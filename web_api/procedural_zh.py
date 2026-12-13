"""Reviewed Chinese summaries of exact English spans in the procedural prototype.

The underlying authority is the paired official Core Rules. The summaries are
ours. Page keys are English index pages; 05.04 is physical PDF page 19 in both
editions of the document. Bind every summary to the exact retrieved wording.
"""
from hashlib import sha256
from pathlib import PureWindowsPath


_SUMMARIES = {
    ("04", 16, "62c530682e4e36bda183227eb8fd3d2224421031ea0d529fece540c154ebedd6"): (
        "每当一个单位进行射击或近战时，活跃玩家依次选择武器、选择目标、结算攻击。"
    ),
    ("04", 16, "18671217edc1d250572d9799e2cf89a82c30816ef548ff9b4ba19e11d8b55ad7"): (
        "射击时，每件选定的远程武器只能选择一个敌方单位。除非另有规定，"
        "目标须对持有该武器的模型可见、位于武器射程内且未处于交战状态。"
        "近战时，一件选定的近战武器可以选择一个或多个敌方单位。每个目标都须与持有该武器的模型交战，"
        "目标数量不得超过该武器的 A 属性。"
    ),
    ("04", 16, "c6ea350d1c772c36ecb9be5f6c74f2555a2e8d81267ad8762279004bb802d0f3"): (
        "射击或近战时，不同武器可以选择不同的目标。若无法为某件武器选择目标，"
        "或主动不给某件远程武器选择目标，持有该武器的模型就不会用它攻击。"
    ),
    ("04.03", 17, "2e9bbbce321d4d87e3418585faa87af69a6da5c0177c0d2af60885bb97866dba"): (
        "若一件近战武器选择了多个目标单位，须在选择目标时声明对每个单位分配多少次攻击，"
        "每个目标至少分配一次。"
    ),
    ("04.03", 17, "ac7b578a6a380485fc63df392e4a8ff780a249162050854921588a8cd8bba93f"): (
        "只能从先前已被一件或多件武器选为目标的敌方单位中选择一个。"
    ),
    ("04.03", 17, "cd0f8730e2454c7fbf3c9e63e3e90fe0f9ea8b017741b3f45657702468b82ea3"): (
        "先结算已拾取的攻击骰。随后优先结算对同一目标尚未进行的攻击。"
        "若还有对另一已选目标的攻击尚未结算，回到选择敌方单位步骤。"
        "所有选定武器的攻击完成后，结算结束。"
    ),
    ("10.02", 34, "f9d44db3f5558e0b353bb3a48362d9b345bd7472ee6d8a7022af1edd811cef64"): (
        "活跃玩家逐个选择能够射击的单位，并逐个结算攻击。单位须位于战场，"
        "且本阶段尚未被选择进行射击。"
    ),
    ("05.04", 18, "c29f7501be08f6a001519bb08e93ea1d19defe44b61ea23e2aea26e972254e45"): (
        "在造成伤害步骤，由对立玩家从最低到最高依次结算豁免掷骰。"
        "若目标单位的所有模型都被摧毁，针对该单位的多余攻击就会丢失，不能转给另一单位。"
    ),
}


def _summary(span):
    if (span.book != "Core Rules - New 40K Core Rules"
            or PureWindowsPath(span.source).name != f"{span.book}.pdf"):
        return ""
    digest = sha256(span.text.encode("utf-8")).hexdigest()
    return _SUMMARIES.get((span.section, span.page, digest), "")


_COMMON = {"### MAKING ATTACKS", "**2. SELECT TARGETS**", "1. **Select Enemy Unit**", "3. **Resolve Attack Dice**"}
_PROOFS = {
    "Select Targets": _COMMON | {"**SELECTING TARGETS**", "**SPLITTING MELEE ATTACKS**"},
    "Resolve Attacks": _COMMON,
    "Inflict Damage": _COMMON | {"The opposing player"},
}


def summarize(ruling):
    if ruling.inference_zh:
        spans = (ruling.span, *ruling.supporting_spans)
        expected = _PROOFS.get(ruling.phase, set())
        if (len(spans) != len(expected) or len({item.source for item in spans}) != 1
                or not all(_summary(item) for item in spans)
                or not all(any(item.text.startswith(role) for item in spans) for role in expected)):
            return ""
        return ruling.inference_zh
    return _summary(ruling.span)
