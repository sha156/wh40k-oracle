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
