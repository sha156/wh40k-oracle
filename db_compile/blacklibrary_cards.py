"""Read same-faction community card text separately from canonical rule rows."""
from __future__ import annotations

import hashlib
import json
import logging
import re
from copy import deepcopy
from functools import lru_cache
from pathlib import Path

from db_compile.ability_localization import is_reviewed_unit, split_ability_entries
from db_compile.blacklibrary_identity import SOURCE_FACTIONS, quarantined_detail
from db_compile.source_reconcile import requires_current_english


SNAPSHOT_SHA256 = "df7a09ca502ee1abe158ed9d61337bae03b1599b975e4c98dc90b5617529c7a0"
EXCLUDED_SOURCES = frozenset({
    "122", "293", "503", "504", "802", "806", "807", "808", "961", "1023", "1024",
    "1025", "1026", "1027", "1028", "3519", "5430", "5620", "5622", "5649", "5678",
})
REVIEWED_CACHE = {"000001447": "546", "000001542": "464"}
_log = logging.getLogger(__name__)


REVIEWED_CARDS = {
    "000001047": ("810", "DG", "66d65b1470521a6b32a138b7ae77770c56c2ab37b910b0b3b87228c097a93218"),
    "000001052": ("782", "DG", "19f84e473022d930a4875e4b45e9d1095cc4de222dfb579b679d408c4ae45cdb"),
    "000002702": ("3030", "SM", "b6ca6feae845b142c296c45a5748296842b4de9f2a40b477df038ad1fb8deea6"),
    "000002749": ("783", "DG", "6a34cb5781bdbb328e9b7f6a3e5c1f5215cc282f6ba7d06813610c552e0d26de"),
    "000004209": ("2316", "DG", "154468d3ad26332fbd067f1f650e47f2cb82f94c2bb4a7b12f36acf577eb4896"),
    "000004239": ("2983", "ORK", "a204952fb8216bd99981989205804798e01c99ce892374eb6291342d031797da"),
    "000004241": ("2986", "ORK", "ab4c9aa1bc1fe6cbe40713b6d260f2da7ec6867e9695130175e094429da66438"),
    "000004251": ("3739", "AC", "61f679db8373bdc311fdb57c426e7d648ac528ac067a08dfbf011aa697a3f922"),
    "000004252": ("558", "AC", "dd15bbb3453418ecb5ec31783404725988fce6337e20f4bc81ac0fff0533b596"),
    "000004253": ("3741", "AC", "ce9738a4bfa02536d4541b08ed2096fd71b4e19d5fa44ce9081b051eae2b4a84"),
    "000004254": ("868", "AC", "2def1c3284ea0ab8c2319e32f802aa54a3c83b743f0b4a27c86a8cff891d0178"),
    "000004255": ("3961", "AC", "41e9e86137ff8041c63d29683a2d72532971afdb0cb916a46fb75acbed9ddc0b"),
    "000004256": ("560", "AC", "2d480f00fbdde90e5ae13a25c6c91094fc625e3e1c2c378ac04fb96135a4d31c"),
    "000004257": ("3959", "AC", "b1b321a97d8006b6e28db1932ea5014395cb7e175161ceda34e0c318740f2c4c"),
    "000004258": ("559", "AC", "6c4741c5865168a505d954ab474437c56dfdf9513c8efb6f66096304dc0b7260"),
    "000004259": ("3737", "AC", "0326262c6c25ed83a85efd691652bcf2e70508cdc706686431e2570292355a61"),
    "000004261": ("5452", "AC", "b801f48b6a188046195ba8783b7ec41df4630668c598080e20f19e0f2f7df9d3"),
    "000004262": ("3962", "AC", "48d658bce0f64d601fc7b3574531f8c9c913e07644bb709fb67540f495770988"),
}


_CHAPTERS = {
    "圣血天使": "Blood Angels", "太空野狼": "Space Wolves", "死亡守望": "Deathwatch",
    "黑暗天使": "Dark Angels", "黑色圣堂": "Black Templars", "帝国之拳": "Imperial Fists",
    "暗鸦守卫": "Raven Guard", "极限战士": "Ultramarines", "火蜥蜴": "Salamanders",
    "白色疤痕": "White Scars", "钢铁之手": "Iron Hands",
}


def _matches_chapter(faction, raw):
    keywords = json.loads(raw or "{}").get("faction_keywords") or []
    chapters = {word.casefold() for word in keywords} - {"adeptus astartes"}
    expected = _CHAPTERS.get(faction)
    return chapters == ({expected.casefold()} if expected else set())


def _keywords(blocks):
    sections = {"关键词": [], "阵营关键词": []}
    current = None
    for block in blocks or ():
        if not isinstance(block, dict):
            continue
        content = block.get("content")
        if block.get("type") == "h3":
            current = sections.get(str(content).strip().rstrip("：:"))
            continue
        if current is None or block.get("type") != "text" or not isinstance(content, list):
            continue
        words = [str(span.get("text") or "").strip() for span in content if isinstance(span, dict)]
        line = "".join(words)
        if not line:
            continue
        if line in sections:
            current = sections[line]
        elif re.search(r"[：:。！]|花费|\d\s*[分点]", line):
            current = None
        elif current:
            current.clear()
            current = None
        else:
            current.extend(dict.fromkeys(word for word in words if word))
    return sections


def card_text(detail):
    entries, labels = split_ability_entries(detail.get("能力"))
    if not entries:
        entries, alternate_labels = split_ability_entries(detail.get("技能"))
        labels = labels or alternate_labels
    for item in detail.get("阵营技能") or ():
        label = str(item.get("text") or "").strip() if isinstance(item, dict) else ""
        if label and label not in labels:
            labels.append(label)
    keywords = _keywords(detail.get("简介"))
    return {
        "entries": [{key: item[key] for key in ("id", "name", "标题", "title", "content", "contentHtml")
                     if key in item} for item in entries],
        "labels": labels,
        "keywords": keywords["关键词"],
        "faction_keywords": keywords["阵营关键词"],
    }


def _valid_record(source_id, record):
    return (isinstance(record, dict) and record.get("id") == source_id
            and all(isinstance(record.get(key), str) and record[key].strip()
                    for key in ("name_en", "faction_zh", "capture_sha256", "fetched_at"))
            and all(isinstance(record.get(key), list) and all(isinstance(item, str) for item in record[key])
                    for key in ("keywords", "faction_keywords", "labels"))
            and isinstance(record.get("entries"), list)
            and all(isinstance(item, dict) and isinstance(item.get("name"), str)
                    and isinstance(item.get("contentHtml"), str) for item in record["entries"]))


@lru_cache(maxsize=2)
def _index(raw, expected):
    if hashlib.sha256(raw).hexdigest() != expected:
        _log.warning("Black Library card file does not match its reviewed digest")
        return {}
    try:
        snapshot = json.loads(raw)
    except (ValueError, RecursionError):
        _log.warning("Malformed Black Library card file")
        return {}
    if (not isinstance(snapshot, dict) or snapshot.get("schema_version") != 1 or snapshot.get("game_id") != 2
            or not isinstance(snapshot.get("excluded"), dict) or not isinstance(snapshot.get("cards"), dict)
            or not all(_valid_record(key, value) for key, value in snapshot["cards"].items())):
        _log.warning("Invalid Black Library card records")
        return {}
    return snapshot


def _snapshot(db_path):
    path = Path(db_path).with_suffix(".blacklibrary.json")
    try:
        return _index(path.read_bytes(), SNAPSHOT_SHA256)
    except FileNotFoundError:
        return None
    except OSError:
        _log.warning("Cannot read Black Library card file")
        return {}


def _reviewed_card(conn, db_path, unit_id):
    """Bind text-only captures independently of missing or obsolete cache rows."""
    source_id, faction_id, digest = REVIEWED_CARDS[unit_id]
    snapshot = _snapshot(db_path)
    if (not snapshot or source_id in EXCLUDED_SOURCES or source_id in snapshot["excluded"]
            or requires_current_english(conn, unit_id)):
        return None
    record = snapshot["cards"].get(source_id)
    if (not record or record["id"] != source_id or record.get("capture_sha256") != digest
            or record["faction_zh"] not in SOURCE_FACTIONS[faction_id] or quarantined_detail(record)):
        return None
    row = conn.execute("SELECT name_en,keywords_json FROM units WHERE id=? AND faction_id=?",
                       (unit_id, faction_id)).fetchone()
    if not row or row[0].strip().casefold() != record["name_en"].strip().casefold():
        return None
    if faction_id == "SM" and not _matches_chapter(record["faction_zh"], row[1]):
        return None
    return deepcopy(record)


def source_card(conn, db_path, unit_id, zh):
    row = conn.execute(
        "SELECT i.source_id,i.source_name_en,i.source_faction_zh,i.faction_id,d.intro_json,u.keywords_json "
        "FROM blacklibrary_detail_identity i JOIN unit_zh_detail d USING(canonical_id) "
        "JOIN units u ON u.id=i.canonical_id AND u.faction_id=i.faction_id AND u.name_en=i.canonical_name_en "
        "WHERE i.canonical_id=? AND d.source='blackforum' AND d.faction_zh=i.source_faction_zh",
        (unit_id,)).fetchone()
    if not row:
        return None
    source_id, name, faction, faction_id, intro, keywords = row
    identity = {"id": source_id, "name_en": name, "faction_zh": faction}
    if (not source_id or source_id in EXCLUDED_SOURCES or not name or faction not in SOURCE_FACTIONS.get(faction_id, ())
            or (faction_id == "SM" and not _matches_chapter(faction, keywords))
            or quarantined_detail(identity)):
        return None
    snapshot = _snapshot(db_path)
    if snapshot is not None:
        if not snapshot or source_id in snapshot["excluded"]:
            return None
        record = snapshot["cards"].get(source_id)
        if record is not None:
            if (record["id"] != source_id or record["faction_zh"] != faction
                    or record["name_en"].strip().casefold() != name.strip().casefold()
                    or quarantined_detail(record)):
                return None
            return deepcopy(record)
        if REVIEWED_CACHE.get(unit_id) != source_id:
            return None
    return {"id": source_id, **card_text({"能力": zh["能力"], "简介": json.loads(intro or "[]")})}


def card_sources(conn, db_path, unit_id, zh):
    """Keep reviewed projections intact and select one community version for unreviewed cards."""
    if is_reviewed_unit(unit_id):
        return zh, None
    if unit_id in REVIEWED_CARDS:
        return None, _reviewed_card(conn, db_path, unit_id)
    if not zh or zh.get("能力") is None:
        return zh, None
    if not conn.execute("SELECT 1 FROM sqlite_master WHERE name='blacklibrary_detail_identity'").fetchone():
        return zh, None
    community = source_card(conn, db_path, unit_id, zh)
    if community is None:
        return {**zh, "能力": [], "abilities": []}, None
    return zh, community
