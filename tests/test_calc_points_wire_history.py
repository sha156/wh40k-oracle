"""Provider packing must not trade current faction prices for repeated history."""
import json
from copy import deepcopy

from agent.llm_client import _NEXT_STEP_CONTRACT, _TOOL_ARG_HINTS, _render_loop_message


def _wire(payload):
    original = deepcopy(payload)
    msg = _render_loop_message({'role': 'tool', 'name': 'calc_points', 'content': payload})
    text = msg['content'].split('\n', 1)[1]
    assert len(text) <= 4000
    assert payload == original
    return json.loads(text)


def _history(name, cost):
    source = {'name': 'Munitorum Field Manual (MFM)', 'date': '2026-09-14',
              'date_kind': 'snapshot_capture', 'status': 'historical',
              'url': 'https://mfm.warhammer-community.com/en/space-marines',
              'mfm_checked_at': '2026-11-29T06:06:25.031440+00:00',
              'tiers': [{'tier': 'YOUR UNIT COSTS', 'models': '1 model', 'cost': cost}]}
    return {'query': name, 'points': None, 'historical_points': cost,
            'note': '历史点数不作为当前点数', 'historical_points_source': source,
            'points_sources': [source.copy()]}


def test_duplicate_history_does_not_displace_four_dated_faction_prices():
    siblings = []
    for faction, cost in [('CSM', 125), ('DG', 105), ('TS', 110), ('WE', 120)]:
        source = {'name': 'Munitorum Field Manual (MFM)', 'date': '2026-11-29',
                  'date_kind': 'snapshot_capture', 'status': 'published_snapshot',
                  'url': 'https://mfm.warhammer-community.com/en/' + faction,
                  'fetched_at': '2026-11-29T06:06:25.031440+00:00'}
        siblings.append({'candidate': f'Helbrute ({faction})', 'faction': faction,
                         'points': cost, 'points_sources': [source],
                         'is_the_one_answered_above': faction == 'WE'})
    group = {'query': '地狱兽', 'points': 120, 'points_sources': siblings[-1]['points_sources'],
             'same_name_other_factions': siblings}
    payload = {'source_scope': '抓取日，不是生效日', 'units': [
        _history('Pedro Kantor', 80), _history('Marneus Calgar in Armour of Antilochus', 155), group]}
    # Leave room for the complete response except for the repeated citations.
    group['note'] = '消歧' * ((4400 - len(json.dumps(payload, ensure_ascii=False))) // 2)
    wire = _wire(payload)
    assert len(wire['units']) == 3
    assert wire['units'][2] == group
    assert wire['source_scope'] == payload['source_scope']
    for actual, original in zip(wire['units'][:2], payload['units']):
        assert actual == {k: v for k, v in original.items() if k != 'points_sources'}


def test_overflow_keeps_distinct_citations_and_reports_whole_missing_units():
    unit = _history('Earlier listing', 95)
    unit['points_sources'][0]['date'] = '2026-08-01'
    wire = _wire({'units': [unit] * 12})
    note = wire['_truncated_fields']['units']
    assert 0 < note['kept_items'] < 12
    assert note['omitted_items'] == 12 - note['kept_items']
    assert note['requery']
    assert wire['units'] == [unit] * note['kept_items']


def test_compaction_preserves_other_tiers_distinct_source_fields_and_unmatched_links():
    source = {'status': 'published_snapshot', 'date': '2026-11-29',
              'url': 'https://mfm.warhammer-community.com/en/space-marines'}
    price = {'source_url': source['url'], 'unit_name': 'Example', 'cost': 80,
             'faction_slug': 'space-marines', 'models': '5 models', 'fetched_at': '2026-11-29'}
    single = {'points': 80, 'name_en': 'Example', 'faction_slug': 'space-marines',
              'points_sources': [source], 'official_prices': [price]}
    tiered = {**single, 'official_prices': [price, {**price, 'cost': 160, 'models': '10 models'}]}
    different = {**single, 'official_prices': [{**price, 'unit_name': 'Example (variant)'}]}
    group = {'points_only': True, 'ambiguous': True, 'candidates': [single, tiered, different]}
    payload = {'units': [group], 'official_sources': [{'url': source['url'], 'fetched_at': '2026-10-01'}]}
    payload['note'] = 'x' * (4050 - len(json.dumps(payload)))
    wire = _wire(payload)
    packed, other_tiers, variant = wire['units'][0]['candidates']
    assert packed['official_prices'] == [{'models': '5 models', 'fetched_at': '2026-11-29'}]
    assert packed['points_sources'] == [source]
    assert other_tiers == tiered and variant == different
    assert wire['official_sources'] == payload['official_sources']


def test_price_hint_separates_unmatched_official_snapshots_from_deleted_archives():
    hint = _TOOL_ARG_HINTS['calc_points']
    assert 'historical_points_source' in hint and 'MFM' in hint
    assert '未匹配' in hint and '不能据此推断删除' in hint
    assert 'historical_record' in hint and '已删除' in hint
    assert '历史点数不计入现行总分' in hint


def test_history_instructions_require_check_evidence_even_for_archived_units():
    for instruction in (_TOOL_ARG_HINTS['calc_points'], _NEXT_STEP_CONTRACT):
        assert 'lifecycle' in instruction and '归档' in instruction
        assert '仅当有 mfm_checked_at' in instruction
        assert 'snapshot_capture' in instruction and '抓取日' in instruction
        assert '不能据此推断删除' in instruction


def test_oversized_price_note_keeps_only_one_copy_of_its_scope():
    scope = 'A dated price is not evidence for current rules. ' * 3
    group = {'ambiguous': True, 'points_only': True, 'source_scope': scope.strip(),
             'note': 'Capture date unknown. ' + scope + 'Choose the correct faction.',
             'candidates': [{'name_en': 'Example', 'query': '@mfm:example:Example', 'points': 125}]}
    payload = {'units': [group, _history('Older listing', 80)]}
    payload['units'][1].pop('points_sources')
    group['candidates'][0]['details'] = 'x' * (4060 - len(json.dumps(payload, ensure_ascii=False)))
    current, history = _wire(payload)['units']
    assert current['source_scope'] == group['source_scope']
    assert current['note'] == 'Capture date unknown. Choose the correct faction.'
    assert current['candidates'] == group['candidates']
    assert history == payload['units'][1]


def test_web_history_cites_the_recorded_capture_separately_from_current_prices():
    from agent.loop import AgentResult
    from web_api.formatter import format_answer
    from web_api.trace import TraceRecorder

    recorder = TraceRecorder({})
    history = _history('Pedro Kantor', 80)
    source = history['historical_points_source']
    result = AgentResult(answer='历史点数 80', intent='查', degraded=True, sources=[source])
    assert not format_answer('来源', result, recorder).cites
    evidence = {'found': True, 'units': [history, deepcopy(history)]}
    recorder.last_result['calc_points'] = evidence
    old, = format_answer('来源', result, recorder).cites
    assert old.book == 'Munitorum Field Manual' and old.term == 'Pedro Kantor'
    assert old.url == source['url'] and old.page is None
    assert '历史' in old.section and '抓取日 2026-09-14' in old.section
    assert '2026-11-29' not in old.section
    evidence['official_sources'] = [{'url': source['url']}]
    cites = format_answer('来源', result, recorder).cites
    assert sorted(cite.section for cite in cites) == sorted([old.section, '官方当前点数'])


def test_web_history_keeps_distinct_capture_dates_at_the_same_url():
    from agent.loop import AgentResult
    from web_api.formatter import format_answer
    from web_api.trace import TraceRecorder

    recorder = TraceRecorder({})
    earlier = _history('Pedro Kantor', 85)
    earlier['historical_points_source']['date'] = '2024-02-29'
    later = _history('Pedro Kantor', 80)
    recorder.last_result['calc_points'] = {'found': True, 'units': [earlier, later, deepcopy(earlier)]}
    result = AgentResult(answer='历史点数', intent='查')
    cites = format_answer('来源', result, recorder).cites
    assert [(cite.n, cite.section) for cite in cites] == [
        (1, '历史点数 · 抓取日 2024-02-29'), (2, '历史点数 · 抓取日 2026-09-14')]


def test_current_captures_preserve_calendar_days_in_citations_and_faction_prices():
    from agent.loop import AgentResult, _evidence_facts
    from web_api.formatter import format_answer
    from web_api.trace import TraceRecorder

    recorder = TraceRecorder({})
    url = 'https://40k-rules.warhammer-community.com/en/space-marines'
    links, siblings = [], []
    for index, day in enumerate(('2026-11-29', '2026-12-10'), 1):
        links.append({'url': url, 'fetched_at': day + 'T22:10:00-08:00'})
        source = dict(links[-1], name='Munitorum Field Manual (MFM)', status='published_snapshot',
                      date_kind='snapshot_capture', date=day)
        siblings.append({'candidate': f'Shared ({index})', 'points': 100 * index, 'points_sources': [source]})
    evidence = {'found': True, 'official_sources': [*links, links[1]],
                'units': [{'same_name_other_factions': siblings}]}
    recorder.last_result['calc_points'] = evidence
    facts = _evidence_facts('calc_points', evidence)
    assert len(facts) == 2
    assert '抓取日 2026-11-29' in facts[0] and '2026-12-10' not in facts[0]
    assert '抓取日 2026-12-10' in facts[1] and '2026-11-29' not in facts[1]
    result = AgentResult(answer='点数', intent='查')
    assert [cite.section for cite in format_answer('点数', result, recorder).cites] == [
        '官方点数快照 · 抓取日 2026-11-29', '官方点数快照 · 抓取日 2026-12-10']
    links[1]['fetched_at'] = '2026-02-30'
    assert '2026-02-30' not in format_answer('点数', result, recorder).model_dump_json()


def test_price_fallback_keeps_the_latest_unmatched_check_distinct_from_a_history_capture():
    from agent.loop import _evidence_facts

    row = _history('Earlier listing', 90)
    facts = lambda: _evidence_facts('calc_points', {'units': [row]})[0]
    assert '抓取日 2026-09-14' in facts() and '2026-11-29 核对时未匹配' in facts()
    for invalid in (None, '2026-09-13', '2026-09-14', '2026-02-30', '2026-11-29 invalid'):
        row['historical_points_source']['mfm_checked_at'] = invalid
        assert '核对时未匹配' not in facts()
    row['historical_points_source']['mfm_checked_at'] = '2026-11-29'
    row['lifecycle'] = {'status': 'archived'}
    assert '核对时未匹配' not in facts()


def test_history_cites_the_writer_origin_and_verified_december_faction_pages():
    from agent.loop import AgentResult
    from db_compile.mfm import MFM_BASE
    from web_api.formatter import format_answer
    from web_api.trace import TraceRecorder

    recorder = TraceRecorder({})
    result = AgentResult(answer='历史点数', intent='查')
    for url in (MFM_BASE, MFM_BASE + '/', 'https://40k-rules.warhammer-community.com/en/death-guard'):
        unit = _history('Earlier listing', 90)
        unit['historical_points_source']['url'] = url
        recorder.last_result['calc_points'] = {'found': True, 'units': [unit]}
        cite, = format_answer('来源', result, recorder).cites
        assert cite.url == url and cite.section == '历史点数 · 抓取日 2026-09-14'


def test_web_history_rejects_missing_or_unrelated_price_provenance():
    from agent.loop import AgentResult
    from web_api.formatter import format_answer
    from web_api.trace import TraceRecorder

    recorder = TraceRecorder({})
    result = AgentResult(answer='历史点数', intent='查')
    for overrides in ({'status': 'published_snapshot'}, {'name': 'Other source'},
                      {'date_kind': 'publication'}, {'date': None}, {'date': '2026-02-30'},
                      {'date': '20260914'}, {'date': '2026-W38-1'}, {'url': 'javascript:invalid'},
                      {'url': 'https://mfm.warhammer-community.com.example.org/en'},
                      {'url': 'https://mfm.warhammer-community.com@example.org/en'},
                      {'url': 'https://40k-rules.warhammer-community.com.example.org/en/death-guard'},
                      {'url': 'https://40k-rules.warhammer-community.com/en/../unrelated'},
                      {'url': 'http://mfm.warhammer-community.com/'}):
        history = _history('Pedro Kantor', 80)
        history['historical_points_source'].update(overrides)
        recorder.last_result['calc_points'] = {'found': True, 'units': [history]}
        assert not format_answer('来源', result, recorder).cites
