import json
import sqlite3
from contextlib import closing

import pytest

from db_compile import mirror11
from db_compile.schema import ALL_DDL


def test_exact_caladius_publisher_heading_resolves_without_broad_normalization():
    from db_compile import mfm
    rows = [('000004261', 'Caladius Annihilator Grav-Tank', None)]
    db = {('AC', rows[0][1].lower()): rows}
    assert mfm._resolve_db_hits(db, {}, 'AC', 'caladius annihilator grav‑tank') == rows
    assert not mfm._resolve_db_hits(db, {}, 'AC', 'caladius grav‑tank')
    assert not mfm._resolve_db_hits({('ORK', rows[0][1].lower()): rows}, {}, 'ORK',
                                    'caladius annihilator grav‑tank')
    heading = 'caladius annihilator grav‑tank'
    db['AC', heading] = [('other', heading, None)]
    assert not mfm._resolve_db_hits(db, {}, 'AC', heading)


def test_caladius_exact_agent_identity(tmp_path):
    from db_compile.entity_resolver import EntityResolver
    from web_api.official_points import _canonical_identity_matches

    db = tmp_path / 'cards.sqlite'
    uid = '000004261'
    name = 'Caladius Annihilator Grav-Tank'
    heading = 'Caladius Annihilator Grav‑Tank'
    with closing(sqlite3.connect(db)) as c, c:
        for ddl in ALL_DDL:
            c.execute(ddl)
        for cid, title in [(uid, name), ('000001460', 'Caladius Grav-tank')]:
            c.execute("INSERT INTO datasheets(id,name,faction_id) VALUES(?,?,'AC')", (cid, title))
            c.execute("INSERT INTO units(id,name_en,faction_id) VALUES(?,?,'AC')", (cid, title))
    resolver = EntityResolver(db_path=db)
    for query in (name, heading):
        resolved = resolver.resolve(query)
        assert (resolved.canonical_id, resolved.confidence) == (uid, 'exact')
    price = dict(faction_slug='adeptus-custodes', name_en=heading)
    assert _canonical_identity_matches(db, uid, price)
    assert not _canonical_identity_matches(db, '000001460', price)


@pytest.mark.parametrize('drift', ['rival', 'tier', 'equipment', 'metadata', 'write'])
def test_staged_price_drift_rolls_back(tmp_path, drift):
    from db_compile import mfm

    db = tmp_path / 'prices.sqlite'
    title = 'Caladius Annihilator Grav‑Tank'
    factions = {'adeptus-custodes': [(title, 'YOUR UNIT COSTS', '1 model', 250)],
                'orks': [('Gunwagon', 'YOUR 1ST UNIT COSTS', '1 model', 140),
                         ('Gunwagon', 'YOUR 2ND UNIT COSTS', '1 model', 160)]}
    ids = {('AC', title.lower()): '000004261', ('ORK', 'gunwagon'): '000004241'}
    with closing(sqlite3.connect(db)) as c:
        c.execute('CREATE TABLE units(id PRIMARY KEY, faction_id, name_en, points_json)')
        c.execute("INSERT INTO units VALUES('000004261','AC','Caladius Annihilator Grav-Tank',NULL)")
        c.execute("INSERT INTO units VALUES('000004241','ORK','Gunwagon',NULL)")
        if drift == 'rival':
            c.execute("INSERT INTO units VALUES('rival','AC',?,NULL)", (title,))
        elif drift == 'write':
            c.execute("CREATE TRIGGER corrupt AFTER UPDATE OF points_json ON units "
                      "BEGIN UPDATE units SET points_json='{}' WHERE id=NEW.id; END")
        else:
            mfm.apply_points(db, factions, fetched_at='capture', connection=c)
            points = json.loads(c.execute("SELECT points_json FROM units WHERE id='000004241'").fetchone()[0])
            if drift == 'tier':
                points['mfm']['tiers'][1]['cost'] = 999
            elif drift == 'equipment':
                points['mfm']['tiers'].append(dict(tier='equipment', models='extra', cost=999))
            else:
                points['mfm']['fetched_at'] = 'changed'
            c.execute("UPDATE units SET points_json=? WHERE id='000004241'", (json.dumps(points),))
        c.commit()
        before = db.read_bytes()
        with pytest.raises(ValueError, match='price'), c:
            c.execute('BEGIN IMMEDIATE')
            c.execute('CREATE TABLE rollback_marker(id)')
            mirror11._project_prices(c, factions, ids, 'capture', replay=drift not in ('rival', 'write'))
        assert db.read_bytes() == before


def test_enhancement_sources_and_exact_agent_lookup(tmp_path):
    from agent.tools import get_entity
    from db_compile.entity_resolver import EntityResolver
    from web_api import wiki_browse
    from wiki_engine.entity_pages import render_enhancement

    fields = [dict(field=key, label=label, url='https://example.org/' + key,
                   sha256='a' * 64, captured_at='2026-12-14')
              for key, label in [('description', mirror11.MIRROR), ('points', mirror11.MFM)]]
    index = []
    uid = 'mirror11-Enhancements-7-proper-killy'
    for cid, det, name, zh in [(uid, 'Brute Bosses', 'Proper Killy', '正经杀手'),
                               ('000008868003', 'Da Big Hunt', 'Proper Killy', '真能杀'),
                               ('mirror11-Enhancements-2-boss-boomer', 'Blitz Brigade', 'Boss Boomer', '测试')]:
        row = dict(id=cid, name=name, name_zh=zh, detachment_name=det, cost=15,
                   description='WARBOSS model only. Re-roll hit rolls of 1.')
        page, _ = render_enhancement(row, '兽人', {}, fields=fields if cid.startswith('mirror11-') else ())
        path = tmp_path / (cid + '.md')
        path.write_text(page.to_markdown(), encoding='utf8')
        index.append(f'| enhancement | [{zh}]({path.name}) | rule | - |')
    (tmp_path / 'index.md').write_text('\n'.join(index), encoding='utf8')
    resolver = EntityResolver()
    for query in (uid, 'Brute Bosses / Proper Killy', 'Boss Boomer'):
        result = get_entity(query, tmp_path, resolver)
        assert result['found'] and mirror11.MIRROR in result['source_note']
        expected = 'mirror11-Enhancements-2-boss-boomer' if query == 'Boss Boomer' else uid
        assert result['page'].fm.id == expected
    assert get_entity('Da Big Hunt / Proper Killy', tmp_path, resolver)['page'].fm.id == '000008868003'
    assert not get_entity('Proper Killy', tmp_path, resolver)['found']
    doc = wiki_browse._parse_doc(tmp_path / (uid + '.md'))
    brief = wiki_browse._enhancement(doc, uid).model_dump(by_alias=True)
    assert {s['field']: s['label'] for s in brief['fieldSources']} == {
        'description': mirror11.MIRROR, 'points': mirror11.MFM}
    assert all(s['capturedAt'] and s['sha256'] and s['url'] for s in brief['fieldSources'])


def test_supplement_pins_all_unmodeled_entries():
    from collections import Counter
    from pathlib import Path
    from engines.simulator.dsl import load_payload_file

    entries = load_payload_file(Path('dsl_payloads/mirror11.json'))
    assert Counter(e.table for e in entries) == {'abilities': 54, 'enhancements': 28}
    assert len({e.row_id for e in entries}) == 82
    assert len({e.row_id.split('_')[0] for e in entries if e.table == 'abilities'}) == 13
    assert all(e.status == 'not_modeled' and not e.effects and len(e.provenance['text_sha256']) == 64
               for e in entries)
    preview = next(e for e in entries if e.row_id == 'official-preview-ork-dreadherder')
    assert preview.provenance['source'] == mirror11.PREVIEW


def test_pinned_capture_rejects_drift(tmp_path):
    path = tmp_path / 'MIRROR-PACKET.json'
    path.write_bytes(b'{}')
    with pytest.raises(ValueError, match='SHA-256'):
        mirror11.read_pinned(path, mirror11.AC_PACKET)


def test_insert_and_replay_require_exact_values_and_rollback(tmp_path):
    path = tmp_path / 'copy.sqlite'
    with closing(sqlite3.connect(path)) as conn, conn:
        for ddl in ALL_DDL:
            conn.execute(ddl)
        row = dict(id='123', faction_id='AC', name_en='Example')
        mirror11.insert_checked(conn, 'units', row, replay=False)
        mirror11.insert_checked(conn, 'units', row, replay=True)
        conn.commit()
        with pytest.raises(ValueError, match='units'), conn:
            mirror11.insert_checked(conn, 'units', dict(row, id='456'), replay=False)
            mirror11.insert_checked(conn, 'units', dict(row, name_en='Changed'), replay=True)
        assert conn.execute('SELECT id FROM units').fetchall() == [('123',)]
        with pytest.raises(ValueError, match='units'):
            mirror11.insert_checked(conn, 'units', row, replay=False)


def test_mirror_sources_survive_card_wiki_and_chat(tmp_path):
    from agent.loop import _evidence_qualifiers
    from db_compile.datasheet import lookup_datasheet
    from db_compile.tool_provenance import body_sources
    from web_api.entity_card import build_entity_card
    from web_api.formatter import format_answer
    from web_api.trace import TraceRecorder
    from agent.loop import AgentResult
    from wiki_engine.from_db import render_unit
    from dataclasses import asdict

    path = tmp_path / 'copy.sqlite'
    with closing(sqlite3.connect(path)) as conn, conn:
        for ddl in ALL_DDL:
            conn.execute(ddl)
        conn.execute("INSERT INTO factions VALUES ('ORK','Orks',NULL)")
        conn.execute("INSERT INTO datasheets(id,name,faction_id) VALUES ('1','Example','ORK')")
        conn.execute("INSERT INTO units(id,name_en,faction_id) VALUES ('1','Example','ORK')")
        conn.execute("INSERT INTO models(unit_id,name,t) VALUES ('1','Example','5')")
        conn.execute('CREATE TABLE unit_zh_detail(canonical_id,stats_json,abilities_json,weapons_json)')
        conn.execute(mirror11.DDL)
        conn.execute('INSERT INTO card_field_sources VALUES (?,?,?,?,?,?,?)',
                     ('1', 'profile', mirror11.MIRROR, 'https://wahapedia.ru/example',
                      'a' * 64, '2026-12-15', None))
        conn.commit()
        sources = body_sources(conn, '1')
        conn.row_factory = sqlite3.Row
        page, _ = render_unit(conn, '1', '兽人')
        assert mirror11.MIRROR in page.body
        assert page.fm.version['source'] != 'official-db'
    ds = asdict(lookup_datasheet(path, '1'))
    result = dict(found=True, datasheet=ds, body_sources=sources)
    assert any(mirror11.MIRROR in note for note in _evidence_qualifiers(result))
    card = build_entity_card(result).model_dump(by_alias=True)
    assert card['fieldSources'][0]['label'] == mirror11.MIRROR
    recorder = TraceRecorder({})
    recorder.last_result['get_datasheet'] = result
    answer = format_answer('Example', AgentResult(answer='T5', intent='lookup'), recorder)
    assert any(mirror11.MIRROR in c.book and c.url == 'https://wahapedia.ru/example' for c in answer.cites)
