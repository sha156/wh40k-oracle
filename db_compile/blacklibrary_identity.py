"""Scope reviewed same-name families and rebuild bridges to source identities.

The source's detail endpoint can return a different faction's same-name unit.
Four retained cache records have this confirmed failure, so their old bodies are
unusable until a new capture passes the endpoint identity checks. This policy
does not infer faction equivalence for other shared datasheets.
"""
from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from pathlib import Path
from typing import Iterable, Mapping, Optional


SOURCE_FACTIONS = {
    "AC": ("帝皇禁军", "禁军"), "AdM": ("机械修会", "机械神教"),
    "AE": ("艾达灵族", "艾尔达"), "AM": ("星界军", "帝国卫队"),
    "AoI": ("帝国特勤", "帝国密探"), "AS": ("修女会", "战斗修女"),
    "CD": ("混沌恶魔",), "CSM": ("混沌星际战士",), "DG": ("死亡守卫",),
    "DRU": ("黑暗灵族",), "EC": ("帝皇之子", "皇帝之子"),
    "GC": ("基因窃取者", "基因窃取者教派"), "GK": ("灰骑士",),
    "LoV": ("沃坦联盟",), "NEC": ("太空死灵", "死灵"), "ORK": ("欧克蛮人", "兽人"),
    "QI": ("帝国骑士",), "QT": ("混沌骑士",), "TAU": ("钛帝国",), "TL": ("泰坦修会", "泰坦军团"),
    "TS": ("千子",), "TYR": ("泰伦虫族",), "WE": ("吞世者",),
    "SM": ("星际战士", "圣血天使", "太空野狼", "死亡守望", "黑暗天使", "黑色圣堂",
           "帝国之拳", "暗鸦守卫", "极限战士", "火蜥蜴", "白色疤痕", "钢铁之手"),
}


# source ID: (normalized English family, source faction, canonical ID, faction,
#             requires a newly verified capture)
_REVIEWED = {
    "577": ("ministorumpriest", "修女会", "000001553", "AS", False),
    "992": ("ministorumpriest", "帝国特勤", "000003812", "AoI", True),
    "122": ("watchcaptainartemis", "死亡守望", "000003872", "SM", False),
    "1001": ("watchcaptainartemis", "帝国特勤", "000003814", "AoI", True),
    "121": ("watchmaster", "死亡守望", "000003871", "SM", False),
    "1002": ("watchmaster", "帝国特勤", "000003815", "AoI", True),
    "238": ("lordofchange", "混沌恶魔", "000001120", "CD", False),
    "1094": ("lordofchange", "闪耀军团", "000004124", "TS", True),
    "214": ("techpriestenginseer", "星界军", "000001396", "AM", False),
    "598": ("techpriestenginseer", "机械修会", "000000840", "AdM", False),
}
_FAMILIES = frozenset(signature[0] for signature in _REVIEWED.values())

_ENGINSEER_SHA256 = {
    "214": "77be346436c5d76b63a9f8f373841529af3b4ea8eb09d26b78c6e05d50b884ee",
    "598": "88618f2e38367ec611b8a859b665c990f1ae6cb0a2c672b4246db4296837d358",
}
_ENGINSEER_TARGETS = {
    "000001396": ("Tech-Priest Enginseer", {
        "keywords": ["Imperium", "Tech-Priest Enginseer", "Infantry", "Character"],
        "faction_keywords": ["Astra Militarum"]}),
    "000000840": ("Tech-priest Enginseer", {
        "keywords": ["Infantry", "Cult Mechanicus", "Enginseer", "Tech-Priest", "Character", "Imperium"],
        "faction_keywords": ["Adeptus Mechanicus"]}),
}
_ENGINSEER_SOURCES = {
    "214": " Tech-Priest Enginseer",
    "598": "TECH-PRIEST ENGINSEER",
}


def is_enginseer(canonical_id: str) -> bool:
    return canonical_id in _ENGINSEER_TARGETS


def detail_identity_allowed(conn: sqlite3.Connection, canonical_id: str) -> bool:
    """Exclude cross-faction overlays already stored by the older importer."""
    if not is_enginseer(canonical_id):
        return True
    if not conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' "
                        "AND name='blacklibrary_detail_identity'").fetchone():
        return False
    rows = conn.execute(
        "SELECT i.source_id,i.source_name_en,i.source_faction_zh,i.canonical_name_en,"
        "i.faction_id,d.faction_zh,d.source FROM blacklibrary_detail_identity i "
        "JOIN unit_zh_detail d ON d.canonical_id=i.canonical_id WHERE i.canonical_id=?",
        (canonical_id,)).fetchall()
    if len(rows) != 1 or rows[0][0] not in _ENGINSEER_SOURCES:
        return False
    key = rows[0][0]
    _, faction_zh, expected_id, faction, _ = _REVIEWED[key]
    name, keywords = _ENGINSEER_TARGETS[canonical_id]
    return (canonical_id == expected_id and
            rows[0][1:] == (_ENGINSEER_SOURCES[key], faction_zh, name, faction, faction_zh, "blackforum") and
            bool(_canonical_target(conn, canonical_id, name, faction, keywords)))

# Frozen, independently verified raw/cached lineage. These exceptions authorize
# community Chinese text only; they never import source stats into official cells.
_BINDINGS = {
    row["source_id"]: row for row in json.loads(
        Path(__file__).with_name("blacklibrary_identity_bindings.json").read_text("utf-8")
    )["bindings"]
}
_BOUND_IDS = frozenset(row["canonical_id"] for row in _BINDINGS.values()) | {"000000847"}
_BOUND_FAMILIES = frozenset(
    re.sub(r"[^a-z0-9]", "", row[field].lower())
    for row in _BINDINGS.values()
    for field in ("source_name_en", "canonical_name_en")
)


def _bound_signature(record: Mapping):
    key, family, _ = _signature(record)
    return _BINDINGS.get(key), key in _BINDINGS or family in _BOUND_FAMILIES


def original_detail_record(record: Mapping) -> Mapping:
    """Recover the underlying record from the snapshot merge's retention metadata."""
    provenance = record.get("provenance")
    if not isinstance(provenance, dict) or provenance.get("status") != "retained_previous_cache":
        return record
    while isinstance(provenance, dict) and provenance.get("status") == "retained_previous_cache":
        provenance = provenance.get("previous")
    original = dict(record)
    if provenance is None:
        original.pop("provenance")
    else:
        original["provenance"] = provenance
    return original


def _record_sha256(record: Mapping) -> str:
    encoded = json.dumps(record, ensure_ascii=False, sort_keys=True,
                         separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _verified_binding(record: Mapping, binding: Mapping) -> bool:
    # A snapshot merge wraps retained records without changing their body.
    # Verify the complete original record against the reviewed hash.
    record = original_detail_record(record)
    if (record.get("name_en") != binding["source_name_en"]
            or record.get("faction_zh") != binding["source_faction_zh"]
            or record.get("provenance") != binding["provenance"]):
        return False
    return _record_sha256(record) == binding["record_sha256"]


def source_bound_detail_ids(conn: sqlite3.Connection, record: Mapping) -> Optional[list[str]]:
    """Resolve a reviewed spelling bridge without list names or old Chinese names.

    None delegates unrelated records to the existing matcher. An empty list is
    a final denial, so neither Chinese-name fallback nor an English lookalike can
    evade drift checks. The full cached fingerprint pins the verified raw fields
    and capture provenance to the audited manifest; new captures need review.
    """
    binding, governed = _bound_signature(record)
    if not governed:
        return None
    if binding is None or not _verified_binding(record, binding):
        return []
    return _canonical_target(conn, binding["canonical_id"], binding["canonical_name_en"],
                             binding["canonical_faction_id"], binding["canonical_keywords"])


def _canonical_target(conn: sqlite3.Connection, cid: str, name: str, faction: str,
                      expected_keywords: Mapping) -> list[str]:
    columns = {r[1] for r in conn.execute("PRAGMA table_info(units)")}
    if not {"id", "name_en", "faction_id", "keywords_json"} <= columns:
        return []
    row = conn.execute("SELECT name_en, faction_id, keywords_json FROM units WHERE id = ?",
                       (cid,)).fetchone()
    if not row or row[:2] != (name, faction):
        return []
    try:
        keywords = json.loads(row[2])
    except (TypeError, ValueError):
        return []
    if keywords != expected_keywords:
        return []
    return [cid]


def _family(record: Mapping) -> str:
    name = record.get("name_en")
    return re.sub(r"[^a-z0-9]", "", name.lower()) if isinstance(name, str) else ""


def _signature(record: Mapping):
    source_id = record.get("id")
    # bool is an int in Python, but is not a valid source identity.
    key = str(source_id) if isinstance(source_id, (str, int)) and not isinstance(source_id, bool) else ""
    return key, _family(record), _REVIEWED.get(key)


def quarantined_detail(record: Mapping) -> bool:
    """Reject drifted reviewed identities and unverified known wrong responses.

    Unknown family signatures need review. Enginseers require the exact original
    cache fingerprints. The four confirmed wrong retained bodies are
    accepted only after top-level ``verified_capture`` provenance replaces them.
    """
    binding, governed = _bound_signature(record)
    if governed:
        return binding is None or not _verified_binding(record, binding)
    key, family, signature = _signature(record)
    if signature is None:
        return family in _FAMILIES
    expected_family, expected_faction, _, _, needs_verification = signature
    if family != expected_family or record.get("faction_zh") != expected_faction:
        return True
    if key in _ENGINSEER_SHA256:
        return _record_sha256(original_detail_record(record)) != _ENGINSEER_SHA256[key]
    provenance = record.get("provenance")
    verified = isinstance(provenance, dict) and provenance.get("status") == "verified_capture"
    return needs_verification and not verified


def scoped_detail_ids(record: Mapping, candidate_ids: Iterable[str],
                      factions_by_id: Mapping[str, str], *,
                      conn: Optional[sqlite3.Connection] = None) -> list[str]:
    """Return allowed canonical candidates without mutating inputs or guessing.

    Candidates for unrelated English families retain existing multi-faction
    behavior. A reviewed identity needs both its exact canonical ID and faction;
    a changed canonical build therefore fails closed rather than reassigning it.
    """
    # Source-bound targets (including the explicitly denied AdM Servitors reuse)
    # are available only through source_bound_detail_ids with canonical guards.
    candidates = [cid for cid in candidate_ids if cid not in _BOUND_IDS]
    if quarantined_detail(record):
        return []
    key, _, signature = _signature(record)
    if signature is None:
        return [cid for cid in candidates if cid not in _ENGINSEER_TARGETS]
    _, _, canonical_id, canonical_faction, _ = signature
    if canonical_id in candidates and factions_by_id.get(canonical_id) == canonical_faction:
        if key in _ENGINSEER_SHA256:
            if conn is None:
                return []
            name, keywords = _ENGINSEER_TARGETS[canonical_id]
            return _canonical_target(conn, canonical_id, name, canonical_faction, keywords)
        return [canonical_id]
    return []
