import assert from "node:assert/strict";
import test from "node:test";
import { chineseAbility } from "../src/lib/ability-zh.ts";
import { normalizeKeywords, validate } from "../scripts/ability-validation.mjs";

const anvil = "While this model is leading a unit, each time a model in that unit makes a melee attack, you can re-roll the Wound roll.";
const pyroclasts = "While an enemy unit is within Engagement Range of this model, halve the Objective Control characteristic of models in that enemy unit.";

test("Adrax Agatone reference translations accept layout whitespace", () => {
  assert.deepEqual(chineseAbility(" Unto the\tAnvil ", anvil.replace("melee attack", "melee\n  attack")), {
    name: "奔赴铁砧",
    description: "本模型领导单位时，该单位中的模型每次进行近战攻击，你都可以重掷造伤骰。",
  });
  assert.deepEqual(chineseAbility("Lord of the Pyroclasts", pyroclasts), {
    name: "火山碎屑之主",
    description: "敌方单位处于本模型的接战范围内时，该敌方单位中所有模型的目标控制值（OC）减半。",
  });
});

test("an unknown, renamed, truncated or amended rule keeps its source", () => {
  assert.equal(chineseAbility("Unto the Anvil", pyroclasts), null);
  assert.equal(chineseAbility("Unto the Anvil", anvil.replace("melee", "ranged")), null);
  assert.equal(chineseAbility("Unto the Anvil", anvil.replace("Wound", "Hit")), null);
  assert.equal(chineseAbility("Unto the Anvil", anvil.slice(0, -1)), null);
  assert.equal(chineseAbility("Unto the Anvil", `${anvil} Once per turn.`), null);
  assert.equal(chineseAbility("Lord of the Pyroclasts", pyroclasts.replace("halve", "double")), null);
  assert.equal(chineseAbility("Lord of the Pyroclasts (Aura)", pyroclasts), null);
  assert.equal(chineseAbility("奔赴铁砧", anvil), null);
  assert.equal(chineseAbility("One Shot", ""), null);
});

test("a shared rule only applies to the exact title and profile", () => {
  const save = "The bearer has a 4+ invulnerable save.";
  const wounds = "The bearer has a Wounds characteristic of 4.";
  assert.equal(chineseAbility("Storm Shield", save)?.description, "持有者拥有 4+ 无敌豁免。");
  assert.equal(chineseAbility("Storm Shield", wounds)?.description, "持有者的生命值（W）为 4。");
  assert.equal(chineseAbility("Astartes Shield", save)?.name, "阿斯塔特盾牌");
  assert.equal(chineseAbility("Astartes Shield", wounds), null);
  assert.equal(chineseAbility("Storm Shield", save.replace("4+", "3+")), null);
});

test("Command phase timing is specific to each ability", () => {
  const start = "At the start of your Command phase, this model regains 1 lost wound.";
  const end = start.replace("start", "end");
  assert.match(chineseAbility("Self Repair", start).description, /指挥阶段开始/);
  assert.match(chineseAbility("Self Repair", end).description, /指挥阶段结束/);
  assert.match(chineseAbility("Grot Riggers", start).description, /指挥阶段开始/);
  assert.equal(chineseAbility("Grot Riggers", end), null);
});

test("the gate keeps thresholds, repeated dice, signs, distances and ranges intact", () => {
  const check = text => validate("Test", '2D6+1, -1, 3+, 6 inches, 12“, D3, D3, 2-4', "测试", text);
  const translated = "测试 2D6+1，−1，3+，6寸，12英寸，D3，D3，2–4";
  assert.equal(check(translated), null);
  for (const [before, after] of [["2D6+1", "D6+1"], ["−1", "+1"], ["3+", "3"], ["6寸", "6"], ["D3，", ""], ["2–4", "2–5"]]) {
    assert.match(check(translated.replace(before, after)), /expected/);
  }
});

test("bracketed keywords use the site label and preserve parameters and unknown terms", () => {
  const terms = new Map([["SUSTAINED HITS", "连击"], ["LETHAL HITS", "致命一击"]]);
  const unknown = new Set();
  assert.equal(normalizeKeywords("[SUSTAINED HITS 1] [LETHAL HITS] [ANTI]", "【持续命中 1】[致命命中][反制]", terms, unknown),
    "【连击1】【致命一击】[反制]");
  assert.deepEqual([...unknown], ["ANTI → 反制"]);
  assert.throws(() => normalizeKeywords("[SUSTAINED HITS 1]", "[连击2]", terms, unknown));
  assert.equal(chineseAbility("Deadly Demise D6", "").description, "");
  assert.equal(chineseAbility("Deadly Demise D6", "官方中文"), null);
});
