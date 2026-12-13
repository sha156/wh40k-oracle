"""Offline bilingual checks against two captured v1.7 pages and a copied ledger."""
from contextlib import closing
import hashlib
import os
from pathlib import Path
import re
import sqlite3
from urllib.parse import quote

import pytest

from agent import tools
from agent.context import SessionContext
from agent.llm_client import _render_loop_message
from agent.loop import AgentLoop, AgentResult, _evidence_facts
from db_compile import custodes_prices as prices
from db_compile.entity_resolver import EntityResolver
from db_compile.mfm import _resolve_rsc_placeholders
from db_compile.mfm_source import _Tree, parse_source_page
from tests.test_agent_loop import ScriptedLLM
from web_api.formatter import _derive_cites, format_answer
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


@pytest.mark.parametrize("title", prices.HEADINGS)
def test_localized_heading_is_only_a_price_identity(database, tmp_path, schedules, title):
    resolver = EntityResolver(db_path=database, terms_path=tmp_path / "terms.json")
    expected = schedules[title]
    english = prices.HEADINGS[title]
    reference = exact_unit(database, english)
    assert browse(database, title)["rows"] == reference["official_prices"]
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
        assert {cite.url for cite in cites} == {prices.EN_URL, prices.ZH_URL}
        assert any(cite.term == title and cite.section == "中文点数表名称" for cite in cites)
    for prefix in ("@literal:", "@mfm:adeptus-custodes:"):
        with pytest.raises(PriceSelectorError):
            exact_unit(database, prefix + quote(title, safe=""))


@pytest.mark.parametrize("tool", ["get_entity", "get_datasheet"])
@pytest.mark.parametrize("question,preview", [
    ("禁军卫士兄弟会现在多少点？", False),
    ("禁军卫士兄弟会的分值是多少？", False),
    ("禁军卫士兄弟会点数和移动力是多少？", True),
])
def test_localized_guard_preview_scope_through_chat(database, tmp_path, tool, question, preview):
    title = "禁军卫士兄弟会"
    resolver = EntityResolver(db_path=database, terms_path=tmp_path / "terms.json")
    lookups = {
        "get_entity": lambda name_or_id: tools.get_entity(name_or_id, wiki_root=tmp_path, resolver=resolver),
        "get_datasheet": lambda name_or_id: tools.get_datasheet(name_or_id, db_path=database, resolver=resolver),
    }
    trace = TraceRecorder({tool: lookups[tool]})
    llm = ScriptedLLM("查", [{"type": "tool_call", "tool": tool, "args": {"name_or_id": title}},
                            {"type": "final", "content": []}])
    result = AgentLoop(llm=llm, tools=trace.wrapped_tools()).run(question, session=SessionContext())
    source = trace.get_result(tool)["official_preview"]["source"]
    message, = [item for item in llm.next_step_calls[-1] if item["role"] == "tool"]
    assert ("official_preview" in _render_loop_message(message)["content"]) == preview
    assert result.degraded and "官方点数" in result.answer
    assert ("官方预览" in result.answer) == (source in result.sources) == preview
    answer = format_answer(question, result, trace)
    assert {cite.url for cite in answer.cites} == {prices.EN_URL, prices.ZH_URL} | ({source["url"]} if preview else set())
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
