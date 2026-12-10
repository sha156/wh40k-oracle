"""Recognize the asked clause of a bounded English or Chinese rules question.

Each accepted form binds an actor or affected attacks to a supported predicate.
Temporal and conditional adjuncts supply context without licensing a ruling.
"""
import re


_EN_ACTOR = r"(?:i|we|(?:(?:the|a|one|each|my|our) )?(?:ranged|melee|shooting|attacking) (?:weapons?|units?|models?|players?)|(?:a|my|the) guns?)"
_EN_QUESTION = r"(?:(?:when|at what point) )?(?:can|could|may|must|should|do|does) "
_EN_TARGETS = r"(?:a |the |its |their |new |next |different |two |multiple |all |ranged |weapon )*targets?"
_EN_SELECT = (
    rf"(?:select|pick|choose|declare|assign|switch|change|nominate) {_EN_TARGETS}"
    r"(?: for (?:a|the|its|all selected|my) (?:ranged |melee )?weapons?)?"
    r"|target (?:one|two|multiple) enemy (?:units|squads)"
    r"|pick (?:separate|different) enemy (?:units|squads) as targets"
    r" for a single (?:ranged|melee) weapon(?: with a \d+)?"
    rf"|(?:allocate|split|divide) (?:its |my )?attacks(?: (?:across|between) {_EN_TARGETS})?"
    r"|(?:retarget|re-target)"
    r"|redirect (?:a|the|my|its) (?:ranged |melee )?weapon"
    r" to (?:a|another|one) (?:different |new )?enemy (?:unit|squad)"
)
_EN_WAIT = (
    r"wait until (?:its|my|the) first (?:hit|attack) roll (?:comes up|is resolved)"
    r" before declaring where (?:its|my|the) other weapon is aimed"
)
_EN_TIME_WORD = r"(?:after|before|once|following|if)"
_EN_LEADING_TIME = re.compile(rf"^{_EN_TIME_WORD} (?P<event>[^,;!?]+),\s*", re.I)
_EN_TRAILING_TIME = re.compile(rf" {_EN_TIME_WORD} (?P<event>[^,;!?]+)$", re.I)
_EN_IMPLICIT_EVENT = re.compile(r"(?:rolling(?: (?:attack dice|for the first (?:ranged |melee )?weapon))?|determining casualties)", re.I)
_EN_EXPLICIT_EVENT = re.compile(
    r"(?:the |an? |my |our |its |their |your |i |we |it )"
    r"(?:(?!(?:and|or)\b)[\w’'-]+ )*[\w’'-]+", re.I,
)
_EN_RESOLUTION = re.compile(r"^in resolve attacks,\s*", re.I)
_EN_ALTERNATIVE = re.compile(r",?\s+or can (?:i|we) pick as (?:i|we) go$", re.I)
_EN_ATTACKS = (
    r"(?:(?:the|its|any|a (?:ranged|melee) weapon['’]s) )?"
    r"(?:(?:leftover|remaining|pending|unresolved|excess) )?(?:ranged |melee )?attacks"
)
_EN_LOSS = re.compile(
    rf"(?:can|could|may|will) {_EN_ATTACKS} "
    r"(?:spill over|carry over|be (?:reassigned|redirected|transferred)(?: to (?:another|a different) (?:unit|target))?)"
    rf"|(?:are|will) {_EN_ATTACKS} (?:be )?lost", re.I,
)
_EN_DESTROYED = re.compile(
    r"(?:it|the unit|(?:the|a) (?:target|targeted enemy) (?:unit|squad))"
    r" (?:is|was|has been) (?:wiped out|destroyed)", re.I,
)
_EN_QUOTED_RULING = re.compile(
    r"^(?:my|the) opponent (?:says|claims) (.+)\.\s+does the (?:shooting|fighting) sequence permit that$", re.I,
)
_EN_STATEMENT = re.compile(rf"{_EN_ACTOR} (?:can|may) (?P<predicate>.+)", re.I)
_EN_TARGET_QUESTION = re.compile(rf"{_EN_QUESTION}{_EN_ACTOR} (?P<predicate>.+)", re.I)
_EN_TARGET_PREDICATE = re.compile(rf"{_EN_SELECT}|{_EN_WAIT}", re.I)
_EN_PASSIVE_SELECT = re.compile(rf"when (?:are|must) {_EN_TARGETS} (?:be )?(?:declared|selected|chosen)", re.I)


def _english_event(event: str) -> bool:
    return bool(_EN_IMPLICIT_EVENT.fullmatch(event) or _EN_EXPLICIT_EVENT.fullmatch(event))


def _english_rule(question: str) -> str | None:
    if quoted := _EN_QUOTED_RULING.fullmatch(question):
        question = quoted[1]
        target_question = _EN_STATEMENT
    else:
        target_question = _EN_TARGET_QUESTION
    clause = _EN_RESOLUTION.sub("", question)
    events = []
    if leading := _EN_LEADING_TIME.match(clause):
        if not _english_event(leading["event"]):
            return None
        events.append(leading["event"])
        clause = clause[leading.end():]
    clause = _EN_ALTERNATIVE.sub("", clause)
    # Try the complete predicate first because a verb can govern a complement
    # introduced by a word such as "before".
    if (asked := target_question.fullmatch(clause)) and _EN_TARGET_PREDICATE.fullmatch(asked["predicate"]):
        return "targets"
    temporal = _EN_TRAILING_TIME.search(clause)
    if temporal and _english_event(temporal["event"]):
        events.append(temporal["event"])
        clause = clause[:temporal.start()]
    if _EN_LOSS.fullmatch(clause) and any(_EN_DESTROYED.fullmatch(event) for event in events):
        return "loss"
    if _EN_PASSIVE_SELECT.fullmatch(clause):
        return "targets"
    if (asked := target_question.fullmatch(clause)) and _EN_TARGET_PREDICATE.fullmatch(asked["predicate"]):
        return "targets"
    return None


_ZH_SENTENCES = re.compile(r"[。！.!]\s*")
_ZH_MODAL = r"(?:能不能|可不可以|是否可以|可以|还能|能|可否|何时|什么时候)"
_ZH_ACTOR = r"(?:(?:我(?:们)?(?:的)?|同一件|一件|每件)?(?:远程|近战)(?:武器|单位)|射击方|攻击方|我(?:们)?)"
_ZH_ASK = re.compile(rf"^(?P<actor>{_ZH_ACTOR})?{_ZH_MODAL}(?P<predicate>.+?)(?:吗|呢)?$")
_ZH_TIME_END = r"(?:之后|以后|之前|后|前|时)"
_ZH_COMBAT_SETUP = re.compile(r"(?:用(?:远程|近战)武器时|(?:同一件|一件)近战武器要攻击(?:两个|多个)目标单位)")
_ZH_SETUP = re.compile(rf"(?:[^？?]+{_ZH_TIME_END}|等.+)")
_ZH_BACKGROUND = re.compile(r"(?:(?:11\s*版里)?我(?:的)?(?:小队|单位)想分火|(?:两个|多个)敌方单位都在射程内)")
_ZH_ATTACHED_TIME = re.compile(
    rf"^(?P<actor>{_ZH_ACTOR})(?:在|选定|选择|指定).+?{_ZH_TIME_END}(?={_ZH_MODAL})"
)
_ZH_INNER_TIME = re.compile(rf"^(?:在.+?{_ZH_TIME_END}(?:才|再)?|等.+(?:才|再))")
_ZH_TARGET = re.compile(
    r"(?:(?:给(?:一件|同一件)?(?:远程|近战)武器)?(?:重新)?(?:改选|换|更换|选定|选择|指定)(?:新的|另一个)?目标"
    r"|分配攻击(?:次数)?|决定其余武器打谁|声明(?:下一把|另一把)武器的(?:瞄准对象|目标))"
)
_ZH_SPLIT_ORDER = re.compile(
    r"^是先给(?:全队|所有模型)选好(?:枪|武器)和各自的目标再掷攻击骰[，,]\s*还是可以边打边选$"
)
_ZH_LOSS = re.compile(
    rf"(?:它还没处理的攻击骰怎么算|(?:多出来的攻击|(?:剩余|未结算|多余)的?攻击)"
    rf"(?:{_ZH_MODAL}|会)(?:改打另一个|转给另一(?:个单位|支部队)|重新分配|丢失))(?:吗|呢)?"
)
_ZH_DESTROYED = re.compile(r"(?:目标|敌方单位|敌方小队).*(?:全灭|消灭|摧毁)|打光.*(?:目标|敌方单位|敌方小队)")


def _chinese_rule(question: str) -> str | None:
    *background, clause = _ZH_SENTENCES.split(question)
    if any(not _ZH_BACKGROUND.fullmatch(part.strip()) for part in background):
        return None
    clause = clause.strip()
    if _ZH_SPLIT_ORDER.fullmatch(clause):
        return "targets"
    *context, asked = re.split(r"[，,]", clause)
    context = [part.strip() for part in context]
    asked = asked.strip()
    if len(context) == 1 and _ZH_LOSS.fullmatch(asked) and _ZH_DESTROYED.search(context[0]):
        return "loss"
    if any(not (_ZH_SETUP.fullmatch(part) or _ZH_COMBAT_SETUP.fullmatch(part)) for part in context):
        return None
    if match := _ZH_ASK.fullmatch(_ZH_ATTACHED_TIME.sub(r"\g<actor>", asked)):
        if context and not (match["actor"] or _ZH_COMBAT_SETUP.fullmatch(context[-1])):
            return None
        predicate = _ZH_INNER_TIME.sub("", match["predicate"])
        if _ZH_TARGET.fullmatch(predicate):
            return "targets"
    return None


def asked_rule(question: str) -> str | None:
    """Return the supported predicate for the whole question part, if recognized."""
    if re.search(r"[\u3400-\u9fff]", question):
        return _chinese_rule(question)
    return _english_rule(question)
