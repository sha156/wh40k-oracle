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
