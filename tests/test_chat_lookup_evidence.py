import pytest

from agent.context import SessionContext
from agent.loop import AgentLoop
from tests.test_agent_loop import ScriptedLLM
from web_api.formatter import TraceRecorder, format_answer


def call(tool, **args):
    return {"type": "tool_call", "tool": tool, "args": args}


class IncompleteLayout:
    def structure(self, *args):
        return {"verdict": {"lede": "仅有部分资料。"}}


def search(query):
    book, text = ("Rules", "Verified rule.") if query == "Rule" else ("Other", "Unrelated W 99.")
    return {"found": True, "passages": [{"book": book, "page": 12, "text": text}]}


def sheet(name_or_id):
    if name_or_id == "Alpha (AA)":
        return {"found": True, "datasheet": {"name_en": "Alpha", "faction": "AA", "models": []}}
    return {"found": False, "reason": "ambiguous",
            "candidates": [f"{name_or_id} (AA)", f"{name_or_id} (BB)"]}


def history(unit_list):
    source = {"name": "Munitorum Field Manual (MFM)", "status": "historical",
              "date_kind": "snapshot_capture", "date": "2026-09-14", "mfm_checked_at": "2026-12-10",
              "url": "https://mfm.warhammer-community.com/en/space-marines",
              "tiers": [{"tier": "YOUR UNIT COSTS", "models": "1 model", "cost": 80},
                        {"tier": "YOUR 2ND UNIT COSTS", "models": "2 models", "cost": 80}]}
    return {"found": True, "units": [{"name_en": "Pedro Kantor", "unit_id": "000002713",
            "points": None, "historical_points": 80, "historical_points_source": source,
            "points_sources": [source], "note": "历史点数不作为当前点数。"}]}


def render(steps, final, **overrides):
    question = "比较 Pedro Kantor 和 Alpha 的点数。"
    tools = {"rag_search": search, "calc_points": history, "get_datasheet": sheet, **overrides}
    recorder = TraceRecorder(tools)
    session = SessionContext()
    script = ScriptedLLM("查", [*steps, {"type": "final", "content": final}])
    result = AgentLoop(script, tools=recorder.wrapped_tools()).run(question, session)
    answer = format_answer(question, result, recorder, structurer=IncompleteLayout())
    body = "\n".join("".join(span.s for span in parts) for parts in
                     [answer.verdict.lede, *(row.text for row in answer.calc)])
    assert session.history[-1]["content"] == result.chat_answer
    return result, body, answer.cites


@pytest.mark.parametrize("tool,args", [
    ("entity_resolver", {"name": "Alpha"}), ("get_entity", {"name_or_id": "Alpha"}),
    ("calc_points", {"unit_list": ["Alpha"]}), ("get_datasheet", {"name_or_id": "Alpha"}),
])
def test_all_name_misses_keep_raw_hits_out_of_chat(tool, args):
    miss = {"confidence": "none", "canonical_id": None, "candidates": []}
    payload = {
        "entity_resolver": miss, "get_entity": {"found": False, "resolved_via": miss},
        "calc_points": {"found": True, "unresolved": ["Alpha"], "units": [
            {"unit_id": "Alpha", "points": None, "unresolved": True}]},
        "get_datasheet": {"found": False, "datasheet": None},
    }[tool]
    result, body, cites = render([call(tool, **args)], [], **{tool: lambda **kwargs: payload})
    assert 'Unrelated' not in result.answer and not result.sources
    if tool in ('entity_resolver', 'get_entity'):
        assert result.tool_calls == [tool]
    assert not cites
    for text in result.chat_answer, body:
        assert "Alpha" in text and "Unrelated" not in text


@pytest.mark.parametrize("query", ["Alpha", " ＡＬＰＨＡ  的属性", "points for Alpha?"])
@pytest.mark.parametrize("final", [[], "Unrelated W 99."])
def test_rejected_search_does_not_displace_independent_evidence(query, final):
    steps = [call("rag_search", query=query), call("rag_search", query="Rule"),
             call("calc_points", unit_list=["Pedro Kantor"]), call("get_datasheet", name_or_id="Alpha")]
    result, body, cites = render(steps, final)
    assert result.degraded and result.unverified_search
    assert [cite.book for cite in cites] == ["Munitorum Field Manual", "Rules"]
    for text in result.chat_answer, body:
        assert "Verified rule." in text and "Unrelated" not in text and "Alpha (BB)" in text
        assert "80" in text and "2026-09-14" in text and "2026-12-10" in text


@pytest.mark.parametrize("lookup_first", [False, True])
@pytest.mark.parametrize("final", [[], "Pedro Kantor 的历史点数是 80。"])
def test_mixed_comparison_retains_ambiguity_and_history(lookup_first, final):
    steps = [call("get_datasheet", name_or_id="Alpha"), call("calc_points", unit_list=["Pedro Kantor"])]
    result, body, cites = render(steps if lookup_first else steps[::-1], final)
    assert result.degraded == (not final)
    assert [(cite.term, cite.section) for cite in cites] == [("Pedro Kantor", "历史点数 · 抓取日 2026-09-14")]
    for text in result.chat_answer, body:
        assert "Alpha (AA)" in text and "Alpha (BB)" in text
        assert "80" in text and "2026-09-14" in text and "2026-12-10" in text
        assert "1 model" in text and "2 models" not in text


def test_requery_clears_only_the_identified_subject():
    steps = [call("get_datasheet", name_or_id=name) for name in ("Alpha", "Beta", "Alpha (AA)")]
    result, body, _ = render(steps, "Alpha (AA) 已确认。")
    for text in result.chat_answer, body:
        assert "Alpha (BB)" not in text and "Beta (BB)" in text
