"""Opt-in rulings with exact Core Rules premises retained on each conclusion."""
from __future__ import annotations

import re
from dataclasses import dataclass

from core_rules_sections import EXCERPT_PAGE_VERIFIED, EXCERPT_TAG, MAX_SECTIONS, parse_heading
from web_api.multipart_rule_evidence import _BOOK, _DATED, _SCOPES
from web_api.procedural_intent import asked_rule
from web_api.procedural_zh import _summary, summarize


_CORE = re.compile(r"\bcore rules\b|核心规则", re.I)
_EDITION = re.compile(r"\b(\d+)(?:st|nd|rd|th)?\s+edition\b|(\d+)\s*版", re.I)
_EXCEPTION = re.compile(
    r"\b(?:abilities|ability|special rules?|charge|stratagem|indirect|assault|sidearms?|close[ ‑-]quarters|extra attacks|"
    r"blast|pistols?|overwatch|engagement range|codex|errata|datasheet|advance|movement|triggers?)\b"
    r"|撤退|能力|技能|特殊规则|冲锋|战略|间接|曲射|突击|近距离射击|近身射击|手枪|爆炸|警戒|阵营|勘误|兵牌|移动|推进|触发", re.I,
)
_CORE_INTRO = re.compile(
    r"^(?:(?:under (?:the )?)?(?:11th edition |current )?core rules\s*[.:,]\s*"
    r"|(?:按照|根据|按)?(?:第?11\s*版)?核心规则(?:[里中][，,]?|[：:，,])\s*)", re.I,
)
_CITATION_REQUEST = re.compile(
    r"please cite (?:the )?(?:core rules|rulebook)(?: pages?)?[.!]?"
    r"|请(?:给|引用|注明|标注)(?:11版)?核心规则(?:的)?页码[。！]?", re.I,
)
_MISSING_TARGETS = "weapon target limits, declaration timing and which unit can be selected at resolution"
_MISSING_SIDEBAR = "whether different weapons can target different units"
_MISSING_MELEE = "when to declare a melee weapon’s allocation across several targets"
_MISSING_DAMAGE = "prior targets and the effect of complete target loss during Inflict Damage"
_MISSING_PHASE = "the applicable shooting or fighting procedure"
_MISSING_ORDER = "the order of resolution against previously selected targets"
_MISSING_ZH = {
    _MISSING_ORDER: "对已选目标结算攻击的顺序",
    _MISSING_TARGETS: "武器的目标数量限制、声明时机及结算时可以选择哪个单位",
    _MISSING_SIDEBAR: "不同武器是否可以选择不同的目标",
    _MISSING_MELEE: "何时声明一件近战武器在多个目标之间的攻击分配",
    _MISSING_DAMAGE: "既定目标及造成伤害时目标单位全灭后如何处理剩余攻击",
    _MISSING_PHASE: "适用的射击或近战攻击流程",
}


@dataclass(frozen=True)
class Scope:
    combat: str
    targets: bool
    loss: bool
    resolution: bool = False

    @property
    def required_sections(self) -> tuple[tuple[str, str], ...]:
        keys = ("04", "04.03") if self.targets or self.resolution or self.loss else ()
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
    inference_zh: str = ""

    def paragraph(self, *, chinese: bool = False) -> str:
        if self.inference_zh:
            spans = (self.span, *self.supporting_spans)
            if not (translated := summarize(self)):
                return "证据不完整，无法确认。" if chinese else "Insufficient verified evidence."
            locations = sorted({(item.section, item.page) for item in spans})
            refs = []
            for section, page in locations:
                physical = 19 if section == "05.04" else page
                locator = f"PDF 第{physical}页" if chinese else f"PDF p. {physical}"
                refs.append(f"§{section} ({locator}) [《{self.span.book}》第{page}页]")
            if chinese:
                combat = {"shooting": "射击", "fighting": "近战"}[self.scope]
                return f"**{combat}·规则应用** {translated} " + "、".join(refs)
            return f"**{self.scope.title()} · Ruling** {self.inference} " + ", ".join(refs)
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
            or _EXCEPTION.search(question)
            or any((english or chinese) != "11" for english, chinese in _EDITION.findall(question))):
        return None
    scopes = [scope for scope, pattern in _SCOPES.items() if re.search(pattern, question, re.I)]
    if len(scopes) != 1:
        return None
    if re.search(rf"(?:\b(?:not|without|except)\s+|而非|不是)(?:{_SCOPES[scopes[0]]})", question, re.I):
        return None

    targets = loss = resolution = False
    *parts, tail = re.split(r"[?？]", _CORE_INTRO.sub("", question.strip()))
    if tail.strip() and not _CITATION_REQUEST.fullmatch(tail.strip()):
        return None
    for part in parts:
        rule = asked_rule(part.strip())
        if rule == "loss" and not targets and re.search(r"\bit (?:is|was|has been)\b", part, re.I):
            return None
        if rule == "targets" and re.search(r"\ballocate (?:my |its )?attacks\s*$|分配攻击(?:次数)?[吗呢]?$", part, re.I):
            if not re.search(r"\b(?:targets?|enemy units)\b|目标|近战武器|主动玩家", part, re.I):
                return None
        if rule is None:
            return None
        targets |= rule == "targets"
        loss |= rule == "loss"
        resolution |= rule == "resolution"
    return Scope(scopes[0], targets, loss, resolution) if parts else None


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
    if scope.combat not in _SCOPES or not scope.required_sections:
        return Procedure((), (_MISSING_PHASE,))
    sources = set()
    for row in blocks:
        if (not isinstance(row, dict) or type(row.get("page")) is not int
                or not all(isinstance(row.get(key), str) and row[key].strip()
                           for key in ("book", "source", "heading", EXCERPT_TAG, "text"))
                or row.get("edition", "11") != "11" or row.get("layer", "rules") != "rules"
                or row.get("status") == "historical" or row.get(EXCERPT_PAGE_VERIFIED, True) is not True):
            return Procedure((), (_MISSING_PHASE,))
        heading = parse_heading(row["heading"])
        if not heading or heading[1] != row[EXCERPT_TAG] or heading[3]:
            return Procedure((), (_MISSING_PHASE,))
        sources.add((row["book"], row["source"]))
    if len(sources) != 1:
        return Procedure((), (_MISSING_PHASE,))
    rulings: list[Ruling] = []
    missing: list[str] = []

    def span(row):
        return Span(row["book"], row["source"], row["page"], row[EXCERPT_TAG], row["text"])

    def add(row, phase, subject, english, chinese, supports):
        rulings.append(Ruling(phase, scope.combat, subject, span(row), english,
                              tuple(span(support) for support in supports), chinese))

    def unique(predicate):
        matches = [row for row in blocks if predicate(row)]
        return matches[0] if len(matches) == 1 else None

    # Reuse the reviewed text/page/source fingerprints, including the complete
    # Other Attacks continuation; a step title alone cannot attest the order.
    def reviewed(key, predicate):
        row = unique(lambda item: item[EXCERPT_TAG] == key and predicate(item))
        return row if row and _summary(span(row)) else None

    order = reviewed("04", lambda row: _ORDER.fullmatch(row["text"]))
    selection = reviewed("04", lambda row: _SELECT.fullmatch(row["text"]))
    opening = reviewed("04.03", lambda row: _RESOLVE.fullmatch(row["heading"]) and _START.fullmatch(row["text"]))
    later = reviewed("04.03", lambda row: _RESOLVE.fullmatch(row["heading"])
                     and row["text"].startswith("3. **Resolve Attack Dice**"))
    if not (order and selection and opening and later and _PRIOR.search(opening["text"])
            and re.findall(r"^\d+\. ([A-Z ]+)$", order["text"], re.M)
            == ["SELECT WEAPONS", "SELECT TARGETS", "RESOLVE ATTACKS"]):
        if scope.targets:
            missing.append(_MISSING_TARGETS)
        if scope.resolution:
            missing.append(_MISSING_ORDER)
        if scope.loss:
            missing.append(_MISSING_DAMAGE)
        return Procedure((), tuple(missing))

    if scope.targets:
        sidebar = reviewed("04", lambda row: _SIDEBAR.fullmatch(row["text"]))
        melee = reviewed("04.03", lambda row: _RESOLVE.fullmatch(row["heading"]) and _MELEE.fullmatch(row["text"]))
        if not sidebar:
            missing.append(_MISSING_SIDEBAR)
        if not melee:
            missing.append(_MISSING_MELEE)
        if not missing:
            english = ("Choose targets for the whole unit before rolling attack dice or resolving any of its attacks. "
                       "No model can wait for earlier results to choose or change targets. "
                       "Choosing which declared target to resolve first can wait until resolution. "
                       "Different weapons can target different units. ")
            chinese = ("掷攻击骰或结算本单位的任何攻击前，须为整个单位选好目标。不能等先前攻击有了结果再选或改选目标。"
                       "先处理哪个已选目标，可以到结算时再决定。不同武器可以选择不同单位。")
            if scope.combat == "shooting":
                english += "Each ranged weapon targets one unit. A weapon left without a target does not attack."
                chinese += "每件远程武器只能选一个目标单位，未选目标的武器不进行攻击。"
            else:
                english += ("Each melee weapon can target one or more units engaged with its bearer, up to its "
                            "A characteristic. Declare the split when selecting targets, at least one attack per target.")
                chinese += ("每件近战武器可选一个或多个与持有者交战的单位，数量不超过其 A 属性。"
                            "若分配给多个目标，选目标时就须声明各分几次攻击，每个目标至少一次。")
            add(selection, "Select Targets", "per selected weapon", english, chinese,
                (order, sidebar, melee, opening, later))

    if scope.resolution:
        add(later, "Resolve Attacks", "previously targeted enemy units",
            "At resolution, the active player chooses which declared target to resolve first. Finish this unit’s "
            "attacks against that target before choosing another declared target with attacks pending. "
            "Do not alternate or switch back.",
            "活跃玩家从已选目标中选择先结算哪一个。先结清本单位对该目标的攻击，再选另一个还有攻击待结算的既定目标。不能交替结算或中途切换后再返回。",
            (order, selection, opening))

    if scope.loss:
        damage = reviewed("05.04", lambda row: _DAMAGE.fullmatch(row["heading"])
                        and _EXCESS_LOSS.search(row["text"]))
        if damage:
            add(damage, "Inflict Damage", "excess attacks against the target unit",
                "If every model in the target unit is destroyed during Inflict Damage, excess attacks committed "
                "to that unit are lost, not redirected. Resolve attacks already committed to other units against "
                "their original targets.",
                "在造成伤害时，若目标单位的所有模型都被摧毁，已分给该单位的多余攻击就会丢失，不能转移。已分给其他单位的攻击仍对原定目标结算。",
                (order, selection, opening, later))
        else:
            missing.append(_MISSING_DAMAGE)
    return Procedure(() if missing else tuple(rulings), tuple(missing))
