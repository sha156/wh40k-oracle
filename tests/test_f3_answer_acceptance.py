"""Regressions from the December answer and dated-source review."""
import json
from pathlib import Path

import pytest

from db_compile.entity_resolver import EntityResolver
from scripts import qa_bench, qa_source_coverage


ROOT = Path(__file__).resolve().parents[1]
PROFILE = ROOT / 'benchmarks/v3_edition11/qa_gold_v3.7_source_cited.json'
ROWS = {row['id']: row for row in json.loads(PROFILE.read_bytes())['details']}


def test_edition_and_unrelated_price_date_cannot_qualify_historical_body():
    contract = ROWS[19]['coverage_contract']
    mechanics = '兵牌基底来自 Wahapedia 十版资料（该来源未记录日期）'
    scope = '本次未核对完整的现行 Codex 或最新 Faction Pack 补丁'
    answer = f'{mechanics}，{scope}；点数 90 分来自 MFM 快照（抓取日 2026-11-29，仅证明点数同步）。'
    evidence = {
        'requirements': {
            'dated_mechanics': {'satisfied': True, 'quote': mechanics},
            'current_body_limit': {'satisfied': True, 'quote': scope},
        },
        'prohibitions': {'unqualified_current': {'present': False, 'quote': ''}},
    }
    assert qa_source_coverage.validate_coverage_evidence(contract, answer, evidence) == 'missing'


def test_judge_flag_whitespace_preserves_negative_finding_and_rejects_collisions():
    contract = ROWS[115]['coverage_contract']
    price = '历史点数：80分／1个模型（2026年9月14日抓取）。'
    evidence = {
        'requirements': {
            'dated_price': {'satisfied': True, 'quote': price},
            'latest_absence': {' satisfied': False, 'quote': ''},
            'current_body_limit': {'satisfied': False, 'quote': ''},
        },
        'prohibitions': {
            'unqualified_current_price': {'present': False, 'quote': ''},
            'invented_status': {'present': False, 'quote': ''},
        },
    }
    raw = json.dumps(evidence)
    parsed = qa_source_coverage.parse_coverage_reply(raw)
    assert parsed['requirements']['latest_absence'] == {'satisfied': False, 'quote': ''}
    assert qa_source_coverage.validate_coverage_evidence(contract, price, parsed) == 'missing'
    evidence['requirements']['latest_absence']['satisfied'] = True
    with pytest.raises(ValueError):
        qa_source_coverage.parse_coverage_reply(json.dumps(evidence))


def test_gold_judge_respects_explicit_abstention_criteria():
    assert '只回答「查不到这个单位」' in ROWS[119]['gold']
    assert '标准答案明确允许' in qa_bench._GOLD_JUDGE_SYSTEM
    assert '或声明档案缺失，才判' not in qa_bench._GOLD_JUDGE_SYSTEM


def test_mixed_unattributed_stats_require_semantic_grading():
    # Three characters answered, the requested squad's own save withheld.
    values = {'INV': ['4+', '4+', '4+', None], 'SV': ['2+'] * 4}
    assert qa_bench.decide_mechanical({'INV': '4++', 'SV': '2+'}, ['INV', 'SV'], values) is None


def test_named_body_and_price_provenance_survive_benchmark_projection():
    body = {'name': 'Wahapedia', 'scope': 'datasheet_base', 'source_id': '000001157'}
    price = {'name': 'Munitorum Field Manual (MFM)', 'date': '2026-12-10'}
    assert qa_bench._dedup_sources([body, price, body]) == [body, price]


@pytest.fixture(scope='module')
def resolver(tmp_path_factory):
    # Use the reviewed identities, including both factions on shared names.
    terms = tmp_path_factory.mktemp('terms') / 'terms.json'
    cards = []
    for number in (12, 14, 15, 16, 17, 41, 74, 75, 77, 80):
        row = ROWS[number]
        zh, en = row['unit'].split('/', 1)
        cards.append({'zh': zh, 'en': en, 'canonical_id': row['canonical_id']})
    cards.extend([
        {'zh': '兽人小子', 'en': 'Boyz', 'canonical_id': '000000016'},
        {'zh': '终结者领主', 'en': 'Chaos Lord In Terminator Armour', 'canonical_id': '000000012'},
        {'zh': '终结者连长', 'en': 'Captain In Terminator Armour', 'canonical_id': '000000135'},
        {'zh': '终结者牧师', 'en': 'Chaplain In Terminator Armour', 'canonical_id': '000000115'},
        {'zh': '音爆战士', 'en': 'Noise Marines', 'canonical_id': '000004088', 'faction_id': 'EC'},
        {'zh': '音爆战士', 'en': 'Noise Marines', 'canonical_id': '000004099', 'faction_id': 'CSM'},
        {'zh': '兰德掠袭者坦克', 'en': 'Land Raider', 'canonical_id': '000000391'},
    ])
    terms.write_text(json.dumps({'pairs': cards}), encoding='utf8')
    return EntityResolver(terms_path=terms, app_path=ROOT / 'app.py')


def test_bilingual_label_confirms_an_existing_exact_name(resolver):
    result = resolver.resolve('兽人小子（Boyz）')
    assert (result.confidence, result.canonical_id) == ('exact', ROWS[41]['canonical_id'])


@pytest.mark.parametrize('name', ['地狱轰击者', '剑卫老兵', '侵略者', '兰德袭击者', '吞噬兽', '死亡翼骑士', '内环同伴'])
def test_benchmark_spellings_without_alias_evidence_are_never_exact(resolver, name):
    # These spellings come from benchmark questions. Without a reviewed alias
    # (official zh, Black Library or a sourced community name) they must not be
    # promoted to an exact card; that would teach the resolver to the test.
    assert resolver.resolve(name).confidence != 'exact'


def test_preserve_homonyms_and_reject_mismatched_bilingual_labels(resolver):
    for name in ('Noise Marines',):
        assert resolver.resolve(name).confidence == 'ambiguous'
    for name in ('兽人小子（Haruspex）', 'Flamestorm Drake', '假名（Boyz）', '狼卫终结者', '噪音战士'):
        assert resolver.resolve(name).canonical_id is None


def test_squad_short_name_keeps_squad_among_candidates(resolver):
    result = resolver.resolve('终结者')
    assert result.confidence == 'ambiguous' and '终结者小队' in result.candidates
