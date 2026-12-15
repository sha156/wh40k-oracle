import pytest

from agent import tools
from agent.loop import AgentLoop, AgentResult
from web_api.formatter import TraceRecorder, format_answer


class Planner:
    def __init__(self, steps):
        self.steps = iter(steps)

    def classify_intent(self, question):
        return '谋'

    def next_step(self, messages, specs):
        return next(self.steps)


@pytest.mark.parametrize('question', ['模拟一下基利曼打xv8', '基利曼 vs XV8危机战斗服', '模拟一下XV999打基里曼'])
@pytest.mark.skipif(not tools.DB_PATH.exists(), reason='local unit database required')
def test_partial_identity_keeps_known_subject(question):
    recorder = TraceRecorder({'entity_resolver': tools.entity_resolver, 'simulate_combat': tools.simulate_combat})
    result = AgentLoop(llm=Planner([]), tools=recorder.wrapped_tools()).run(question)
    assert 'Guilliman' in result.answer and '请' in result.answer
    if '999' in question:
        assert 'XV999' in result.answer
    else:
        assert all(label in result.answer for label in ('Fireknife', 'Starscythe', 'Sunforge'))
    assert not result.degraded and 'rag_search' not in result.tool_calls
    assert 'simulate_combat' not in result.tool_calls


@pytest.mark.skipif(not tools.DB_PATH.exists(), reason='local unit database required')
def test_matchup_with_qualified_legacy_name_requests_identity_confirmation():
    recorder = TraceRecorder({'entity_resolver': tools.entity_resolver, 'simulate_combat': tools.simulate_combat})
    result = AgentLoop(Planner([]), tools=recorder.wrapped_tools()).run('模拟一下基利曼打噪音战士 (EC)')
    assert 'Guilliman' in result.answer and '旧译名' in result.answer and 'Noise Marines (EC)' in result.answer
    assert 'CSM' not in result.answer and '阵营' not in result.answer
    assert 'simulate_combat' not in result.tool_calls


@pytest.mark.skipif(not tools.DB_PATH.exists(), reason='local unit database required')
def test_exact_pair_runs_simulator():
    recorder = TraceRecorder({'entity_resolver': tools.entity_resolver, 'simulate_combat': tools.simulate_combat})
    result = AgentLoop(llm=Planner([]), tools=recorder.wrapped_tools()).run('模拟一下基里曼打XV8危机战斗服（Fireknife）')
    assert recorder.get_result('simulate_combat')['report']['iterations'] > 0
    assert 'Fireknife' in result.answer and 'Guilliman' in result.answer


@pytest.mark.parametrize('tool,key', [('entity_resolver', 'name'), ('get_entity', 'name_or_id')])
def test_miss_reaches_planner_and_keeps_earlier_mapping(tool, key):
    def lookup(**args):
        if args[key] == 'A':
            return {'canonical_id': '1', 'confidence': 'exact', 'name_en': 'Alpha'}
        return {'found': False, 'canonical_id': None, 'confidence': 'none'}

    planner = Planner([{'type': 'tool_call', 'tool': tool, 'args': {key: name}} for name in ('A', 'B')])
    result = AgentLoop(llm=planner, tools={tool: lookup}).run('Compare A and B')
    assert result.tool_calls == [tool, tool]
    assert 'Alpha' in result.answer and 'B' in result.answer


@pytest.mark.parametrize('tool,key', [('entity_resolver', 'name'), ('get_entity', 'name_or_id')])
@pytest.mark.parametrize('price_order', ['before', 'after', None])
def test_unresolved_identity_cannot_authorize_an_invented_answer(tool, key, price_order):
    from agent.context import SessionContext

    session = SessionContext()
    question = 'Unknown Unit 和 Alpha 各多少分' if price_order else 'Unknown Unit多少分'
    steps = [{'type': 'tool_call', 'tool': tool, 'args': {key: 'Unknown Unit'}}]
    if price_order:
        steps.insert(int(price_order == 'after'),
                     {'type': 'tool_call', 'tool': 'calc_points', 'args': {'unit_list': ['Alpha']}})
    planner = Planner([*steps, {'type': 'final', 'content': 'Unknown Unit costs 123 points.',
                                'sources': [{'book': 'Unverified'}]}])
    recorder = TraceRecorder({
        tool: lambda **kwargs: {'found': False, 'confidence': 'none'},
        'calc_points': lambda unit_list: {'found': True, 'units': [{'name_en': 'Alpha', 'points': 90}]},
    })
    result = AgentLoop(planner, tools=recorder.wrapped_tools()).run(question, session)
    assert result.tool_calls == [step['tool'] for step in steps] and not result.sources
    answer = format_answer(question, result, recorder)
    visible = '\n'.join(''.join(span.s for span in parts)
                        for parts in [answer.verdict.lede, *(row.text for row in answer.calc)])
    for text in (result.answer, session.history[-1]['content'], visible):
        assert 'Unknown Unit' in text and '未解析' in text and '123' not in text
        if price_order:
            assert 'Alpha' in text and '90' in text


@pytest.mark.skipif(not tools.DB_PATH.exists(), reason='local MFM required')
@pytest.mark.parametrize('question', ['请列出钛帝国有哪些分队', '请帮我列出钛帝国的分队', '请问钛帝国有哪些团策？'])
def test_polite_catalogue_request_preserves_the_faction(question):
    result = AgentLoop(Planner([]), tools={'list_detachments': tools.list_detachments}).run(question)
    assert 'Kauyon' in result.answer and '7 个' in result.answer


@pytest.mark.skipif(not tools.DB_PATH.exists(), reason='local MFM required')
def test_compound_catalogue_request_allows_planner_to_lookup_both_factions():
    planner = Planner([{'type': 'tool_call', 'tool': 'list_detachments', 'args': {'faction': faction}}
                       for faction in ('钛帝国', '帝国骑士')])
    result = AgentLoop(planner, tools={'list_detachments': tools.list_detachments}).run('钛帝国和帝国骑士有哪些分队')
    assert 'Kauyon' in result.answer and 'Gate Warden Lance' in result.answer


def test_unrelated_fallback_does_not_escape():
    planner = Planner([{'type': 'tool_call', 'tool': 'get_datasheet', 'args': {'name_or_id': 'Missing'}}])
    recorder = TraceRecorder({'get_datasheet': lambda **kw: {'found': False},
                              'rag_search': lambda q: {'found': True, 'passages': [
                                  {'book': '黑图书馆', 'page': 0, 'text': '## Other\nUnrelated'}]}})
    result = AgentLoop(llm=planner, tools=recorder.wrapped_tools()).run('Missing stats')
    assert 'Unrelated' not in result.answer and not result.sources
    assert '未找到' in result.chat_answer and not format_answer('Missing stats', result, recorder).cites


def test_rejected_layout_retains_readable_prose():
    class Unsupported:
        def structure(self, *args):
            return {'verdict': {'lede': '卡尔加·无畏机甲'}}

    result = AgentResult(answer='《黑图书馆》第0页：\n## 标题\n正文', intent='查')
    answer = format_answer('查证', result, TraceRecorder({}), Unsupported())
    visible = answer.model_dump_json()
    assert answer.degraded and '正文' in visible
    assert all(token not in visible for token in ('##', '第0页', '无畏机甲'))


def test_completed_simulation_survives_later_identity_miss():
    planner = Planner([
        {'type': 'tool_call', 'tool': 'simulate_combat', 'args': {'attacker': 'A', 'defender': 'B'}},
        {'type': 'tool_call', 'tool': 'entity_resolver', 'args': {'name': 'C'}},
    ])
    simulation = {'ok': True, 'attacker': 'Alpha', 'defender': 'Beta', 'phase': 'shooting',
                  'report': {'iterations': 20, 'expected_damage': 2.5, 'expected_kills': 1,
                             'wipe_probability': 0.15, 'not_modeled': ['Example limitation']}}
    result = AgentLoop(planner, tools={
        'simulate_combat': lambda **kw: simulation,
        'entity_resolver': lambda **kw: {'confidence': 'none', 'canonical_id': None},
    }).run('Compare A and B, then identify C')
    assert all(part in result.chat_answer for part in ['Alpha', 'Beta', '2.50', '15.0%', 'Example limitation', '「C」'])
    assert 'rag_search' not in result.tool_calls


def test_named_fallback_keeps_only_matching_code():
    planner = Planner([{'type': 'tool_call', 'tool': 'get_datasheet', 'args': {'name_or_id': 'XV8'}}])
    passages = [{'text': 'XV88 unrelated'}, {'text': 'XV8 confirmed'}]
    result = AgentLoop(planner, tools={
        'get_datasheet': lambda **kw: {'found': False},
        'rag_search': lambda q: {'found': True, 'passages': passages},
    }).run('XV8 stats')
    assert result.sources == [passages[1]] and 'XV88' not in result.answer


@pytest.mark.skipif(not tools.DB_PATH.exists(), reason='local unit database required')
def test_legacy_profile_is_verified_per_faction():
    recorder = TraceRecorder({'entity_resolver': tools.entity_resolver, 'get_weapon_profile': tools.get_weapon_profile})
    result = AgentLoop(Planner([]), tools=recorder.wrapped_tools()).run('噪音战士的音波爆能枪属性')
    assert all(part in result.answer for part in ('旧译名', 'Chaos Space Marines', 'Emperor’s Children', '历史'))
    assert result.answer.count('S 5 / AP -1') == 2
