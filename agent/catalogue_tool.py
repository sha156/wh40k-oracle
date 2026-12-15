"""Matched-play detachment membership comes from a single MFM publication."""
from collections import defaultdict
from contextlib import closing
import json
from pathlib import Path
import re

from db_compile.faction_units import matching_factions
from db_compile.lifecycle import Lifecycle, read_only
from engines.roster import official


def _rule_names(conn, faction, containers, policy):
    names = defaultdict(list)
    for uid, title, zh, parent, parent_id in conn.execute(
            'SELECT id,name_en,name_zh,detachment_name,detachment_id FROM detachments '
            'WHERE faction=? ORDER BY id', (faction,)):
        if not title or title.upper() in {'KEYWORDS', 'RESTRICTIONS'}:
            continue
        if not parent and not parent_id and uid.startswith('fp11e-'):
            row = conn.execute('SELECT effect_dsl_json FROM abilities WHERE id=? AND name_en=?',
                               ('det' + uid, title)).fetchone()
            if not row or not row[0]:
                continue
            try:
                link = json.loads(row[0])
            except ValueError:
                continue
            expected = {'from_table': 'detachments', 'from_id': uid, 'from_column': 'rule_text'}
            if (not isinstance(link, dict) or link.get('materialize') != expected
                    or link.get('faction') != faction or link.get('id') != 'det' + uid
                    or link.get('name_en') != title):
                continue
            parent = link.get('detachment')
        if not isinstance(parent, str):
            continue
        ids = containers.get(parent.upper(), set())
        if len(ids) > 1 or (parent_id and ids and parent_id not in ids):
            continue
        if policy.current(faction, 'detachment_rule', uid, parent_id=parent_id or next(iter(ids), None),
                          parent_name=parent):
            names[parent.upper()].append(zh or title)
    return names


def list_detachments(faction: str, *, db_path=None) -> dict:
    from agent.tools import DB_PATH

    path = Path(db_path or DB_PATH)
    if not path.is_file():
        return {'found': False, 'error': True, 'note': '结构库不可用，暂时无法核实分遣队。'}
    if not isinstance(faction, str) or not faction.strip():
        return {'found': False, 'param_error': True, 'note': '请提供阵营名称。'}
    with closing(read_only(path)) as conn:
        hits = matching_factions(conn.execute('SELECT id,name FROM factions'), faction)
        if len(hits) != 1:
            return {'found': False, 'note': '请确认阵营全名或 ID。'}
        fid, english = hits[0]
        publication = official.catalogue(conn, fid)
        if not publication or not publication.detachments:
            return {'found': False, 'faction_id': fid, 'note': '未核实该阵营的匹配对战分遣队表。'}
        _, url, _ = official._publication(conn, fid)
        policy = Lifecycle(conn)
        containers = defaultdict(set)
        wider = set()
        for _, uid, name in policy.detachment_catalogue(conn, faction_id=fid, include_unavailable=True):
            if name:
                containers[name.upper()].add(uid)
                if name.upper() not in publication.detachments and policy.current(fid, 'detachment', uid):
                    wider.add(name)
        rules = _rule_names(conn, fid, containers, policy)
    labels = {next(iter(keys)): label for label, keys in publication.labels.items()
              if len(keys) == 1 and re.search(r'[\u3400-\u9fff]', label)}
    rows = []
    for name, (dp, _) in sorted(publication.detachments.items()):
        display = name.title().replace('’K', '’k').replace('-At-', '-at-')
        rows.append({'name_en': display, 'name_zh': labels.get(name), 'dp': dp,
                     'rule_name': '、'.join(rules[name]) or None, 'source': url})
    note = ('本地目录另收录' + '、'.join(sorted(wider)) + '，未计入本期匹配对战表。' if wider else '')
    return {'found': True, 'faction_id': fid, 'faction': english, 'date': publication.date,
            'detachments': rows, 'wider_inventory_note': note}
