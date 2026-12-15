import pytest

from agent import tools


@pytest.mark.skipif(not tools.DB_PATH.exists(), reason="local MFM required")
def test_tau_detachments_are_seven():
    result = tools.TOOLS['list_detachments'](faction='钛帝国')
    assert result['faction_id'] == 'TAU'
    assert len(result['detachments']) == 7
    assert {row['name_en'] for row in result['detachments']} == {
        'Advanced Acquisition Cadre', 'Auxiliary Cadre', 'Experimental Prototype Cadre',
        'Kauyon', 'Kroot Hunting Pack', 'Mont’ka', 'Retaliation Cadre'}
    assert all(row['source'] and 'name_zh' in row and 'rule_name' in row for row in result['detachments'])
    assert all(name in result['wider_inventory_note'] for name in ('Starfire Cadre', 'Kroot Raiding Party'))


@pytest.mark.skipif(not tools.DB_PATH.exists(), reason="local MFM required")
def test_knights_detachments_are_eight():
    result = tools.TOOLS['list_detachments'](faction='帝国骑士')
    assert result['faction_id'] == 'QI'
    assert len(result['detachments']) == 8
    assert {row['name_en'] for row in result['detachments']} == {
        'Dominus Foebreakers', 'Freeblade Company', 'Gate Warden Lance', 'Questor Forgepact',
        'Questoris Companions', 'Spearhead-at-Arms', 'Throne-Bonded Outriders', 'Valourstrike Lance'}


def test_public_catalogue_contract():
    assert tools.PUBLIC_TOOL_ARGUMENTS['list_detachments'] == {'faction'}
    assert not tools.TOOLS['list_detachments'](faction='Invented faction')['found']


@pytest.mark.skipif(not tools.DB_PATH.exists(), reason='local MFM required')
def test_list_has_one_dated_publication_citation():
    from web_api.formatter import run_and_format

    answer = run_and_format('帝国骑士有哪些分队', llm=None, tools={'list_detachments': tools.list_detachments})
    cite, = answer.cites
    assert 'imperial-knights' in cite.url and '2026-' in cite.section
