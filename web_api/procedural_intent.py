"""Recognize the asked clause of a bounded English or Chinese rules question.

Each accepted form binds an actor or affected attacks to a supported predicate.
Temporal and conditional adjuncts supply context without licensing a ruling.
"""
import re


_EN_ACTOR = r"(?:i|we|the active player|the attacker|my opponent|my unit|(?:(?:the|a|one|each|my|our|different|a single) )?(?:ranged|melee|shooting|attacking) (?:weapons?|units?|models?|players?)|(?:a|my|the) guns?)"
_EN_QUESTION = r"(?:(?:when|at what point) )?(?:can|could|may|must|should|do|does) "
_EN_TARGETS = r"(?:a |the |its |their |new |next |different |two |multiple |all |ranged |weapon )*targets?"
_EN_SELECT = (
    rf"(?:select|pick|choose|declare|assign|switch|change|nominate) {_EN_TARGETS}"
    r"(?: for (?:a|the|its|each|all selected|my) (?:ranged |melee )?weapons?)?"
    r"|target (?:one|two|multiple|different|separate) enemy (?:units?|squads?)"
    r"|pick (?:separate|different) enemy (?:units|squads) as targets"
    r" for a single (?:ranged|melee) weapon(?: with a \d+)?"
    rf"|(?:allocate|split|divide) (?:its |my )?attacks(?: (?:across|between) (?:{_EN_TARGETS}|(?:two|multiple|different) enemy units))?"
    r"|declare how many attacks (?:go|are allocated) to each (?:target|unit)"
    r"|(?:retarget|re-target)"
    r"|redirect (?:a|the|my|its) (?:ranged |melee )?weapon"
    r" to (?:a|another|one) (?:different |new )?enemy (?:unit|squad)"
)
_EN_WAIT = (
    r"wait until (?:its|my|the) first (?:hit|attack) roll (?:comes up|is resolved)"
    r" before declaring where (?:its|my|the) other weapon is aimed"
)
_EN_TIME_WORD = r"(?P<relation>after|before|once|following|if)"
_EN_LEADING_TIME = re.compile(rf"^{_EN_TIME_WORD} (?P<event>[^,;!?]+),\s*", re.I)
_EN_TRAILING_TIME = re.compile(rf" {_EN_TIME_WORD} (?P<event>[^,;!?]+)$", re.I)
_EN_IMPLICIT_EVENT = re.compile(r"(?:rolling(?: (?:(?:any |the )?(?:attack )?dice|for the first (?:ranged |melee )?weapon))?|determining casualties)", re.I)
_EN_EXPLICIT_EVENT = re.compile(
    r"(?:the |an? |my |our |its |their |your |i |we |it )"
    r"(?:(?!(?:and|or)\b)[\w’'-]+ )*[\w’'-]+", re.I,
)
_EN_RESOLUTION = re.compile(r"^in resolve attacks,\s*", re.I)
_EN_ALTERNATIVE = re.compile(r",?\s+or can (?:i|we) pick as (?:i|we) go$", re.I)
_EN_ATTACKS = (
    r"(?:(?:the|its|my|any|a (?:ranged|melee) weapon['’]s) )?"
    r"(?:(?:leftover|remaining|pending|unresolved|excess|outstanding) )?(?:ranged |melee )?attacks"
)
_EN_LOSS = re.compile(
    rf"(?:can|could|may|will) {_EN_ATTACKS} "
    r"(?:spill over|carry over|be (?:reassigned|redirected|transferred)(?: to (?:another|a different) (?:unit|target))?)"
    rf"|what happens to {_EN_ATTACKS}"
    rf"|(?:can|may|could) (?:i|we|the attacker) (?:redirect|reassign|transfer) {_EN_ATTACKS}"
    r"(?: to (?:another|a different) (?:unit|target))?"
    rf"|(?:are|will) {_EN_ATTACKS} (?:be )?lost", re.I,
)
_EN_TARGET_UNIT = r"(?:the|a) (?:target|targeted enemy) (?:unit|squad)"
_EN_DESTROYED = re.compile(
    rf"(?:(?:it|the unit|{_EN_TARGET_UNIT}|(?:every|the last|the final) model in {_EN_TARGET_UNIT}) (?:is|was|has been)"
    rf"|all models in {_EN_TARGET_UNIT} (?:are|were|have been)) (?:wiped out|destroyed)", re.I,
)
_EN_QUOTED_RULING = re.compile(
    r"^(?:my|the) opponent (?:says|claims) (.+)\.\s+does the (?:shooting|fighting) sequence permit that$", re.I,
)
_EN_STATEMENT = re.compile(rf"{_EN_ACTOR} (?:can|may) (?P<predicate>.+)", re.I)
_EN_TARGET_QUESTION = re.compile(rf"{_EN_QUESTION}{_EN_ACTOR} (?P<predicate>.+)", re.I)
_EN_TARGET_PREDICATE = re.compile(rf"{_EN_SELECT}|{_EN_WAIT}", re.I)
_EN_PASSIVE_SELECT = re.compile(rf"when (?:are|must) {_EN_TARGETS} (?:be )?(?:declared|selected|chosen)", re.I)


def _english_event(event: str) -> bool:
    return bool(_EN_IMPLICIT_EVENT.fullmatch(event) or (
        _EN_EXPLICIT_EVENT.fullmatch(event) and re.search(
            r"\b(?:rolls?|rolled|dice|saves?|saving throws?|armou?r (?:tests?|checks?)|casualties|attacks?|weapons?)\b",
            event, re.I)))


def _english_loss(event: re.Match) -> str | None:
    # The loss ruling starts when the whole target is gone, not before then.
    if event["relation"].lower() in ("if", "after", "once", "following") and _EN_DESTROYED.fullmatch(event["event"]):
        return "loss"
    return None


def _english_rule(question: str) -> str | None:
    if quoted := _EN_QUOTED_RULING.fullmatch(question):
        question = quoted[1]
        target_question = _EN_STATEMENT
    else:
        target_question = _EN_TARGET_QUESTION
    clause = _EN_RESOLUTION.sub("", question)
    if re.fullmatch(rf"how many (?:targets|enemy units) can {_EN_ACTOR} (?:select|target|choose)", clause, re.I):
        return "targets"
    clause = re.sub(rf"^((?:when )?do(?:es)? {_EN_ACTOR}) (?:have|need) to ", r"\1 ", clause, flags=re.I)
    leading = _EN_LEADING_TIME.match(clause)
    if leading:
        clause = clause[leading.end():]
        if _EN_LOSS.fullmatch(clause):
            return _english_loss(leading)
        if not _english_event(leading["event"]):
            return None
    clause = _EN_ALTERNATIVE.sub("", clause)
    # Try the complete predicate first because a verb can govern a complement
    # introduced by a word such as "before".
    if (asked := target_question.fullmatch(clause)) and _EN_TARGET_PREDICATE.fullmatch(asked["predicate"]):
        return "targets"
    temporal = _EN_TRAILING_TIME.search(clause)
    if temporal:
        main_clause = clause[:temporal.start()]
        if leading is None and _EN_LOSS.fullmatch(main_clause):
            return _english_loss(temporal)
        if _english_event(temporal["event"]):
            clause = main_clause
    if _EN_PASSIVE_SELECT.fullmatch(clause):
        return "targets"
    if (asked := target_question.fullmatch(clause)) and _EN_TARGET_PREDICATE.fullmatch(asked["predicate"]):
        return "targets"
    return None


_ZH_SENTENCES = re.compile(r"[。！.!]\s*")
_ZH_MODAL = r"(?:能不能|可不可以|是否可以|可以|还能|能否|能|可否|何时|什么时候|是否必须|必须|需要)"
_ZH_ACTOR = r"(?:(?:我(?:们)?(?:的)?|同一件|一件|每件)?(?:远程|近战)(?:武器|单位)|不同(?:的)?武器|主动玩家|活跃玩家|射击方|攻击方|我(?:们)?)"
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
    r"(?:(?:给(?:一件|同一件)?(?:远程|近战)武器)?(?:先|重新)?(?:声明|改选|换|更换|选定|选择|指定|选)(?:新的|另一个|不同的?|几个|多少个?|多个|所有)?目标(?:单位)?(?:再掷(?:攻击)?骰)?"
    r"|分配攻击(?:次数)?|决定其余武器打谁|声明(?:下一把|另一把)武器的(?:瞄准对象|目标))"
)
_ZH_SPLIT_ORDER = re.compile(
    r"^是先给(?:全队|所有模型)选好(?:枪|武器)和各自的目标再掷攻击骰[，,]\s*还是可以边打边选$"
)
_ZH_LOSS = re.compile(
    rf"(?:(?:剩下|剩余|未结算)的?攻击(?:怎么办|如何处理|怎么处理)|(?:{_ZH_MODAL})[把将](?:剩余|剩下|未结算)的?攻击(?:转给|转移给|改打)另一(?:个单位|支部队)|它还没处理的攻击骰怎么算|(?:多出来的攻击|(?:剩余|未结算|多余)的?攻击)"
    rf"(?:{_ZH_MODAL}|会)(?:改打另一个|转给另一(?:个单位|支部队)|重新分配|丢失))(?:吗|呢)?"
)
# Bind destruction to the whole target. A mention of a target followed by
# 消灭 is not sufficient: it may be one casualty, a negation or a different object.
_ZH_TARGET_UNIT = r"(?:目标(?:单位|小队)?|敌方(?:单位|小队))"
_ZH_DESTROYED = re.compile(
    r"(?:如果|若|当|在)?(?:(?:射击|近战|远程)(?:阶段|结算)?(?:中|时|的)?)?"
    rf"(?:(?:先选的|选定的|指定的)?{_ZH_TARGET_UNIT}(?:的?(?:所有|全部|最后一[个名])模型)?"
    r"(?:已经|已)?(?:全灭|被(?:全部|完全)?(?:消灭|摧毁))"
    rf"|打光(?:了)?(?:一个|一个完整的|一支)?{_ZH_TARGET_UNIT})"
    r"(?:了)?(?:之后|以后|后|时)?"
)


def _chinese_rule(question: str) -> str | None:
    *background, clause = _ZH_SENTENCES.split(question)
    if any(not _ZH_BACKGROUND.fullmatch(part.strip()) for part in background):
        return None
    clause = clause.strip()
    if re.fullmatch(r"(?:射击|近战)时(?:所有|每件|各个)?(?:武器的)?目标(?:是否)?(?:需要|必须|要)在掷(?:攻击)?骰前(?:同时|全部)?(?:声明|选定)", clause):
        return "targets"
    if _ZH_SPLIT_ORDER.fullmatch(clause):
        return "targets"
    *context, asked = re.split(r"[，,]", clause)
    context = [part.strip() for part in context]
    asked = asked.strip()
    if len(context) == 1 and _ZH_LOSS.fullmatch(asked) and _ZH_DESTROYED.fullmatch(context[0]):
        return "loss"
    if any(not (_ZH_SETUP.fullmatch(part) or _ZH_COMBAT_SETUP.fullmatch(part)) for part in context):
        return None
    if match := _ZH_ASK.fullmatch(_ZH_ATTACHED_TIME.sub(r"\g<actor>", asked)):
        if context and not (match["actor"] or _ZH_COMBAT_SETUP.fullmatch(context[-1])):
            return None
        predicate = _ZH_INNER_TIME.sub("", match["predicate"]).removeprefix("需要")
        if _ZH_TARGET.fullmatch(predicate):
            return "targets"
    return None


# Consume only complete, known setup clauses. A declaration supplies a prior
# target set; a phase or a turn alone does not. Never discard an unknown aside.
_BACKGROUND = re.compile(
    r"(?:in|during) (?:my|our|the|my opponent['’]s) (?:shooting|fight|melee) phase"
    r"|(?:when|while|during) (?:shooting|fighting)|(?:it is|it's|during|in) (?:my|my opponent['’]s) turn"
    r"|(?:my|our|the) (?:unit|squad) (?:is (?:shooting|fighting)|has (?:two|three|several|multiple|\d+) (?:ranged |melee )?weapons)"
    r"|(?:在)?(?:我的?|对手的?|本方的?)?(?:射击|近战|格斗)(?:阶段|时|中)(?:中)?"
    r"|在?(?:我|对手|本方)的回合|(?:我的?|本方的?)?(?:单位|小队)有[两三多二\d]+[把件](?:远程|近战)?武器", re.I,
)
_ASSIGNED = re.compile(
    r"(?:i|we|the attacker|my unit) (?:have |has )?(?:already )?(?:declared|selected|chosen|picked|targeted) "
    r"(?:two|several|multiple|different|\d+) (?:targets|enemy units)"
    r"|(?:我|攻击方|我的单位)?(?:已(?:经)?)?(?:选择|选定|指定|声明|选)了?[两多三\d]+个(?:目标(?:单位)?|敌方单位)", re.I,
)
_ORDER_ASK = re.compile(
    rf"(?:which (?:target|unit) (?:do|can|must|should) {_EN_ACTOR} resolve(?: attacks against)? first"
    rf"|(?:in )?what order (?:do|must|should) {_EN_ACTOR} resolve (?:the )?attacks"
    r"|(?:我|攻击方)?(?:可以|能|要|应该)?先结算哪(?:个|一个)目标(?:的攻击)?)", re.I,
)
_SEQUENCE = re.compile(
    rf"(?:can|may|must|do) {_EN_ACTOR} (?:finish|resolve) (?:all )?(?:the )?attacks against (?:one|the same|the first) "
    r"(?:target|unit) before (?:moving on|switching) to (?:the next|another|a different)(?: target| unit)?"
    rf"|(?:can|may) {_EN_ACTOR} alternate (?:attacks )?between (?:the )?(?:two |declared |selected )?targets"
    r"|(?:我|攻击方)?(?:可以|能否|能|必须)(?:交替结算(?:两个|多个|不同)目标的攻击|先结算完一个目标的攻击再结算另一个)(?:吗)?", re.I,
)


def asked_rule(question: str) -> str | None:
    """Return a rule only when every clause has a supported role."""
    question = " ".join(question.split())
    question = re.sub(r" under (?:the )?(?:current )?core rules$", "", question, flags=re.I)
    question = re.sub(r"^(?:射击|近战)时(?=(?:需要|必须|是否|可以|能|什么时候))", "", question)
    assigned = False
    while separator := re.search(r"[，,。.;；] *", question):
        setup = question[:separator.start()]
        rest = question[separator.end():]
        if _ASSIGNED.fullmatch(setup):
            assigned = True
        elif _EN_DESTROYED.fullmatch(setup):
            return "loss" if _EN_LOSS.fullmatch(rest) else None
        elif _ZH_DESTROYED.fullmatch(setup):
            return "loss" if _ZH_LOSS.fullmatch(rest) else None
        elif not _BACKGROUND.fullmatch(setup):
            break
        question = rest
    if _SEQUENCE.fullmatch(question) or (assigned and _ORDER_ASK.fullmatch(question)):
        return "resolution"
    chinese = bool(re.search(r"[\u3400-\u9fff]", question))
    rule = _chinese_rule(question) if chinese else _english_rule(question)
    if rule == "targets" and re.search(r"destroy|wiped out|killed|消灭|摧毁|全灭|阵亡", question, re.I):
        return None
    return rule
