import json
import sqlite3
from contextlib import closing

import pytest

from agent import tools
from db_compile.schema import ALL_DDL
from wiki_engine.models import WikiPage, WikiPageFrontmatter


@pytest.fixture
def stale_wiki(tmp_path, monkeypatch):
    db = tmp_path / 'test.sqlite'
    patches = tools.REPO_ROOT / 'db_compile/fp_rules_patches.json'
    rows = json.loads(patches.read_text(encoding='utf-8'))['deactivations']
    index = []
    with closing(sqlite3.connect(db)) as conn, conn:
        for ddl in ALL_DDL:
            conn.execute(ddl)
        for row in rows:
            kind = row['table'][:-1]
            uid = row['id']
            name = row.get('name_en') or row.get('name')
            if kind == 'stratagem':
                conn.execute("INSERT INTO stratagems(id,name_en,fp_status) VALUES (?,?,?)",
                             (uid, name, row['status']))
            else:
                conn.execute("INSERT INTO enhancements(id,name,fp_status) VALUES (?,?,?)",
                             (uid, name, row['status']))
            fm = WikiPageFrontmatter(id=uid, name_en=name, name_zh=name, type=kind)
            (tmp_path / f'{uid}.md').write_text(WikiPage(fm, 'old text').to_markdown(), encoding='utf-8')
            index.append(f'| {kind} | [{name}]({uid}.md) | old rule | - |')
    (tmp_path / 'index.md').write_text('\n'.join(index), encoding='utf-8')
    monkeypatch.setattr(tools, 'DB_PATH', db)
    monkeypatch.setattr(tools, '_default_resolver', None)
    return tmp_path


def test_removed_rules_absent_from_ordinary_search(stale_wiki):
    entries = tools.load_index(stale_wiki)
    assert len(entries) == 74
    assert {'000009770005.md', '000009770007.md', '000009770003.md'} <= {e.path for e in entries}
    assert not tools.search_wiki('old rule', stale_wiki)['results']
    policy = tools.Lifecycle.from_path(tools.DB_PATH)
    assert not any(tools._current_wiki_entry(e, stale_wiki, policy) for e in entries)


def test_removed_rule_named_query_returns_history_label(stale_wiki):
    for lookup in (tools.get_entity, tools.search_wiki):
        for query in ('CLOUDSTRIKE', '000009770005'):
            result = lookup(query, wiki_root=stale_wiki)
            assert result['found'] and result['current_play'] is False
            assert '11版已移除' in result['note'] and '2026-07-22' in result['note']
            assert result['historical_record']['id'] == '000009770005'
            assert result['page'].fm.current_play is False
            assert '11版已移除' in result['page'].body
            assert not result.get('results')
    (stale_wiki / 'index.md').write_text('', encoding='utf-8')
    assert '11版已移除' in tools.search_wiki('cloudstrike', stale_wiki)['note']


def test_current_namesake_is_still_searchable(stale_wiki):
    with closing(sqlite3.connect(tools.DB_PATH)) as conn, conn:
        conn.execute("INSERT INTO stratagems(id,name_en) VALUES ('live','CLOUDSTRIKE')")
    fm = WikiPageFrontmatter(id='live', name_en='CLOUDSTRIKE', type='stratagem')
    (stale_wiki / 'live.md').write_text(WikiPage(fm, 'live').to_markdown(), encoding='utf-8')
    with (stale_wiki / 'index.md').open('a', encoding='utf-8') as index:
        index.write('\n| stratagem | [CLOUDSTRIKE](live.md) | live | - |')
    assert tools.search_wiki('CLOUDSTRIKE', stale_wiki)['page'].fm.id == 'live'
    assert tools.get_entity('000009770005', stale_wiki)['current_play'] is False


def test_stale_detachment_drops_removed_children(stale_wiki):
    fm = WikiPageFrontmatter(id='parent', name_en='Warhost', type='detachment')
    page = WikiPage(fm, '## 战略\n- [[000009770005.md\\|CLOUDSTRIKE]]\n- [[live.md|Live]]\n')
    (stale_wiki / 'parent.md').write_text(page.to_markdown(), encoding='utf-8')
    with (stale_wiki / 'index.md').open('a', encoding='utf-8') as index:
        index.write('\n| detachment | [Warhost](parent.md) | rules | - |')
    for lookup in (tools.get_entity, tools.search_wiki):
        body = lookup('Warhost', wiki_root=stale_wiki)['page'].body
        assert 'CLOUDSTRIKE' not in body and 'Live' in body
