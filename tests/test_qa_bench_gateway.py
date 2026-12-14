import json
import sys
from types import SimpleNamespace

import httpx
import pytest
from openai import APIConnectionError, OpenAI

from agent.openai_policy import ASTRA_MODEL
from scripts import qa_bench


@pytest.fixture
def gateway(monkeypatch):
    monkeypatch.setenv("SUB2API_BASE_URL", "https://gateway.invalid/v1/")
    monkeypatch.setenv("SUB2API_API_KEY", "offline-fixture")
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    requests = []
    replies = []

    def respond(request):
        requests.append(json.loads(request.content))
        assert request.url == "https://gateway.invalid/v1/chat/completions"
        assert request.headers["authorization"] == "Bearer offline-fixture"
        if not replies:
            raise httpx.ConnectError("offline failure", request=request)
        model, content = replies.pop(0)
        return httpx.Response(200, json={
            "id": "fixture", "object": "chat.completion", "created": 1, "model": model,
            "choices": [{"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": content}}],
        })

    with httpx.Client(transport=httpx.MockTransport(respond)) as isolated:
        monkeypatch.setattr("openai.OpenAI", lambda **options: OpenAI(http_client=isolated, **options))
        yield requests, replies


@pytest.mark.parametrize("setting", ["SUB2API_BASE_URL", "SUB2API_API_KEY"])
def test_gateway_configuration_fails_before_loading_assets(monkeypatch, tmp_path, gateway, setting):
    monkeypatch.setenv(setting, "  ")
    monkeypatch.setenv("DEEPSEEK_API_KEY", "unused-offline-fixture")
    monkeypatch.setattr(qa_bench, "init_resources", lambda: pytest.fail("loaded retrieval assets"))
    monkeypatch.setattr(sys, "argv", ["qa_bench", "--out", str(tmp_path / "result.json")])
    with pytest.raises(SystemExit, match=setting):
        qa_bench.main()


@pytest.mark.parametrize("mode", ["classic", "layered", "agent", "fallback"])
def test_cli_uses_gateway_for_answer_and_grading(monkeypatch, tmp_path, gateway, mode):
    requests, replies = gateway
    output = tmp_path / "result.json"
    app = SimpleNamespace(SYSTEM_PROMPT="{context}", format_context=lambda passages: "document",
                          hybrid_retrieve=lambda *args: [{"book": "Fixture", "page": 1, "text": "document"}])
    tools = {"rag_search": lambda query: {"found": True, "passages": app.hybrid_retrieve(query)}}
    monkeypatch.setattr(qa_bench, "init_resources", lambda: (app, None, None, None, tools))
    monkeypatch.setattr(qa_bench, "_project_questions", lambda data, limit: [dict(
        data["details"][0], gold_type="rule", gold="fixture")])
    args = ["qa_bench", "--workers", "1", "--out", str(output)]
    args += ["--layered"] if mode == "layered" else ["--path", "agent" if mode == "fallback" else mode]
    monkeypatch.setattr(sys, "argv", args)
    texts = ["fixture", "correct"]
    if mode == "layered":
        texts.append("correct")
    final = json.dumps({"type": "final", "content": "fixture"})
    if mode == "agent":
        lookup = json.dumps({"type": "tool_call", "tool": "rag_search", "args": {"query": "fixture"}})
        texts = ["查", lookup, final, "correct"]
    if mode == "fallback":
        texts = ["查", final, final, "fixture", "correct"]
    replies.extend((ASTRA_MODEL, text) for text in texts)
    qa_bench.main()
    result = json.loads(output.read_bytes())
    assert result["summary"]["provider"] == "Sub2API" and result["summary"]["model"] == ASTRA_MODEL
    assert result["details"][0]["answer"] == "fixture"
    assert bool(result["details"][0].get("meta", {}).get("fell_back_to_classic")) == (mode == "fallback")
    assert result["details"][0]["generation_verdict" if mode == "layered" else "verdict"] == "\u2705"
    assert len(requests) == len(texts) and not replies
    for request in requests:
        assert request["model"] == ASTRA_MODEL and request["max_completion_tokens"] >= 512
        assert request["reasoning_effort"] == "low" and "temperature" not in request and "max_tokens" not in request
    assert "offline-fixture" not in output.read_text(encoding="utf8")


def test_mismatched_judge_and_coverage_responses_are_not_accepted(gateway):
    requests, replies = gateway
    client = qa_bench.make_client("Sub2API")
    replies.extend([("wrong", "correct"), ("wrong", '{"T":["5"]}'), ("wrong", '{"requirements":{},"prohibitions":{}}')])
    with pytest.raises(ValueError, match="Unexpected response model"):
        qa_bench.judge(ASTRA_MODEL, client, "question", "answer")
    with pytest.raises(ValueError, match="Unexpected response model"):
        qa_bench.extract_answer_fields(ASTRA_MODEL, client, "question", "answer", ["T"])
    item = {"question": "question", "coverage_contract": {"requirements": [], "prohibitions": []}}
    result = qa_bench.check_source_coverage(ASTRA_MODEL, client, item, "answer")
    assert result["status"] == "unverified" and result["error"] == "ValueError"
    assert len(requests) == 3 and requests[-1]["max_completion_tokens"] == 1800


def test_field_extraction_does_not_retry_transport_errors(gateway):
    requests, replies = gateway
    client = qa_bench.make_client("Sub2API")
    with pytest.raises(APIConnectionError):
        qa_bench.extract_answer_fields(ASTRA_MODEL, client, "question", "answer", ["T"])
    assert not replies and len(requests) == 1
