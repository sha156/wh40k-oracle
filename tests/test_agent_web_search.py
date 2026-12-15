from types import SimpleNamespace as Item
from unittest.mock import Mock

import pytest

from agent.loop import AgentLoop
from agent.openai_policy import ASTRA_MODEL
from agent.tools import TOOLS
from web_api.formatter import format_answer
from web_api.trace import TraceRecorder


def response(*urls, model=ASTRA_MODEL):
    annotations = [Item(type="url_citation", url=url, title="Card") for url in urls]
    text = Item(type="output_text", text="Crisis Fireknife Battlesuits", annotations=annotations)
    return Item(model=model, status="completed", output=[
        Item(type="web_search_call", status="completed"), Item(type="message", content=[text]),
    ])


@pytest.fixture
def transport(monkeypatch):
    from agent import web_search

    monkeypatch.setenv("SUB2API_BASE_URL", "https://fixture.invalid/v1")
    monkeypatch.setenv("SUB2API_API_KEY", "fixture")
    monkeypatch.delenv("WEB_SEARCH_ENABLED", raising=False)
    monkeypatch.setattr(web_search, "_cache", {})
    client = Mock()
    client.responses.create.return_value = response("https://mfm.warhammer-community.com/card")
    monkeypatch.setattr(web_search, "create_openai_client", lambda *args: client)
    return client.responses.create


def test_search_citations_and_request(transport):
    transport.return_value = response(
        "https://mfm.warhammer-community.com/card?utm_source=test&id=3#rules",
        "https://mfm.warhammer-community.com/card?id=3#rules",
        "https://wahapedia.ru/40k?UTM_medium=chat", "https://warhammer-community.com.example.org/",
        "javascript:alert(1)", "https://bad.invalid\\@wahapedia.ru/", "https://notwahapedia.ru/",
    )
    result = TOOLS["web_search"](query="XV8")
    assert result["found"] and "Fireknife" in result["summary"]
    assert [c["domainLabel"] for c in result["citations"]] == [
        "官方网页", "社区镜像，非官方", "网络搜索，未核实", "网络搜索，未核实"]
    assert result["citations"][0] == {"url": "https://mfm.warhammer-community.com/card?id=3#rules",
                                      "title": "Card", "domainLabel": "官方网页"}
    assert result["citations"][1]["url"] == "https://wahapedia.ru/40k"
    request = transport.call_args.kwargs
    assert request["model"] == ASTRA_MODEL and request["timeout"] == 45
    assert request["tools"] == [{"type": "web_search", "filters": {"allowed_domains": [
        "warhammer-community.com", "40k-rules.warhammer-community.com",
        "mfm.warhammer-community.com", "wahapedia.ru"]}}]


def test_normalized_cache_expiry_and_disable(transport, monkeypatch):
    clock = Mock(return_value=10)
    monkeypatch.setattr("agent.web_search.monotonic", clock)
    search = TOOLS["web_search"]
    search("xv8  Crisis")["citations"].clear()
    clock.return_value += 86399
    assert search(" XV8 crisis ")["citations"] and transport.call_count == 1
    monkeypatch.setenv("WEB_SEARCH_ENABLED", "off")
    assert "不可用" in search("XV8 Crisis")["note"] and transport.call_count == 1
    monkeypatch.setenv("WEB_SEARCH_ENABLED", "1")
    clock.return_value += 1
    assert search("XV8 Crisis")["found"] and transport.call_count == 2


@pytest.mark.parametrize("failure", [TimeoutError("private"), RuntimeError("private"),
                                     response("https://example.org", model="unexpected")])
def test_failure_is_public_and_retryable(transport, failure):
    transport.side_effect = [failure, transport.return_value]
    result = TOOLS["web_search"]("query")
    assert not result["found"] and not result["citations"] and "不可用" in result["note"]
    assert "private" not in str(result) and "Fireknife" not in str(result)
    assert TOOLS["web_search"]("query")["found"]


def test_no_citations_no_claim(transport):
    transport.return_value = response()
    result = TOOLS["web_search"]("xv8")
    assert not result["found"] and "不能据此" in result["note"] and "Fireknife" not in str(result)


def call(tool, **args):
    return {"type": "tool_call", "tool": tool, "args": args}


def run(question, tools, *steps):
    llm = Mock()
    llm.classify_intent.return_value = "查"
    llm.next_step.side_effect = [*steps, {"type": "final", "content": "请确认具体型号。"}]
    recorder = TraceRecorder({"web_search": TOOLS["web_search"], **tools})
    result = AgentLoop(llm, tools=recorder.wrapped_tools()).run(question)
    assert not result.degraded
    return result, recorder


@pytest.mark.parametrize("miss", [{"canonical_id": None, "confidence": "none"}, {"canonical_id": None}])
def test_empty_resolver_then_search_then_local_card_and_points(transport, miss):
    name = "Crisis Fireknife Battlesuits"
    tools = {
        "entity_resolver": lambda name: miss,
        "get_datasheet": lambda name_or_id: {"found": True, "datasheet": {"name_en": name_or_id}},
        "calc_points": lambda unit_list: {"found": True, "units": []},
    }
    result, recorder = run("XV8是什么单位？", tools, call("entity_resolver", name="xv8"),
                           call("web_search", query="XV8"), call("get_datasheet", name_or_id=name),
                           call("calc_points", unit_list=[name]))
    assert result.tool_calls == ["entity_resolver", "web_search", "get_datasheet", "calc_points"]
    answer = format_answer("XV8是什么单位？", result, recorder, structurer=None)
    cites = answer.model_dump(by_alias=True, exclude_none=True)["cites"]
    assert "domainLabel" not in cites[0]
    assert cites[-1]["domainLabel"] == "官方网页" and cites[-1]["book"] == "Card"
    assert cites[-1]["url"] == "https://mfm.warhammer-community.com/card"


def test_limit_is_per_question(transport):
    result, _ = run("请联网查", {}, *(call("web_search", query=q) for q in "abc"))
    assert result.tool_calls == ["web_search", "web_search"] and transport.call_count == 2
    run("再查", {}, call("web_search", query="c"))
    assert transport.call_count == 3


def test_only_uncited_result_broadens_the_next_search(transport):
    transport.side_effect = [response(), response("https://example.org/news")]
    search = call("web_search", query="news")
    result, recorder = run("请联网查", {}, search, search)
    assert result.tool_calls == ["web_search", "web_search"]
    assert "filters" in transport.call_args_list[0].kwargs["tools"][0]
    assert transport.call_args_list[1].kwargs["tools"] == [{"type": "web_search"}]
    assert recorder.get_result("web_search")["citations"][0]["domainLabel"] == "网络搜索，未核实"


def test_unavailable_search_preserves_local_sources(transport):
    transport.side_effect = TimeoutError()
    tools = {"get_datasheet": lambda name_or_id: {"found": True, "datasheet": {"name_en": name_or_id}}}
    result, recorder = run("查兵牌并联网核对", tools, call("get_datasheet", name_or_id="Roboute Guilliman"),
                           call("web_search", query="latest FAQ"))
    assert result.tool_calls == ["get_datasheet", "web_search"]
    answer = format_answer("查兵牌并联网核对", result, recorder, structurer=None)
    assert len(answer.cites) == 1 and answer.cites[0].term == "Roboute Guilliman"
    assert "不可用" in answer.trace[-1].note


def test_locally_answerable_skips_search(transport):
    result, _ = run("基里曼多少分", {"calc_points": lambda unit_list: {
        "found": True, "units": [{"name_en": "Roboute Guilliman", "points": 1}]}},
        call("calc_points", unit_list=["基里曼"]))
    assert result.tool_calls == ["calc_points"]
    transport.assert_not_called()
