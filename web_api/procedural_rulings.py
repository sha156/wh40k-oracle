"""Opt-in extractive synthesis for current Core Rules attack timing.

The grammar recognizes complete instructions by their role in the procedure.
Source words, quantities, conditions and actors remain in the rendered spans.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from core_rules_sections import EXCERPT_PAGE_VERIFIED, EXCERPT_TAG, MAX_SECTIONS, parse_heading
from web_api.multipart_rule_evidence import _BOOK, _DATED, _SCOPES
from web_api.procedural_zh import summarize


_CORE = re.compile(r"\bcore rules\b|核心规则", re.I)
_EDITION = re.compile(r"\b(\d+)(?:st|nd|rd|th)?\s+edition\b|(\d+)\s*版", re.I)
_EXCEPTION = re.compile(
    r"\b(?:charge|stratagem|indirect|assault|sidearms?|close[ ‑-]quarters|extra attacks|"
    r"blast|pistols?|overwatch|engagement range|codex|errata|datasheet|advance|movement|triggers?)\b"
    r"|冲锋|战略|间接|曲射|突击|近距离射击|近身射击|手枪|爆炸|警戒|阵营|勘误|兵牌|移动|推进|触发", re.I,
)
_SAVE_STEP = re.compile(
    r"\b(?:sav(?:e|ing)\s+(?:rolls?|throws?)|roll(?:s|ing|ed)?\s+(?:\w+\s+)?saves?)\b"
    r"|豁免(?:掷骰|骰)|(?:掷|投)(?:掷)?豁免", re.I,
)
_CITATION_REQUEST = re.compile(
    r"please cite (?:the )?(?:core rules|rulebook)(?: pages?)?[.!]?"
    r"|请(?:给|引用|注明|标注)(?:11版)?核心规则(?:的)?页码[。！]?", re.I,
)
_TARGET = re.compile(r"\b(?:target\w*|split fire|aim\w*|redirect\w*)\b|目标|打谁|分火|瞄准|选敌|改打", re.I)
_TIMING = re.compile(
    r"\b(?:select\w*|declar\w*|pick|assign\w*|before|after|when|roll\w*|"
    r"resolv\w*|allocat\w*|multiple|separate|different|two)\b|选|声明|掷|分配|结算|不同|两个", re.I,
)
_LOSS = re.compile(
    r"\b(?:wip\w*|destroy\w*|excess|surplus|leftover|pending|spill\w*)\b|全灭|打光|消灭|多余|剩余|溢出", re.I,
)
_ATTACKS = re.compile(r"\b(?:attack\w*|dice|weapon\w*|ranged)\b|攻击|射击|武器|骰", re.I)
_MISSING_TARGETS = "weapon target limits, declaration timing and which unit can be selected at resolution"
_MISSING_SIDEBAR = "whether different weapons can target different units"
_MISSING_MELEE = "when to declare a melee weapon’s allocation across several targets"
_MISSING_DAMAGE = "what happens to excess attacks during Inflict Damage"
_MISSING_ZH = {
    _MISSING_TARGETS: "武器的目标数量限制、声明时机及结算时可以选择哪个单位",
    _MISSING_SIDEBAR: "不同武器是否可以选择不同的目标",
    _MISSING_MELEE: "何时声明一件近战武器在多个目标之间的攻击分配",
    _MISSING_DAMAGE: "造成伤害步骤中多余攻击如何处理",
}


@dataclass(frozen=True)
class Scope:
    combat: str
    targets: bool
    loss: bool

    @property
    def required_sections(self) -> tuple[tuple[str, str], ...]:
        keys = ("04", "04.03") if self.targets else ()
        if self.loss:
            keys += ("05.04",)
        return tuple((_BOOK, key) for key in keys)


@dataclass(frozen=True)
class Span:
    book: str
    source: str
    page: int
    section: str
    text: str


@dataclass(frozen=True)
class Ruling:
    phase: str
    scope: str
    subject: str
    span: Span
    inference: str = ""
    supporting_spans: tuple[Span, ...] = ()

    def paragraph(self, *, chinese: bool = False) -> str:
        title = " · ".join(filter(None, (self.phase, self.scope, self.subject)))
        pages = dict.fromkeys((span.book, span.page) for span in (self.span, *self.supporting_spans))
        refs = "".join(f"[《{book}》第{page}页]" for book, page in pages)
        summary = f"{self.inference} " if self.inference else ""
        paragraph = f"**{title}**\n{summary}{self.span.text} {refs}"
        if chinese:
            if translated := summarize(self):
                return f"**中文规则摘要** {translated} {refs}\n{paragraph}"
            return f"**此条仅有已核实的英文证据。**\n{paragraph}"
        return paragraph


@dataclass(frozen=True)
class Procedure:
    rulings: tuple[Ruling, ...]
    missing: tuple[str, ...]

    def paragraphs(self, *, chinese: bool = False) -> list[str]:
        paragraphs = [ruling.paragraph(chinese=chinese) for ruling in self.rulings]
        if self.missing:
            if chinese:
                paragraphs.append("检索到的规则未能确认以下事项。\n"
                                  + "\n".join(f"- {_MISSING_ZH[point]}" for point in self.missing))
            else:
                paragraphs.append("The retrieved instructions leave the following unconfirmed.\n"
                                  + "\n".join(f"- {point}" for point in self.missing))
        return paragraphs


def procedure_scope(question: str) -> Scope | None:
    if (len(question) > 600 or not _CORE.search(question) or _DATED.search(question)
            or _EXCEPTION.search(question) or _SAVE_STEP.search(question)
            or any((english or chinese) != "11" for english, chinese in _EDITION.findall(question))):
        return None
    scopes = [scope for scope, pattern in _SCOPES.items() if re.search(pattern, question, re.I)]
    if len(scopes) != 1:
        return None
    if re.search(rf"(?:\b(?:not|without|except)\s+|而非|不是)(?:{_SCOPES[scopes[0]]})", question, re.I):
        return None

    targets = loss = False
    *parts, tail = re.split(r"[?？]", question)
    if tail.strip() and not _CITATION_REQUEST.fullmatch(tail.strip()):
        return None
    for part in parts:
        if _LOSS.search(part) and _ATTACKS.search(part):
            loss = True
        elif _TARGET.search(part) and _TIMING.search(part):
            targets = True
        else:
            return None
    return Scope(scopes[0], targets, loss) if targets or loss else None


_ORDER = re.compile(r"^#{1,6} MAKING ATTACKS\n[^\n]+:\n(?:\d+\. [A-Z ]+\n)*\d+\. [A-Z ]+$")
_SELECT = re.compile(r"^\*\*\d+\. SELECT TARGETS\*\*: [^\n]+:\n(?P<scopes>- WHILE .+)$", re.S)
_SIDEBAR = re.compile(r"^\*\*SELECTING TARGETS\*\*: When (?:shooting|fighting).+\.$")
_MELEE = re.compile(r"^\*\*SPLITTING MELEE ATTACKS\*\*\nWhile selecting targets, .+\.$")
_RESOLVE = re.compile(r"^#{1,6} \d+\. RESOLVE ATTACKS \d+\.\d+$")
_START = re.compile(r"^1\. \*\*Select Enemy Unit\*\*: [^.\n]+\.(?=\n|$)")
_DAMAGE = re.compile(r"^#{1,6} \d+\. INFLICT DAMAGE \d+\.\d+$")
_SHOOT = re.compile(r"^\*\*\d+\. SHOOT \d+\.\d+\*\*$")
_PRIOR = re.compile(r"\bSelect one of the [^.]+ targeted by [^.]+\.$")
_EXCESS_LOSS = re.compile(r"\buntil .+? or all models in the target unit are destroyed [–—-] "
                          r"in the latter case, (?:any )?excess attacks are lost\.$")


def select_blocks(heading: str, blocks: list[str]) -> list[str]:
    """Return only blocks in recognized roles within an already retrieved section."""
    if _DAMAGE.fullmatch(heading) or _SHOOT.fullmatch(heading):
        return blocks[:1]
    if _RESOLVE.fullmatch(heading):
        selected = [match[0] for block in blocks if (match := _START.match(block))]
        selected += [block for block in blocks if block.startswith("3. **Resolve Attack Dice**")
                     or _MELEE.fullmatch(block)]
        return selected
    parsed = parse_heading(heading)
    if parsed and "." not in parsed[1]:
        return [block for block in blocks if any(pattern.fullmatch(block)
                                                 for pattern in (_ORDER, _SELECT, _SIDEBAR))]
    return []


def section_anchors(result: dict) -> list[dict]:
    if not result.get("found") or result.get("error") or result.get("partial"):
        return []
    eligible = [row for row in result.get("passages", [])
                if isinstance(row, dict) and row.get("book") == _BOOK and row.get("layer") == "rules"
                and row.get("edition") == "11" and row.get("status") != "historical"
                and row.get(EXCERPT_PAGE_VERIFIED) is True and isinstance(row.get(EXCERPT_TAG), str)
                and type(row.get("page")) is int and row["page"] > 0
                and isinstance(row.get("source"), str) and row["source"]
                and isinstance(row.get("text"), str) and row["text"].strip()]
    return eligible if len(eligible) <= MAX_SECTIONS else []


def derive_procedure(scope: Scope, blocks: list[dict]) -> Procedure:
    rulings: list[Ruling] = []
    missing: list[str] = []

    def span(row):
        return Span(row["book"], row["source"], row["page"], row[EXCERPT_TAG], row["text"])

    def add(row, phase, subject="", combat="", inference="", supports=()):
        rulings.append(Ruling(phase, combat, subject, span(row), inference,
                              tuple(span(support) for support in supports)))

    def unique(predicate):
        matches = [row for row in blocks if predicate(row)]
        return matches[0] if len(matches) == 1 else None

    if scope.targets:
        order = unique(lambda row: _ORDER.fullmatch(row["text"]))
        selection = unique(lambda row: _SELECT.fullmatch(row["text"]))
        opening = unique(lambda row: _RESOLVE.fullmatch(row["heading"]) and _START.fullmatch(row["text"]))
        later = unique(lambda row: _RESOLVE.fullmatch(row["heading"])
                       and row["text"].startswith("3. **Resolve Attack Dice**"))

        if (order and selection and opening and later
                and order[EXCERPT_TAG] == selection[EXCERPT_TAG] == opening[EXCERPT_TAG].partition(".")[0]
                and opening[EXCERPT_TAG] == later[EXCERPT_TAG]
                and _PRIOR.search(opening["text"])
                and re.findall(r"^\d+\. ([A-Z ]+)$", order["text"], re.M)
                == ["SELECT WEAPONS", "SELECT TARGETS", "RESOLVE ATTACKS"]):
            add(order, "Making Attacks", "active player per attacking unit", scope.combat)
            add(selection, "Select Targets", "per selected weapon")
            sidebar = unique(lambda row: row[EXCERPT_TAG] == selection[EXCERPT_TAG]
                             and _SIDEBAR.fullmatch(row["text"]))
            if sidebar:
                add(sidebar, "Select Targets", "different weapons in the attacking unit")
            else:
                missing.append(_MISSING_SIDEBAR)
            melee = unique(lambda row: row[EXCERPT_TAG] == opening[EXCERPT_TAG]
                           and _MELEE.fullmatch(row["text"]))
            if melee:
                add(melee, "Select Targets", "per melee weapon targeting multiple units", combat="fighting")
            else:
                missing.append(_MISSING_MELEE)
            add(opening, "Resolve Attacks", "previously targeted enemy unit",
                inference="Choose weapons and declare their targets before rolling attack dice.",
                supports=(order, later))
            add(later, "Resolve Attacks")
            shoot = unique(lambda row: _SHOOT.fullmatch(row["heading"]))
            if shoot and scope.combat == "shooting":
                add(shoot, "Shooting Phase", "unit eligibility")
        else:
            missing.append(_MISSING_TARGETS)

    if scope.loss:
        damage = unique(lambda row: _DAMAGE.fullmatch(row["heading"])
                        and _EXCESS_LOSS.search(row["text"]))
        if damage:
            add(damage, "Inflict Damage", "excess attacks against the target unit",
                inference="If the target unit is wiped out at this step, its excess attacks cannot be reassigned.")
        else:
            missing.append(_MISSING_DAMAGE)
    return Procedure(tuple(rulings), tuple(missing))
