"""Explicit integration checks against the retained F3/F4, F5 and F6 copies."""

import json
import os
from pathlib import Path

import pytest

from agent import tools
from agent.llm_client import _render_loop_message
from agent.loop import _evidence_facts
from db_compile.entity_resolver import EntityResolver
from db_compile.tool_provenance import public_profile_preview
from scripts import stage_f3_f4_prices as prices
from scripts.qa_bench import load_questions
from scripts.stage_f3_f4_source_adoption import CORPUS, MANIFEST, SCOPES, query, select_documents
from scripts.stage_f4_custodian_guard_preview import PREVIEW, SOURCES, stage_preview


SUPPLEMENT = Path(__file__).resolve().parents[2] / "benchmarks/v3_edition11/qa_gold_v3.8_custodes_supplement.json"


def test_custodes_supplement_matches_all_missing_price_schedules(root):
    questions = load_questions(gold_path=SUPPLEMENT)
    document = json.loads(SUPPLEMENT.read_bytes())
    assert [item["id"] for item in questions] == list(range(201, 213))
    pages, audit = prices.snapshot(root, root / "f4/source-adoption-20261210/approved-stage-v1", "points")
    slug = "adeptus-custodes"
    captured = audit["pages"][slug]
    assert document["meta"]["points"] == {
        "url": captured["source"], "sha256": captured["sha256"], "captured_at": captured["captured_at"]}
    verified = set()
    for item in document["details"][:-1]:
        assert item["gold_type"] == "points" and "2026-12-10" in item["question"]
        assert item["heading"].replace("‑", "-") in item["question"].upper()
        rows = [(index, row) for index, row in enumerate(pages[slug]["rows"])
                if row["kind"] == "unit" and row["unit"] == item["heading"]]
        assert rows and not verified.intersection(index for index, _ in rows)
        verified.update(index for index, _ in rows)
        if len(rows) == 4:
            assert all(row["tier"] == "YOUR UNIT COSTS" for _, row in rows)
            expected = "，".join(f"{row['models'].split()[0]} 人 {row['cost']} 分" for _, row in rows) + "。"
        else:
            (_, first), (_, later) = rows
            end = {"YOUR 1ST TO 2ND UNITS COST": 2, "YOUR 1ST TO 3RD UNITS COST": 3}[first["tier"]]
            assert later["tier"] == {2: "YOUR 3RD + UNIT COSTS", 3: "YOUR 4TH + UNIT COSTS"}[end]
            assert first["models"] == later["models"]
            size = first["models"].split()[0]
            count = "辆" if size == "1" else "人"
            expected = (f"{size} {count}一队，第 1 至 {end} 队每队 {first['cost']} 分，"
                        f"第 {end + 1} 队起每队 {later['cost']} 分。")
        assert item["gold"] == expected
    assert verified == {*range(33, 37), 41, 42, 51, 52, 57, 58, 63, 64, *range(75, 79), *range(86, 98)}


def test_custodes_schedules_reach_the_prompt_and_fallback(root, tmp_path):
    folder, _, pin = prices.PINS["points"]
    source = root / "finish-20261212/continue-f5-set/run-integrated-01" / folder / "wh40k.sqlite"
    database = tmp_path / "december.sqlite"
    database.write_bytes(prices.verified_bytes(source, pin))
    resolver = EntityResolver(db_path=database, terms_path=tmp_path / "terms.json")
    pages, _ = prices.snapshot(root, root / "f4/source-adoption-20261210/approved-stage-v1", "points")
    rows = pages["adeptus-custodes"]["rows"]
    for case in json.loads(SUPPLEMENT.read_bytes())["details"][:-1]:
        title = case["heading"].replace("‑", "-")
        query = case["question"].split("，", 1)[1][:len(title)]
        assert query.upper() == title
        expected = [(row["tier"], row["models"], row["cost"]) for row in rows if row["unit"] == case["heading"]]
        assert expected
        for tool, result in [
            ("calc_points", tools.calc_points([query], db_path=database, resolver=resolver)),
            ("get_datasheet", tools.get_datasheet(query, db_path=database, resolver=resolver)),
            ("get_entity", tools.get_entity(query, wiki_root=tmp_path / "wiki", resolver=resolver)),
        ]:
            wire = _render_loop_message({"role": "tool", "name": tool, "content": result})
            payload = json.loads(wire["content"].split("\n", 1)[1])
            record = payload["units"][0] if tool == "calc_points" else payload
            assert record["points_only"] and record["unit_id"] is None and record["effective_date"] is None
            assert [(row["tier"], row["models"], row["cost"]) for row in record["official_prices"]] == expected
            facts = _evidence_facts(tool, result)
            for tier, models, cost in expected:
                assert any(tier in fact and models in fact and f"官方点数 {cost}" in fact for fact in facts)


def test_custodes_supplement_preview_cannot_claim_current_rules(root, tmp_path):
    source = root / "f4/source-adoption-20261210/guard-preview"
    for filename, pin in SOURCES.values():
        (tmp_path / filename).write_bytes(prices.verified_bytes(source / filename, pin))
    receipt = json.loads(stage_preview(tmp_path).read_bytes())
    document = json.loads(SUPPLEMENT.read_bytes())
    assert document["meta"]["preview"] == {"url": PREVIEW, "sha256": SOURCES["preview"][1], "effective_date": None}
    item = document["details"][-1]
    assert not receipt["ready_to_apply"] and receipt["effective_date"] is None
    assert receipt["title"] in item["question"] and item["gold_type"] == "rule"
    profile = receipt["card"]["profile"]
    preview = public_profile_preview(receipt["title"], "adeptus-custodes")
    assert preview["profile"] == profile and preview["effective_date"] is None
    assert preview["source"]["url"] == PREVIEW and preview["source"]["sha256"] == SOURCES["preview"][1]
    assert preview["source"]["article"] == receipt["card"]["article"]
    assert f'"datePublished":"{preview["source"]["date"]}"' in (tmp_path / SOURCES["article"][0]).read_text("utf8")
    assert item["gold"] == (f"官方公开预览为 T{profile['T']}、W{profile['W']}、OC{profile['OC']}。"
                            "仅凭预览无法确认现行正式兵牌或生效日期。")


@pytest.fixture(scope="module")
def root():
    return Path(os.environ["F3_F4_PRICE_SCRATCH"])


@pytest.fixture(scope="module")
def overlay(root, tmp_path_factory):
    destination = tmp_path_factory.mktemp("prices") / "result"
    prices.build(root, destination)
    return destination


@pytest.fixture(scope="module")
def audit(overlay):
    return json.loads((overlay / MANIFEST).read_bytes())


def test_inventory_and_limits(root, audit, overlay):
    assert audit["documents_scanned"] == 754
    historical, = audit["historical_pdf_prices_not_projected"]
    assert (historical["index"], historical["listing_id"], historical["page"]) == (415, "31", 66)
    assert historical["effective_date"] == "2026-08-26"
    assert audit["blocked_carriers"] == ["000008930003", "000001449"]
    assert audit["current_cards_inserted"] == 0
    assert {item.name for item in overlay.iterdir()} == {CORPUS, MANIFEST}
    parent = root / "f4/source-adoption-20261210/approved-stage-v1"
    originals = select_documents(parent, "en", "points")
    archived = select_documents(overlay, "en", "history")
    assert len(archived) == len(originals) == 3
    for doc, old in zip(archived, originals, strict=True):
        assert doc["page_content"] == old["page_content"]
        assert doc["metadata"]["status"] == "historical"
        for key, value in old["metadata"].items():
            if key not in {"status", "scope"}:
                assert doc["metadata"][key] == value


@pytest.mark.parametrize("scope, date, superior, first, later", [
    ("points", "2026-12-10", 35, 230, 260), ("history", "2026-11-29", 30, 240, 270),
])
def test_scoped_queries(overlay, audit, scope, date, superior, first, later):
    auric, = query(overlay, "Superior Creation", "en", scope, "01")
    guard, = query(overlay, "Custodian Guard Sodality", "en", scope, "01")
    aquila, = query(overlay, "Aquila Kill Team", "en", scope, "26")
    assert f"Superior Creation at {superior} points" in auric["page_content"]
    assert "pending" in auric["metadata"]["limitation"]
    assert [row["cost"] for row in auric["metadata"]["price_rows"]] == [10, 20, superior]
    assert f"{first} points for 3 models for the first through third units" in guard["page_content"]
    assert f"{later} points for 3 models for the fourth and later units" in guard["page_content"]
    assert "preview only" in guard["metadata"]["limitation"]
    assert aquila["metadata"]["unit_id"] == "000004174"
    assert "110 points for 5 models or 210 points for 10 models" in aquila["page_content"]
    assert "unverified" in aquila["page_content"]
    assert {row["section"] for row in aquila["metadata"]["price_rows"]} == {"UNITS"}
    for doc in (auric, guard, aquila):
        meta = doc["metadata"]
        assert meta["mode"] == "matched_play" and meta["layer"] == "points"
        assert meta["status"] == ("current" if scope == "points" else "historical")
        assert meta["scope"] == scope and meta["effective_date"] is None
        assert meta["fetched_at"].startswith(date)
        assert meta["captured_at"].startswith(date) if scope == "points" else meta["captured_at"] is None
        page = audit[scope]["pages"][prices.FACTIONS[meta["listing_id"]]]
        assert all(meta[key] == value for key, value in page.items())
    assert not query(overlay, "Aquila Kill Team", "en", scope, "01")
    assert not query(overlay, "Superior Creation", "en", scope, "26")
    assert not query(overlay, "Custodian Guard Sodality", "zh", scope)
    assert not query(overlay, "Gyrfalcon Praesidium Gunwagon Wreckas Ferren", "en", scope)


def test_no_other_scopes(overlay):
    for scope in SCOPES.keys() - {"points", "history"}:
        assert not select_documents(overlay, "en", scope)
    with pytest.raises(ValueError, match="scope"):
        select_documents(overlay, "en", "all")


def test_identity_is_not_an_ordinal(audit):
    old = audit["history"]["controls_not_indexed"]
    current = audit["points"]["controls_not_indexed"]
    assert [(row["ordinal"], row["cost"]) for row in current["aquila"]] == [
        (20, 110), (21, 210), (57, 110), (58, 210)]
    primary = old["aquila"][0]
    assert prices.bind(current["aquila"][::-1], primary)["section"] == "UNITS"
    with pytest.raises(ValueError, match="one exact"):
        prices.bind(current["aquila"][2:], primary)
    with pytest.raises(ValueError, match="one exact"):
        prices.bind(current["aquila"] * 2, primary)
    previous = old["custodes"]
    updated = current["custodes"]
    assert [(row["ordinal"], row["cost"]) for row in (previous[2], updated[2])] == [(66, 25), (67, 35)]
    assert prices.bind(updated, previous[2])["models"] == "per Praesidium Shield"
    assert updated[2]["tier"] == "WARGEAR OPTIONS"
    assert [row["tier"] for row in updated[:2]] == ["YOUR 1ST TO 2ND UNITS COST", "YOUR 3RD + UNIT COSTS"]
    with pytest.raises(ValueError, match="one exact"):
        prices.bind(updated, previous[0])


def test_f6_is_evidence_only(audit):
    assert audit["f6_orks"]["matching_rows"] == 155
    assert not audit["f6_orks"]["released_rules_verified"]
    assert audit["f6_orks"]["sha256"] != audit["points"]["pages"]["orks"]["sha256"]
    old = audit["history"]["controls_not_indexed"]["orks"]
    rows = audit["points"]["controls_not_indexed"]["orks"]
    changed = [(row["unit"], row["models"], prices.bind(old, row)["cost"], row["cost"]) for row in rows
               if row["kind"] == "enhancement" and row["cost"] != prices.bind(old, row)["cost"]]
    assert changed == [("BLITZ BRIGADE", "Targetin’ Gizmos (Upgrade)", 25, 35), ("WRECKAS", "Kaptin's Hat", 25, 35)]
    assert [(row["models"], row["cost"]) for row in rows if row["unit"] == "GUNWAGON"] == [
        ("1 model", 150), ("1 model", 160), ("per Zzap Gun", 10)]
    assert [row["cost"] for row in rows if row["unit"] == "RUNTHERD"] == [10]


def test_replay_and_drift(root, overlay, tmp_path):
    replay = tmp_path / "replay"
    prices.build(root, replay)
    for filename in (MANIFEST, CORPUS):
        assert (replay / filename).read_bytes() == (overlay / filename).read_bytes()
    with pytest.raises(FileExistsError):
        prices.build(root, replay)
    (replay / CORPUS).write_bytes(b"changed")
    with pytest.raises(ValueError, match="hash mismatch"):
        select_documents(replay, "en", "points")


def test_wrong_raw_source_does_not_publish(root, tmp_path, monkeypatch):
    original = prices.verified_bytes

    def mismatch(path, sha):
        return original(path, "0" * 64 if path.name == "adeptus-custodes.html" else sha)

    monkeypatch.setattr(prices, "verified_bytes", mismatch)
    with pytest.raises(ValueError, match="hash mismatch: adeptus-custodes.html"):
        prices.build(root, tmp_path / "rejected")
    assert not (tmp_path / "rejected").exists()
