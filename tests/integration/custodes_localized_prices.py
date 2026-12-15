"""Offline bilingual checks against two captured v1.7 pages and a copied ledger."""
from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
from urllib.parse import quote

import pytest

from agent import tools
from agent.context import SessionContext
from agent.llm_client import _render_loop_message
from agent.loop import AgentLoop, AgentResult, _evidence_facts, _scope_preview
from db_compile import custodes_prices as prices
from db_compile import mirror11
from db_compile.entity_resolver import EntityResolver
from db_compile.mfm import _resolve_rsc_placeholders
from db_compile.mfm_source import _Tree, parse_source_page
from tests.test_agent_loop import ScriptedLLM
from web_api.formatter import _derive_cites, _evidence_digest, format_answer
from web_api.official_points import browse, exact_unit, PriceSelectorError
from web_api.trace import TraceRecorder


SECTIONS = {"单位": "UNITS", "巫咒": "ANATHEMA PSYKANA"}
TIERS = {
    "您的单位花费": "YOUR UNIT COSTS",
    "YOUR 1个 到 2个 单位花费": "YOUR 1ST TO 2ND UNITS COST",
    "YOUR 1个 到 3个 单位花费": "YOUR 1ST TO 3RD UNITS COST",
    "您的 3个 + 单位花费": "YOUR 3RD + UNIT COSTS",
    "您的 4个 + 单位花费": "YOUR 4TH + UNIT COSTS",
}


def _capture(locale, digest, title):
    path = Path(os.environ["CUSTODES_CAPTURE_DIR"]) / f"{locale}-adeptus-custodes.body"
    raw = path.read_bytes()
    assert hashlib.sha256(raw).hexdigest() == digest
    tree = _Tree(_resolve_rsc_placeholders(raw.decode()))
    assert [node.text() for node in tree.root.walk() if node.tag in {"h1", "h2"}][:2] == [title, "v1.7"]
    return tree, raw.decode()


def _chinese_cards(tree):
    cards = {}
    section = None
    for node in tree.root.walk():
        if node.tag == "h3":
            section = node.text()
        if "print:break-inside-avoid-page" not in node.classes() or section not in SECTIONS:
            continue
        title, = [child.text() for child in node.walk() if "text-xl" in child.classes()]
        if title not in prices.HEADINGS:
            continue
        assert title not in cards
        cards[title] = []
        tier = None
        for child in node.walk():
            if child.tag == "div" and "bg-slate-200" in child.classes():
                tier = TIERS[child.text()]
            if child.tag == "li":
                quantity, value = [part.text() for part in child.walk() if part.tag == "span"]
                count = int(re.fullmatch(r"(\d+) 模型", quantity)[1])
                cost = int(re.fullmatch(r"(?:[▲▼] \([+-]\d+\) )?(\d+) 点", value)[1])
                cards[title].append((SECTIONS[section], tier, f"{count} model" + ("s" if count != 1 else ""), cost))
    return cards


@pytest.fixture(scope="module")
def schedules():
    chinese, _ = _capture("zh", prices.ZH_CAPTURE, "帝皇禁军")
    _, english = _capture("en", prices.EN_CAPTURE, "ADEPTUS CUSTODES")
    cards = _chinese_cards(chinese)
    assert cards.keys() == prices.HEADINGS.keys() and len(cards) == len(set(prices.HEADINGS.values())) == 11
    assert sum(map(len, cards.values())) == 28
    assert prices.HEADINGS["禁军卫士兄弟会"] == "CUSTODIAN GUARD SODALITY"
    assert prices.HEADINGS["哨戒禁军兄弟会"] == "SENTINEL GUARD SODALITY"
    rows = parse_source_page(english)["rows"]
    for title, name in prices.HEADINGS.items():
        assert cards[title] == [(row["section"], row["tier"], row["models"], row["cost"])
                                for row in rows if row["kind"] == "unit" and row["unit"] == name]
    return cards


@pytest.fixture(scope="module")
def database(tmp_path_factory):
    path = tmp_path_factory.mktemp("price-only") / "db.sqlite"
    path.write_bytes(Path(os.environ["CUSTODES_PRICE_DB"]).read_bytes())
    return path


@pytest.fixture(scope="module")
def staged_wiki():
    path = os.environ.get("CUSTODES_STAGED_WIKI")
    return Path(path) if path else None


@pytest.fixture(scope="module")
def ledger_url(database):
    with closing(sqlite3.connect(database)) as conn:
        receipt, = conn.execute(
            "SELECT DISTINCT source_url,source_sha256,fetched_at FROM official_mfm_points "
            "WHERE faction_slug='adeptus-custodes' AND kind='unit'"
        )
    assert receipt in prices.REVIEWED_LEDGERS
    return receipt[0]


def test_localized_heading_rejects_mixed_reviewed_receipts(database):
    with closing(sqlite3.connect(database)) as conn:
        conn.row_factory = sqlite3.Row
        ledger = [dict(row) for row in conn.execute(
            "SELECT * FROM official_mfm_points WHERE faction_slug='adeptus-custodes' ORDER BY ordinal"
        ) if row["unit_name"] in prices.HEADINGS.values() and row["kind"] == "unit"]
        title = "禁军卫士兄弟会"
        assert prices.localized_rows(conn, ledger, title)
        alternative = next(item for item in prices.REVIEWED_LEDGERS if item[0] != ledger[0]["source_url"])
        ledger[0].update(source_url=alternative[0], source_sha256=alternative[1], fetched_at=alternative[2])
        assert not prices.localized_rows(conn, ledger, title)
        for row in ledger:
            row["source_url"] = alternative[0]
        assert not prices.localized_rows(conn, ledger, title)


@pytest.mark.parametrize("title", prices.HEADINGS)
def test_localized_heading_matches_reviewed_identity(database, tmp_path, schedules, title, staged_wiki, ledger_url):
    resolver = EntityResolver(db_path=database, terms_path=tmp_path / "terms.json")
    expected = schedules[title]
    english = prices.HEADINGS[title]
    reference = exact_unit(database, english)
    assert browse(database, title)["rows"] == reference["official_prices"]
    assert exact_unit(database, title)["official_prices"] == reference["official_prices"]
    for prefix in ("@literal:", "@mfm:adeptus-custodes:"):
        with pytest.raises(PriceSelectorError):
            exact_unit(database, prefix + quote(title, safe=""))
    if staged_wiki:
        card = tools.get_datasheet(title, db_path=database, resolver=resolver)
        page = tools.get_entity(title, wiki_root=staged_wiki, resolver=resolver)["page"]
        row, = tools.calc_points([title], db_path=database, resolver=resolver)["units"]
        assert row["unit_id"] == card["datasheet"]["unit_id"] == page.fm.id
        assert card["datasheet"]["name_zh"] == page.fm.name_zh == title
        assert row["points"] == reference["points"]
        for payload in (card, row):
            assert [(tier["tier"], tier["models"], tier["cost"]) for tier in payload["points_sources"][0]["tiers"]] == [
                item[1:] for item in expected]
        return
    for name, lookup in (
        ("get_entity", lambda: tools.get_entity(title, wiki_root=tmp_path, resolver=resolver)),
        ("get_datasheet", lambda: tools.get_datasheet(title, db_path=database, resolver=resolver)),
        ("calc_points", lambda: tools.calc_points([title], db_path=database, resolver=resolver)),
    ):
        trace = TraceRecorder({name: lookup})
        result = trace.wrapped_tools()[name]()
        row = result["units"][0] if name == "calc_points" else result
        assert row["name_zh"] == title and row["name_en"] == english
        assert row["points_only"] and row["unit_id"] is None and row["effective_date"] is None
        assert not row.get("datasheet") and not row.get("page") and not row.get("historical_record")
        assert row["official_prices"] == reference["official_prices"]
        assert [(item["section"], item["tier"], item["models"], item["cost"])
                for item in row["official_prices"]] == expected
        assert row["price_sources"][-1] == prices.heading_source(title)
        content = _render_loop_message({"role": "tool", "name": name, "content": result})["content"]
        facts = _evidence_facts(name, result)
        assert title in content and english in content
        for _, tier, models, cost in expected:
            assert any(title in fact and tier in fact and models in fact and f"官方点数 {cost}" in fact for fact in facts)
        cites = _derive_cites(AgentResult(answer="", intent="查", tool_calls=[name]), trace, question=f"{title}多少分？")
        assert {cite.url for cite in cites} == {ledger_url, prices.ZH_URL}
        assert any(cite.term == title and cite.section == "中文点数表名称" for cite in cites)


@pytest.mark.parametrize("tool", ["get_entity", "get_datasheet"])
@pytest.mark.parametrize("question,preview", [
    ("禁军卫士兄弟会现在多少点？", False),
    ("禁军卫士兄弟会的分值是多少？", False),
    ("禁军卫士兄弟会点数和移动力是多少？", True),
    ("Custodian Guard Sodality points?", False),
    ("Custodian Guard Sodality cost and abilities?", True),
    ("Is Custodian Guard Sodality 230pts or 260pts?", False),
    ("Custodian Guard Sodality pricing?", False),
    ("What is the price range for Custodian Guard Sodality?", False),
    ("What does Custodian Guard Sodality cost, and do I pay more for the fourth unit?", False),
    ("What does Custodian Guard Sodality cost? Do I pay 230 or 260 points?", False),
    ("Isn’t Custodian Guard Sodality 230 points?", False),
    ("What's Custodian Guard Sodality's cost?", False),
    ("How many points would I save by taking three Custodian Guard Sodality units instead of four?", False),
    ("Can I save points by fielding fewer Custodian Guard Sodality units?", False),
    ("Can I take three Custodian Guard Sodality units instead of four and save points?", False),
    ("Would taking fewer Custodian Guard Sodality units save me 30 pts?", False),
    ("How many points does taking one fewer Custodian Guard Sodality unit save?", False),
    ("How much do I save if I take three Custodian Guard Sodality units?", False),
    ("How many points can I save on Custodian Guard Sodality?", False),
    ("What does my army save on total points if I drop one Custodian Guard Sodality unit?", False),
    ("What does a player save on the fourth Custodian Guard Sodality unit in points?", False),
    ("What do they save on the fourth unit if Custodian Guard Sodality drops from 260 to 230 points?", False),
    ("What does my list save on a second purchase of Custodian Guard Sodality in points?", False),
    ("What do Custodian Guard Sodality save on normally and what is their points cost?", True),
    ("What do Custodian Guard Sodality save on when in cover and how many points are they?", True),
    ("What do Custodian Guard Sodality save on against another unit and how many points are they?", True),
    ("What do I save on a fourth Custodian Guard Sodality unit and what do they save on for those points?", True),
    ("What do I save on Custodian Guard Sodality if I buy three instead of four units in points?", False),
    ("What does taking one fewer Custodian Guard Sodality save on points?", False),
    ("What does taking one fewer Custodian Guard Sodality save on my points bill?", False),
    ("What do Custodian Guard Sodality save on their points cost?", False),
    ("How many points can we save on the fourth Custodian Guard Sodality unit?", False),
    ("What number of points would I save on Custodian Guard Sodality if I take fewer units?", False),
    ("Which Custodian Guard Sodality unit can I save on if I have fewer points?", False),
    ("How many points do Custodian Guard Sodality cost and what do they save on?", True),
    ("What do Custodian Guard Sodality save on and how many points do they cost?", True),
    ("How many points does Custodian Guard Sodality cost and what roll do they save on?", True),
    ("What number does Custodian Guard Sodality save on and how many points does it cost?", True),
    ("What dice roll would Custodian Guard Sodality save on, and how many points do they cost?", True),
    ("On what roll do they save and how many points are Custodian Guard Sodality?", True),
    ("Custodian Guard Sodality cost and what number do I save on?", True),
    ("Custodian Guard Sodality points and what roll do they save on normally?", True),
    ("What do Custodian Guard Sodality save on for 230 points?", True),
    ("Custodian Guard Sodality points and what roll do they save on usually?", True),
    ("What do Custodian Guard Sodality save on at 230 points?", True),
    ("What number do they save on unmodified, and how much for Custodian Guard Sodality?", True),
    ("What do they save on most of the time, and what is the Custodian Guard Sodality points cost?", True),
    ("Custodian Guard Sodality points and which number will they save on against shooting?", True),
    ("Can I save points on Custodian Guard Sodality and what roll does it normally save on?", True),
    ("How many points is Custodian Guard Sodality and what do they save on vs shooting?", True),
    ("Can I save points by taking fewer Custodian Guard Sodality units and what do they save on?", True),
    ("How many points does Custodian Guard Sodality cost and what does it save on?", True),
    ("What does Custodian Guard Sodality save on and how many points does it cost?", True),
    ("How many points does Custodian Guard Sodality cost and does it save on a 2+?", True),
    ("Does Custodian Guard Sodality save on 2s and what is its points cost?", True),
    ("How many points does Custodian Guard Sodality cost and do they save on a roll of 2 or higher?", True),
    ("How many points does Custodian Guard Sodality cost and do they save on a 2 or better?", True),
    ("How many points does Custodian Guard Sodality cost and do they save on a two plus?", True),
    ("How many points does Custodian Guard Sodality cost and what do they save on by default?", True),
    ("Do Custodian Guard Sodality save on twos and how many points are they?", True),
    ("Custodian Guard Sodality points and do they save on an unmodified roll of two?", True),
    ("How many points do I save on two Custodian Guard Sodality units?", False),
    ("What do they save on 2 or more Custodian Guard Sodality units in points?", False),
    ("Custodian Guard Sodality points/save?", True),
    ("Custodian Guard Sodality save and points cost?", True),
    ("What save does Custodian Guard Sodality have and how much does it cost?", True),
    ("Can I save points by taking fewer Custodian Guard Sodality units and what is their save?", True),
    ("What is the points cost of Custodian Guard Sodality and its armour save?", True),
    ("Custodian Guard Sodality points and save?", True),
    ("Custodian Guard Sodality points and how far can its Guardian Spear shoot?", True),
    ("Custodian Guard Sodality points and how many shots does a Guardian Spear get?", True),
    ("Custodian Guard Sodality points and Guardian Spear?", True),
    ("禁军卫士兄弟会多少点，守护长矛能打多远？", True),
    ("禁军卫士兄弟会多少点，能射几发？", True),
    ("How many points does Custodian Guard Sodality cost, and what does Impenetrable Defence do?", True),
    ("Custodian Guard Sodality points and Guardian Spear range?", True),
    ("Custodian Guard Sodality points and Guardian Spear strength?", True),
    ("How many points is Custodian Guard Sodality, and does it have Deep Strike?", True),
    ("禁军卫士兄弟会多少点，守护长矛力量多少？", True),
    ("禁军卫士兄弟会多少点，守护长矛射程多远？", True),
])
def test_localized_guard_preview_scope_through_chat(database, tmp_path, tool, question, preview, staged_wiki, ledger_url):
    title = "Custodian Guard Sodality" if "Custodian Guard Sodality" in question else "禁军卫士兄弟会"
    resolver = EntityResolver(db_path=database, terms_path=tmp_path / "terms.json")
    lookups = {
        "get_entity": lambda name_or_id: tools.get_entity(name_or_id, wiki_root=staged_wiki or tmp_path, resolver=resolver),
        "get_datasheet": lambda name_or_id: tools.get_datasheet(name_or_id, db_path=database, resolver=resolver),
    }
    trace = TraceRecorder({tool: lookups[tool]})
    llm = ScriptedLLM("查", [{"type": "tool_call", "tool": tool, "args": {"name_or_id": title}},
                            {"type": "final", "content": []}])
    result = AgentLoop(llm=llm, tools=trace.wrapped_tools()).run(question, session=SessionContext())
    message, = [item for item in llm.next_step_calls[-1] if item["role"] == "tool"]
    if staged_wiki:
        raw = trace.get_result(tool)
        url = next(s["url"] for s in raw["body_sources"] if s["label"] == mirror11.PREVIEW)
        assert _scope_preview(raw, "Custodian Guard Sodality points and Impenetrable Defence?") is raw
        assert result.degraded and "230" in result.answer and "260" in result.answer
        wire = _render_loop_message(message)["content"]
        if "Impenetrable Defence" in question:
            assert "Impenetrable Defence" in wire and "sustained hits" in wire.casefold()
        if "Deep Strike" in question:
            assert "Deep Strike" in wire
        if "Guardian Spear" in question or "守护长矛" in question:
            assert "Guardian Spear" in wire and "24" in wire
        if not preview:
            assert "Impenetrable Defence" not in wire and "Guardian Spear" not in wire
        for text in (_render_loop_message(message)["content"], result.answer, _evidence_digest(trace, question=question)):
            assert ("官方预览" in text) == preview
        assert any(source.get("url") == url for source in result.sources) == preview
        for response in (result, AgentResult(answer="sample", intent="lookup")):
            answer = format_answer(question, response, trace)
            assert ("官方预览" in answer.model_dump_json()) == preview
            assert any(cite.url == url for cite in answer.cites) == preview
            assert any(cite.url == ledger_url for cite in answer.cites)
            if tool == "get_datasheet":
                assert (answer.entity_card is not None) == preview
            if not preview:
                assert answer.entity_card is None and "Guardian Spear" not in answer.model_dump_json()
        return
    source = trace.get_result(tool)["official_preview"]["source"]
    if "Deep Strike" in question or question.endswith("and Guardian Spear?"):
        assert "Deep Strike" not in str(trace.get_result(tool)["official_preview"])
        assert "Guardian Spear" not in str(trace.get_result(tool)["official_preview"])
        preview = False
    assert ("official_preview" in _render_loop_message(message)["content"]) == preview
    assert result.degraded and "官方点数" in result.answer
    assert ("官方预览" in result.answer) == (source in result.sources) == preview
    answer = format_answer(question, result, trace)
    urls = {ledger_url} if title.isascii() else {ledger_url, prices.ZH_URL}
    assert {cite.url for cite in answer.cites} == urls | ({source["url"]} if preview else set())
    assert ("官方预览" in answer.model_dump_json()) == preview


@pytest.mark.parametrize("mutation", [
    "DELETE FROM official_mfm_points WHERE faction_slug='adeptus-custodes' AND ordinal=52",
    "UPDATE official_mfm_points SET cost=1",
    "UPDATE official_mfm_points SET models='9 models'",
    "UPDATE official_mfm_points SET section='OTHER'",
    "UPDATE official_mfm_points SET tier='YOUR UNIT COSTS'",
    "UPDATE official_mfm_points SET source_sha256='changed'",
    "UPDATE official_mfm_points SET fetched_at='2026-12-03'",
    "UPDATE official_mfm_points SET source_url='https://example.invalid'",
    "UPDATE units SET name_zh='禁军卫士兄弟会' WHERE id=(SELECT min(id) FROM units)",
    "UPDATE source_archived_units SET name_zh='禁军卫士兄弟会（已删除）'",
    "UPDATE aliases SET alias='禁军卫士兄弟会' WHERE rowid=(SELECT min(rowid) FROM aliases)",
    "UPDATE aliases SET alias='禁军卫士·兄弟会' WHERE rowid=(SELECT min(rowid) FROM aliases)",
])
def test_drift_and_identity_collisions_cannot_acquire_prices(database, tmp_path, mutation):
    copy = tmp_path / "drift.sqlite"
    copy.write_bytes(database.read_bytes())
    with closing(sqlite3.connect(copy)) as conn, conn:
        assert conn.execute(mutation).rowcount > 0
    with pytest.raises(PriceSelectorError):
        exact_unit(copy, "禁军卫士兄弟会")
    assert not browse(copy, "禁军卫士兄弟会")["rows"]


def test_staged_identity_rejects_unverified_matches(database, staged_wiki):
    if not staged_wiki:
        return
    with closing(sqlite3.connect(database)) as conn:
        conn.row_factory = sqlite3.Row
        ledger = list(conn.execute("SELECT * FROM official_mfm_points ORDER BY faction_slug,ordinal"))
        for mutation in (
            "UPDATE units SET name_en='Guard' WHERE id='000004251'",
            "UPDATE units SET faction_id='ORK' WHERE id='000004251'",
            "UPDATE units SET name_zh='禁军卫士·兄弟会' WHERE id='000004251'",
            "UPDATE units SET id='other' WHERE id='000004251'",
            "UPDATE units SET name_en='Custodian Guard Sodality' WHERE id='000004252'",
            "DELETE FROM card_field_sources WHERE field='name_zh'",
            "UPDATE card_field_sources SET sha256='changed' WHERE field='name_zh'",
            "UPDATE card_field_sources SET label='other' WHERE field='name_zh'",
        ):
            assert conn.execute(mutation).rowcount
            assert not prices.localized_rows(conn, ledger, '禁军卫士兄弟会'), mutation
            conn.rollback()


def test_legacy_roster_squad_prices_survive_staging(database):
    from engines.roster import Roster, RosterUnit
    from engines.roster.points import recompute

    roster = Roster("AC", None, "strike_force", (
        RosterUnit("000002521", "Prosecutors", 5),
        RosterUnit("000002521", "Prosecutors", 4),
        RosterUnit("000002522", "Vigilators", 5),
    ))
    priced = recompute(database, roster)
    assert [unit.points for unit in priced.units] == [50, 45, 55]
    assert [unit.canonical_id for unit in priced.units] == [unit.canonical_id for unit in roster.units]


def test_legacy_roster_rejects_unverified_squad_bindings(database, staged_wiki):
    if not staged_wiki:
        return
    from engines.roster.official import squad_rows

    with closing(sqlite3.connect(database)) as conn:
        captured = conn.execute("SELECT fetched_at FROM official_mfm_points WHERE unit_name='PROSECUTOR SQUAD'").fetchone()[0]
        for mutation in (
            "UPDATE units SET name_en='Prosecutor Squad' WHERE id='000004258'",
            "UPDATE units SET id='unknown' WHERE id='000004252'",
            "UPDATE units SET faction_id='ORK' WHERE id='000004252'",
            "UPDATE units SET name_en='Other Squad' WHERE id='000004252'",
            "UPDATE units SET id='unknown', name_en='Other Squad' WHERE id='000004252'",
            "DELETE FROM card_field_sources WHERE entity_id='000004252' AND field='name_zh'",
            "UPDATE official_mfm_points SET cost=99 WHERE unit_name='PROSECUTOR SQUAD' AND models='5 models'",
        ):
            assert conn.execute(mutation).rowcount
            assert not squad_rows(conn, "AC", "000002521", "Prosecutors", captured), mutation
            conn.rollback()


@pytest.mark.parametrize("tool", ["get_entity", "search_wiki"])
def test_staged_wiki_lookup_and_wire_budget(database, staged_wiki, monkeypatch, tool):
    if not staged_wiki:
        return
    from wiki_engine.models import WikiPage

    resolver = EntityResolver(db_path=database)
    monkeypatch.setattr(tools, "DB_PATH", database)
    monkeypatch.setattr(tools, "_default_resolver", resolver)
    paths = (staged_wiki.parent / 'wiki-scoped.txt').read_text(encoding='utf8').splitlines()
    assert len(paths) == 40
    for path in paths:
        page = WikiPage.from_markdown((staged_wiki / path).read_text(encoding='utf8'))
        query = page.fm.name_zh if page.fm.type == 'enhancement' else page.fm.name_en
        result = (tools.get_entity(query, staged_wiki, resolver) if tool == "get_entity"
                  else tools.search_wiki(query, staged_wiki))
        assert result['page'].fm.id == page.fm.id
        message = _render_loop_message(dict(role='tool', name=tool, content=result))
        wire = message['content'].split('\n', 1)[1]
        assert len(wire) <= 4000
        packed = json.loads(wire)
        assert packed['page'] == page.body
        assert packed['identity']['id'] == page.fm.id
        if tool == "search_wiki":
            assert packed["results"] == []
        if page.fm.type == 'unit':
            assert packed['points_sources'] == result['points_sources']
            assert packed['body_sources']
        assert all(s['book'] in wire for s in page.fm.sources)
        assert result['page'].fm.sources == page.fm.sources


def test_staged_simulation_discloses_both_sides(database, staged_wiki):
    if not staged_wiki:
        return
    from web_api.simulate import run_simulation

    success = run_simulation(database, '000004252', '000004251', {'n': 1})
    assert success.ok and success.report
    assert 'attacker: 000004252' in success.warning and mirror11.MIRROR in success.warning
    assert 'defender: 000004251' in success.warning and mirror11.PREVIEW in success.warning
    failure = run_simulation(database, '000004241', '000004252', {'n': 1})
    assert failure.reason == 'loadout_required'
    assert 'attacker: 000004241' in failure.note and 'defender: 000004252' in failure.note
    assert failure.note.count(mirror11.MIRROR) == 2 and failure.note.count(mirror11.MFM) == 2
