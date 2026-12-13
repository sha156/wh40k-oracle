"""Whole, question-relevant card rows for replies without model synthesis."""
import html
import re

from db_compile.mirror_profiles import historical_ability_links


_CORE_NAMES = {
    "Scouts": ("斥候", "Scout"),
    "Deadly Demise": ("致命破灭", "致命消亡", "致命覆灭"),
    "Feel No Pain": ("不觉疼痛", "不怕疼", "不知疼痛"),
    "Firing Deck": ("火力平台", "开火口", "射击甲板"),
}


def roll_target(value):
    text = "" if value is None else str(value).strip()
    return text + "+" if text.isdigit() else text


def profile_stats(profile):
    skill = "WS" if profile.get("kind") == "melee" else "BS"
    fields = [("射程", "range"), ("A", "a"), (skill, "bs_ws"), ("S", "s"), ("AP", "ap"), ("D", "d")]
    parts = []
    for label, key in fields:
        value = profile.get(key)
        if value is not None and value != "":
            parts.append(f"{label} {roll_target(value) if key == 'bs_ws' else value}")
    if profile.get("keywords"):
        parts.append(", ".join(profile["keywords"]))
    return " / ".join(parts)


def _whole_rows(rows, limit=1600):
    selected = []
    used = 0
    for row in rows:
        if used + len(row) > limit:
            break
        selected.append(row)
        used += len(row) + 1
    if len(selected) < len(rows):
        selected.append(f"另有 {len(rows) - len(selected)} 条未展开")
    return "；".join(selected)


def _mentioned(question, name):
    if not name:
        return False
    name = name.removeprefix("武器技能-").strip()
    return bool(name and re.search(r"(?<![a-z0-9])" + re.escape(name) + r"(?![a-z0-9])", question, re.I))


def ability_text(result, question):
    abilities = result.get("abilities") or result.get("official_abilities") or []
    aliases = {item["name_en"]: item.get("name_zh") for item in result.get("ability_index") or []
               if isinstance(item, dict) and item.get("name_en")}
    rows = []
    named = []
    for item in abilities:
        if not isinstance(item, dict) or not item.get("name_en"):
            continue
        name = item["name_en"]
        translation = item.get("name_zh") or aliases.get(name)
        title = f"{translation} / {name}" if translation else name
        body = re.sub(r"<(?:br\s*/?|/p|/li)>", " ", item.get("text") or "", flags=re.I)
        body = " ".join(html.unescape(re.sub(r"<[^>]+>", "", body)).split())
        row = f"{title}：{body}" if body and len(body) <= 1400 else f"{title}（正文未展开）"
        rows.append(row)
        if _mentioned(question, name) or _mentioned(question, translation):
            named.append(row)
    if named:
        return _whole_rows(named)
    if re.search(r"技能|能力|效果|\b(?:abilit(?:y|ies)|effects?)\b", question, re.I):
        return _whole_rows(rows)
    return ""


def ability_source(result, question):
    """Require both the verified carrier profile and an independent full ability match."""
    sheet = result.get("datasheet")
    if not isinstance(sheet, dict) or not sheet.get("unit_id") or not question:
        return None
    if result.get("ambiguous") or result.get("same_name_other_factions"):
        return None
    resolved = result.get("resolved_via") or {}
    if not isinstance(resolved, dict) or resolved.get("confidence") in ("fuzzy", "ambiguous"):
        return None
    if not any(isinstance(source, dict) and source.get("scope") == "historical_profiles"
               and source.get("date_kind") == "mirror_export_update" and source.get("status") == "historical"
               and source.get("edition") == "10" and source.get("date") == "2026-06-13"
               for source in result.get("body_sources") or []):
        return None
    named = bool(ability_text(result, question))
    requested = {name for name, aliases in _CORE_NAMES.items()
                 if any(_mentioned(question, term) for term in (name, *aliases))}
    if not named and not requested:
        return None
    links = historical_ability_links(sheet["unit_id"], result.get("abilities"))
    if links is None:
        return None
    parameters = [f"{name} {value}" for name, value in links if name in requested]
    if not named and not parameters:
        return None
    return {"scope": "historical_abilities", "name": "Wahapedia 10版历史技能",
            "url": "https://wahapedia.ru/wh40k10ed/Datasheets_abilities.csv",
            "date": "2026-06-13", "date_kind": "mirror_export_update", "status": "historical",
            "unit_id": sheet["unit_id"], "named_abilities": named, "parameters": parameters}


def equipment_text(sheet, question):
    melee = bool(re.search(r"近战|(?<![a-z])(?:melee|WS)(?![a-z])", question, re.I))
    ranged = bool(re.search(r"射击|远程|(?<![a-z])(?:ranged|shooting|BS)(?![a-z])", question, re.I))
    rows = []
    named = []
    groups = []
    for profile in sheet.get("weapons") or []:
        if not isinstance(profile, dict) or not profile.get("name"):
            continue
        if melee != ranged and profile.get("kind") != ("melee" if melee else "ranged"):
            continue
        names = [name for name in (profile.get("name_zh"), profile["name"]) if name]
        row = " / ".join(names) + "：" + profile_stats(profile)
        rows.append(row)
        if any(_mentioned(question, name) for name in names):
            named.append(row)
        elif any(_mentioned(question, re.split(r"\s+[–—-]\s+|[（(]", name, maxsplit=1)[0]) for name in names):
            groups.append(row)
    if named:
        return _whole_rows(named)
    if groups:
        return _whole_rows(groups)
    if melee or ranged or re.search(r"武器|装备|射程|破甲|(?<![a-z])(?:AP|weapons?|wargear)(?![a-z])", question, re.I):
        return _whole_rows(rows)
    return ""
