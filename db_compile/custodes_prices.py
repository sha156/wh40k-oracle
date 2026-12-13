"""Reviewed Chinese MFM headings for price-only lookups on the v1.7 ledger."""
import hashlib
import json

from db_compile.source_archive import _deleted_name, _normalise


FACTION = "adeptus-custodes"
EN_URL = "https://40k-rules.warhammer-community.com/en/adeptus-custodes"
ZH_URL = "https://40k-rules.warhammer-community.com/zh/adeptus-custodes"
EN_CAPTURE = "41eeee8b9badbfb134f1f7e79b0d07a0f3f75e7866e382b2c6dcbb6e4ce91213"
ZH_CAPTURE = "d95006608a4bcfe8ddfb4c6b0519f29c2086d2ffb502da553c94cac59fc46772"
LEDGER_CAPTURE = "e03d32a5e623113d3d6964738f5db9461c127783f3bf45b1543ed9e56188fd37"
SCHEDULE_SHA256 = "6ba7ec48fe7b7df38db8500cf6cb0e1f6dad18f2ff411c87b7c47c08a547df81"

HEADINGS = {
    "装备耀日动力拳套的天鹰终结者": "AQUILON TERMINATORS WITH SOLARITE POWER GAUNTLETS",
    "装备耀日动力爪的天鹰终结者": "AQUILON TERMINATORS WITH SOLARITE POWER TALONS",
    "歼灭者型神鸟反重力坦克": "CALADIUS ANNIHILATOR GRAV‑TANK",
    "禁军卫士兄弟会": "CUSTODIAN GUARD SODALITY",
    "鹘鹰喷气摩托兄弟会": "GYRFALCON JETBIKE SODALITY",
    "哨戒禁军兄弟会": "SENTINEL GUARD SODALITY",
    "装备动能毁灭者手枪的翔猎禁军": "VENATARI WITH KINETIC DESTROYERS",
    "装备猎手长枪的翔猎禁军": "VENATARI WITH VERUTUM LANCES",
    "审判修女小队": "PROSECUTOR SQUAD",
    "警戒修女小队": "VIGILATOR SQUAD",
    "寻巫修女小队": "WITCHSEEKER SQUAD",
}


def schedule_digest(rows):
    projection = [[row[key] for key in ("unit_name", "section", "tier", "models", "cost")] for row in rows]
    raw = json.dumps(projection, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def localized_rows(conn, ledger, title):
    """Do not authorize aliases, cards, later revisions or partial price schedules."""
    english = HEADINGS[title]
    rows = [row for row in ledger if row["kind"] == "unit" and row["faction_slug"] == FACTION
            and row["unit_name"] in HEADINGS.values()]
    if schedule_digest(rows) != SCHEDULE_SHA256:
        return []
    if ({row["source_url"] for row in rows} != {EN_URL}
            or {(row["source_sha256"], row["fetched_at"]) for row in rows} not in (
                {(LEDGER_CAPTURE, "2026-12-10T12:33:09.989021+00:00")},
                {(EN_CAPTURE, "2026-12-13T14:06:37.925097+00:00")})):
        return []
    for table, field in (("units", "name_zh"), ("aliases", "alias"), ("source_archived_units", "name_zh")):
        if field not in {column[1] for column in conn.execute(f"PRAGMA table_info({table})")}:
            return []
        for value, in conn.execute(f"SELECT {field} FROM {table} WHERE {field} IS NOT NULL"):
            if _normalise(_deleted_name(value) or value) == title:
                return []
    return [row for row in rows if row["unit_name"] == english]


def heading_source(title):
    return {"url": ZH_URL, "sha256": ZH_CAPTURE, "captured_at": "2026-12-13T14:06:46.960021+00:00",
            "scope": "localized_price_heading", "title": title, "source_date": None}
