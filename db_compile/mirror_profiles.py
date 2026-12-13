"""Match the historical English profiles without attributing later overlays to the mirror."""
from functools import lru_cache
import hashlib
import json
from pathlib import Path
import sqlite3


_PROFILE_FILE = Path(__file__).with_name("mirror_profiles.json")
_PROFILE_SHA256 = "1963404a51e0bcaaf415c73c473e8d5853eafb84487bb099a73c42331e6fecc5"
_ABILITY_FILE = Path(__file__).with_name("mirror_abilities.json")
_ABILITY_SHA256 = "3e7a405a64403af395a5c36a9b22d7db0e90e66a1552b574574400b3b5b11eaf"


def profile_fingerprint(conn, unit_id):
    identity = conn.execute(
        "SELECT d.id,d.name,d.faction_id,d.source_id,d.link,u.name_en,u.faction_id "
        "FROM datasheets d JOIN units u ON u.id=d.id WHERE d.id=?", (unit_id,),
    ).fetchone()
    if not identity:
        return None
    models = [tuple(row) for row in conn.execute(
        "SELECT name,m,t,sv,invuln,w,ld,oc,base FROM models WHERE unit_id=? "
        "ORDER BY name,m,t,sv,invuln,w,ld,oc,base", (unit_id,),
    )]
    if not models:
        return None
    equipment = [tuple(row) for row in conn.execute(
        "SELECT id,name_en,range,a,bs_ws,s,ap,d,keywords_json FROM weapons "
        "WHERE unit_id=? ORDER BY id", (unit_id,),
    )]
    raw = json.dumps([tuple(identity), models, equipment], ensure_ascii=False,
                     separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def ability_fingerprint(abilities):
    records = [(row.get("name_en"), row.get("text")) for row in abilities]
    raw = json.dumps(records, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


@lru_cache(maxsize=1)
def _snapshot():
    raw = _PROFILE_FILE.read_bytes().replace(b"\r\n", b"\n")
    if hashlib.sha256(raw).hexdigest() != _PROFILE_SHA256:
        raise ValueError("Historical mirror profile manifest has changed")
    return json.loads(raw)


@lru_cache(maxsize=1)
def _ability_snapshot():
    raw = _ABILITY_FILE.read_bytes().replace(b"\r\n", b"\n")
    if hashlib.sha256(raw).hexdigest() != _ABILITY_SHA256:
        raise ValueError("Historical mirror ability manifest has changed")
    return json.loads(raw)


def historical_ability_links(unit_id, abilities):
    entry = _ability_snapshot().get(unit_id)
    if entry is None or not isinstance(abilities, list) or not all(isinstance(row, dict) for row in abilities):
        return None
    signature, parameters = entry
    if signature != ability_fingerprint(abilities):
        return None
    return tuple((name, value) for name, value in parameters)


def profile_export_date(conn, unit_id):
    snapshot = _snapshot()
    expected = snapshot["profiles"].get(unit_id)
    if expected is None:
        return None
    try:
        fingerprint = profile_fingerprint(conn, unit_id)
    except sqlite3.OperationalError as error:
        if str(error).startswith(("no such column:", "no such table:")):
            return None
        raise
    return snapshot["export_updated"] if fingerprint == expected else None
