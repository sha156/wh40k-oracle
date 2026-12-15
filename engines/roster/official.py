"""Resolve a roster against one faction's retained official points publication."""
from __future__ import annotations

import json
import re
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime

from db_compile.lifecycle import Lifecycle
from db_compile.mfm import MFM_SLUG_TO_FACTION
from engines.roster.contracts import Formation


_DETACHMENTS = {
    ("AC", "MIGHT OF THE MORITOI"): "亡者之威",
    ("AC", "LIONS OF THE EMPEROR"): "帝皇之狮",
    ("AC", "SOLAR WATCH"): "太阳卫",
}
_UPGRADES = {
    ("AC", "MIGHT OF THE MORITOI", "Memento Moritoi (one per army) (Upgrade)"): "亡者纪念",
    ("AC", "MIGHT OF THE MORITOI", "Augury Uplink (one per army) (Upgrade)"): "占卜链接",
    ("AC", "SOLAR WATCH", "Auric Eagle (Upgrade)"): "耀金猎鹰",
}
_DISPOSITIONS = {"占领与坚守": "TAKE AND HOLD"}
_SQUADS = {
    ("AC", "000002521", "Prosecutors"): "PROSECUTOR SQUAD",
    ("AC", "000002522", "Vigilators"): "VIGILATOR SQUAD",
}


def _publication(conn, faction):
    slugs = [slug for slug, owner in MFM_SLUG_TO_FACTION.items() if owner == faction]
    if len(slugs) != 1:
        return None
    columns = {row[1] for row in conn.execute("PRAGMA table_info(official_mfm_points)")}
    if not {"source_url", "source_sha256", "fetched_at"} <= columns:
        return None
    slug = slugs[0]
    heads = conn.execute(
        "SELECT DISTINCT source_url,source_sha256,fetched_at FROM official_mfm_points WHERE faction_slug=?",
        (slug,)).fetchall()
    if len(heads) != 1:
        return None
    url, digest, captured = heads[0]
    if url not in {f"https://{host}.warhammer-community.com/en/{slug}" for host in ("mfm", "40k-rules")}:
        return None
    if not re.fullmatch(r"[a-f0-9]{64}", digest or ""):
        return None
    try:
        datetime.fromisoformat(captured)
    except (ValueError, TypeError):
        return None
    return slug, url, captured


def squad_rows(conn, faction, uid, name, checked_at):
    """Price reviewed roster spellings without replacing their original card identities."""
    from db_compile import custodes_prices
    from db_compile.mirror11 import field_sources

    target = _SQUADS.get((faction, uid, name))
    if not target or not checked_at:
        return None
    head = _publication(conn, faction)
    if not head or head[2] != checked_at:
        return None
    expected = custodes_prices.STAGED_IDS.get(target)
    matches = conn.execute(
        "SELECT id FROM units WHERE id=? OR (faction_id=? AND lower(name_en)=lower(?))",
        (expected, faction, target)).fetchall()
    if matches or (expected and field_sources(conn, expected)):
        if len(matches) != 1 or matches[0][0] != expected or not Lifecycle(conn).current(faction, "unit", expected):
            return None
        title = next(title for title, heading in custodes_prices.HEADINGS.items() if heading == target)
        cursor = conn.execute("SELECT * FROM official_mfm_points WHERE faction_slug=? ORDER BY ordinal", (head[0],))
        keys = [column[0] for column in cursor.description]
        ledger = [dict(zip(keys, row)) for row in cursor]
        if not custodes_prices.localized_rows(conn, ledger, title):
            return None
    rows = conn.execute(
        "SELECT section,tier,models,cost FROM official_mfm_points WHERE faction_slug=? "
        "AND kind='unit' AND unit_name=? ORDER BY ordinal", (head[0], target)).fetchall()
    if not rows or any(row[0] != "ANATHEMA PSYKANA" for row in rows):
        return None
    if len({(row[1], row[2]) for row in rows}) != len(rows):
        return None
    return [{"tier": tier, "models": models, "cost": cost} for _, tier, models, cost in rows]


@dataclass(frozen=True)
class Catalogue:
    faction: str
    date: str
    detachments: dict
    labels: dict
    options: dict

    def parse(self, text):
        match = re.fullmatch(r"(.+?)\s*\(\s*(\d{1,3})\s*DP\s*\)", text, re.I)
        if not match:
            return None
        names = match[1].strip()
        disposition = None
        suffix = re.search(r"\(([^()]+)\)$", names)
        if suffix:
            label = suffix[1].strip().upper()
            disposition = _DISPOSITIONS.get(label, label)
            names = names[:suffix.start()]
        selected = []
        for label in re.split(r"[,、;]", names):
            hits = self.labels.get(label.strip().casefold(), set())
            if len(hits) != 1:
                return None
            selected.append(next(iter(hits)))
        return Formation(tuple(selected), int(match[2]), disposition)

    def check(self, formation):
        if not formation.names or len(formation.names) > 12 or len(set(formation.names)) != len(formation.names):
            raise ValueError("分队数量异常或重复，请核对分队行。")
        if not set(formation.names) <= self.detachments.keys():
            raise ValueError("所选分队不在该阵营的现行分队表中。")
        selected = [self.detachments[name] for name in formation.names]
        expected = sum(entry[0] for entry in selected)
        if expected != formation.dp:
            raise ValueError(f"所选分队合计 {expected} DP，与军表的 {formation.dp} DP 不符。")
        if formation.disposition is not None and not any(formation.disposition in entry[1] for entry in selected):
            raise ValueError("所选分队不支持该作战态势，请核对分队行。")
        choices = defaultdict(list)
        for owner in formation.names:
            for option in self.options.get(owner, []):
                choices[option["name"]].append(option)
        return {name: items[0] for name, items in choices.items() if len(items) == 1}


def catalogue(conn, faction):
    head = _publication(conn, faction)
    if not head or not conn.execute("PRAGMA table_info(official_mfm_detachments)").fetchone():
        return None
    policy = Lifecycle(conn)
    containers = defaultdict(set)
    for _, did, name in policy.detachment_catalogue(conn, faction_id=faction, include_unavailable=True):
        if name:
            containers[name.upper()].add(did)
    translations = defaultdict(set)
    if conn.execute("PRAGMA table_info(detachment_names_zh)").fetchone():
        for english, chinese in conn.execute("SELECT name_en,name_zh FROM detachment_names_zh"):
            if english and chinese:
                translations[english.upper()].add(chinese)
    detachments, labels, options = {}, defaultdict(set), defaultdict(list)
    for name, dp, raw in conn.execute(
            "SELECT name,dp,disposition_json FROM official_mfm_detachments "
            "WHERE faction_slug=? AND source_url=? AND fetched_at=?", head):
        if any(not policy.current(faction, "detachment", did) for did in containers[name.upper()]):
            continue
        try:
            dispositions = json.loads(raw)
        except (ValueError, TypeError):
            continue
        if type(dp) is not int or dp < 0 or not isinstance(dispositions, list):
            continue
        detachments[name] = (dp, dispositions)
        for label in (name, _DETACHMENTS.get((faction, name)), *translations[name.upper()]):
            if label:
                labels[label.strip().casefold()].add(name)
    for owner, name, cost in conn.execute(
            "SELECT unit_name,models,cost FROM official_mfm_points WHERE faction_slug=? "
            "AND kind='enhancement' AND section='DETACHMENTS' AND tier='ENHANCEMENTS' ORDER BY ordinal",
            (head[0],)):
        if owner in detachments and type(cost) is int and cost >= 0:
            options[owner].append({"id": f"{owner}:{name}", "name": name, "cost": cost,
                                   "nameZh": _UPGRADES.get((faction, owner, name)), "owner": owner})
    return Catalogue(faction, head[2][:10], detachments, labels, options)
