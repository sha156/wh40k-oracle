"""Answer explicit matched-play list requests from the retained faction publication."""
from __future__ import annotations

from collections import defaultdict
from contextlib import closing
import json
import re
import sqlite3
import unicodedata

from db_compile.lifecycle import Lifecycle, read_only
from db_compile.mfm import MFM_SLUG_TO_FACTION
from engines.roster.black_library import _FACTIONS
from engines.roster.official import catalogue
from web_api.codex import _FACTION_ZH
from web_api.contract import Answer, CalcStep, Cite, TraceStep, Verdict
from web_api.richtext import to_richtext


_CATEGORY = r"(?:团策|團策|分(?:遣)?队(?:规则|团策)?|支队(?:规则)?|detachments?(?:rules?)?)"
_LIST = r"(?:都?有(?:哪些|什么|几个|多少(?:个|条|种)?|哪几(?:个|条|种))|分别是(?:什么|哪些)|是什么|有哪些|清单|列表|一览)"
_REQUEST = re.compile(
    rf"(?:请问|请|帮我|给我)?(?:列出|列举|列一下|介绍一下|看看|查一下|说一下|列出一下)?"
    rf"(?P<faction>.{{1,50}}?)(?:的)?(?:目前|现在|当前|第?11版|匹配对战)?"
    rf"(?:{_CATEGORY}(?:{_LIST})?|{_LIST}{_CATEGORY})(?:呢|吗|吧)?[?。!]*"
)
_EN_LIST = r"(?:all )?(?:the )?(?:current )?(?:matched[ -]play )?detachments?(?: rules?)?"
_EN_REQUESTS = [
    re.compile(pattern) for pattern in (
        rf"(?:please )?(?:list |show (?:me )?|what are |which are )?{_EN_LIST} (?:available )?(?:for|of|to) (?:the )?(.+)",
        rf"(?:please )?(?:list |show (?:me )?|what are )?(?:all )?(?:the )?(.+?) {_EN_LIST}(?: list)?",
        rf"(?:what|which|how many) {_EN_LIST} (?:do|does|can) (?:the )?(.+?) (?:have|use|take|choose from)",
    )
]
_PUBLICATIONS = {"黑色圣堂": "black-templars", "圣血天使": "blood-angels", "黑暗天使": "dark-angels",
                 "暗黑天使": "dark-angels", "死亡守望": "deathwatch", "太空野狼": "space-wolves",
                 "星际战士": "space-marines", "泰坦军团": "titan-legions", "混沌泰坦军团": "chaos-titan-legions"}
_TAU_LABELS = {
    "ADVANCED ACQUISITION CADRE": "先攻抢占核心队", "AUXILIARY CADRE": "辅助核心队",
    "EXPERIMENTAL PROTOTYPE CADRE": "原型系统测试核心队", "KAUYON": "考雍",
    "KROOT HUNTING PACK": "克鲁特猎群", "MONT’KA": "蒙特卡", "RETALIATION CADRE": "反击核心队",
}


def _key(text):
    return re.sub(r"[\s'’]", "", unicodedata.normalize("NFKC", text).casefold())


def _subject(conn, text):
    for label, slug in _PUBLICATIONS.items():
        if text in (label, slug.replace("-", "")):
            return MFM_SLUG_TO_FACTION[slug], label, slug
    matches = []
    for faction, english in conn.execute("SELECT id,name FROM factions"):
        label = _FACTION_ZH.get(faction, english)
        aliases = _FACTIONS.get(faction, ()) if faction != "SM" else ()
        if text in {_key(name) for name in (faction, english, label, *aliases)}:
            matches.append((faction, label, _PUBLICATIONS.get(label)))
    return matches[0] if len(matches) == 1 else None


def _linked_parent(conn, faction, rule_id, name):
    row = conn.execute("SELECT effect_dsl_json FROM abilities WHERE id=? AND name_en=?",
                       ("det" + rule_id, name)).fetchone()
    if not row or not row[0]:
        return None
    try:
        link = json.loads(row[0])
    except ValueError:
        return None
    expected = {"from_table": "detachments", "from_id": rule_id, "from_column": "rule_text"}
    if (isinstance(link, dict) and link.get("materialize") == expected and link.get("faction") == faction
            and link.get("id") == "det" + rule_id and link.get("name_en") == name
            and isinstance(link.get("detachment"), str)):
        return link["detachment"]
    return None


def _rule_names(conn, publication):
    faction = publication.faction
    policy = Lifecycle(conn)
    containers = defaultdict(set)
    for _, parent, name in policy.detachment_catalogue(conn, faction_id=faction, include_unavailable=True):
        if name:
            containers[name.upper()].add(parent)
    names = defaultdict(list)
    for rule_id, title, chinese, name, parent in conn.execute(
            "SELECT id,name_en,name_zh,detachment_name,detachment_id FROM detachments "
            "WHERE faction=? ORDER BY id", (faction,)):
        if not title or title.upper() in {"KEYWORDS", "RESTRICTIONS"}:
            continue
        if not name and not parent and rule_id.startswith("fp11e-"):
            name = _linked_parent(conn, faction, rule_id, title)
        if not name or name.upper() not in publication.detachments:
            continue
        key = name.upper()
        candidates = containers[key]
        if len(candidates) > 1 or (parent and candidates and parent not in candidates):
            continue
        parent = parent or next(iter(candidates), None)
        if policy.current(faction, "detachment_rule", rule_id, parent_id=parent, parent_name=name):
            names[key].append(chinese or title)
    return names


def _render(publication, faction_name, rules):
    entries = publication.detachments
    labels = {name: label for label, matches in publication.labels.items() if len(matches) == 1
              and re.search(r"[\u3400-\u9fff]", label) for name in matches}
    if publication.faction == "TAU":
        labels.update(_TAU_LABELS)
    count = sum(map(len, rules.values()))
    lede = f"按第 11 版匹配对战分遣队表（{publication.date}），**{faction_name}有 {len(entries)} 个分遣队**。[1]"
    cites = [Cite(n=1, book="官方阵营点数表", section="分遣队与分遣点", term=faction_name,
                  url=publication.source_url)]
    if count:
        lede += f"本地规则库收录了其中 **{count} 条具名团策**（分遣队规则）。[2]"
        cites.append(Cite(n=2, book="本地规则库", section="分遣队规则名称", term=faction_name))
    lines = []
    for name, (points, _) in sorted(entries.items(), key=lambda entry: (entry[1][0], entry[0])):
        title = labels.get(name, name.title())
        names = "、".join(rules.get(name, ())) or "团策名称待核实"
        lines.append(f"**{title}**（{points} 分遣点）：{names}。")
    partial = any(not rules.get(name) for name in entries)
    answer = Answer(
        summary=f"{len(entries)} 个分遣队 · {count} 条已收录团策",
        trace=[TraceStep(fn="查询分遣队表", args=faction_name, result=f"{len(entries)} 个分遣队"),
               TraceStep(fn="核对团策", args=faction_name, result=f"{count} 条具名规则")],
        verdict=Verdict(label="分遣队", labelEn="Detachments", lede=to_richtext(lede)),
        calc=[CalcStep(n=index, text=to_richtext(line)) for index, line in enumerate(lines, 1)],
        cites=cites, followups=[], degraded=partial,
        trace_warn="部分分遣队尚未匹配到具名规则，未核实不代表没有团策。" if partial else None,
    )
    return answer, "\n".join([lede, *lines])


def _requested_faction(question):
    if len(question) > 150:
        return None
    text = " ".join(unicodedata.normalize("NFKC", question).casefold().split()).rstrip("?!.。")
    for pattern in _EN_REQUESTS:
        if match := pattern.fullmatch(text):
            return _key(match[1])
    if match := _REQUEST.fullmatch(_key(text)):
        return match["faction"]
    return None


def detachment_answer(question, db_path):
    requested = _requested_faction(question)
    if not requested or not db_path.is_file():
        return None
    try:
        with closing(read_only(db_path)) as conn:
            subject = _subject(conn, requested)
            if not subject:
                return None
            faction, label, slug = subject
            publication = catalogue(conn, faction, faction_slug=slug)
            if not publication or not publication.detachments:
                return None
            return _render(publication, label, _rule_names(conn, publication))
    except sqlite3.OperationalError as error:
        if str(error).startswith(("no such table:", "no such column:")):
            return None
        raise
