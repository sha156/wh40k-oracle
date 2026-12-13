import { expect, test, type Page } from "@playwright/test";

async function openChat(page: Page) {
  const requests: { question: string; session_id: string }[] = [];
  await page.addInitScript(() => {
    Object.defineProperty(crypto, "randomUUID", { value: undefined });
  });
  await page.route("**/chat", async (route) => {
    const request = route.request();
    expect(request.method()).toBe("POST");
    requests.push(request.postDataJSON());
    const answer = { label: "回答", labelEn: "Answer", lede: [{ t: "text", s: `测试回复 ${requests.length}` }] };
    await route.fulfill({
      contentType: "text/event-stream",
      headers: { "Access-Control-Allow-Origin": "*" },
      body: `event: meta\ndata: {"summary":"","degraded":false}\n\nevent: verdict\ndata: ${JSON.stringify(answer)}\n\nevent: done\ndata: {"ok":true}\n\n`,
    });
  });
  await page.goto("/");
  await expect(page.getByRole("button", { name: "基里曼当前多少分？" })).toBeEnabled();
  const input = page.getByRole("textbox", { name: "向 40K 规则助手提问" });
  const send = page.getByRole("button", { name: "发送消息" });
  return { requests, input, send };
}

test("click, Enter and example questions work without randomUUID and isolate new chats", async ({ page }) => {
  const { requests, input, send } = await openChat(page);
  await input.fill("  OC 是什么意思？  ");
  await send.click();
  await expect(page.getByText("测试回复 1")).toBeVisible();
  await expect(input).toHaveValue("");
  await input.fill("再问一句");
  await input.press("Shift+Enter");
  await expect(input).toHaveValue("再问一句\n");
  await input.press("Enter");
  await expect(page.getByText("测试回复 2")).toBeVisible();
  await expect(page.getByRole("button", { name: "复制回答" })).toHaveCount(2);
  expect(requests.map((request) => request.question)).toEqual(["OC 是什么意思？", "再问一句"]);
  expect(requests[0].session_id).toMatch(/^[a-f0-9]{32}$/);
  expect(requests[1].session_id).toBe(requests[0].session_id);
  const ids = await page.getByRole("article").evaluateAll((articles) => articles.map((article) => article.getAttribute("aria-labelledby")));
  expect(new Set(ids).size).toBe(2);
  expect(ids).not.toContain(`question-${requests[0].session_id}`);

  await page.getByRole("button", { name: "新对话" }).click();
  await page.getByRole("button", { name: "基里曼当前多少分？" }).click();
  await expect(page.getByText("测试回复 3")).toBeVisible();
  expect(requests).toHaveLength(3);
  expect(requests[2].session_id).toMatch(/^[a-f0-9]{32}$/);
  expect(requests[2].session_id).not.toBe(requests[0].session_id);
});

test("a failed session ID keeps the draft and allows immediate retry", async ({ page }) => {
  const { requests, input, send } = await openChat(page);
  const draft = "  请解释 OC。  ";
  await input.fill(draft);
  await page.evaluate(() => {
    const random = crypto.getRandomValues.bind(crypto);
    let calls = 0;
    Object.defineProperty(crypto, "getRandomValues", {
      value: (bytes: Uint8Array) => {
        if (++calls === 2) throw new Error("Session ID unavailable");
        return random(bytes);
      },
    });
  });
  await input.press("Enter");
  await expect(page.getByRole("alert").filter({ hasText: "消息未发送" })).toBeVisible();
  await expect(input).toHaveValue(draft);
  await expect(page.getByRole("article")).toHaveCount(0);
  expect(requests).toHaveLength(0);
  await send.click();
  await expect(page.getByText("测试回复 1")).toBeVisible();
  await expect(page.getByText(/消息未发送/)).toHaveCount(0);
  await expect(input).toHaveValue("");
  expect(requests).toHaveLength(1);
});

test("source details identify the verified PDF and indexed page separately", async ({ page }) => {
  const { input, send } = await openChat(page);
  await page.route("**/chat", (route) => route.fulfill({
    contentType: "text/event-stream",
    headers: { "Access-Control-Allow-Origin": "*" },
    body: [
      'event: meta\ndata: {"summary":"","degraded":false}',
      'event: verdict\ndata: {"label":"回答","labelEn":"Answer","lede":[{"t":"text","s":"核对页码"},{"t":"cite","n":1}]}',
      'event: cite\ndata: {"n":1,"book":"Core Rules - New 40K Core Rules","section":"05.04","page":18,"wiki":""}',
      'event: done\ndata: {"ok":true}',
    ].join("\n\n") + "\n\n",
  }));
  await input.fill("核对来源");
  await send.click();
  await page.getByText("来源 · 1 条").click();
  await expect(page.getByText("PDF p.19（索引 p.18）", { exact: false })).toBeVisible();
});
