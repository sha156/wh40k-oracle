"""Reviewed community profiles for Black Library imports only.

Black Library game 2, card 873, 2026-12-13 UTC, profile SHA-256
6eb979e9f14625431638940ff53257a37b019c72dde599d1c099c39c77199618.
The English Custodes catalogues Guil-Lima/wh40k-11e (blob 348bce1054db17c26aaf129ab641a3454b761494)
and LeonisAstra/wh40k-11e (blob c7e8106937b17f88693930d3995d564c6b864d25) agree on all
seven rows, including AP -2 where the Chinese projector entry omits the sign.
"""
from __future__ import annotations

from dataclasses import dataclass

from db_compile.lifecycle import Lifecycle
from engines.simulator.profile import weapon_from_row


@dataclass(frozen=True)
class LibraryCard:
    key: str
    source: str
    rows: tuple[tuple[str, ...], ...]
    shared_labels: tuple[str, ...]

    def profiles(self):
        return [weapon_from_row(row) for row in self.rows]


_TELEMON = LibraryCard('blacklibrary-873-20261213', '黑图书馆社区档案 · 2026-12-13', (
    ('阿德拉希克荒灭枪', 'Adrathic Desolator', '24', '4', '2+', '10', '-2', '4', '[]'),
    ('阿拉克努斯风暴炮', 'Arachnus Storm Cannon', '24', '12', '2+', '6', '-1', '1',
     '["devastating wounds", "sustained hits 1"]'),
    ('伊利阿斯图斯加速长炮', 'Iliastus Accelerator Culverin', '48', '3', '2+', '10', '-1', '3', '["rapid fire 3"]'),
    ('针刺爆矢发射器', 'Spiculus Bolt Launcher', '36', '6', '2+', '5', '-1', '1', '["blast 2"]'),
    ('双联中子素级联投射器', 'Twin Neutronium Cascade Projectors', '12', '3', '-', '7', '-2', '1',
     '["twin-linked", "blast 1", "torrent"]'),
    ('凯斯图斯拳', 'Caestus Fist', 'Melee', '5', '2+', '14', '-3', '4', '[]'),
    ('双凯斯图斯拳', 'Dual Caestus Fists', 'Melee', '7', '2+', '14', '-3', '4', '["twin-linked"]'),
), ('阿拉克努斯风暴炮', 'Arachnus Storm Cannon', 'Iliastus Accelerator Culverin', 'Spiculus Bolt Launcher'))


def library_card(conn, unit_id: str, key: str | None = None) -> LibraryCard | None:
    if unit_id != '000001479' or key not in (None, _TELEMON.key):
        return None
    if not conn.execute('PRAGMA table_info(blacklibrary_detail_identity)').fetchone():
        return None
    identity = conn.execute('''
        SELECT 1 FROM units AS unit JOIN blacklibrary_detail_identity AS detail
          ON detail.canonical_id = unit.id AND detail.faction_id = unit.faction_id
         AND detail.canonical_name_en = unit.name_en AND detail.source_name_en = unit.name_en
        WHERE unit.id = ? AND unit.faction_id = 'AC' AND unit.name_en = 'Telemon Heavy Dreadnought'
          AND detail.source_id = '873' AND detail.source_faction_zh = '帝皇禁军'
    ''', (unit_id,)).fetchone()
    if not identity or not Lifecycle(conn).current('AC', 'unit', unit_id):
        return None
    return _TELEMON
