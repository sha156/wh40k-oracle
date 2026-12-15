"""Opt-in December 14 staging layer. Only the reviewed, hash-bound packets are accepted."""
from __future__ import annotations

import csv
import hashlib
import html
import io
import json
import re
import sqlite3
from contextlib import closing
from pathlib import Path

from db_compile import mfm, mfm_sync

AC_PACKET = '458037ea41580e49a09a3f226d1cefbfc065c0c6d9c1cca1bd12623d3092e898'
ORK_PACKET = 'a05bc40e62c730ee29556b422152eac2059ea97ec18281e14447742789f987e0'
ORK_JOINS = 'fc57bd554ba16aac5a54d002c0f031cfaf65ee9f63e8053188135a6989db911b'
MIRROR = '社区镜像，非官方 / community mirror, not official'
PREVIEW = 'GW 官方预览 / official preview'
MFM = 'GW Munitorum Field Manual v1.7'
ERRATA = 'GW v1.6 官方勘误 / official correction'
DDL = '''CREATE TABLE IF NOT EXISTS card_field_sources (
    entity_id TEXT NOT NULL, field TEXT NOT NULL, label TEXT NOT NULL,
    url TEXT NOT NULL, sha256 TEXT NOT NULL, captured_at TEXT NOT NULL, detail TEXT,
    PRIMARY KEY(entity_id,field))'''


def field_sources(conn, uid):
    if not conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='card_field_sources'").fetchone():
        return []
    rows = conn.execute('SELECT field,label,url,sha256,captured_at,detail FROM card_field_sources '
                        'WHERE entity_id=? ORDER BY field', (uid,))
    return [dict(field=field, label=label, url=url, sha256=digest, captured_at=date, detail=detail)
            for field, label, url, digest, date, detail in rows]


def source_note(sources):
    groups = {}
    for source in sources:
        groups.setdefault(source['label'], []).append(source['field'])
    return ' · '.join(f"{label} ({', '.join(fields)})" for label, fields in groups.items())


def wiki_sources(fields):
    return [dict(book=r['label'], section=r['field'], url=r['url'], sha256=r['sha256'],
                 captured_at=r['captured_at']) for r in fields]


def read_pinned(path, digest):
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != digest:
        raise ValueError(f'SHA-256 mismatch: {path.name}')
    return raw


def _plain(text):
    return ' '.join(html.unescape(re.sub('<[^>]*>', ' ', text)).split())


def _enhancement_text(join, page):
    text = join['text']
    if not text.endswith('RANGED WEAPONS'):
        return text
    area = page.split('id="' + join['anchor'] + '"', 1)[1].split(join['title'] + '</span>', 1)[1]
    # The page repeats the title and keywords for narrow and wide layouts.
    profile = _plain(area.split('<ul class="EnhancementsPts">', 1)[0])
    match = re.search(r'RANGE A BS S AP D (.+?) \1 (\d+" \d+ \d\+ \d+ -?\d+ \d+)', profile)
    if not match:
        raise ValueError('Incomplete ranged profile: ' + join['title'])
    return f'{text} · {match[1]} · RANGE A BS S AP D · {match[2]}'


def load_packets(root):
    ac, ork = root / 'f4-custodes', root / 'f6-longtail'
    packet = json.loads(read_pinned(ac / 'MIRROR-PACKET.json', AC_PACKET))
    entries = json.loads(read_pinned(ork / 'MIRROR-PACKET.json', ORK_PACKET))['entries']
    joins = json.loads(read_pinned(ork / 'joins.json', ORK_JOINS))
    sources = packet['sources']

    def capture(name):
        return read_pinned(ac / sources[name]['file'], sources[name]['sha256'])

    def rows(name):
        return list(csv.DictReader(io.StringIO(capture(name).decode('utf-8-sig')), delimiter='|'))

    for name in ('preview', 'en', 'zh', 'en-updates'):
        capture(name)
    for name, key in [('en-orks', 'mfm'), ('zh-orks', 'mfm_zh')]:
        read_pinned(ork / 'raw' / (name + '.body'), entries[0][key]['sha256'])
    for entry in entries[:2]:
        read_pinned(ork / 'raw' / (entry['mirror_key'] + '.body'), entry['mirror']['sha256'])
    page = read_pinned(ork / 'raw/mirror-orks.body', entries[2]['mirror']['sha256']).decode('utf8')
    cards = {r['id']: r for r in rows('Datasheets')}
    master = {r['id']: r['name'] for r in rows('Abilities')}
    tables = {key: rows('Datasheets_' + key) for key in
              ('models', 'wargear', 'abilities', 'keywords', 'unit_composition', 'options')}
    units = []
    for record in packet['units']:
        uid = record['mirror_id']
        read_pinned(ac / record['mirror_source']['file'], record['mirror_source']['sha256'])
        prices = [[r['tier'], r['models'], r['cost']] for r in record['official_price_rows']]
        units.append((uid, record['name'], record['official_zh'], prices, record['mirror_source'],
                      sources['en'], sources['zh'], record['mirror_fields']['leader']))
    for uid, entry in zip(('000004241', '000004239'), entries[:2]):
        units.append((uid, entry['item'], entry['zh'], entry['official_rows'], entry['mirror'],
                      entry['mfm'], entry['mfm_zh'], {}))

    result = []
    for uid, name, zh, prices, source, en_source, zh_source, links in units:
        card = cards[uid]
        if (card['name'], card['link']) != (name, source['url']):
            raise ValueError('Card identity drift: ' + uid)
        group = {k: [r for r in t if r['datasheet_id'] == uid] for k, t in tables.items()}
        for ability in group['abilities']:
            if ability['ability_id']:
                ability['name'] = (master[ability['ability_id']] + ' ' + ability['parameter']).strip()
        result.append(dict(card=card, zh=zh, prices=prices, source=source, en=en_source,
                           zh_source=zh_source, links=links, **group))
    for entry in entries[2:]:
        entry['text'] = _enhancement_text(joins[entry['item']], page)
    return result, entries[2:], packet


def insert_checked(conn, table, row, *, replay):
    key = {'models': ('unit_id',), 'card_field_sources': ('entity_id', 'field')}.get(table, ('id',))
    columns = ','.join(row)
    where = ' AND '.join(k + '=?' for k in key)
    identity = tuple(row[k] for k in key)
    current = conn.execute(f'SELECT {columns} FROM {table} WHERE {where}', identity).fetchall()
    values = tuple(row.values())
    if current != ([values] if replay else []):
        raise ValueError(f'{table} identity or previous value drift: {identity}')
    if not replay:
        marks = ','.join('?' for _ in row)
        conn.execute(f'INSERT INTO {table} ({columns}) VALUES ({marks})', values)


def _unit_rows(unit, packet, put, cite):
    card = unit['card']
    uid = card['id']
    guard = uid == '000004251'
    label = PREVIEW if guard else MIRROR
    source = packet['sources']['preview'] if guard else unit['source']
    cite(uid, 'points', MFM, unit['en'])
    cite(uid, 'name_zh', MFM, unit['zh_source'])
    for field in ('profile', 'weapons', 'abilities', 'keywords', 'loadout', 'role'):
        cite(uid, field, label, source)
    for key, field in [('unit_composition', 'composition'), ('options', 'options')]:
        if unit[key]:
            cite(uid, field, label, source, ' '.join(_plain(r['description']) for r in unit[key]))
    if card['transport']:
        cite(uid, 'transport', label, source, _plain(card['transport']))
    if uid == '000004239':
        cite(uid, 'support', label, source, 'Gretchin')
    for key in ('incoming', 'support'):
        if unit['links'].get(key):
            cite(uid, 'leaders' if key == 'incoming' else key, MFM, unit['en'], ', '.join(unit['links'][key]))
    if uid == '000004257':
        correction = packet['corrections'][1]
        cite(uid, 'leader_correction', ERRATA, dict(packet['sources']['en-updates'], url=correction['en']),
             'Shield-Captain on Dawneagle Jetbike: Gyrfalcon Jetbike Sodality, Vertus Praetors')
    put('datasheets', dict(id=uid, name=card['name'], faction_id=card['faction_id'], source_id=label,
                           role=card['role'], loadout=card['loadout'], transport=card['transport'],
                           virtual=card['virtual'], link=source['url']))
    keywords = {'keywords': [], 'faction_keywords': []}
    for r in unit['keywords']:
        faction = r['is_faction_keyword'] == 'true'
        if faction and unit['links'].get('support'):
            continue  # CSV and rendered Sisters cards disagree.
        keywords['faction_keywords' if faction else 'keywords'].append(r['keyword'])
    put('units', dict(id=uid, name_en=card['name'], name_zh=unit['zh'], faction_id=card['faction_id'],
                      keywords_json=json.dumps(keywords, ensure_ascii=False), version=label))
    model, = unit['models']
    put('models', dict(unit_id=uid, name=model['name'], m=model['M'], t=model['T'], sv=model['Sv'],
                       invuln=model['inv_sv'], w=model['W'], ld=model['Ld'], oc=model['OC'], base=model['base_size']))
    for i, r in enumerate(unit['wargear'], 1):
        keywords = json.dumps([r['description']], ensure_ascii=False) if r['description'] else None
        put('weapons', dict(id=f'{uid}_w{i}', unit_id=uid, name_en=r['name'], range=r['range'],
                            a=r['A'], bs_ws=r['BS_WS'], s=r['S'], ap=r['AP'], d=r['D'], keywords_json=keywords))
    for i, r in enumerate(unit['abilities'], 1):
        put('abilities', dict(id=f'{uid}_a{i}', owner_id=uid, scope=r['type'], name_en=r['name'],
                              text_zh=r['description'], dsl_status='not_modeled', effect_dsl_json=None))


def restore(cfg):
    root = Path((cfg.db.parent / 'mirror11.path').read_text(encoding='utf-8-sig').strip())
    if not root.is_absolute():
        raise ValueError('mirror11.path requires an absolute packet directory')
    return apply(cfg.db, root, cfg.dsl_payloads / 'mirror11.json')


def _project_prices(conn, factions, ids, date, *, replay):
    # Match against the full DB, then compute clean schedules independently of
    # any existing points JSON. An existing tier or source must never leak in.
    selected, unmatched, missing = mfm._canonical_rows(conn, factions)
    actual = {(fid, title): uid for fid, title, uid, *_ in selected}
    if unmatched or missing or actual != ids or len(selected) != len(ids):
        raise ValueError('Unit price identity drift')
    with closing(sqlite3.connect(':memory:')) as projection:
        projection.execute('CREATE TABLE units(id PRIMARY KEY, faction_id, name_en, points_json)')
        projection.executemany('INSERT INTO units VALUES(?,?,?,NULL)',
                               [(uid, fid, name) for fid, _, uid, name, *_ in selected])
        mfm.apply_points(None, factions, fetched_at=date, connection=projection)
        expected = dict(projection.execute('SELECT id,points_json FROM units'))
    if set(expected) != set(ids.values()) or not all(expected.values()):
        raise ValueError('Missing unit price projection')
    for _, _, uid, _, raw, *_ in selected:
        if raw != (expected[uid] if replay else None):
            raise ValueError('Unit price projection drift: ' + uid)
    if not replay:
        conn.executemany('UPDATE units SET points_json=? WHERE id=?',
                         [(price, uid) for uid, price in expected.items()])
        marks = ','.join('?' for _ in expected)
        written = conn.execute(f'SELECT id,points_json FROM units WHERE id IN ({marks})', tuple(expected))
        if dict(written) != expected:
            raise ValueError('Unit price write drift')


def apply(db, root, payload=Path('dsl_payloads/mirror11.json')):
    units, entries, packet = load_packets(root)
    with closing(sqlite3.connect(db.resolve().as_uri() + '?mode=rw', uri=True)) as conn, conn:
        conn.execute('BEGIN IMMEDIATE')
        conn.execute(DDL)
        replay = bool(conn.execute('SELECT 1 FROM card_field_sources LIMIT 1').fetchone())

        def put(table, row):
            insert_checked(conn, table, row, replay=replay)

        def cite(uid, field, label, source, detail=None):
            put('card_field_sources', dict(entity_id=uid, field=field, label=label, url=source['url'],
                                           sha256=source['sha256'], captured_at=source.get('utc') or source['fetched'],
                                           detail=detail))

        factions = {'orks': [], 'adeptus-custodes': []}
        ids = {}
        dates = set()
        for unit in units:
            card = unit['card']
            slug = 'orks' if card['faction_id'] == 'ORK' else 'adeptus-custodes'
            identity = (card['faction_id'], card['id'], card['name'].casefold())
            name = mfm.MFM_CARD_HEADINGS.get(identity, card['name']).upper()
            ids[card['faction_id'], name.lower()] = card['id']
            ledger = conn.execute("SELECT tier,models,cost,fetched_at FROM official_mfm_points "
                                  "WHERE kind='unit' AND faction_slug=? AND unit_name=? ORDER BY ordinal",
                                  (slug, name)).fetchall()
            if [list(r[:3]) for r in ledger] != unit['prices']:
                raise ValueError('Expected December MFM schedule for ' + name)
            dates.update(r[3] for r in ledger)
            factions[slug].extend((name, *r[:3]) for r in ledger)
            hits = conn.execute('SELECT id FROM units WHERE faction_id=? AND name_en=? COLLATE NOCASE',
                                (card['faction_id'], card['name'])).fetchall()
            if hits != ([(card['id'],)] if replay else []):
                raise ValueError('Competing card: ' + name)
            _unit_rows(unit, packet, put, cite)
        targets = mfm_sync._enhancement_targets(conn)
        for entry in entries:
            det, title = entry['item'].split(' / ')
            key = ('ORK', mfm_sync._name_key(det), mfm_sync._name_key(title))
            hits = mfm_sync._enhancement_hits(targets, key)
            cost = entry['official_rows'][0][2]
            if title == 'Dreadherder':
                if hits != [('official-preview-ork-dreadherder', cost)]:
                    raise ValueError('Dreadherder preview drift')
                continue
            uid = 'mirror11-' + entry['anchor'][1:] + '-' + re.sub('[^a-z0-9]+', '-', title.lower()).strip('-')
            if hits != ([(uid, cost)] if replay else []):
                raise ValueError('Competing enhancement: ' + title)
            put('enhancements', dict(id=uid, faction_id='ORK', detachment_name=det, name=title,
                                     name_zh=entry['zh'].split(' / ')[1], cost=cost, description=entry['text'],
                                     dsl_status='not_modeled', effect_dsl_json=None))
            cite(uid, 'description', MIRROR, entry['mirror'])
            cite(uid, 'points', MFM, entry['mfm'])
            cite(uid, 'name_zh', MFM, entry['mfm_zh'])
        correction = packet['corrections'][0]
        cite(correction['id'], 'Auric Champions / Superior Creation', ERRATA,
             dict(packet['sources']['en-updates'], url=correction['en']), correction['official'])
        date, = dates
        if len(ids) != 13:
            raise ValueError('Expected 13 distinct unit price identities')
        _project_prices(conn, factions, ids, date, replay=replay)
        costs = mfm_sync.verified_enhancement_costs(conn)
        for uid, cost in conn.execute("SELECT id,cost FROM enhancements WHERE id LIKE 'mirror11-%'"):
            if costs.get(uid) != cost:
                raise ValueError('Unverified enhancement cost: ' + uid)
        from db_compile.dsl_apply import verify_staged_entries
        verify_staged_entries(conn, json.loads(payload.read_bytes()))
    return {'units': len(units), 'enhancements': len(entries) - 1, 'replay': replay}
