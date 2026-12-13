from contextlib import closing
from copy import deepcopy
import json
import sqlite3

import pytest

from agent.llm_client import _render_loop_message
from agent.loop import AgentLoop, AgentResult, _evidence_facts, _evidence_sources
from db_compile import mirror_profiles
from db_compile.schema import ALL_DDL
from db_compile.tool_provenance import body_sources
from web_api.formatter import TraceRecorder, _derive_cites


@pytest.fixture
def profile_db(monkeypatch):
    with closing(sqlite3.connect(":memory:")) as conn:
        for ddl in ALL_DDL:
            conn.execute(ddl)
        conn.execute("INSERT INTO units(id,name_en,faction_id) VALUES('carrier','Sample','AA')")
        conn.execute("INSERT INTO datasheets(id,name,faction_id,source_id,link) "
                     "VALUES('carrier','Sample','AA','1','https://wahapedia.ru/wh40k10ed/sample')")
        conn.execute("INSERT INTO models(unit_id,name,m,t,sv) VALUES('carrier','Example','7','3','3+')")
        conn.execute("INSERT INTO weapons(unit_id,id,name_en,a) VALUES('carrier','row','Example','2')")
        pin = mirror_profiles.profile_fingerprint(conn, "carrier")
        assert pin
        snapshot = {"export_updated": "2026-06-13", "profiles": {"carrier": pin}}
        monkeypatch.setattr(mirror_profiles, "_snapshot", lambda: snapshot)
        yield conn


def test_manifest_hash_and_missing_model():
    snapshot = mirror_profiles._snapshot()
    assert snapshot["export_updated"] == "2026-06-13" and snapshot["edition"] == "10"
    assert len(snapshot["profiles"]) == 1711 and "000003708" not in snapshot["profiles"]


def test_reject_changed_manifest(tmp_path, monkeypatch):
    record = tmp_path / "profiles.json"
    original = mirror_profiles._PROFILE_FILE.read_bytes().replace(b"\r\n", b"\n")
    record.write_bytes(original.replace(b"\n", b"\r\n"))
    monkeypatch.setattr(mirror_profiles, "_PROFILE_FILE", record)
    assert mirror_profiles._snapshot.__wrapped__() == json.loads(original)
    record.write_bytes(original.replace(b"2026-06-13", b"2026-06-14"))
    with pytest.raises(ValueError, match="manifest has changed"):
        mirror_profiles._snapshot.__wrapped__()


@pytest.mark.parametrize("operation", [
    "UPDATE units SET faction_id='BB'",
    "UPDATE units SET name_en='Other'",
    "UPDATE datasheets SET link='https://wahapedia.ru/wh40k11ed/sample'",
    "UPDATE datasheets SET source_id='2'",
    "UPDATE models SET t='7'",
    "INSERT INTO models(unit_id,name) VALUES('carrier','Extra')",
    "DELETE FROM models",
    "UPDATE weapons SET a='5'",
    "UPDATE weapons SET name_en='Changed'",
    "DELETE FROM weapons",
    "DROP TABLE weapons",
])
def test_drift_cannot_inherit_a_snapshot(profile_db, operation):
    assert mirror_profiles.profile_export_date(profile_db, "carrier") == "2026-06-13"
    profile_db.execute(operation)
    assert mirror_profiles.profile_export_date(profile_db, "carrier") is None
    assert not any(row["scope"] == "historical_profiles" for row in body_sources(profile_db, "carrier"))


def test_localization_and_price_have_separate_dates(profile_db):
    profile_db.row_factory = sqlite3.Row
    profile_db.execute("UPDATE weapons SET name_zh='示例'")
    profile_db.execute("UPDATE units SET points_json='{}',name_zh='示例'")
    original, snapshot = body_sources(profile_db, "carrier")
    assert original["scope"] == "datasheet_base" and original["date"] is None
    assert snapshot["scope"] == "historical_profiles" and snapshot["status"] == "historical"
    assert snapshot["date_kind"] == "mirror_export_update" and snapshot["date"] == "2026-06-13"
    assert snapshot["url"].endswith("/wh40k10ed/Last_update.csv")


def test_historical_source_stays_with_the_matching_carrier(profile_db):
    sources = [dict(source, unit_id="carrier") for source in body_sources(profile_db, "carrier")]
    matches = [{"unit": {"unit_id": key, "name_en": key, "faction_id": "AA"},
                "name_en": "Example", "name_zh": None,
                "profile": dict(kind="melee", range=None, a="2", bs_ws=None, s=None, ap=None, d=None, keywords=[])}
               for key in ("carrier", "other")]
    response = dict(found=True, matches=matches, sources=sources, total=2)
    recorder = TraceRecorder({"get_weapon_profile": lambda: response})
    result = recorder.wrapped_tools()["get_weapon_profile"]()
    lines = _evidence_facts("get_weapon_profile", result)
    assert "2026-06-13" in lines[0] and "2026-06-13" not in lines[1]
    cites = _derive_cites(AgentResult(answer="", intent="查", tool_calls=["get_weapon_profile"]), recorder)
    dated, = [cite for cite in cites if "2026-06-13" in (cite.section or "")]
    assert dated.term == "Example · carrier · AA · carrier" and dated.page is None


def test_homonymous_cards_retain_distinct_citations(profile_db):
    sources = body_sources(profile_db, "carrier")
    trace = TraceRecorder({"get_datasheet": lambda key, faction: {
        "found": True, "body_sources": sources,
        "datasheet": {"unit_id": key, "name_en": "Shared", "faction": faction, "models": [{"t": "3"}]},
    }})
    lookup = trace.wrapped_tools()["get_datasheet"]
    lookup("first", "Alpha")
    lookup("second", "Beta")
    lookup("first", "Alpha")
    cites = _derive_cites(AgentResult(answer="", intent="查", tool_calls=["get_datasheet"]), trace)
    assert [cite.term for cite in cites if "2026-06-13" in (cite.section or "")] == [
        "Shared · Alpha · first", "Shared · Beta · second",
    ]


def test_wiki_does_not_export_the_profile_date_as_a_general_source(profile_db):
    from wiki_engine.from_db import render_unit
    from wiki_engine.models import WikiPage

    profile_db.execute("CREATE TABLE unit_zh_detail(canonical_id, stats_json, abilities_json, weapons_json)")
    page, _ = render_unit(profile_db, "carrier", "Alpha")
    restored = WikiPage.from_markdown(page.to_markdown())
    assert "镜像更新日 2026-06-13" in restored.fm.version["historical_profiles"]
    references = _evidence_sources({"page": restored})
    assert references and "2026-06-13" not in str(references)
    profile_db.execute("UPDATE models SET sv='2+'")
    changed, _ = render_unit(profile_db, "carrier", "Alpha")
    assert "historical_profiles" not in changed.fm.version


def test_long_profile_response_keeps_sources_and_complete_rows(profile_db):
    sources = [dict(source, unit_id="carrier") for source in body_sources(profile_db, "carrier")]
    sources[0]["url"] += "x" * 3800
    data = dict(found=True, matches=[{"unit": {"unit_id": "carrier"}}], sources=sources)
    result = _render_loop_message({"role": "tool", "name": "get_weapon_profile", "content": data})
    rows, citations = result["content"].split("\n", 1)[1].split("\n[兵牌来源证据]\n")
    assert json.loads(rows)["matches"] == data["matches"]
    assert json.loads(citations)["sources"] == data["sources"] == sources


def test_rebuild_rejects_an_unreviewed_receipt(tmp_path):
    from scripts.rebuild_mirror_profiles import reconstruct

    (tmp_path / "manifest.json").write_bytes(b"[]")
    with pytest.raises(ValueError, match="export receipt"):
        reconstruct(tmp_path)


def test_ability_manifest_integrity(tmp_path, monkeypatch):
    entries = mirror_profiles._ability_snapshot()
    assert len(entries) == 1711
    assert sum(len(record[1]) for record in entries.values()) == 1016
    assert entries["000000423"][1] == [["Deadly Demise", "1"], ["Scouts", '9"']]
    copy = tmp_path / "abilities.json"
    data = mirror_profiles._ABILITY_FILE.read_bytes().replace(b"\r\n", b"\n")
    monkeypatch.setattr(mirror_profiles, "_ABILITY_FILE", copy)
    copy.write_bytes(data.replace(b"\n", b"\r\n"))
    assert mirror_profiles._ability_snapshot.__wrapped__() == entries
    copy.write_bytes(data.replace(b"Scouts", b"Changed"))
    with pytest.raises(ValueError, match="ability manifest"):
        mirror_profiles._ability_snapshot.__wrapped__()


@pytest.fixture
def verified_card(profile_db, monkeypatch):
    rows = [{"name_en": "Example skill", "text": "Only in reserve."},
            {"name_en": "Partial", "text": "Once per turn."}]
    record = [mirror_profiles.ability_fingerprint(rows), [["Scouts", '6"'], ["Deadly Demise", "D3"]]]
    monkeypatch.setattr(mirror_profiles, "_ability_snapshot", lambda: {"carrier": record})
    return {"found": True, "body_sources": body_sources(profile_db, "carrier"),
            "abilities": rows, "datasheet": {"unit_id": "carrier", "name_en": "Sample",
                                             "faction": "Alpha", "models": [{"m": "7"}]}}


@pytest.mark.parametrize("question, expected, excluded", [
    ("斥候距离是多少？", 'Scouts 6"', "Deadly Demise"),
    ("What does the Example skill do?", "Only in reserve.", "Once per turn."),
    ("What is its Deadly Demise value?", "Deadly Demise D3", "Scouts"),
])
def test_ability_sources_reach_provider_fallback_and_citation(verified_card, question, expected, excluded):
    from tests.test_agent_loop import ScriptedLLM

    original = deepcopy(verified_card)
    trace = TraceRecorder({"get_datasheet": lambda name_or_id: verified_card})
    llm = ScriptedLLM("查", [{"type": "tool_call", "tool": "get_datasheet", "args": {"name_or_id": "carrier"}},
                            {"type": "final", "content": []}])
    result = AgentLoop(llm, tools=trace.wrapped_tools()).run(question)
    assert result.degraded and expected in result.answer and excluded not in result.answer
    line = next(line for line in result.answer.splitlines() if expected in line)
    assert "历史技能" in line and "2026-06-13" in line and "现行版本未核实" in line
    message, = [entry for entry in llm.next_step_calls[-1] if entry["role"] == "tool"]
    content = _render_loop_message(message)["content"]
    assert "historical_abilities" in content and json.dumps(expected)[1:-1] in content
    assert verified_card == original
    cites = _derive_cites(result, trace, question=question)
    source, = [cite for cite in cites if "历史技能" in cite.book]
    assert source.term == "Sample · Alpha · carrier" and "2026-06-13" in source.section
    assert source.url.endswith("/Datasheets_abilities.csv")


@pytest.mark.parametrize("change", [
    "body", "order", "missing", "added", "carrier", "profile", "fuzzy", "ambiguous", "price",
])
def test_ability_date_is_independent_and_question_scoped(verified_card, change):
    from agent.datasheet_facts import ability_source

    question = "技能和斥候距离？"
    if change == "body":
        verified_card["abilities"][0]["text"] += " Extra condition."
    elif change == "order":
        verified_card["abilities"].reverse()
    elif change == "missing":
        verified_card["abilities"].pop()
    elif change == "added":
        verified_card["abilities"].append({"name_en": "New", "text": ""})
    elif change == "carrier":
        verified_card["datasheet"]["unit_id"] = "other"
    elif change == "profile":
        verified_card["body_sources"] = verified_card["body_sources"][:1]
    elif change == "fuzzy":
        verified_card["resolved_via"] = {"confidence": "fuzzy"}
    elif change == "ambiguous":
        verified_card["same_name_other_factions"] = [{"points": 100}]
    else:
        question = "点数是多少？"
    assert ability_source(verified_card, question) is None
    facts = _evidence_facts("get_datasheet", verified_card, question=question)
    assert not any("历史技能" in fact or "Scouts" in fact for fact in facts)
