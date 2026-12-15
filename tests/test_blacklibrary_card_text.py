import hashlib
import json
import sqlite3
from contextlib import closing

import pytest

from agent.tools import get_datasheet
from db_compile import blacklibrary_cards
from db_compile.blacklibrary import populate_zh_details
from db_compile.blacklibrary_cards import card_text
from scripts.fetch_blacklibrary_snapshot import Snapshot
from scripts.stage_blacklibrary_cards import stage_cards
from tests.roster_fixtures import create_schema, insert_unit
from web_api.codex import unit_card


UNIT = "000002100"
LISTING = {"id": 27, "gameId": 2, "unitEnglishName": "Adrax Agatone", "unitName": "阿加通连长",
           "topName": "火蜥蜴", "unitDetail": None}


@pytest.fixture
def database(tmp_path):
    path = tmp_path / "cards.sqlite"
    with closing(sqlite3.connect(path)) as conn, conn:
        create_schema(conn)
        conn.execute("INSERT INTO factions(id,name) VALUES('SM','Space Marines')")
        insert_unit(conn, UNIT, LISTING["unitEnglishName"], "SM", ["Adeptus Astartes", "Salamanders"],
                    points={"items": [{"desc": "1 model", "cost": 90}]})
        conn.executemany("INSERT INTO abilities(id,owner_id,name_en,text_zh) VALUES(?,?,?,?)", [
            ("first", UNIT, "Unto the Anvil", "Original one."),
            ("second", UNIT, "Lord of the Pyroclasts", "Original two."),
        ])
    populate_zh_details(path, [{"id": 27, "name_en": LISTING["unitEnglishName"], "name_zh": LISTING["unitName"],
                                "faction_zh": LISTING["topName"], "detail": {
                                    "能力": [{"name": "【阵营技能】：战斗条令"},
                                           {"name": "熔岩之主", "contentHtml": "<p>已收录的中文。</p>"}],
                                    "简介": [{"type": "h3", "content": "关键词"},
                                             {"type": "text", "content": [{"text": "步兵"}]},
                                             {"type": "h3", "content": "单位构成"},
                                             {"type": "text", "content": [{"text": "1个模型，80分"}]}]}}])
    return path


def capture(tmp_path, monkeypatch, **overrides):
    power = {"id": 13005, "gameId": 2, "powerType": 5, "status": 1, "topName": "火蜥蜴",
             "unitName": "阿加通连长", "powerName": "熔岩之主",
             "effect": json.dumps({"remark": "每场战斗限一次", "contentHtml": "<p>技能正文。</p>"}), **overrides}
    data = {**LISTING, "unitDetail": json.dumps({"能力": [], "单位分数": [123]}),
            "unitScore": 123, "powerDTOS": [power]}
    snapshot = Snapshot(tmp_path / "source", interval=0)
    response = type("Response", (), {"raise_for_status": lambda self: None,
                                     "json": lambda self: {"code": 200, "data": data}})()
    monkeypatch.setattr(snapshot.session, "post", lambda *args, **kwargs: response)
    snapshot.output("units.json", [LISTING])
    snapshot.fetch_details([LISTING])
    snapshot.checkpoint()
    return snapshot.out


def reviewed_fixture(source, output, monkeypatch):
    result = stage_cards(source, output)
    monkeypatch.setattr(blacklibrary_cards, "SNAPSHOT_SHA256", result["sha256"], raising=False)
    return result


@pytest.mark.parametrize("reviewed", [True, False])
def test_changed_entries_do_not_inherit_source_identity(database, tmp_path, monkeypatch, reviewed):
    output = database.with_suffix(".blacklibrary.json")
    reviewed_fixture(capture(tmp_path, monkeypatch), output, monkeypatch)
    snapshot = json.loads(output.read_bytes())
    record = snapshot["cards"]["27"]
    if reviewed:
        monkeypatch.setitem(blacklibrary_cards.REVIEWED_CARDS, UNIT, ("27", "SM", record["capture_sha256"]))
    assert unit_card(database, UNIT).blacklibrary.abilities
    record["entries"][0]["contentHtml"] = "<p>其他单位的技能。</p>"
    output.write_text(json.dumps(snapshot), encoding="utf8")
    card = unit_card(database, UNIT)
    assert card.blacklibrary is None and not card.blacklibrary_faction_labels
    assert card.abilities == unit_card(database, UNIT, "en").abilities
    assert "其他单位" not in card.model_dump_json()


@pytest.mark.parametrize("change", ["truncated", "null", "label", "missing", "content"])
def test_invalid_snapshot_falls_back_to_originals(database, tmp_path, monkeypatch, change):
    output = database.with_suffix(".blacklibrary.json")
    stage_cards(capture(tmp_path, monkeypatch), output)
    snapshot = json.loads(output.read_bytes())
    record = snapshot["cards"]["27"]
    if change == "missing":
        del snapshot["cards"]["27"]
    elif change == "null":
        record["entries"] = None
    elif change == "label":
        record["labels"] = [None]
    elif change == "content":
        record["entries"][0]["contentHtml"] = {"invalid": True}
    data = b'{"cards":' if change == "truncated" else json.dumps(snapshot).encode()
    output.write_bytes(data)
    monkeypatch.setattr(blacklibrary_cards, "SNAPSHOT_SHA256", hashlib.sha256(data).hexdigest(), raising=False)
    card = unit_card(database, UNIT)
    assert card.blacklibrary is None and not card.blacklibrary_faction_labels
    assert card.abilities == unit_card(database, UNIT, "en").abilities
    assert card.pts == "90"
    evidence = get_datasheet(UNIT, db_path=database)
    assert not evidence.get("blacklibrary_faction_labels")
    assert evidence["datasheet_zh"]["能力"] == []


@pytest.mark.parametrize("source_id", ["122", "293", "961"])
def test_missing_snapshot_cannot_restore_excluded_abilities(database, source_id):
    with closing(sqlite3.connect(database)) as conn, conn:
        conn.execute("UPDATE blacklibrary_detail_identity SET source_id=?", (source_id,))
    card = unit_card(database, UNIT)
    assert not card.blacklibrary and not card.blacklibrary_faction_labels
    assert card.abilities == unit_card(database, UNIT, "en").abilities
    assert not get_datasheet(UNIT, db_path=database).get("blacklibrary_faction_labels")


def test_labels_follow_the_selected_ability_version(database, tmp_path, monkeypatch):
    output = database.with_suffix(".blacklibrary.json")
    stage_cards(capture(tmp_path, monkeypatch), output)
    snapshot = json.loads(output.read_bytes())
    snapshot["cards"]["27"]["labels"] = ["来源的阵营技能"]
    data = json.dumps(snapshot).encode()
    output.write_bytes(data)
    monkeypatch.setattr(blacklibrary_cards, "SNAPSHOT_SHA256", hashlib.sha256(data).hexdigest(), raising=False)
    card = unit_card(database, UNIT)
    assert card.blacklibrary_faction_labels == card.blacklibrary.faction_labels == ["来源的阵营技能"]
    assert get_datasheet(UNIT, db_path=database)["blacklibrary_faction_labels"] == card.blacklibrary.faction_labels


def test_card_keeps_unpaired_chinese_and_all_english_rows_separate(database):
    chinese = unit_card(database, UNIT)
    english = unit_card(database, UNIT, "en")
    assert chinese.abilities == english.abilities
    assert [entry.name for entry in english.abilities] == ["Unto the Anvil", "Lord of the Pyroclasts"]
    assert "blacklibrary" not in english.model_dump(by_alias=True)
    source = chinese.model_dump(by_alias=True)["blacklibrary"]
    assert source["sourceId"] == "27" and source["keywords"] == ["步兵"]
    assert [entry["text"] for entry in source["abilities"]] == ["已收录的中文。"]
    assert chinese.blacklibrary_faction_labels == ["战斗条令"]
    assert chinese.pts == english.pts == "90"


def test_secondary_ability_field_and_content_only_text():
    data = card_text({"能力": [{"name": "【阵营技能】：战斗条令"}],
                      "技能": [{"name": "日铸", "content": [{"content": [{"text": "中文原文。"}]}]}]})
    assert data["labels"] == ["战斗条令"]
    assert [entry["name"] for entry in data["entries"]] == ["日铸"]


def test_generic_chapter_source_does_not_qualify_a_same_named_chapter_card(database):
    with closing(sqlite3.connect(database)) as conn, conn:
        conn.execute("UPDATE blacklibrary_detail_identity SET source_faction_zh='星际战士'")
        conn.execute("UPDATE unit_zh_detail SET faction_zh='星际战士'")
        conn.execute("UPDATE units SET keywords_json=?", (json.dumps({"faction_keywords": [
            "Black Templars", "Adeptus Astartes"]}),))
    card = unit_card(database, UNIT)
    assert not card.blacklibrary and not card.blacklibrary_faction_labels
    with closing(sqlite3.connect(database)) as conn, conn:
        conn.execute("UPDATE units SET keywords_json=?", (json.dumps({"faction_keywords": ["Adeptus Astartes"]}),))
    assert unit_card(database, UNIT).blacklibrary.source_id == "27"


def test_source_heading_cost_is_not_a_price_and_rule_numbers_survive(database, tmp_path, monkeypatch):
    source = capture(tmp_path, monkeypatch, powerName="风暴盾（10分）", effect=json.dumps({"remark": "结果为 4+。"}))
    reviewed_fixture(source, database.with_suffix(".blacklibrary.json"), monkeypatch)
    card = unit_card(database, UNIT)
    assert card.pts == "90"
    assert card.blacklibrary.abilities[0].name == "风暴盾"
    assert card.blacklibrary.abilities[0].text == "结果为 4+。"


def test_keywords_exclude_price_prose_editor_notes_and_model_specific_lists():
    detail = {"简介": [
        {"type": "h3", "content": "关键词："},
        {"type": "text", "content": [{"text": "步兵"}, {"text": "手雷"}]},
        {"type": "text", "content": [{"text": "1-2个单位花费 280分，3+单位花费300分。"}]},
        {"type": "h3", "content": "阵营关键词"},
        {"type": "text", "content": [{"text": "帝国"}]},
        {"type": "text", "content": [{"text": "维护者注：说明"}]},
    ]}
    assert card_text(detail)["keywords"] == ["步兵", "手雷"]
    assert card_text(detail)["faction_keywords"] == ["帝国"]
    detail["简介"][2]["content"] = [{"text": "其他模型"}]
    assert not card_text(detail)["keywords"]


@pytest.mark.parametrize("has_originals", [True, False])
def test_fresh_version_has_precedence_and_keeps_english_rows(database, tmp_path, monkeypatch, has_originals):
    with closing(sqlite3.connect(database)) as conn, conn:
        if has_originals:
            conn.execute("UPDATE abilities SET name_zh='熔岩之主' WHERE id='first'")
        else:
            conn.execute("DELETE FROM abilities")
    source = capture(tmp_path, monkeypatch, effect=json.dumps({"remark": "来源中只有备注。"}))
    reviewed_fixture(source, database.with_suffix(".blacklibrary.json"), monkeypatch)
    card = unit_card(database, UNIT)
    assert card.abilities == unit_card(database, UNIT, "en").abilities
    assert len(card.abilities) == (2 if has_originals else 0)
    assert [ability.text for ability in card.blacklibrary.abilities] == ["来源中只有备注。"]
    assert "已收录的中文" not in card.model_dump_json()


def test_verified_capture_recovers_empty_list_without_changing_database(database, tmp_path, monkeypatch):
    with closing(sqlite3.connect(database)) as conn, conn:
        conn.execute("UPDATE unit_zh_detail SET abilities_json='[]'")
    before = database.read_bytes()
    original = unit_card(database, UNIT, "en")
    assert not unit_card(database, UNIT).blacklibrary.abilities
    output = database.with_suffix(".blacklibrary.json")
    result = reviewed_fixture(capture(tmp_path, monkeypatch), output, monkeypatch)
    assert result["cards"] == 1 and not result["excluded"]
    card = unit_card(database, UNIT)
    assert card.blacklibrary.abilities[0].text == "每场战斗限一次\n技能正文。"
    assert card.blacklibrary.captured_at
    assert original == unit_card(database, UNIT, "en")
    assert card.abilities == original.abilities and card.pts == original.pts
    assert "单位分数" not in output.read_text(encoding="utf8")
    assert before == database.read_bytes()


@pytest.mark.parametrize("change", [
    "UPDATE blacklibrary_detail_identity SET faction_id='AM'",
    "UPDATE blacklibrary_detail_identity SET canonical_name_en='Someone else'",
    "UPDATE blacklibrary_detail_identity SET source_faction_zh='星界军'",
    "UPDATE unit_zh_detail SET faction_zh='星界军'",
    "CREATE TABLE official_rule_revisions AS SELECT '000002100' AS unit_id",
])
def test_identity_or_new_official_revision_blocks_community(database, tmp_path, monkeypatch, change):
    reviewed_fixture(capture(tmp_path, monkeypatch), database.with_suffix(".blacklibrary.json"), monkeypatch)
    with closing(sqlite3.connect(database)) as conn, conn:
        conn.execute(change)
    card = unit_card(database, UNIT)
    assert card.blacklibrary is None and not card.blacklibrary_faction_labels
    assert card.abilities == unit_card(database, UNIT, "en").abilities


@pytest.mark.parametrize("change", [{"gameId": 1}, {"unitName": "其他单位"}, {"topName": "帝国特勤"}])
def test_power_identity_must_match_parent(tmp_path, monkeypatch, change):
    with pytest.raises(ValueError, match="No verified"):
        stage_cards(capture(tmp_path, monkeypatch, **change), tmp_path / "out.json")


def test_tampered_capture_never_published(tmp_path, monkeypatch):
    source = capture(tmp_path, monkeypatch)
    raw = next((source / "raw/unit-details").glob("*.json"))
    raw.write_bytes(raw.read_bytes() + b"\n")
    with pytest.raises(ValueError, match="hash mismatch"):
        stage_cards(source, tmp_path / "out.json")
    assert not (tmp_path / "out.json").exists()


@pytest.mark.parametrize("failure", ["incomplete", "missing", "failed"])
def test_incomplete_snapshot_cannot_replace_published_file(tmp_path, monkeypatch, failure):
    source = capture(tmp_path, monkeypatch)
    manifest = source / "manifest.json"
    data = json.loads(manifest.read_text(encoding="utf8"))
    if failure == "incomplete":
        data["details_progress"]["processed"] = 0
    elif failure == "missing":
        data["requests"].clear()
    else:
        next(iter(data["requests"].values()))["status"] = "failed"
    manifest.write_text(json.dumps(data), encoding="utf8")
    output = tmp_path / "cards.blacklibrary.json"
    output.write_bytes(b"existing")
    with pytest.raises(ValueError, match="Incomplete|Missing|No verified"):
        stage_cards(source, output)
    assert output.read_bytes() == b"existing"


def test_output_cannot_replace_database_or_raw_capture(database, tmp_path, monkeypatch):
    source = capture(tmp_path, monkeypatch)
    for target in (database, source / "units.json"):
        before = target.read_bytes()
        with pytest.raises(ValueError, match="separate JSON"):
            stage_cards(source, target)
        assert target.read_bytes() == before


def test_independent_capture_requires_reviewed_identity_without_legacy_detail(database, tmp_path, monkeypatch):
    with closing(sqlite3.connect(database)) as conn, conn:
        conn.execute("DELETE FROM unit_zh_detail")
        conn.execute("DELETE FROM blacklibrary_detail_identity")
    output = database.with_suffix(".blacklibrary.json")
    reviewed_fixture(capture(tmp_path, monkeypatch), output, monkeypatch)
    record = json.loads(output.read_bytes())["cards"]["27"]
    assert unit_card(database, UNIT).blacklibrary is None
    monkeypatch.setitem(blacklibrary_cards.REVIEWED_CARDS, UNIT, ("27", "SM", record["capture_sha256"]))
    chinese = unit_card(database, UNIT)
    english = unit_card(database, UNIT, "en")
    assert chinese.blacklibrary.source_id == "27"
    assert chinese.blacklibrary.abilities[0].text == "每场战斗限一次\n技能正文。"
    assert not english.blacklibrary and chinese.abilities == english.abilities
    assert chinese.pts == english.pts == "90"
    with closing(sqlite3.connect(database)) as conn, conn:
        conn.execute("CREATE TABLE official_rule_revisions AS SELECT ? AS unit_id", (UNIT,))
    assert unit_card(database, UNIT).blacklibrary is None


@pytest.mark.parametrize("drift", ["hash", "source", "name", "faction", "chapter", "exclusion"])
def test_independent_capture_rejects_identity_drift(database, tmp_path, monkeypatch, drift):
    output = database.with_suffix(".blacklibrary.json")
    stage_cards(capture(tmp_path, monkeypatch), output)
    snapshot = json.loads(output.read_bytes())
    record = snapshot["cards"]["27"]
    monkeypatch.setitem(blacklibrary_cards.REVIEWED_CARDS, UNIT, ("27", "SM", record["capture_sha256"]))
    if drift == "exclusion":
        snapshot["excluded"]["27"] = "requires review"
    else:
        field = {"hash": "capture_sha256", "source": "id", "name": "name_en",
                 "faction": "faction_zh", "chapter": "faction_zh"}[drift]
        record[field] = "星际战士" if drift == "chapter" else "changed"
    output.write_text(json.dumps(snapshot), encoding="utf8")
    monkeypatch.setattr(blacklibrary_cards, "SNAPSHOT_SHA256", hashlib.sha256(output.read_bytes()).hexdigest(), raising=False)
    card = unit_card(database, UNIT)
    assert not card.blacklibrary and not card.blacklibrary_faction_labels
    assert card.abilities == unit_card(database, UNIT, "en").abilities
