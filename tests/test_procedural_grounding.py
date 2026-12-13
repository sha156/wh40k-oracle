"""Exact reviewed Core Rules passages, independent of any query or scorer."""
from dataclasses import replace

import pytest

from web_api import procedural_rulings as rules


_ORDER = """### MAKING ATTACKS
Each time a unit shoots or fights, the active player follows these steps:
1. SELECT WEAPONS
2. SELECT TARGETS
3. RESOLVE ATTACKS"""
_TARGETS = """**2. SELECT TARGETS**: For each weapon selected:
- WHILE SHOOTING: Select one enemy unit to be the target of that weapon. Unless otherwise stated, each target must be:
  - ▪Visible to the model that has that weapon (06.01).
  - ▪Within range of that weapon.
  - ▪Unengaged.
- WHILE FIGHTING: Select one or more enemy units to be the targets of that weapon:
  - ▪Each target must be engaged with the model that has that weapon.
  - ▪You cannot select more targets than that weapon’s A characteristic."""
_SIDEBAR = (
    "**SELECTING TARGETS**: When shooting or fighting, you can select different targets for each weapon. "
    "If you cannot select a target for a weapon, or if you choose not to select a target for a ranged weapon, "
    "the model with that weapon will not make attacks with it."
)
_SPLIT = (
    "**SPLITTING MELEE ATTACKS**\nWhile selecting targets, if you select more than one unit as the target of "
    "a melee weapon, you must split that weapon’s attacks between those target units. To do so, declare how many "
    "of that weapon’s attacks will be made against each unit (you must declare at least one attack per unit targeted)."
)
_OPENING = "1. **Select Enemy Unit**: Select one of the enemy units targeted by one or more weapons."
_OTHER = (
    "3. **Resolve Attack Dice**: Resolve the attack sequence (05) for all of the attack dice you just gathered.\n"
    "4. **Other Attacks**: Follow the first of the instructions below that applies:\n"
    "   - If there are any weapons targeting the same unit that have not yet been used to make attacks, "
    "return to the Gather Attack Dice step.\n"
    "   - Otherwise, if there are any weapons with unresolved attacks targeting a different unit, return to "
    "the Select Enemy Unit step.\n"
    "   - Otherwise, if all weapons have been used to make all of their attacks, this sequence ends and the "
    "attacking unit’s attacks have been resolved."
)
_DAMAGE = (
    "The opposing player resolves the following sequence for each save roll, working from lowest result(s) to "
    "highest result(s), until all attacks are resolved or all models in the target unit are destroyed – in the "
    "latter case, any excess attacks are lost."
)


@pytest.fixture
def blocks():
    return [
        dict(book=rules._BOOK, source=f"data/{rules._BOOK}.pdf", page=page, heading=heading,
             text=text, section_excerpt=section)
        for section, page, heading, passages in (
            ("04", 16, "## 04", [_ORDER, _TARGETS, _SIDEBAR]),
            ("04.03", 17, "## 3. RESOLVE ATTACKS 04.03", [_OPENING, _OTHER, _SPLIT]),
            ("05.04", 18, "### 4. INFLICT DAMAGE 05.04", [_DAMAGE]),
        )
        for text in rules.select_blocks(heading, passages)
    ]


@pytest.mark.parametrize("combat", ["shooting", "fighting"])
def test_complete_bilingual_applications_and_per_claim_premises(blocks, combat):
    scope = rules.Scope(combat, True, True, True)
    result = rules.derive_procedure(scope, blocks)
    assert not result.missing
    declaration, ordering, loss = result.paragraphs()
    targets_zh, order_zh, loss_zh = result.paragraphs(chinese=True)
    assert "whole unit" in declaration and "can wait until resolution" in declaration
    assert "整个单位" in targets_zh and "再决定" in targets_zh
    if combat == "fighting":
        assert "at least one attack per target" in declaration and "每个目标至少一次" in targets_zh
    else:
        assert "without a target does not attack" in declaration and "不进行攻击" in targets_zh
    assert "active player chooses" in ordering and "Do not alternate" in ordering
    assert "活跃玩家" in order_zh and "不能交替" in order_zh
    assert "lost, not redirected" in loss and "their original targets" in loss
    assert "不能转移" in loss_zh and "原定目标" in loss_zh
    assert "PDF p. 19" in loss and "PDF 第19页" in loss_zh
    for ruling in result.rulings:
        texts = {item.text for item in (ruling.span, *ruling.supporting_spans)}
        assert {_ORDER, _TARGETS, _OPENING, _OTHER} <= texts
        assert ruling.scope == combat
    assert result.rulings[-1].span.text == _DAMAGE


@pytest.mark.parametrize("intent", ["targets", "resolution", "loss"])
def test_standalone_intent_needs_phase_and_prior_commitment(blocks, intent):
    scope = rules.Scope("shooting", intent == "targets", intent == "loss", intent == "resolution")
    expected = ("04", "04.03", "05.04") if scope.loss else ("04", "04.03")
    assert scope.required_sections == tuple((rules._BOOK, key) for key in expected)
    required = [row for row in blocks if row[rules.EXCERPT_TAG] in expected]
    assert len(rules.derive_procedure(scope, required).rulings) == 1
    for text in (_ORDER, _TARGETS, _OPENING, _OTHER):
        result = rules.derive_procedure(scope, [row for row in required if row["text"] != text])
        assert not result.rulings and result.missing


def test_compound_request_never_returns_partial_ruling(blocks):
    scope = rules.Scope("fighting", True, True, True)
    for index, block in enumerate(blocks):
        remaining = blocks[:index] + blocks[index + 1:]
        for invalid in (remaining, blocks + [block], remaining + [dict(block, text=block["text"] + "!")]):
            result = rules.derive_procedure(scope, invalid)
            assert result.missing and not result.rulings


@pytest.mark.parametrize("change", [
    {"source": f"other/{rules._BOOK}.pdf"}, {"edition": "10"}, {"page": 19}, {"layer": "other"},
    {"status": "historical"}, {"_single_page_excerpt": False}, {"heading": "### 4. INFLICT DAMAGE 06.04"},
    {"text": _DAMAGE.replace("all models", "one model")}, {"text": None},
])
def test_loss_does_not_survive_conflicting_proof(blocks, change):
    scope = rules.Scope("fighting", False, True)
    blocks[-1].update(change)
    result = rules.derive_procedure(scope, blocks)
    assert result.missing and not result.rulings


def test_changed_support_suppresses_both_renderings(blocks):
    ruling, = rules.derive_procedure(rules.Scope("shooting", False, True), blocks).rulings
    phase, *other = ruling.supporting_spans
    for revised in (replace(phase, page=17), replace(phase, text=_SIDEBAR)):
        changed = replace(ruling, supporting_spans=(revised, *other))
        assert "not redirected" not in changed.paragraph()
        assert "不能转移" not in changed.paragraph(chinese=True)
    assert not rules.derive_procedure(rules.Scope("other", False, True), blocks).rulings
