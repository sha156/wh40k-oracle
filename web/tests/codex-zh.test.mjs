import assert from "node:assert/strict";
import test from "node:test";
import { apiError, responseMessage } from "../src/lib/api-errors.mjs";

test("shared errors provide Chinese actions and respect the server retry interval", () => {
  assert.match(responseMessage(404), /未找到/);
  assert.match(responseMessage(422), /检查输入/);
  assert.match(responseMessage(429, "17"), /17 秒/);
  assert.match(responseMessage(503), /繁忙/);
  assert.match(apiError(new TypeError("Failed to fetch")), /检查网络/);
  assert.equal(apiError(new Error("回答传输中断")), "回答传输中断");
});
import { chineseTerm, keywordLabels, localComposition, localKeyword, localLoadout, sourceNotice, statLabels, unitLabel } from "../src/lib/codex-zh.ts";

test("Codex maps exact faction, role and keyword labels, including the unit's own name", () => {
  assert.equal(chineseTerm("Space Marines"), "星际战士");
  assert.equal(chineseTerm("T’au Empire"), "钛帝国");
  assert.equal(chineseTerm("Characters"), "角色");
  assert.equal(keywordLabels("Infantry，Character，Epic Hero，Captain，Imperium，Adrax Agatone，Tacticus", "Adrax Agatone", "阿加通连长"),
    "步兵，角色，史诗英雄，连长，帝国，阿加通连长，战术型");
  assert.equal(keywordLabels("Salamanders, ADEPTUS ASTARTES", "", ""), "火蜥蜴，阿斯塔特修会");
  assert.equal(keywordLabels("Captain Extra，步兵", "Captain", "连长"), "步兵，1 项暂无译名");
  assert.equal(statLabels.OC, "目标控制");
});

test("weapon labels preserve dice, lookup metadata, source inputs and existing Chinese", () => {
  const kw = Object.freeze({ text: "Rapid Fire D6+3", base: "RAPID FIRE", nameZh: "速射", slug: "rapid-fire", section: "24.30" });
  assert.deepEqual(localKeyword(kw), { ...kw, text: "速射D6+3" });
  const zh = { ...kw, text: "速射 D6+3" };
  assert.equal(localKeyword(zh), zh);
  const unknown = { ...kw, text: "Rapid Fire Variant" };
  assert.equal(localKeyword(unknown), unknown);
});

test("source limits stay explicit and unfamiliar notices use the verbatim fallback", () => {
  const note = sourceNotice("Historical price tiers (captured 2026-11-29). Source coverage: sample. Body: fields_only;");
  assert.match(note, /历史点数/);
  assert.match(note, /完整兵牌待核实/);
  assert.match(note, /2026-11-29/);
  assert.equal(sourceNotice("Other source warning"), "");
});

test("only known Chinese equipment names lose the API's residual plural suffix", () => {
  assert.equal(localLoadout("本模型装备：2 导弹仓s；2 other items。", ["导弹仓"]), "本模型装备：2 导弹仓；2 other items。");
});

test("unit, equipment and composition use exact labels while preserving published names and numbers", () => {
  const unit = { nameEn: "Rukkatrukk Squigbuggy", nameZh: null };
  assert.equal(unitLabel(unit), "跳跳送餐车");
  assert.equal(unitLabel({ ...unit, nameZh: "已收录的译名" }), "已收录的译名");
  assert.equal(chineseTerm("Twin boltgun"), "双联爆弹枪");
  assert.equal(chineseTerm("Hand flamer"), "手持喷火器");
  const count = Object.freeze({ t: "num", s: "3" });
  const line = localComposition([count, { t: "text", s: " Wolf Guard Headtakers — " }]);
  assert.equal(line[0], count);
  assert.equal(line[1].s, " 狼卫猎首者 — ");
});
