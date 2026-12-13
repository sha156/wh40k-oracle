import pytest

from web_api import procedural_rulings as rules


@pytest.mark.parametrize("question", [
    "Core Rules. Can I assign ranged weapon targets before rolling saves for my opponent?",
    "Core Rules. Following ranged target selection, may the defender make a saving throw?",
    "核心规则里，选定射击目标后还要不要掷豁免骰？",
    "Core Rules. When do ranged weapons select targets? Also explain deployment.",
    "Core Rules. When a rule triggers in shooting, can I pick a different target?",
    "核心规则：使用曲射的远程武器什么时候选目标？",
])
def test_unhandled_context_does_not_activate_prototype(question):
    assert rules.procedure_scope(question) is None


@pytest.mark.parametrize(("question", "keys"), [
    ("Core Rules. When must I declare ranged weapon targets?", ("04", "04.03")),
    ("核心规则：近战武器选定多个目标后什么时候分配攻击？", ("04", "04.03")),
    ("Core Rules. Are a ranged weapon's leftover attacks lost if the unit is destroyed?", ("04", "04.03", "05.04")),
    ("Core Rules. When are ranged weapon targets declared? Are leftover attacks lost if it is destroyed?",
     ("04", "04.03", "05.04")),
])
def test_procedure_names_only_its_required_sections(question, keys):
    scope = rules.procedure_scope(question)
    assert scope is not None
    assert scope.required_sections == tuple((rules._BOOK, key) for key in keys)


@pytest.mark.parametrize(("attacker_question", "defender_question"), [
    (
        "Core Rules. After the defender rolls a save, can I switch targets for a ranged weapon?",
        "Core Rules. After I declare ranged targets, when do the defending unit's armour checks happen?",
    ),
    (
        "Core Rules. Can my ranged weapon select a new target once the defender rolls its save?",
        "Core Rules. When does the defender make its armour check once my ranged weapon selects a target?",
    ),
    (
        "核心规则：守方掷完豁免骰后，我能给远程武器改选目标吗？",
        "核心规则：我给远程武器选定目标后，守方什么时候做装甲检定？",
    ),
    (
        "核心规则：远程武器能在守方掷豁免骰后换目标吗？",
        "核心规则：守方能在远程武器更换目标后做装甲检定吗？",
    ),
])
def test_routes_the_asked_predicate_instead_of_the_temporal_clause(attacker_question, defender_question):
    assert rules.procedure_scope(defender_question) is None
    assert rules.procedure_scope(attacker_question) == rules.Scope("shooting", targets=True, loss=False)


@pytest.mark.parametrize("question", [
    "Core Rules. When do ranged weapons select targets and when does the unit test its armour?",
    "Core Rules. Can I switch targets for my ranged weapon after the first roll and can the defender save?",
    "Core Rules. After a ranged weapon picks a target, when does it happen?",
    "Core Rules. Are leftover ranged attacks lost after the terrain is destroyed?",
    "核心规则：选好射击目标后，什么时候结算护甲？",
    "核心规则：远程武器能换目标，守方何时结算装甲？",
    "核心规则：守方掷完豁免骰后，能给远程武器改选目标吗？",
])
def test_unrecognized_or_compound_asked_predicate_defers(question):
    assert rules.procedure_scope(question) is None


@pytest.mark.parametrize("question", [
    "Core Rules: After all models in the target unit are destroyed, can remaining ranged attacks carry over?",
    "Core Rules: Are excess melee attacks lost once all models in the targeted enemy squad have been wiped out?",
    "Core Rules: If every model in the target unit is destroyed, can pending ranged attacks be reassigned?",
    "Core Rules: Can remaining ranged attacks carry over after the target unit is destroyed?",
    "核心规则：近战中目标单位被消灭后，剩余攻击能重新分配吗？",
])
def test_loss_question_needs_prior_targeting_and_inflict_damage(question):
    scope = rules.procedure_scope(question)
    assert scope is not None
    assert scope.required_sections == tuple((rules._BOOK, key) for key in ("04", "04.03", "05.04"))


@pytest.mark.parametrize("event", [
    "after one model in the target unit is destroyed",
    "after all but one of the models in the target unit are destroyed",
    "after all models in the attacking unit are destroyed",
    "after all models in the target unit are wounded",
    "before all models in the target unit are destroyed",
    "before the target unit is destroyed",
])
def test_loss_rule_does_not_apply_before_or_without_destruction_of_the_target(event):
    assert rules.procedure_scope(f"Core Rules: Can remaining ranged attacks carry over {event}?") is None


@pytest.mark.parametrize("event", [
    "射击中目标单位的一名模型被消灭后",
    "射击中目标单位被消灭之前",
    "射击中目标单位没有被消灭",
    "射击中除了一个模型外目标小队都被消灭后",
    "射击中目标单位摧毁了地形后",
])
def test_chinese_loss_requires_destruction_of_the_whole_target(event):
    assert rules.procedure_scope(f"核心规则：{event}，剩余攻击能重新分配吗？") is None


@pytest.mark.parametrize("event", ["射击中目标单位的所有模型被消灭后", "射击结算时目标小队已经全灭"])
def test_chinese_whole_target_destruction_keeps_the_loss_rule(event):
    scope = rules.procedure_scope(f"核心规则：{event}，剩余攻击能重新分配吗？")
    assert scope is not None and scope.loss
    assert scope.required_sections == tuple((rules._BOOK, key) for key in ("04", "04.03", "05.04"))


@pytest.mark.parametrize(('body', 'phase'), [
    ('In my Shooting phase, my unit has three ranged weapons. Do I have to declare all targets before rolling any dice?', 'shooting'),
    ('It is my opponent’s turn. When fighting, can the active player split attacks between two enemy units?', 'fighting'),
    ('Can different ranged weapons target different enemy units?', 'shooting'),
    ('How many targets can a single melee weapon select?', 'fighting'),
    ('During the Fight phase, when must the attacker declare how many attacks go to each target?', 'fighting'),
    ('我的射击阶段，我的单位有两把远程武器。是否必须先声明所有目标再掷骰？', 'shooting'),
    ('在对手的回合，近战时，主动玩家什么时候需要分配攻击次数？', 'fighting'),
    ('一件近战武器可以选择几个目标单位？', 'fighting'),
    ('射击时，不同武器可以选择不同的目标吗？', 'shooting'),
])
def test_declaration_with_turn_phase_or_equipment_context(body, phase):
    assert rules.procedure_scope('Core Rules: ' + body) == rules.Scope(phase, True, False)


@pytest.mark.parametrize(('body', 'phase'), [
    ('In the Shooting phase, I have already declared two targets. Which target do I resolve first?', 'shooting'),
    ('My unit is fighting. Must I finish all attacks against one target before moving on to the next?', 'fighting'),
    ('射击时，我已经选了两个目标。可以交替结算两个目标的攻击吗？', 'shooting'),
    ('近战阶段，已经指定了多个目标。先结算哪个目标？', 'fighting'),
])
def test_sequence_is_not_a_new_declaration(body, phase):
    scope = rules.procedure_scope('Core Rules: ' + body)
    assert scope and scope.combat == phase and scope.resolution and not scope.loss
    assert scope.required_sections == ((rules._BOOK, '04'), (rules._BOOK, '04.03'))


@pytest.mark.parametrize('body', [
    'During shooting, the target unit has been destroyed. What happens to the outstanding attacks?',
    'In my Shooting phase, if the last model in the target unit is destroyed, can I redirect my remaining attacks to another unit?',
    '射击阶段，目标单位被消灭了。剩下的攻击怎么办？',
    '射击时，如果目标单位的最后一个模型被摧毁，能否把剩余攻击转给另一个单位？',
])
def test_loss_has_its_own_event_and_object(body):
    assert rules.procedure_scope('Core Rules: ' + body) == rules.Scope('shooting', False, True)


@pytest.mark.parametrize('body', [
    'In my Shooting phase, my unit has three weapons. When do I roll saves?',
    'During shooting, one model in the target unit is destroyed. What happens to the outstanding attacks?',
    'During shooting, the target unit has not been destroyed. What happens to the outstanding attacks?',
    'During shooting, the target unit has been destroyed. What happens to the excess damage?',
    'Can I switch ranged targets if my ability lets me shoot twice?',
    'Can I switch ranged targets after one model in the target unit is destroyed?',
    'In my Shooting phase, can I select targets and how do I wound?',
    'When fighting, which unit fights first?',
    'When fighting, which target do I resolve first?',
    '射击时，我已经选了两个目标。可以交替结算两个目标的攻击吗？守方怎么豁免？',
    '射击阶段，目标单位的一名模型被消灭了。剩下的攻击怎么办？',
    '射击阶段，目标单位即将被消灭。剩下的攻击怎么办？',
    '远程武器能在发动特殊技能后换目标吗？',
    '射击时，守方什么时候选目标？',
    '按旧版核心规则，射击时什么时候选目标？',
])
def test_context_cannot_hide_a_different_rule(body):
    assert rules.procedure_scope('Core Rules: ' + body) is None


@pytest.mark.parametrize('question', [
    'Core Rules: Are remaining ranged attacks lost if it is destroyed?',
    'Core Rules: When shooting, can I switch targets after the target teleports?',
    '核心规则：射击时，我在对方撤退后能换目标吗？',
    'Core Rules: When shooting, can I allocate attacks?',
    '核心规则：射击阶段，我什么时候分配攻击？',
])
def test_context_is_not_evidence_for_an_ambiguous_object(question):
    assert rules.procedure_scope(question) is None


@pytest.mark.parametrize('question', [
    'Under current Core Rules, during my Shooting phase, when do I choose targets for each weapon?',
    'In the shooting phase, when must I select targets under the Core Rules?',
    '按照第11版核心规则，射击时所有武器的目标是否必须在掷骰前同时声明？',
    '核心规则中射击时需要先声明目标吗？',
])
def test_current_authority_can_modify_the_question(question):
    assert rules.procedure_scope(question) == rules.Scope('shooting', True, False)


@pytest.mark.parametrize('marker', ['armour test', 'armor check', 'saving throw'])
def test_save_event_synonyms_do_not_change_the_asked_actor(marker):
    start = f'Core Rules: Following the defender’s {marker}, can I switch ranged targets?'
    end = f'Core Rules: May I switch ranged targets after the opponent makes a {marker}?'
    for question in (start, end):
        assert rules.procedure_scope(question) == rules.Scope('shooting', True, False)
    defence = f'Core Rules: After my ranged weapon selects a target, when does the defender make a {marker}?'
    assert rules.procedure_scope(defence) is None


def test_resolution_needs_the_attested_continuation_and_phase_link():
    from pathlib import Path
    from tests.test_procedural_grounding import _ORDER, _TARGETS
    source = Path(__file__).parents[1] / 'wiki/core-rules/sections/04-making-attacks.md'
    raw = source.read_text(encoding='utf-8')
    opening = next(line for line in raw.splitlines() if line.startswith('1. **Select Enemy Unit**'))
    continuation = raw[raw.index('3. **Resolve Attack Dice**'):].split('\n\n')[0]
    scope = rules.procedure_scope('Core Rules: When shooting, I selected two targets. Which target do I resolve first?')
    assert scope is not None
    def render(text, *, with_phase=True):
        blocks = [dict(book=rules._BOOK, source=f'data/{rules._BOOK}.pdf', page=17,
                       heading='## 3. RESOLVE ATTACKS 04.03', text=value,
                       **{rules.EXCERPT_TAG: '04.03'}) for value in (opening, text)]
        if with_phase:
            blocks.extend(dict(book=rules._BOOK, source=f'data/{rules._BOOK}.pdf', page=16,
                               heading='## 04', text=value, **{rules.EXCERPT_TAG: '04'})
                          for value in (_ORDER, _TARGETS))
        return rules.derive_procedure(scope, blocks)
    assert not render(continuation, with_phase=False).rulings
    complete = render(continuation)
    assert not complete.missing and len(complete.rulings) == 1
    assert all('第17页' in paragraph for paragraph in complete.paragraphs(chinese=True))
    for changed in (continuation.splitlines()[0], continuation.replace('same unit', 'other unit')):
        incomplete = render(changed)
        assert incomplete.missing and not incomplete.rulings


def test_chinese_summary_is_bound_to_the_exact_source_and_keeps_original_citation():
    text = "1. **Select Enemy Unit**: Select one of the enemy units targeted by one or more weapons."
    span = rules.Span(rules._BOOK, "data/Core Rules - New 40K Core Rules.pdf", 17, "04.03", text)
    ruling = rules.Ruling("Resolve Attacks", "", "previously targeted enemy unit", span)
    procedure = rules.Procedure((ruling,), ())
    expected = "只能从先前已被一件或多件武器选为目标的敌方单位中选择一个。"
    rendered = procedure.paragraphs(chinese=True)[0]
    assert expected in rendered
    assert f"{text} [《{rules._BOOK}》第17页]" in rendered

    from dataclasses import replace

    for revision in (replace(span, text=text + " New edition."), replace(span, page=18),
                     replace(span, source="data/Other.pdf")):
        changed = rules.Procedure((replace(ruling, span=revision),), ())
        assert expected not in changed.paragraphs(chinese=True)[0]
