import { expect, test } from "@playwright/test";

test("黑图书馆与结构库分别展示，保留官方中文与来源标记", async ({ page }) => {
  // Exercise the field-source contract independently of the installed snapshot.
  await page.route("**/codex/units/*?lang=zh", async route => {
    const response = await route.fetch();
    const { card } = await response.json();
    card.fieldSources = [{ field: "abilities", label: "社区镜像，非官方 / community mirror, not official",
      url: "https://example.org/source", capturedAt: "2026-12-14", sha256: "a".repeat(64) }];
    card.abilities = [
      { tag: "官方中文", name: "官方译名", text: "已收录的官方译文" },
      { name: "One Shot", text: "The bearer can only shoot with this weapon once per battle." },
      { name: "One Shot", text: "An amended rule." },
    ];
    card.blacklibrary = {
      sourceId: "fixture", keywords: ["来源关键词"], factionKeywords: [], factionLabels: [],
      abilities: [{ name: "黑图书馆译名", text: "已收录的黑图书馆译文" }],
    };
    await route.fulfill({ response, json: { card } });
  });
  await page.goto("/codex");
  await page.locator("main ul button").first().click();
  await expect(page.getByRole("link", { name: "社区镜像，非官方" })).toHaveAttribute("href", "https://example.org/source");
  await expect(page.getByText(/已收录的官方译文/)).toBeVisible();
  await expect(page.getByText(/已收录的黑图书馆译文/)).toBeVisible();
  await expect(page.getByText(/来源关键词/)).toBeVisible();
  await expect(page.getByText(/参考译文|每场战斗中，持有者只能使用此武器射击一次/)).toHaveCount(0);
  const toggle = page.getByText("查看结构库技能原文（2 条）");
  await expect(toggle).toHaveCount(1);
  const original = page.getByText(/The bearer can only shoot/);
  await expect(original).not.toBeVisible();
  await toggle.click();
  await expect(original).toBeVisible();
  await expect(page.getByText(/An amended rule/)).toBeVisible();
});

test("中文资料为空时只提供可展开的原文", async ({ page }) => {
  await page.route("**/codex/units/*?lang=zh", async route => {
    const response = await route.fetch();
    const { card } = await response.json();
    delete card.blacklibrary;
    card.abilities = [{ name: "Unto the Anvil", text: "While this model is leading a unit, each time a model in that unit makes a melee attack, you can re-roll the Wound roll." }];
    await route.fulfill({ response, json: { card } });
  });
  await page.goto("/codex");
  await page.locator("main ul button").first().click();
  await expect(page.getByText(/奔赴铁砧|锤击铁砧|参考译文/)).toHaveCount(0);
  await expect(page.getByText("Unto the Anvil")).not.toBeVisible();
  await page.getByText("暂无中文技能，查看原文（1 条）").click();
  await expect(page.getByText("Unto the Anvil")).toBeVisible();
});

/** 图鉴页冒烟：阵营→单位→兵牌装配，以及中英切换只换文案不换数值。 */

test("图鉴：选单位出兵牌，中英切换保留数值", async ({ page }) => {
  await page.goto("/codex");

  // 先选阵营再筛选：筛选只在当前阵营的单位里过（Broadside 属钛帝国，默认阵营是星际战士）
  const tau = page.getByRole("button", { name: /^钛帝国/ });
  await expect(tau).toBeVisible({ timeout: 30_000 });
  await tau.click();

  const search = page.getByPlaceholder("筛选单位（中/英名）");
  await expect(search).toBeVisible();
  await search.fill("Broadside");

  await page.getByRole("button", { name: /舷炮战斗服|炮击战斗服|Broadside/ }).first().click();

  const table = page.getByRole("table", { name: "远程武器" });
  await expect(table.getByRole("columnheader", { name: "射击技巧" })).toBeVisible();
  await expect(page.getByText("Broadside Battlesuits", { exact: true })).not.toBeVisible();
  const firstRange = await table.locator("tbody tr:first-child td:nth-child(2)").innerText();
  const ability = page.getByText(/查看结构库技能原文|暂无中文技能，查看原文/).first();
  await expect(ability).toBeVisible();
  await ability.click();
  await expect(page.locator("details[open]").first()).toContainText("Advanced Armour");
  await ability.click();
  await page.getByText("查看原名、关键词与来源原文").click();
  await expect(page.locator("details[open]").getByText(/Broadside Battlesuits/).first()).toBeVisible();
  // 中文模式下武器名是中文（不是英文原名）
  await expect(page.getByText("Heavy rail rifle")).toHaveCount(0);

  // 切到英文原文：武器名换成英文权威名，单位英文名仍在（只换文案不换数值）
  const toggle = page.getByRole("button", { name: "查看英文原文" });
  await expect(toggle).toBeVisible();
  await toggle.click();
  await expect(page.getByText("Heavy rail rifle").first()).toBeVisible();
  await expect(page.getByText("Broadside Battlesuits").first()).toBeVisible();
  await expect(table.locator("tbody tr:first-child td:nth-child(2)")).toHaveText(firstRange);
  await page.getByRole("button", { name: "返回中文" }).click();
  await expect(table.getByRole("columnheader", { name: "射击技巧" })).toBeVisible();
  await search.fill("舷炮");
  await expect(page.getByRole("button", { name: /舷炮/ }).first()).toBeVisible();
});
