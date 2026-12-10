// What the interface shows when the server refuses by a limit of one account or key (decisions 227, 228).
// The limits themselves are checked by the server tests; here the server answer is replaced, and the test
// reads the text the user sees.
import { expect, test, type Page, type Route } from "@playwright/test";
import { device, editAndSave, freshUser, syncNow } from "./devices";
import { ADMIN, USER, build, createFromExample, openWithKey, sim } from "./stand";

async function refuse(page: Page, url: RegExp, status: number, error: Record<string, unknown>): Promise<void> {
  await page.route(url, (route: Route) => {
    if (route.request().method() !== "POST") return route.fallback();
    return route.fulfill({
      status,
      contentType: "application/json",
      headers: { "access-control-allow-origin": "*" },
      body: JSON.stringify({ error }),
    });
  });
}

test("квота учётной записи: отказ синхронизации называет предел в мегабайтах", async ({
  browser,
  baseURL,
  request,
}) => {
  test.skip(!ADMIN.password || !USER.password, "стенд не завёл учётные записи (e2e/run.sh)");
  const user = await freshUser(request, "q");
  const [context, page] = await device(browser, baseURL, user);
  await createFromExample(page, "blink3");
  await syncNow(page);
  await refuse(page, /\/v1\/projects\/[^/]+\/sync$/, 413, {
    code: "PROJECT_TOO_LARGE",
    text: "Проекты учётной записи занимают больше 50 МБ: удалите ненужные файлы или проекты",
    args: { reason: "accountTooLarge", megabytes: 50 },
  });
  await editAndSave(page, "top.v", "// сверх квоты\n");
  const status = page.getByTestId("sync-status");
  await expect(status).toHaveAttribute("data-state", "error", { timeout: 15_000 });
  const shown = await sim(page, async (api) => (await api.sync())?.error ?? null);
  expect(shown).toBe("Проекты учётной записи занимают больше 50 МБ: удалите ненужные файлы или проекты");
  await context.close();
});

test("предел заданий владельца: сборка показывает отказ «слишком много запросов»", async ({ page }) => {
  await openWithKey(page);
  await createFromExample(page, "blink3");
  await refuse(page, /\/v1\/build$/, 429, {
    code: "RATE_LIMITED",
    text: "Слишком много ваших заданий сразу, дождитесь ответа на предыдущие",
  });
  expect(await build(page)).toBe("error");
  expect(await sim(page, (api) => api.state().build.errorCode)).toBe("RATE_LIMITED");
  await expect(page.getByTestId("build-status")).toHaveText(
    "Сборка не выполнена: Слишком много запросов, подождите минуту",
  );
});
