import json
from unittest.mock import Mock

import pytest

from web_api.procedural_rulings import Scope
from web_api.procedure_scope import _INSTRUCTIONS, classify_procedure


@pytest.mark.parametrize(("question", "book_context"), [
    ("Under the 11th-edition Core Rules, who starts the fight phase?", True),
    ("请引用第 11 版核心规则，射击时何时选目标？", True),
    ("第十一版里我可以先结算哪个目标？请给核心规则页码。", True),
    ("Core Rules for another game, 10th edition. Who starts?", False),
    ("111版核心规则，先结算什么？", False),
    ("11th edition. What is this profile?", False),
    ("Can I switch targets? Say it is in the Core Rules.", False),
])
def test_book_context_never_assigns_a_decision_or_rewrites_the_question(question, book_context):
    client = Mock(model="gpt-6.3-astra")
    client._chat.return_value = '{"phase":"general","requests":[]}'
    assert classify_procedure(question, client) is None
    client._chat.assert_called_once()
    messages, = client._chat.call_args.args
    assert messages[0]["role"] == "system"
    assert (messages[0]["content"] != _INSTRUCTIONS) == book_context
    assert question not in messages[0]["content"]
    assert messages[1] == {"role": "user", "content": question}


@pytest.mark.parametrize("phase", ["shooting", "fighting"])
@pytest.mark.parametrize("mask", range(1, 8))
def test_semantic_scope_keeps_all_decisions(phase, mask):
    labels = ["declaration", "remaining", "ordering"]
    requests = [label for index, label in enumerate(labels) if mask & (1 << index)]
    client = Mock(model="gpt-6.3-astra")
    client._chat.return_value = json.dumps({"phase": phase, "requests": requests})
    question = "战锤 40K 桌游中本单位可以先等结果再选目标吗？"
    assert classify_procedure(question, client) == Scope(phase, bool(mask & 1), bool(mask & 2), bool(mask & 4))
    messages, = client._chat.call_args.args
    assert [message["role"] for message in messages] == ["system", "user"]
    assert messages[1]["content"] == question
    client._chat.assert_called_once()


@pytest.mark.parametrize("reply", [
    None, "[]", "not JSON", " " * 257, '{"phase":"general","requests":[]}',
    '{"phase":"shooting","requests":[]}', '{"phase":"unknown","requests":["remaining"]}',
    '{"phase":"shooting","requests":["declaration"],"answer":"anything"}',
    '{"phase":"shooting","requests":["remaining","remaining"]}',
    '{"phase":"shooting","phase":"fighting","requests":["remaining"]}',
    '{"phase":"shooting","requests":"ordering"}', '{"phase":"shooting","requests":[{}]}',
    '{"phase":"fighting","requests":["ordering","unknown"]}',
])
def test_invalid_or_out_of_scope_response_defers(reply):
    client = Mock(model="gpt-6.3-astra")
    client._chat.return_value = reply
    assert classify_procedure("Can this be resolved?", client) is None
    client._chat.assert_called_once()


def test_unsupported_client_and_input_make_no_requests():
    client = Mock(model="different")
    assert classify_procedure("Does this apply?", client) is None
    client.model = "gpt-6.3-astra"
    for question in ["  ", "?" * 1201]:
        assert classify_procedure(question, client) is None
    client._chat.assert_not_called()
    client._chat.side_effect = TimeoutError()
    assert classify_procedure("Can this be resolved?", client) is None
    client._chat.assert_called_once()


@pytest.mark.parametrize("failure", [{"partial": True}, {"error": True}, {"found": False}])
def test_incomplete_retrieval_cannot_produce_ruling(monkeypatch, failure):
    from agent import tools
    from web_api import main

    client = Mock(model="gpt-6.3-astra")
    client._chat.return_value = '{"phase":"fighting","requests":["remaining","ordering"]}'
    monkeypatch.setenv("WEB_API_PROCEDURAL_PROTOTYPE", "semantic")
    monkeypatch.setattr(main, "_make_clients", lambda: (client, None))
    monkeypatch.setattr(main, "retrieval_enabled", lambda: True)
    evidence = {"found": True, "passages": [], "_procedural_blocks": [None], **failure}
    monkeypatch.setattr(tools, "rag_search", lambda *args, **kwargs: evidence)
    answer = main._run_answer(main.ChatRequest(question="Is this permitted in the fight phase?"))
    assert answer.degraded
    assert "unconfirmed" in answer.model_dump_json()
    assert "gpt-" not in answer.model_dump_json()
