"""Failed synthesis must not turn a points snapshot into a stat citation."""
from copy import deepcopy

import pytest

from agent.loop import AgentLoop, _scope_preview


@pytest.mark.parametrize("question, wants_profile", [
    ("How many points do I save on 2+ Custodian Guard Sodality units?", False),
    ("How much can I save on 2+ units of Custodian Guard Sodality?", False),
    ("What do they save on two or more units in points?", False),
    ("Custodian Guard Sodality cost 260 points each. What can I save on two or more?", False),
    ("At 260 points per unit, what would we save on 2 or more?", False),
    ("At 260 points each, what could you save on 2+?", False),
    ("At 260 points, what do I save on a roll of two or higher?", True),
    ("What can I save on a 2+ against, and how many points are they?", True),
    ("What do I save on 2+ rolls, and how many points are they?", True),
    ("At 260 points each, what will we save on two or more if we take three?", False),
    ("What can I save on two or more, and what roll do they save on for 230 points?", True),
    ("Do they save on a 2+ and what can I save on two or more at 260 points each?", True),
    ("Custodian Guard Sodality cost 260 points each. What do I save on 2+ dice rolls?", True),
    ("Custodian Guard Sodality cost 260 points each. What do I save on 2+ on a D6?", True),
    ("Custodian Guard Sodality cost 260 points each. What do I save on 2+ or 3+?", True),
    ("Custodian Guard Sodality cost 260 points each. What can I save on two or more, "
     "and do they save on a 2+ at 260 points?", True),
    ("Custodian Guard Sodality cost 260 points each. Do they save on a 2+ at 260 points, "
     "and what can I save on two or more?", True),
    ("Do they save on a 2+ at 260 points?", True),
    ("At 260 points, what do I save on 2+ or a 3+ in cover?", True),
    ("At 260 points, what do I save on 2+ in cover?", True),
    ("What can I save on two or more at 260 points each?", False),
    ("What could I save on 2+ instead of one at 260 points?", False),
    ("At 260 points, what do I save on 2+ Custodian Guard Sodality units?", False),
    ("At 260 points, what do I save on 2+ units?", False),
    ("At 260 points, what do I save on 2+ or 3+ units?", False),
    ("At 260 points, what do I save on 2+ or 3+ Custodian Guard Sodality units?", False),
    ("At 260 points, what do I save on 2+ or 3+ additional models?", False),
    ("At 260 points, what do I save on 2+ or 3+ against additional models?", True),
    ("At 260 points, what do I save on 2+ or 3+ or 4+ additional models?", False),
    ("At 260 points, what do I save on 2+ or 3+ or 4+ rolls?", True),
    ("Custodian Guard Sodality cost 260 points each. How many points do I save on two?", False),
    ("How many points do I save on two if I buy two Custodian Guard Sodality units?", False),
    ("How many points do we save on 2 instead of 3?", False),
    ("How much can I save on two or more?", False),
    ("What do they save on 2+ Custodian Guard Sodality units in points?", False),
    ("What is the points cost and do they save on a 2?", True),
    ("How many points does Custodian Guard Sodality cost and do they save on a 2+ or a 3+?", True),
    ("How many points does Custodian Guard Sodality cost and do they save on a 2+ even in cover?", True),
    ("How many points does Custodian Guard Sodality cost and do they save on 2+ rolls?", True),
    ("How many points do I save on two and do they save on a two plus even in cover?", True),
    ("Do they save on 2+ against units in cover and how many points do I save on two?", True),
    ("Do they save on a two plus, and how many points are they?", True),
    ("What do they save on by default and how many points are they?", True),
    ("How many points do I save on 2+ units and do they save on 2+ against other units?", True),
    ("What is the cost and do they save on a roll of two or higher?", True),
])
def test_save_threshold_and_unit_count_have_distinct_source_scopes(question, wants_profile):
    from db_compile.mirror11 import PREVIEW

    prices = {"found": True, "points_only": True}
    full = {"body_sources": [{"label": PREVIEW}], "price_evidence": prices}
    assert _scope_preview(full, question) is (full if wants_profile else prices)


class FailedSynthesis:
    def classify_intent(self, question):
        return '查'

    def next_step(self, messages, specs):
        if any(message['role'] == 'tool' for message in messages):
            raise RuntimeError('offline synthesis failure')
        return {'type': 'tool_call', 'tool': 'get_datasheet',
                'args': {'name_or_id': '000002627'}}


def test_failed_synthesis_keeps_base_and_field_amendment_separate():
    base = {'name': 'Wahapedia', 'scope': 'datasheet_base', 'date': None, 'date_kind': None,
            'url': 'https://wahapedia.ru/wh40k10ed/factions/world-eaters/Khorne-Berzerkers'}
    amendment = {'name': 'Faction Pack: World Eaters', 'scope': 'stat_amendment',
                 'field': 'T', 'value': '5', 'version': '1.3', 'page': 7,
                 'date_kind': 'matched_play_start', 'date': '2026-09-30'}
    price = {'url': 'https://mfm.warhammer-community.com', 'fetched_at': '2026-11-29'}

    def lookup(name_or_id):
        assert name_or_id == '000002627'
        return {'found': True, 'body_sources': [base, amendment], 'official_sources': [price],
                'datasheet': {'name_en': 'Khorne Berzerkers', 'points_min': 170,
                              'models': [{'m': '8"', 't': '5'}]}}

    result = AgentLoop(FailedSynthesis(), tools={'get_datasheet': lookup}, max_steps=1).run('属性来源？')
    assert result.degraded and result.tool_calls == ['get_datasheet']
    assert all(result.sources.count(ref) == 1 for ref in (base, amendment, price))
    stats = next(line for line in result.answer.splitlines() if 'M 8" / T 5' in line)
    assert '底本：Wahapedia（日期未记录）' in stats
    assert 'T 5 修订：Faction Pack: World Eaters v1.3 p.7' in stats
    assert '匹配赛起始日 2026-09-30' in stats
    assert '2026-11-29' not in stats
    assert '修订' not in next(line for line in result.answer.splitlines() if '点数 170' in line)


def test_web_cites_bind_the_amendment_to_the_matching_field_not_the_mfm():
    from agent.loop import AgentResult
    from web_api.formatter import format_answer
    from web_api.trace import TraceRecorder

    mirror = {'name': 'Wahapedia', 'scope': 'datasheet_base', 'date': None,
              'url': 'https://wahapedia.ru/wh40k10ed/factions/world-eaters/Khorne-Berzerkers'}
    change = {'name': 'Faction Pack: World Eaters', 'scope': 'stat_amendment',
              'field': 'T', 'value': '5', 'version': '1.3', 'page': 7,
              'date_kind': 'matched_play_start', 'date': '2026-09-30'}
    price = {'url': 'https://mfm.warhammer-community.com', 'fetched_at': '2026-11-29'}
    recorder = TraceRecorder({})
    evidence = {'found': True, 'datasheet': {'name_en': 'Khorne Berzerkers', 'faction': 'WE',
                                            'models': [{'m': '8"', 't': '5'}]},
                'body_sources': [mirror, change], 'official_sources': [price]}
    recorder.last_result['get_datasheet'] = evidence
    result = AgentResult(answer='M 8" / T 5', intent='查', degraded=True,
                         sources=[mirror, change, {'name': 'Unrecorded', 'scope': 'stat_amendment'}])
    cites = format_answer('属性来源？', result, recorder).cites
    base, = [c for c in cites if c.book == 'Wahapedia']
    assert base.page is None and base.url == mirror['url'] and '日期未记录' in base.section
    amended, = [c for c in cites if c.book == change['name']]
    assert amended.page == 7 and 'T 5' in amended.section and 'v1.3' in amended.section
    assert '匹配赛起始日 2026-09-30' in amended.section and '2026-11-29' not in amended.section
    assert not any(c.book == 'Unrecorded' for c in cites)
    assert [c.section for c in cites if c.book == 'Munitorum Field Manual'] == ['官方点数快照 · 抓取日 2026-11-29']

    # Neither an old stat nor an unverified model source should acquire this amendment.
    evidence['datasheet']['models'] = [{'m': '8"', 't': '4'}]
    previous = format_answer('旧版出处？', result, recorder).cites
    assert not any(c.book == change['name'] for c in previous)
    evidence['body_sources'] = []
    assert not any(c.book == 'Wahapedia' for c in format_answer('出处？', result, recorder).cites)


@pytest.fixture
def card():
    return {
        'found': True, 'source_scope': '仅限结构库，尚未核实版本。',
        'body_sources': [{'name': 'Mirror', 'scope': 'historical_profiles', 'status': 'historical',
                          'date_kind': 'mirror_export_update', 'date': '2026-06-13'}],
        'datasheet': {'name_en': 'Example', 'faction': 'Alpha', 'points_min': 80,
                      'models': [{'name': 'Leader', 'w': '3', 'invuln': '4'}],
                      'keywords': ['Walker', 'FRAME'],
                      'weapons': [
                          {'name': 'Example – normal', 'name_zh': '示例（标准）', 'kind': 'ranged',
                           'bs_ws': '3', 's': '4', 'ap': '0'},
                          {'name': 'Example – boosted', 'name_zh': '示例（增强）', 'kind': 'ranged',
                           'bs_ws': '3+', 's': '5', 'ap': '-1'},
                          {'name': 'Melee example', 'kind': 'melee', 'bs_ws': '4', 's': '6', 'ap': '-2'}]},
        'abilities': [{'name_en': 'Signal', 'text': 'Once per turn.<br>Exclude <b>Leaders</b> &amp; vehicles.'},
                      {'name_en': 'Backup', 'name_zh': '武器技能-后备', 'text': 'Only in reserve.'}],
        'datasheet_zh': {'能力': [{'name': '无对应', 'contentHtml': 'Do not use.'}]},
    }


def recover_card(card, question):
    original = deepcopy(card)
    result = AgentLoop(FailedSynthesis(), tools={'get_datasheet': lambda name_or_id: card}).run(question)
    assert result.degraded and card == original
    assert card['source_scope'] in result.answer and 'Do not use.' not in result.answer
    return result.answer


@pytest.mark.parametrize('question', ['有哪些技能？', 'What are its abilities?', '有什么效果？'])
def test_recovery_includes_whole_canonical_rules_without_profile_dates(card, question):
    answer = recover_card(card, question)
    line = next(line for line in answer.splitlines() if 'Signal' in line)
    assert 'Once per turn. Exclude Leaders & vehicles.' in line
    assert '2026-06-13' not in line and '结构库' in line and 'Alpha' in line
    assert 'Only in reserve.' in answer and 'Melee example' not in answer


def test_recovery_keeps_named_ability_ahead_of_long_unrelated_entries(card):
    card['abilities'][0]['text'] = 'A' * 5000
    answer = recover_card(card, '「后备」给单位的远程武器加了哪个词条？')
    assert 'Backup' in answer and 'Only in reserve.' in answer
    assert 'AAAA' not in answer and 'Melee example' not in answer
    overview = recover_card(card, '技能有哪些？')
    assert 'Signal' in overview and 'AAAA' not in overview and '未展开' in overview


@pytest.mark.parametrize('question', ['有哪些关键词？', 'List the unit keywords.'])
def test_recovery_lists_unit_keywords_without_inferring_abilities(card, question):
    answer = recover_card(card, question)
    line = next(line for line in answer.splitlines() if 'FRAME' in line)
    assert 'Walker' in line and '2026-06-13' not in line and 'Signal' not in answer


def test_recovery_preserves_profile_modes_and_scope(card):
    answer = recover_card(card, '示例有几种射击模式？')
    assert '示例（标准）' in answer and '示例（增强）' in answer
    assert 'S 4 / AP 0' in answer and 'S 5 / AP -1' in answer and 'Melee example' not in answer
    assert 'BS 3++' not in answer and 'BS 3+' in answer
    melee = recover_card(card, 'WS 和 AP 是多少？')
    assert 'Melee example' in melee and 'WS 4+' in melee and '示例（标准）' not in melee
    profiles = recover_card(card, 'What are its S and AP?')
    assert 'Melee example' in profiles and '示例（增强）' in profiles


@pytest.mark.parametrize('value, expected', [('4', '4+'), ('5+', '5+'), ('4*', '4*'), ('-', None)])
def test_recovery_displays_recorded_invulnerable_save_once(card, value, expected):
    card['datasheet']['models'][0]['invuln'] = value
    answer = recover_card(card, '特殊保护是多少？')
    if expected:
        assert '特殊保护 ' + expected in answer and '++' not in answer
    else:
        assert '特殊保护' not in answer
    assert 'Signal' not in answer and 'Melee example' not in answer


def test_recovery_avoids_delivering_unrequested_rules_for_price(card):
    answer = recover_card(card, 'How many points does this cost?')
    assert '点数 80' in answer
    assert all(value not in answer for value in ('Melee example', 'FRAME', 'Signal', 'Only in reserve.'))


@pytest.mark.parametrize('details, expected', [
    ({'reason': 'ambiguous', 'candidates': ['Commander (AA)', 'Commander (BB)'],
      'candidates_preview': [{'t': 99}]}, ['Commander (AA)', 'Commander (BB)', '请确认']),
    ({'reason': 'ambiguous', 'suggestions': ['Unrelated Squad']}, ['相似名称', '身份仍待确认']),
    ({'reason': 'near_miss_only', 'suggestions': ['Unrelated Squad']}, ['相似名称', '身份仍待确认']),
    ({'candidates': []}, ['未解析名称', '完整名称']),
])
@pytest.mark.parametrize('corpus', [False, True])
def test_failed_synthesis_preserves_lookup_limits(details, expected, corpus):
    from tests.test_agent_loop import ScriptedLLM
    from web_api.formatter import TraceRecorder, format_answer

    name = '指挥官'
    question = name + '的属性是什么？'
    lookup = {'found': False, 'datasheet': None, **details}
    tools = {'get_datasheet': lambda name_or_id: lookup}
    if corpus:
        tools['rag_search'] = lambda query: {'found': True, 'passages': [
            {'book': 'Example', 'page': 3, 'text': 'Additional passage.'}]}
    trace = TraceRecorder(tools)
    steps = [{'type': 'tool_call', 'tool': 'get_datasheet', 'args': {'name_or_id': name}},
             {'type': 'final', 'content': []}]
    result = AgentLoop(ScriptedLLM('查', steps), tools=trace.wrapped_tools()).run(question)
    assert result.degraded and result.prior_evidence
    assert result.tool_calls == ['get_datasheet'] + (['rag_search'] if corpus else [])
    reply = format_answer(question, result, trace)
    for text in (result.answer, result.prior_evidence.text):
        assert name in text and all(term in text for term in expected)
        assert 'Unrelated Squad' not in text and '99' not in text
    assert 'Additional passage.' not in result.answer
    assert all(cite.book == 'Example' for cite in reply.cites)
    assert lookup == {'found': False, 'datasheet': None, **details}


@pytest.mark.parametrize('details', [
    {'reason': 'ambiguous', 'candidates': ['Alpha (AA)', 'Alpha (BB)']},
    {'reason': 'near_miss_only', 'suggestions': ['Other Unit']},
    {'candidates': []},
])
def test_unresolved_web_lookup_keeps_unverified_hits_out_of_chat_and_history(details):
    from agent.loop import SessionContext
    from tests.test_agent_loop import ScriptedLLM
    from web_api.formatter import TraceRecorder, format_answer

    passages = [{'book': 'Community', 'page': 0, 'text': 'Other Unit with W 99'},
                {'book': 'Rules', 'page': 18, 'text': 'Unrelated procedure.'}]
    trace = TraceRecorder({
        'get_datasheet': lambda name_or_id: {'found': False, **details},
        'rag_search': lambda query: {'found': True, 'passages': passages},
    })
    steps = [{'type': 'tool_call', 'tool': 'get_datasheet', 'args': {'name_or_id': 'Alpha'}},
             {'type': 'final', 'content': []}]
    session = SessionContext()
    result = AgentLoop(ScriptedLLM('查', steps), tools=trace.wrapped_tools()).run('Alpha 的 W？', session)
    answer = format_answer('Alpha 的 W？', result, trace)
    assert trace.get_result('rag_search')['passages'] == passages
    assert result.degraded and answer.degraded and not answer.cites
    assert 'Alpha' in result.prior_evidence.text
    assert session.history[-1]['content'] == result.prior_evidence.text
    assert ''.join(part.s for part in answer.verdict.lede) == result.prior_evidence.text


def test_unresolved_search_preserves_verified_comparison_citations(card):
    from tests.test_agent_loop import ScriptedLLM
    from web_api.formatter import TraceRecorder, format_answer

    trace = TraceRecorder({
        'get_datasheet': lambda name_or_id: card if name_or_id == 'Example' else {
            'found': False, 'reason': 'near_miss_only', 'suggestions': ['Other Unit']},
        'rag_search': lambda query: {'found': True, 'passages': [
            {'book': 'Other collection', 'page': 1, 'text': 'Unrelated profile.'}]},
    })
    steps = [{'type': 'tool_call', 'tool': 'get_datasheet', 'args': {'name_or_id': name}}
             for name in ('Example', 'Unknown')]
    question = '比较 Example 和 Unknown 的 W。'
    result = AgentLoop(ScriptedLLM('查', steps), tools=trace.wrapped_tools()).run(question)
    answer = format_answer(question, result, trace)
    visible = ''.join(part.s for part in answer.verdict.lede)
    assert 'Unknown' in visible and 'Example' in visible and 'W 3' in visible
    assert 'Unrelated' not in visible
    assert answer.cites and all(cite.book != 'Other collection' for cite in answer.cites)


def test_unresolved_search_preserves_an_earlier_explicit_search():
    from tests.test_agent_loop import ScriptedLLM
    from web_api.formatter import TraceRecorder, format_answer

    def search(query):
        book, text = ('Rules', 'Confirmed rule.') if query == 'Rule' else ('Other', 'Unrelated.')
        return {'found': True, 'passages': [{'book': book, 'page': 12, 'text': text}]}

    trace = TraceRecorder({
        'rag_search': search,
        'get_datasheet': lambda name_or_id: {'found': False, 'reason': 'near_miss_only'},
    })
    steps = [{'type': 'tool_call', 'tool': 'rag_search', 'args': {'query': 'Rule'}},
             {'type': 'tool_call', 'tool': 'get_datasheet', 'args': {'name_or_id': 'Unknown'}}]
    result = AgentLoop(ScriptedLLM('查', steps), tools=trace.wrapped_tools()).run('Rule and Unknown')
    reply = format_answer('Rule and Unknown', result, trace)
    assert len(trace.get_results('rag_search')) == 2
    assert [(cite.book, cite.page) for cite in reply.cites] == [('Rules', 12)]
    assert 'Confirmed rule.' in result.chat_answer and 'Unrelated.' not in result.chat_answer


@pytest.mark.parametrize('page', [None, 0, '0', 'unknown', -1])
def test_retrieval_without_a_page_keeps_the_source_and_excerpt(page):
    from agent.loop import _rag_evidence_facts

    facts = _rag_evidence_facts([{'book': 'Library', 'page': page, 'text': 'Entry.'},
                                 {'book': 'Rules', 'page': '12', 'text': 'Rule.'}])
    assert facts == ['《Library》：Entry.', '《Rules》第12页：Rule.']


@pytest.mark.parametrize('tool', ['get_datasheet', 'entity_resolver', 'get_entity'])
@pytest.mark.parametrize('lookup_first', [True, False])
def test_degraded_comparison_preserves_choices_and_verified_card(card, tool, lookup_first):
    from tests.test_agent_loop import ScriptedLLM
    from web_api.formatter import TraceRecorder, format_answer

    class LossyLayout:
        def structure(self, *args):
            return {'verdict': {'lede': '仅有部分资料。'}}

    choices = ['Commander (AA)', 'Commander (BB)']
    resolution = {'canonical_id': None, 'confidence': 'ambiguous', 'candidates': choices}
    lookup = {
        'entity_resolver': resolution,
        'get_entity': {'found': False, 'page': None, 'resolved_via': resolution},
        'get_datasheet': {'found': False, 'reason': 'ambiguous', 'candidates': choices},
    }[tool]
    trace = TraceRecorder({
        'get_datasheet': lambda name_or_id: card if name_or_id == 'Example' else lookup,
        'get_entity': lambda name_or_id: lookup,
        'entity_resolver': lambda name: lookup,
    })
    argument = 'name' if tool == 'entity_resolver' else 'name_or_id'
    steps = [
        {'type': 'tool_call', 'tool': tool, 'args': {argument: '指挥官'}},
        {'type': 'tool_call', 'tool': 'get_datasheet', 'args': {'name_or_id': 'Example'}},
    ]
    if not lookup_first:
        steps.reverse()
    steps.append({'type': 'final', 'content': []})
    question = '比较指挥官和 Example 的 W。'
    result = AgentLoop(ScriptedLLM('查', steps), tools=trace.wrapped_tools()).run(question)
    assert result.degraded and result.prior_evidence
    reply = format_answer(question, result, trace, structurer=LossyLayout())
    visible = ''.join(getattr(span, 's', '') for span in reply.verdict.lede)
    for text in (result.answer, result.prior_evidence.text, visible):
        assert 'Example' in text and 'W 3' in text
        assert '指挥官' in text and all(text.count(choice) == 1 for choice in choices)


def test_nested_spelling_suggestions_are_not_selectable_candidates():
    from tests.test_agent_loop import ScriptedLLM

    resolution = {'confidence': 'ambiguous', 'canonical_id': None,
                  'candidates': ['Unrelated Squad'], 'suggestions': ['Unrelated Squad']}
    tools = {'get_entity': lambda name_or_id: {'found': False, 'resolved_via': resolution}}
    steps = [{'type': 'tool_call', 'tool': 'get_entity', 'args': {'name_or_id': '指挥官'}},
             {'type': 'final', 'content': []}]
    result = AgentLoop(ScriptedLLM('查', steps), tools=tools).run('指挥官的属性是什么？')
    assert result.degraded and result.prior_evidence
    for text in (result.answer, result.prior_evidence.text):
        assert '指挥官' in text and '相似名称' in text and 'Unrelated Squad' not in text
