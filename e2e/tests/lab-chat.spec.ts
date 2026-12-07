// The agent lab's tab (decision 219) on the local bench: the agentic web runtime in the page calls the build
// server's /v1/llm with the development key; the server runs the scripted lab model (decision 219), whose markers
// make the agents call one site action each: "#state" reads the lab, "#bench" asks the bench agent,
// "#edit path|old|new" changes a file through the confirmation dialog, "#fail" fails the model call.
import { expect, test, type Page } from "@playwright/test";
import { freshUser } from "./devices";
import { ADMIN, createFromExample, openAs, openWithKey, sim } from "./stand";

async function ask(page: Page, text: string): Promise<void> {
  const before = await page.locator("#ns-msgs .ns-msg.bot").count();
  await page.locator("#ns-input").fill(text);
  await page.locator("#ns-send").click();
  await expect(page.locator("#ns-msgs .ns-msg.bot")).toHaveCount(before + 1, { timeout: 30_000 });
}

const lastAnswer = (page: Page) => page.locator("#ns-msgs .ns-msg.bot").last();

async function openLab(page: Page): Promise<void> {
  await page.getByTestId("tab-lab").click();
  await expect.poll(() => sim(page, (api) => api.labChat().state), { timeout: 30_000 }).toBe("ready");
}

test("лаборатория агентов: чат через /v1/llm, действия сайта, диалог правки и ошибка модели", async ({ page }) => {
  test.setTimeout(180_000);
  await openWithKey(page);
  await createFromExample(page, "blink3");
  await openLab(page);
  expect(await sim(page, (api) => api.labChat())).toEqual({ state: "ready", served: true, error: null });
  await expect(page.getByTestId("lab-status")).toHaveText("Assistant connected to this page.");

  await ask(page, "#state what is open?");
  await expect(lastAnswer(page)).toContainText("Scripted website_lab_state:");
  await expect(lastAnswer(page)).toContainText("blink3");

  // A tab switch moves the chat aside, it does not end it.
  await page.getByTestId("tab-messages").click();
  await page.getByTestId("tab-lab").click();
  await ask(page, "#bench");
  await expect(lastAnswer(page)).toContainText("Scripted bench:");
  expect(await sim(page, (api) => api.lab().map((c) => c.name))).toEqual(["lab_state", "lab_state"]);

  // apply_edit: the page's dialog; the confirm button changes the file.
  const line = "reg [2:0]  q = 0;";
  await page.locator("#ns-input").fill(`#edit top.v|${line}|reg [2:0]  q = 3'b001;`);
  await page.locator("#ns-send").click();
  const dialog = page.locator("dialog.assistant-review");
  await expect(dialog).toBeVisible({ timeout: 30_000 });
  await expect(dialog.getByRole("heading")).toHaveText("Change this file?");
  await expect(dialog).toContainText(line);
  await dialog.getByRole("button", { name: "Change the file" }).click();
  await expect(lastAnswer(page)).toContainText("Scripted website_apply_edit:", { timeout: 30_000 });
  expect(await sim(page, (api) => api.file("top.v"))).toContain("reg [2:0]  q = 3'b001;");

  // The decline button changes nothing.
  await page.locator("#ns-input").fill("#edit top.v|3'b001|3'b111");
  await page.locator("#ns-send").click();
  await expect(dialog).toBeVisible({ timeout: 30_000 });
  await dialog.getByRole("button", { name: "Keep the file" }).click();
  await expect(lastAnswer(page)).toContainText("Scripted website_apply_edit:", { timeout: 30_000 });
  expect(await sim(page, (api) => api.file("top.v"))).toContain("reg [2:0]  q = 3'b001;");

  // Stale text: the page's check refuses before any dialog, and the agent gets the reason.
  await ask(page, "#edit top.v|no such line|x");
  await expect(dialog).toHaveCount(0);
  await expect(lastAnswer(page)).toContainText("old_text is not in the file");

  // A failed model call shows the server's own text in the chat (the error body crosses origins).
  await page.locator("#ns-input").fill("#fail");
  await page.locator("#ns-send").click();
  await expect(page.locator("#ns-msgs")).toContainText("The lab's model did not answer", { timeout: 30_000 });
});

test("лаборатория без допуска: свой ключ посетителя, к /v1/llm запросов нет", async ({ page, request }) => {
  // A fresh account of its own: a project left in the permanent bench account breaks sync.spec.ts.
  test.skip(!ADMIN.password, "стенд не завёл учётные записи (e2e/run.sh)");
  const user = await freshUser(request, "lab");
  const relayed: string[] = [];
  page.on("request", (request) => {
    if (request.url().includes("/v1/llm")) relayed.push(request.url());
  });
  await openAs(page, user);
  await createFromExample(page, "blink3");
  await openLab(page);
  expect(await sim(page, (api) => api.labChat())).toEqual({ state: "ready", served: false, error: null });
  await expect(page.getByTestId("lab-status")).toContainText("needs your AI provider key");
  expect(relayed).toEqual([]);
});
