import { expect, test } from "@playwright/test";

test("军表：仅接受黑图书馆导出，预览后切换阵营并分别保留同名单位", async ({ page }) => {
  await page.goto("/roster");
  const input = page.getByRole("textbox", { name: "粘贴黑图书馆格式军表" });
  const preview = page.getByRole("button", { name: "预览导入" });
  const replace = page.getByRole("button", { name: /使用这份军表/ });
  await expect(page.getByLabel("阵营").locator("option").first()).toBeAttached();
  await page.getByLabel("阵营").selectOption("SM");
  await input.fill("5x Intercessor Squad");
  await preview.click();
  await expect(page.getByText(/暂时只支持黑图书馆格式/)).toBeVisible();
  await expect(replace).toHaveCount(0);
  await input.fill(`导入演练(730分)
编码：TEST0001
帝皇禁军
亡者之威,帝皇之狮,太阳卫(占领与坚守)(3DP)
突击(2000)
-------------------
人物
图拉真·瓦洛瑞斯(主将)(280分)
    · 1x 守望者之斧
-------------------
其他单位
阿拉琉斯终结者(270分)
单位组成：
    · 3x 阿拉琉斯终结者
        · 3x 卫士之矛
        · 1x 禁军鹰旗
阿拉琉斯终结者(180分)
单位组成：
    · 2x 阿拉琉斯终结者
        · 2x 卫士之矛
-------------------
由黑图书馆提供技术支持
版本号：v1.0
感/谢/您/的/使/用`);
  await preview.click();
  await expect(page.getByText("已识别 3 个单位 · 6 个模型")).toBeVisible();
  await expect(page.getByLabel("阵营")).toHaveValue("SM");
  await replace.click();
  await expect(page.getByLabel("阵营")).toHaveValue("AC");
  const selection = page.getByRole("combobox", { name: "分队", exact: true });
  await expect(selection).toHaveValue("imported-formation");
  await expect(page.getByText(/已匹配 3 个分队 · 3 DP/)).toBeVisible();
  await expect(page.getByText("原表 730 分", { exact: true })).toBeVisible();
  const upgrade = page.getByRole("combobox", { name: "阿拉琉斯终结者的强化" }).first();
  await upgrade.selectOption("Auric Eagle (Upgrade)");
  await expect(page.getByText("未完全校验", { exact: true })).toBeVisible();
  await expect(page.getByText("· 本站 285 分", { exact: true })).toBeVisible();
  const counts = page.getByRole("spinbutton", { name: "模型" });
  await expect(counts).toHaveCount(3);
  await expect(counts.nth(1)).toHaveValue("3");
  await expect(counts.nth(2)).toHaveValue("2");
  await expect(page.getByRole("checkbox").first()).toBeChecked();
  await page.getByText("原表组成与装备").nth(1).click();
  await expect(page.getByText(/禁军鹰旗/)).toBeVisible();
  await page.getByRole("button", { name: /装配 ·1/ }).nth(1).click();
  await expect(page.getByLabel("Guardian spear 件数")).toHaveValue("3");
  await counts.nth(1).fill("2");
  await expect(page.getByText("· 本站 195 分", { exact: true })).toBeVisible();
  await selection.selectOption("");
  await expect(upgrade).toHaveValue("");
  await expect(page.getByText(/已匹配 3 个分队/)).toHaveCount(0);
  await page.getByLabel("阵营").selectOption("SM");
  await expect(counts).toHaveCount(0);
  await expect(page.getByText("原表 730 分", { exact: true })).toHaveCount(0);
});

test("黑图书馆：特拉蒙组合装备在预览、编辑及点评中使用同一份档案", async ({ page }) => {
  await page.goto("/roster");
  const input = page.getByRole("textbox", { name: "粘贴黑图书馆格式军表" });
  const text = `导入演练(290分)
编码：TEST0002
帝皇禁军
突击(2000)
其他单位
特拉蒙重型无畏机甲(290分)
    · 1x 针刺爆矢发射器
    · 1x 1把阿德拉希克荒灭枪、1只凯斯图斯拳及1具双联中子素级联投射器`;
  await expect(page.getByLabel("阵营").locator("option").first()).toBeAttached();
  await input.fill(text.replace("阿德拉希克荒灭枪", "未收录选项"));
  await page.getByRole("button", { name: "预览导入" }).click();
  await expect(page.getByText(/缺少档案，未模拟伤害：未收录选项/)).toBeVisible();
  await expect(page.getByText(/1 项装备未匹配/)).toBeVisible();
  await input.fill(text);
  await page.getByRole("button", { name: "预览导入" }).click();
  await expect(page.getByText("已识别 1 个单位 · 1 个模型")).toBeVisible();
  await expect(page.getByText(/缺少档案|未模拟伤害/)).toHaveCount(0);
  await expect(page.getByText(/装备来源：黑图书馆社区档案/)).toBeVisible();
  await page.getByText("原表组成与装备").click();
  for (const label of ["针刺爆矢发射器", "阿德拉希克荒灭枪", "凯斯图斯拳", "双联中子素级联投射器"]) {
    await expect(page.getByText(`1 × ${label}`, { exact: true })).toBeVisible();
  }
  await page.getByRole("button", { name: /使用这份军表/ }).click();
  await page.getByRole("button", { name: /装配 ·4/ }).click();
  for (const label of ["Spiculus Bolt Launcher", "Adrathic Desolator", "Caestus Fist", "Twin Neutronium Cascade Projectors"]) {
    await expect(page.getByLabel(`${label} 件数`, { exact: true })).toHaveValue("1");
  }
  await expect(page.getByLabel("Twin plasma projector 件数")).toHaveCount(0);
  await expect(page.getByText(/缺少档案|未模拟伤害/)).toHaveCount(0);
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
  await page.getByRole("button", { name: "强度点评" }).click();
  await expect(page.getByRole("row", { name: /Telemon Heavy Dreadnought/ })).toContainText(/\d+\.\d/);
  await expect(page.getByText(/装备数值采用黑图书馆社区档案/)).toBeVisible();
});

test("聊天输入区不展示服务或模型名称", async ({ page }) => {
  await page.goto("/");
  await expect(page.locator("textarea").first()).toBeVisible();
  await expect(page.locator("body")).not.toContainText(/deepseek|gpt-6|sub2api|astra|bge-m3/i);
});

/**
 * 军表实验室冒烟：加单位 → 实时算点数与合法性 → 装配面板（与模拟器共用 LoadoutPanel，
 * 今天那处可用性修复在这里也生效）。点评是蒙特卡洛，另起一条并给足超时。
 */

test("军表：加单位实时出点数与合法性，装配面板可填件数", async ({ page }) => {
  await page.goto("/roster");

  // 阵营决定可搜的单位池（Broadside 属钛帝国，默认是星际战士）
  const faction = page.getByLabel("阵营");
  await expect(faction.locator("option").first()).toBeAttached({ timeout: 30_000 });
  await faction.selectOption("TAU");

  const search = page.getByPlaceholder("搜索单位加入军表…");
  await expect(search).toBeVisible();
  await search.fill("Broadside");
  await page.getByRole("button", { name: /舷炮战斗服|炮击战斗服|Broadside/ }).first().click();

  // 实时校验面板：总点数与合法性判定都该出来（零 LLM）
  await expect(page.getByText("总点数")).toBeVisible();
  await expect(page.getByText(/合法|不合法/).first()).toBeVisible();

  // 展开装配（点评用）——武器池懒加载
  await page.getByRole("button", { name: /^装配/ }).first().click();
  const qty = page.getByLabel("Heavy rail rifle 件数");
  await expect(qty).toBeVisible();
  await page.getByLabel("Heavy rail rifle 全员装配").click();
  await expect(qty).not.toHaveValue("");
  await expect(qty).not.toHaveValue("0");
});

test("军表：装配后能跑强度点评", async ({ page }) => {
  test.slow(); // 4 个典型目标 × 阶段的蒙特卡洛，比其它冒烟慢

  await page.goto("/roster");
  const faction = page.getByLabel("阵营");
  await expect(faction.locator("option").first()).toBeAttached({ timeout: 30_000 });
  await faction.selectOption("TAU");
  await page.getByPlaceholder("搜索单位加入军表…").fill("Broadside");
  await page.getByRole("button", { name: /舷炮战斗服|炮击战斗服|Broadside/ }).first().click();
  await page.getByRole("button", { name: /^装配/ }).first().click();
  await page.getByLabel("Heavy rail rifle 全员装配").click();

  await page.getByRole("button", { name: "强度点评" }).click();
  await expect(page.getByText("逐单位蒙特卡洛解算中…")).toHaveCount(0, {
    timeout: 120_000,
  });
  await expect(page.getByText("强度点评 · 每 100 点期望伤害")).toBeVisible();
  // 光有表头不算产出（P6 教训：装配成功 ≠ 有输出）——该单位那行必须有真实数字，
  // 全是 "—" 说明装配没生效或该阶段 0 攻击
  const row = page.getByRole("row", { name: /Broadside Battlesuits/ });
  await expect(row).toContainText(/\d+\.\d/, { timeout: 120_000 });
});
