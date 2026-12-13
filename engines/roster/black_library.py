"""Import Black Library text exports while keeping their prices separate from validation."""
from __future__ import annotations

import re
from collections import Counter, defaultdict
from contextlib import closing
from dataclasses import asdict, dataclass
from unicodedata import normalize

from db_compile.enhancements import list_for_detachment
from db_compile.lifecycle import Lifecycle, read_only
from engines.roster.library_profiles import library_card
from engines.roster.official import catalogue


_FACTIONS = {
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
_SIZES = {"1000": "incursion", "2000": "strike_force", "3000": "onslaught"}
_SECTIONS = {"人物", "角色", "英雄", "战线", "战线单位", "专属运输载具", "专用运输载具",
             "专属运输", "运输载具", "其他单位", "其它单位", "盟军", "盟军单位", "同盟单位", "工事"}
_PRICED = re.compile(r"(.+?)\(\s*(\d{1,5})\s*分\s*\)")
_CODE = re.compile(r"编码\s*:\s*([A-Za-z0-9_-]{1,64})")
_SIZE = re.compile(r"[^():]+\(\s*(\d{1,5})\s*\)")
_RULE = re.compile(r"[-—─=]{3,}")
_BULLET = re.compile(r"[·•●・∙]\s*(\d{1,3})\s*[xX×]\s*(.+)")
_ENHANCEMENT = re.compile(r"强化\s*:\s*([^;]+?)\s*;\s*分数\s*:\s*(\d{1,5})\s*分?")
_FOOTER = "由黑图书馆提供技术支持"
_FORMAT_ERROR = "暂时只支持黑图书馆格式。请从黑图书馆复制完整军表，保留表名、编码、阵营和规模。"


@dataclass(frozen=True)
class _Line:
    number: int
    text: str
    indent: int


def _key(value):
    return " ".join(normalize("NFKC", value).casefold().replace("’", "'").replace("·", ".").split())


def _lines(text):
    for number, raw in enumerate(text.lstrip("\ufeff").splitlines(), 1):
        line = normalize("NFKC", raw).expandtabs(4).rstrip()
        if line:
            yield _Line(number, line.lstrip(), len(line) - len(line.lstrip()))


def _issue(reason, line=None):
    return {"line": line.number if line else 0, "text": line.text if line else "", "reason": reason}


def _header(lines):
    if len(lines) < 4:
        raise ValueError(_FORMAT_ERROR)
    title = _PRICED.fullmatch(lines[0].text)
    code = _CODE.fullmatch(lines[1].text)
    if not title or not (code or any(line.text == _FOOTER for line in lines)):
        raise ValueError(_FORMAT_ERROR)
    start = 2 if code else 1
    faction = lines[start]
    position = start + 1
    detachment = ""
    if not _SIZE.fullmatch(lines[position].text):
        detachment = lines[position].text
        if _RULE.fullmatch(detachment) or _PRICED.fullmatch(detachment) or ":" in detachment:
            raise ValueError(_FORMAT_ERROR)
        position += 1
    size = _SIZE.fullmatch(lines[position].text) if position < len(lines) else None
    if not size or size[1] not in _SIZES:
        raise ValueError("请保留军表的规模行，目前支持 1000、2000 或 3000 分。")
    source = {"name": title[1].strip(), "points": int(title[2]), "faction": faction.text,
              "detachment": detachment, "entries": []}
    return source, faction, _SIZES[size[1]], lines[position + 1:]


def _unit_index(conn, faction_id):
    names = defaultdict(set)
    units = {}
    for uid, english, chinese in conn.execute(
            "SELECT id,name_en,name_zh FROM units WHERE faction_id=?", (faction_id,)):
        units[uid] = english
        for value in (english, chinese):
            if value:
                names[_key(value)].add(uid)
    for table, column in (("aliases", "alias"), ("unit_zh_detail", "name_zh")):
        if conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone():
            for uid, value in conn.execute(f"SELECT canonical_id,{column} FROM {table}"):
                if uid in units and value:
                    names[_key(value)].add(uid)
    return names, units


def _detachment(conn, policy, faction_id, text):
    label = re.sub(r"\(\s*\d+\s*DP\s*\)$", "", text, flags=re.I).strip()
    if not label or re.search(r"[,、;]", label):
        return None
    translations = defaultdict(set)
    if conn.execute("PRAGMA table_info(detachment_names_zh)").fetchone():
        for english, chinese in conn.execute("SELECT name_en,name_zh FROM detachment_names_zh"):
            if english and chinese:
                translations[_key(english)].add(_key(chinese))
    matches = {did for _, did, name in policy.detachment_catalogue(conn, faction_id=faction_id)
               if name and _key(label) in {_key(name), *translations[_key(name)]}}
    return next(iter(matches)) if len(matches) == 1 else None


def _enhancements(db_path, conn, faction_id, detachment_id):
    choices = defaultdict(set)
    if not detachment_id or not conn.execute("PRAGMA table_info(enhancements)").fetchone():
        return choices
    translations = {}
    if "name_zh" in {row[1] for row in conn.execute("PRAGMA table_info(enhancements)")}:
        translations = dict(conn.execute(
            "SELECT id,name_zh FROM enhancements WHERE faction_id=? AND detachment_id=?",
            (faction_id, detachment_id)))
    for item in list_for_detachment(db_path, detachment_id, faction_id=faction_id):
        for value in (item["name"], translations.get(item["id"])):
            if value:
                choices[_key(value)].add(item["name"])
    return choices


_ALIASES = {
    "000001446": {"守望者之斧": "Watcher's Axe", "雄鹰之啸": "Eagle's Scream"},
}
_BANNERS = {"000001453": {"禁军鹰旗"}, "000001450": {"禁军鹰旗", "军旗"}}
_PART = re.compile(r"(\d{1,3})\s*[把只具门件柄枚对]\s*(.+)")


def _components(item):
    parts = [_PART.fullmatch(label.strip()) for label in re.split(r"[、及]", item["name"])]
    if len(parts) < 2 or not all(parts):
        return [item]
    item["parts"] = [{"name": part[2], "count": int(part[1]) * item["count"]} for part in parts]
    return item["parts"]


def _equipment_pool(conn, uid, components):
    pool = defaultdict(set)
    card = library_card(conn, uid)
    if card:
        selected = {_key(part["name"]) for parts in components for part in parts}
        distinctive = selected.difference(_key(label) for label in card.shared_labels)
        for profile in card.profiles():
            for label in (profile.name_zh, profile.name_en):
                pool[_key(label)].add(profile.name_en)
        if not distinctive.isdisjoint(pool):
            return pool, card
        pool.clear()
    columns = {row[1] for row in conn.execute("PRAGMA table_info(weapons)")}
    if columns:
        chinese = "name_zh" if "name_zh" in columns else "NULL"
        for english, translated in conn.execute(
                f"SELECT name_en,{chinese} FROM weapons WHERE unit_id=?", (uid,)):
            if english:
                for value in (english, translated):
                    if value:
                        pool[_key(value)].add(english)
    for label, canonical in _ALIASES.get(uid, {}).items():
        pool[_key(label)].update(pool[_key(canonical)])
    return pool, None


def _equipment(conn, uid, gear):
    components = [_components(item) for item in gear]
    if sum(map(len, components)) > 40:
        raise ValueError("单个单位最多导入 40 项装备")
    pool, card = _equipment_pool(conn, uid, components)
    has_banner = uid in _BANNERS and conn.execute("PRAGMA table_info(abilities)").fetchone() and conn.execute(
        "SELECT 1 FROM abilities WHERE owner_id=? AND name_en='Vexilla'", (uid,)).fetchone()
    loadout, wargear, unmodeled = Counter(), Counter(), Counter()
    for item, parts in zip(gear, components):
        for part in parts:
            name = part["name"]
            if len(name) > 200:
                raise ValueError("单项装备名称不能超过 200 个字符")
            hits = pool[_key(name)]
            if len(hits) == 1:
                name = next(iter(hits))
                bucket = loadout
            elif not hits and has_banner and name in _BANNERS[uid]:
                name = part["ability"] = "Vexilla"
                bucket = wargear
            else:
                bucket = unmodeled
            part["matched"] = bucket is not unmodeled
            bucket[name] += part["count"]
            if not 1 <= part["count"] <= 100 or bucket[name] > 100:
                raise ValueError("同名装备合计不能超过 100 件")
        item["matched"] = all(part["matched"] for part in parts)
    equipment = {field: [[name, quantity] for name, quantity in entries.items()]
                 for field, entries in (("loadout", loadout), ("wargear", wargear), ("unmodeled", unmodeled))}
    if card:
        equipment["profileSet"] = card.key
    return equipment, card


def _details(lines, issues, unit_name):
    groups, gear = [], []
    composition = False
    group_indent = None
    enhancement = None
    for line in lines:
        if re.fullmatch(r"单位组成\s*:?", line.text):
            if composition or gear:
                issues.append(_issue("单位组成重复或位置错误", line))
            composition = True
            continue
        upgrade = _ENHANCEMENT.fullmatch(line.text)
        if upgrade:
            if enhancement or not upgrade[1].strip():
                issues.append(_issue("请检查强化名称或重复的强化行", line))
            enhancement = {"name": upgrade[1].strip(), "points": int(upgrade[2])}
            continue
        bullet = _BULLET.fullmatch(line.text)
        if not bullet or not 1 <= int(bullet[1]) <= 100:
            issues.append(_issue("无法识别该行，请保留黑图书馆原有的数量、缩进和标点", line))
            continue
        item = {"count": int(bullet[1]), "name": bullet[2].strip()}
        if composition and group_indent is None:
            group_indent = line.indent
        if composition and line.indent == group_indent:
            groups.append(item)
        elif composition and line.indent < group_indent:
            issues.append(_issue("模型和装备的缩进不一致", line))
        else:
            gear.append(item)
    if not gear and len(groups) > 1 and _key(groups[0]["name"]) == _key(unit_name):
        if any(_key(item["name"]) == _key(unit_name) for item in groups[1:]):
            raise ValueError("无法区分模型和装备，请保留单位组成的缩进")
        groups, gear = groups[:1], groups[1:]
    elif not gear and len(groups) > 1 and group_indent == 0:
        raise ValueError("无法区分模型和装备，请保留单位组成的缩进")
    models = sum(group["count"] for group in groups) if composition else 1
    if not 1 <= models <= 100:
        raise ValueError("请检查单位组成，模型总数须在 1 至 100 之间")
    if len(gear) > 40:
        raise ValueError("单个单位最多导入 40 项装备")
    return models, groups, gear, enhancement


def _blocks(lines, issues):
    block = []
    footer = False
    for line in lines:
        if footer:
            if not re.fullmatch(r"版本号\s*:\s*\S+|感/?谢/?您/?的/?使/?用", line.text):
                issues.append(_issue("黑图书馆页脚后有多余内容，请每次只粘贴一份军表", line))
            continue
        header = _PRICED.fullmatch(line.text) if not line.text.startswith(("·", "•", "●", "・", "∙")) else None
        if header or line.text == _FOOTER or _RULE.fullmatch(line.text) or line.text.rstrip(":") in _SECTIONS:
            if block:
                yield block
            block = [line] if header else []
            footer = line.text == _FOOTER
        elif block:
            block.append(line)
        else:
            issues.append(_issue("无法识别该行，请检查单位名称和分数", line))
    if block:
        yield block


def parse_black_library(db_path, text):
    if not isinstance(text, str) or len(text) > 20000:
        raise ValueError("军表文本须在 20000 字符以内")
    issues, units = [], []
    roster = {"factionId": "", "detachmentId": None, "size": "strike_force", "units": units}
    result = {"complete": False, "issues": issues, "roster": roster, "source": None}
    try:
        source, faction, roster["size"], body = _header(list(_lines(text)))
    except ValueError as error:
        issues.append(_issue(str(error)))
        return result
    result["source"] = source
    with closing(read_only(db_path)) as conn:
        factions = {fid for fid, name in conn.execute("SELECT id,name FROM factions")
                    if _key(faction.text) in {_key(label) for label in (fid, name, *_FACTIONS.get(fid, ())) if label}}
        if len(factions) != 1:
            issues.append(_issue("无法确认军表阵营，请核对原文", faction))
            return result
        faction_id = roster["factionId"] = factions.pop()
        policy = Lifecycle(conn)
        official = catalogue(conn, faction_id) if source["detachment"] else None
        formation = official.parse(source["detachment"]) if official else None
        if formation:
            try:
                options = official.check(formation)
            except ValueError as error:
                issues.append(_issue(str(error)))
                return result
            roster["formation"] = asdict(formation)
            roster["formation"]["names"] = list(formation.names)
            source["priceDate"] = official.date
            source["options"] = list(options.values())
            choices = defaultdict(set)
            for name, option in options.items():
                for label in (name, option["nameZh"], name.split(" (")[0]):
                    if label:
                        choices[_key(label)].add(name)
        else:
            detachment_id = roster["detachmentId"] = _detachment(conn, policy, faction_id, source["detachment"])
            choices = _enhancements(db_path, conn, faction_id, detachment_id)
        names, unit_names = _unit_index(conn, faction_id)
        for index, block in enumerate(_blocks(body, issues)):
            heading = block[0]
            if index >= 60:
                issues.append(_issue("每份军表最多导入 60 个单位", heading))
                break
            priced = _PRICED.fullmatch(heading.text)
            name, warlord = re.subn(r"\(\s*(?:主将|军阀)\s*\)\s*$", "", priced[1].strip())
            name = name.strip()
            hits = names[_key(name)]
            if len(hits) != 1:
                issues.append(_issue("所列阵营中找不到此单位或同名单位不止一个", heading))
                continue
            uid = next(iter(hits))
            if not policy.current(faction_id, "unit", uid):
                issues.append(_issue("单位已归档", heading))
                continue
            try:
                models, groups, gear, upgrade = _details(block[1:], issues, name)
                equipment, card = _equipment(conn, uid, gear)
            except ValueError as error:
                issues.append(_issue(str(error), heading))
                continue
            matched = choices[_key(upgrade["name"])] if upgrade else set()
            enhancement = next(iter(matched)) if len(matched) == 1 else None
            units.append({"canonicalId": uid, "nameEn": unit_names[uid], "models": models,
                          "isWarlord": bool(warlord), "enhancement": enhancement, **equipment})
            source["entries"].append({"name": name, "points": int(priced[2]), "groups": groups,
                                      "equipment": gear, "enhancement": upgrade})
            if card:
                source["entries"][-1]["profileSource"] = card.source
    total = sum(entry["points"] for entry in source["entries"])
    if not issues and not units:
        issues.append(_issue("未找到单位，请粘贴完整的黑图书馆军表"))
    elif not issues and total != source["points"]:
        issues.append(_issue(f"单位合计 {total} 分，与原表 {source['points']} 分不符，请检查是否漏贴了单位。"))
    result["complete"] = bool(units) and not issues
    return result
