"""Exercise the two detail-only guards without shipping the community cache."""
import hashlib
import json
import sqlite3
from contextlib import closing
from copy import deepcopy

import pytest

from db_compile import blacklibrary_identity as identity
from db_compile.blacklibrary import build_blacklibrary_docs, load_zh_detail, populate_zh_details
from db_compile.zh_weapons import _localized_profiles
from web_api.codex import _load_zh_composition
from web_api.entity_card import _abilities
from wiki_engine.from_db import render_unit


AM = "000001396"
ADM = "000000840"
RECORDS = [
    dict(id=214, name_en=" Tech-Priest Enginseer", faction_zh="星界军", name_zh="技术技师机械教士"),
    dict(id=598, name_en="TECH-PRIEST ENGINSEER", faction_zh="机械修会", name_zh="工造修士"),
]


@pytest.fixture
def database(tmp_path):
    path = tmp_path / "units.sqlite"
    with closing(sqlite3.connect(path)) as conn, conn:
        conn.execute("CREATE TABLE units(id PRIMARY KEY, name_en, faction_id, name_zh, keywords_json)")
        conn.execute("CREATE TABLE aliases(alias, canonical_id)")
        conn.execute("INSERT INTO aliases VALUES ('技术祭司机械教士',?)", (AM,))
        for cid, name, faction, display, keywords, faction_name in [
            (AM, "Tech-Priest Enginseer", "AM", "工造修士",
             ["Imperium", "Tech-Priest Enginseer", "Infantry", "Character"], "Astra Militarum"),
            (ADM, "Tech-priest Enginseer", "AdM", "技术祭司机械教士",
             ["Infantry", "Cult Mechanicus", "Enginseer", "Tech-Priest", "Character", "Imperium"],
             "Adeptus Mechanicus"),
        ]:
            payload = json.dumps(dict(keywords=keywords, faction_keywords=[faction_name]))
            conn.execute("INSERT INTO units VALUES (?,?,?,?,?)", (cid, name, faction, display, payload))
    return path


@pytest.fixture
def records(monkeypatch):
    """Pin small stand-ins only for the positive and mutation tests."""
    rows = deepcopy(RECORDS)
    for row in rows:
        row.update(detail={"能力": [{"name": "Rule", "contentHtml": "unreviewed text",
                                    "content": [{"content": [{"text": "unreviewed text"}]}]}],
                           "简介": [{"type": "h3", "content": "单位构成"},
                                    {"content": [{"text": "1 名模型，45分"}]}]},
                   provenance={"status": "verified_capture", "capture": str(row["id"])})
        encoded = json.dumps(row, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        monkeypatch.setitem(identity._ENGINSEER_SHA256, str(row["id"]),
                            hashlib.sha256(encoded.encode()).hexdigest())
        row["provenance"] = {"status": "retained_previous_cache", "previous": row["provenance"]}
    return rows


def project(database, rows):
    with closing(sqlite3.connect(database)) as conn:
        def protected():
            return (list(conn.execute("SELECT * FROM units")), list(conn.execute("SELECT * FROM aliases")))
        before = protected()
        populate_zh_details(database, rows)
        assert protected() == before
        result = dict(conn.execute("SELECT canonical_id,source_id FROM blacklibrary_detail_identity"))
        assert set(result) == {cid for cid, in conn.execute("SELECT canonical_id FROM unit_zh_detail")}
        return result


def test_exact_pairs_in_both_orders_and_without_peer(database, records):
    original = deepcopy(records)
    for rows in (records, records[::-1]):
        assert project(database, rows) == {AM: "214", ADM: "598"}
    assert project(database, records[:1]) == {AM: "214"}
    assert project(database, records[1:]) == {ADM: "598"}
    assert records == original


@pytest.mark.parametrize("change", [dict(id=True), dict(id=9876), dict(id=598), dict(faction_zh="机械修会"),
                                    dict(faction_zh=None), dict(name_en="Changed"), dict(provenance=None),
                                    dict(detail={"能力": []}), dict(provenance={"status": "verified_capture"})])
def test_changed_source_denied(database, records, change):
    assert project(database, [dict(records[0], **change)]) == {}


@pytest.mark.parametrize("change", ["faction_id='AdM'", "name_en='Tech-priest Enginseer'",
                                    "name_en='Other'", "keywords_json='{}'", "keywords_json='invalid'",
                                    "id='replacement'"])
def test_changed_canonical_denied(database, records, change):
    with closing(sqlite3.connect(database)) as conn, conn:
        conn.execute(f"UPDATE units SET {change}, name_zh=? WHERE id=?", (records[0]["name_zh"], AM))
    assert project(database, records) == {ADM: "598"}


def test_missing_canonical_evidence_denied(database, records):
    with closing(sqlite3.connect(database)) as conn, conn:
        conn.execute("ALTER TABLE units RENAME COLUMN keywords_json TO missing")
    assert project(database, records) == {}
    assert identity.scoped_detail_ids(records[0], [AM], {AM: "AM"}) == []


def test_unpinned_record_or_zh_fallback_cannot_claim_either_target(database):
    for row in RECORDS:
        assert project(database, [dict(row, detail={"能力": []}, provenance={"status": "verified_capture"})]) == {}
    for display in ("工造修士", "技术祭司机械教士"):
        other = dict(id=50, name_en="Unrelated", name_zh=display, detail={"能力": []})
        assert project(database, [other]) == {}


@pytest.fixture
def localized(database, records):
    with closing(sqlite3.connect(database)) as conn, conn:
        conn.executescript("""
            ALTER TABLE units ADD COLUMN points_json TEXT;
            ALTER TABLE units ADD COLUMN version TEXT;
            CREATE TABLE abilities(owner_id,scope,name_en,name_zh,text_zh);
            CREATE TABLE models(unit_id,name,m,t,sv,invuln,w,ld,oc);
            CREATE TABLE weapons(unit_id,name_en,name_zh,range,a,bs_ws,s,ap,d,keywords_json);
            CREATE TABLE datasheets(id,link);
        """)
        for uid in (AM, ADM):
            conn.execute("INSERT INTO abilities VALUES (?,'','Rule',NULL,?)", (uid, "English " + uid))
            conn.execute("INSERT INTO datasheets VALUES (?,?)", (uid, "https://wahapedia.ru/wh40k10ed/" + uid))
    assert project(database, records) == {AM: "214", ADM: "598"}
    return database


@pytest.mark.parametrize("uid,source_id", [(AM, "214"), (ADM, "598")])
def test_both_enginseers_use_live_english_without_community_citation(localized, uid, source_id):
    detail = load_zh_detail(localized, uid)
    entry, = detail["能力"]
    assert (entry["source"], entry["contentHtml"]) == ("official-db", "English " + uid)
    ability, = _abilities([entry], [{"name_en": "Rule", "text": "English " + uid}])
    assert (ability.name, ability.tag, ability.text) == ("Rule", "结构库英文", "English " + uid)
    doc, = [doc for doc in build_blacklibrary_docs(localized) if doc.metadata["canonical_id"] == uid]
    assert doc.metadata["source_id"] == source_id
    assert doc.metadata["ability_policy"] == "english_only"
    assert all(text not in doc.page_content for text in ("English", "unreviewed text", "**能力**"))
    with closing(sqlite3.connect(localized)) as conn, conn:
        conn.execute("UPDATE abilities SET text_zh='Revised wording' WHERE owner_id=?", (uid,))
        page, _ = render_unit(conn, uid, detail["faction_zh"])
        assert "Revised wording" in page.body and "unreviewed text" not in page.body
        assert "【结构库英文】" in page.body and "【官方英文】" not in page.body
        assert "https://wahapedia.ru/wh40k10ed/" + uid in page.fm.sources[0]["book"]
        assert _load_zh_composition(conn, uid, [{"desc": "1 model", "cost": 45}]) == ["1 名模型，45分"]
    assert load_zh_detail(localized, uid)["能力"][0]["contentHtml"] == "Revised wording"


@pytest.mark.parametrize("damage", ["cross_faction", "missing", "changed_source", "changed_keywords"])
def test_untrusted_overlay_cannot_leak_via_other_consumers(localized, damage):
    with closing(sqlite3.connect(localized)) as conn, conn:
        if damage == "cross_faction":
            conn.execute("UPDATE blacklibrary_detail_identity SET source_id='598', "
                         "source_name_en='TECH-PRIEST ENGINSEER',source_faction_zh='机械修会' WHERE canonical_id=?", (AM,))
            conn.execute("UPDATE unit_zh_detail SET faction_zh='机械修会' WHERE canonical_id=?", (AM,))
        elif damage == "missing":
            conn.execute("DELETE FROM blacklibrary_detail_identity WHERE canonical_id=?", (AM,))
        elif damage == "changed_source":
            conn.execute("UPDATE blacklibrary_detail_identity SET source_name_en='other' WHERE canonical_id=?", (AM,))
        else:
            conn.execute("UPDATE units SET keywords_json='{}' WHERE id=?", (AM,))
        conn.execute("UPDATE unit_zh_detail SET stats_json='broken',weapons_json='broken',"
                     "abilities_json='broken' WHERE canonical_id=?", (AM,))
        assert _load_zh_composition(conn, AM, [{"desc": "1 model", "cost": 45}]) == []
        assert set(dict(_localized_profiles(conn))) == {ADM}
        page, _ = render_unit(conn, AM, "星界军")
        assert page.fm.name_zh == "工造修士" and "English " + AM in page.body
    assert load_zh_detail(localized, AM) is None
    assert [doc.metadata["canonical_id"] for doc in build_blacklibrary_docs(localized)] == [ADM]
