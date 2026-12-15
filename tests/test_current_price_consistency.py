"""Current answers must survive an old projection and an even older wiki."""
import json
import sqlite3
from contextlib import closing

import pytest

from agent import tools
from db_compile.mfm_source import write_ledger
from db_compile.schema import ALL_DDL
from web_api.codex import unit_card
from wiki_engine.models import WikiPage, WikiPageFrontmatter


def check_schedule(tmp_path, monkeypatch, uid, name, prices):
    db = tmp_path / 'test.sqlite'
    tiers = [dict(tier=tier, models='1 model', cost=cost) for tier, cost in prices]
    with closing(sqlite3.connect(db)) as conn, conn:
        for ddl in ALL_DDL:
            conn.execute(ddl)
        conn.execute("INSERT INTO factions VALUES ('AC','Adeptus Custodes',NULL)")
        conn.execute("INSERT INTO datasheets(id,name,faction_id) VALUES (?,?,'AC')", (uid, name))
        stale = {'items': [{'desc': '1 model', 'cost': 265}], 'mfm': {'current': True}}
        conn.execute("INSERT INTO units(id,name_en,faction_id,points_json) VALUES (?,?,'AC',?)",
                     (uid, name, json.dumps(stale)))
        write_ledger(conn, {'fetched_at': '2026-12-13T12:05:00+00:00', 'pages': {
            'adeptus-custodes': {
                'url': 'https://40k-rules.warhammer-community.com/en/adeptus-custodes',
                'sha256': 'a' * 64,
                'rows': [dict(row, unit=name.upper(), kind='unit', section='UNITS') for row in tiers],
            }}})
    page = WikiPage(WikiPageFrontmatter(id=uid, name_en=name, name_zh=name, type='unit',
                                        faction='帝皇卫队', points={'1 model': 99}),
                    '## 单位构成\n- **1个模型** — 99 分\n\n## 关键词\n保留正文\n')
    (tmp_path / 'unit.md').write_text(page.to_markdown(), encoding='utf-8')
    (tmp_path / 'index.md').write_text(f'| unit | [{name}](unit.md) | 99 分 | - |', encoding='utf-8')
    monkeypatch.setattr(tools, 'DB_PATH', db)
    monkeypatch.setattr(tools, '_default_resolver', None)
    base = prices[0][1]
    for lookup in (tools.get_entity, tools.search_wiki):
        result = lookup(name, wiki_root=tmp_path)
        page = result['page']
        assert page.fm.points == {'1 model': base}
        assert '99 分' not in page.body and '保留正文' in page.body
        assert result['points_sources'][0]['tiers'] == tiers
        for tier, cost in prices:
            assert f'{cost} 分' in page.body
            if len(prices) > 1:
                assert tier in page.body
    summary = tools.search_wiki('99 分', wiki_root=tmp_path)['results'][0].summary
    assert '99 分' not in summary and all(f'{cost} 分' in summary for _, cost in prices)
    sheet = tools.get_datasheet(name, db_path=db)
    assert sheet['datasheet']['points_min'] == base
    assert sheet['points_sources'][0]['tiers'] == tiers
    assert tools.calc_points([uid], db_path=db)['units'][0]['points_sources'][0]['tiers'] == tiers
    for lang in ('en', 'zh'):
        card = unit_card(db, uid, lang=lang)
        assert card.pts == str(base)
        lines = [''.join(span.s for span in row) for row in card.composition]
        assert len(lines) == len(prices)
        for line, (tier, cost) in zip(lines, prices):
            assert str(cost) in line
            if len(prices) > 1:
                assert tier in line
    from db_compile.datasheet import current_price
    assert current_price(uid, db_path=db)['mfm']['tiers'] == tiers


def test_trajann_price_identical_on_every_path(tmp_path, monkeypatch):
    check_schedule(tmp_path, monkeypatch, '000001446', 'Trajann Valoris', [('YOUR UNIT COSTS', 280)])


def test_scoped_unit_refreshes_price_without_relabelling_abilities(tmp_path, monkeypatch):
    from agent.llm_client import _render_loop_message
    from db_compile.mirror11 import MIRROR

    uid = '000001446'
    name = 'Trajann Valoris'
    check_schedule(tmp_path, monkeypatch, uid, name, [('YOUR UNIT COSTS', 280)])
    path = tmp_path / 'unit.md'
    page = WikiPage.from_markdown(path.read_text(encoding='utf-8'))
    page.fm.version = {'source': 'scoped-db'}
    page.fm.sources = [{'book': MIRROR, 'section': 'abilities', 'url': 'https://example.org/card'}]
    path.write_text(page.to_markdown(), encoding='utf-8')
    for lookup in (tools.get_entity, tools.search_wiki):
        result = lookup(name, wiki_root=tmp_path)
        assert result['page'].fm.points == {'1 model': 280}
        assert '280 分' in result['page'].body and '99 分' not in result['page'].body
        assert result['points_sources'][0]['tiers'][0]['cost'] == 280
        assert result['source_note'] == f'{MIRROR} (abilities)'
        assert result['body_sources'][0]['label'] == MIRROR
        assert 'official_abilities' not in result
        message = _render_loop_message(dict(role='tool', name=lookup.__name__, content=result))
        packed = json.loads(message['content'].split('\n', 1)[1])
        assert packed['page'] == result['page'].body
        assert packed['identity']['id'] == uid
        assert packed['body_sources'] == [dict(label=MIRROR, url='https://example.org/card', fields=['abilities'])]
        assert packed['points_sources'] == result['points_sources']
    with closing(sqlite3.connect(tools.DB_PATH)) as conn, conn:
        conn.execute("UPDATE official_mfm_points SET unit_name='UNRELATED UNIT'")
    result = tools.get_entity(name, wiki_root=tmp_path)
    assert result['page'].fm.points is None and '99 分' not in result['page'].body
    assert 'points_sources' not in result and MIRROR in result['source_note']


def test_tiered_price_same_on_every_path(tmp_path, monkeypatch):
    from engines.roster import Roster, RosterUnit
    from engines.roster.points import recompute

    check_schedule(tmp_path, monkeypatch, '000001562', 'Pallas Grav-attack', [
        ('YOUR 1ST TO 2ND UNITS COST', 125), ('YOUR 3RD + UNIT COSTS', 135)])
    roster = Roster('AC', None, 'strike_force', (RosterUnit('000001562', 'Pallas Grav-attack', 1),) * 3)
    assert [unit.points for unit in recompute(tools.DB_PATH, roster).units] == [125, 125, 135]


def test_stale_current_projection_cannot_restore_an_unmatched_price(tmp_path, monkeypatch):
    uid = '000001446'
    check_schedule(tmp_path, monkeypatch, uid, 'Trajann Valoris', [('YOUR UNIT COSTS', 280)])
    with closing(sqlite3.connect(tools.DB_PATH)) as conn, conn:
        conn.execute("UPDATE official_mfm_points SET unit_name='UNRELATED UNIT'")
    for lookup in (tools.search_wiki, tools.get_entity):
        page = lookup('Trajann Valoris', wiki_root=tmp_path)['page']
        assert page.fm.points is None and '99 分' not in page.body
    assert tools.get_datasheet(uid, db_path=tools.DB_PATH)['datasheet']['points_min'] is None
    assert unit_card(tools.DB_PATH, uid).pts == '—'


@pytest.mark.parametrize('mutation', [
    "UPDATE official_mfm_points SET unit_name='UNRELATED UNIT'",
    "DELETE FROM official_mfm_points",
    "DROP TABLE official_mfm_points",
])
def test_installed_ledger_never_falls_back_to_legacy_prices(tmp_path, monkeypatch, mutation):
    from db_compile.current_prices import CurrentPrices

    uid = '000001446'
    check_schedule(tmp_path, monkeypatch, uid, 'Trajann Valoris', [('YOUR UNIT COSTS', 280)])
    with closing(sqlite3.connect(tools.DB_PATH)) as conn, conn:
        conn.execute("CREATE TABLE official_mfm_detachments (faction_slug TEXT, name TEXT, dp INTEGER)")
        conn.execute(mutation)
        conn.execute("UPDATE units SET points_json=?", ('{"items":[{"desc":"1 model","cost":265}]}',))
        prices = CurrentPrices(conn)
        assert prices.has_ledger and prices.current_price(uid) is None
        assert prices.points_json(uid, '{"points":265}') is None
    assert tools.calc_points([uid], db_path=tools.DB_PATH)['units'][0]['points'] is None
    assert unit_card(tools.DB_PATH, uid).pts == '—'


@pytest.mark.parametrize('mutation', [
    'DELETE FROM official_mfm_points',
    "UPDATE official_mfm_points SET fetched_at='2026-02-30'",
    "UPDATE official_mfm_points SET source_sha256='missing'",
    "UPDATE official_mfm_points SET source_url='https://40k-rules.warhammer-community.com/en/orks'",
    "UPDATE official_mfm_points SET cost='unknown'",
    "INSERT INTO official_mfm_points SELECT faction_slug,1,kind,section,unit_name,tier,models,999,"
    "source_url,source_sha256,fetched_at FROM official_mfm_points",
    "INSERT INTO official_mfm_points SELECT faction_slug,1,'enhancement',section,unit_name,tier,models,cost,"
    "source_url,source_sha256,'2026-12-01' FROM official_mfm_points",
])
def test_invalid_ledger_does_not_revive_old_prices(tmp_path, monkeypatch, mutation):
    from db_compile.current_prices import CurrentPrices

    uid = '000001446'
    check_schedule(tmp_path, monkeypatch, uid, 'Trajann Valoris', [('YOUR UNIT COSTS', 280)])
    with closing(sqlite3.connect(tools.DB_PATH)) as conn, conn:
        conn.execute(mutation)
        prices = CurrentPrices(conn)
        assert prices.current_price(uid) is None
        assert prices.points_json(uid, '{"points": 265, "mfm": {"current": true}}') is None
        historical = '{"points": 265, "mfm": {"current": false}}'
        assert prices.points_json(uid, historical) == historical
    assert tools.get_datasheet(uid, db_path=tools.DB_PATH)['datasheet']['points_min'] is None
    assert unit_card(tools.DB_PATH, uid).pts == '—'
