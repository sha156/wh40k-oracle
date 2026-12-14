import json
import sqlite3
from pathlib import Path

import pytest

from web_api import wiki_browse
from wiki_engine import entity_pages
from wiki_engine.build_outputs import build_all_outputs, scan_wiki_pages


def test_registered_retirements_keep_history_out_of_navigation(tmp_path, monkeypatch):
    register = Path(__file__).parents[1] / 'db_compile' / 'fp_rules_patches.json'
    records = json.loads(register.read_text(encoding='utf-8'))['deactivations']
    retired = {r['id']: r['name_en'] for r in records
               if r['table'] == 'stratagems' and r['status'] == 'removed_11e'}
    assert len(retired) == 47
    db = tmp_path / 'scope.db'
    conn = sqlite3.connect(db)
    conn.executescript('''
        CREATE TABLE detachments(id TEXT, faction TEXT, detachment_name TEXT,
            name_en TEXT, name_zh TEXT, rule_text TEXT);
        CREATE TABLE enhancements(id TEXT, faction_id TEXT, detachment_id TEXT,
            detachment_name TEXT, name TEXT, cost INTEGER, description TEXT);
        INSERT INTO enhancements VALUES ('e', 'SM', 'parent', 'Example', 'Unverified', 10, 'Body');
        CREATE TABLE stratagems(id TEXT, faction TEXT, detachment TEXT, name_zh TEXT,
            name_en TEXT, cp_cost TEXT, phase TEXT, text_zh TEXT, fp_status TEXT);
    ''')
    rows = [(key, name, 'removed_11e') for key, name in retired.items()]
    rows.append(('active', 'Current Choice', 'added_11e'))
    conn.executemany("INSERT INTO stratagems VALUES (?, 'SM', 'Example', '', ?, '1', '', 'Body', ?)", rows)
    conn.commit()
    conn.close()
    root = tmp_path / 'wiki'
    monkeypatch.setattr(entity_pages, 'load_payload_names', lambda: {})
    monkeypatch.setattr(entity_pages, 'verified_enhancement_costs', lambda conn: {})
    monkeypatch.setattr(wiki_browse, 'WIKI_ROOT', root)
    entity_pages.generate_all(db, root)
    build_all_outputs(root)
    cards = {p.fm.id: p for p in scan_wiki_pages(root) if p.fm.type == 'stratagem'}
    assert set(cards) == set(retired) | {'active'}
    for key in retired:
        assert cards[key].fm.current_play is False
        assert cards[key].body.startswith('> 历史资料')
    detachment = next(root.glob('factions/*/detachments/example.md'))
    assert 'Unverified（本分队当前选用资格尚未核实）' in detachment.read_text(encoding='utf-8')
    for path in (root / 'index.md', detachment.parents[1] / 'index.md', detachment):
        text = path.read_text(encoding='utf-8')
        assert text.count('/stratagems/') == 1
        assert '/stratagems/current-choice' in text
    archived = next(root.rglob('multisensory-scanning.md')).relative_to(root).as_posix()
    with detachment.open('a', encoding='utf-8') as stream:
        stream.write(f'\n- [[{archived}\\|Old]]\n')
    assert len(wiki_browse._read_doc(detachment).strat_links) == 2
    assert wiki_browse.list_detachments('SM')[0].stratagem_count == 1
    detail = wiki_browse.detachment_detail('SM', 'example')
    assert detail.stratagem_count == 1
    assert [s.id for s in detail.stratagems] == ['active']


def test_legacy_stratagem_without_status():
    row = dict(id='old', name_en='Example', name_zh='', cp_cost='0', phase='',
               detachment='Example', text_zh='Body')
    page, _ = entity_pages.render_stratagem(row, '星际战士', {})
    assert page.fm.current_play is None and page.fm.cp == 0
    assert '历史资料' not in page.body


def test_retired_stratagem_resolves_terms_before_current_link_pass():
    row = dict(id='old', name_en='Example', name_zh='', cp_cost='1', phase='',
               detachment='Example', fp_status='removed_11e',
               text_zh='Except <span class="kwb">AIRCRAFT</span>.')
    page, _ = entity_pages.render_stratagem(row, '星际战士', {})
    assert page.fm.current_play is False
    assert '[[core-rules/aircraft.md|AIRCRAFT]]' in page.body


@pytest.mark.parametrize('prices, removed, caveat', [
    (None, False, False), ({}, False, True), ({'e': 0}, False, False), ({}, True, False),
])
def test_enhancement_eligibility(prices, removed, caveat):
    row = dict(id='e', name='Example', cost=None, detachment_name='Example',
               description='Body', fp_status='removed_11e' if removed else None)
    page, _ = entity_pages.render_enhancement(row, '星际战士', {}, prices=prices)
    assert ('选用资格尚未核实' in page.body) == caveat
    assert ('历史资料' in page.body) == removed
    assert (page.fm.current_play is False) == removed
