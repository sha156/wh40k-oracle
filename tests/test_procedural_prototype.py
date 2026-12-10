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
    ("Core Rules. Are a ranged weapon's leftover attacks lost if the unit is destroyed?", ("05.04",)),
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
