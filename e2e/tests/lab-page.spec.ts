// The lab's own page /lab (decision 254): a visitor without an account gets the open example and the agents' chat
// at once; the organizers' check of the agentic web challenge drives the page the same way.
import { expect, test, type Page } from "@playwright/test";
import { KEY, SERVER, USER, sim, signIn } from "./stand";

const account = (page: Page) => sim(page, (api) => api.account());
const names = (page: Page) => sim(page, (api) => api.projects().map((p) => p.name));

async function expectLab(page: Page): Promise<void> {
  await expect(page.getByTestId("project-name")).toHaveText("blink3");
  await expect(page.getByTestId("tab-lab")).toHaveAttribute("aria-selected", "true");
  await expect.poll(() => sim(page, (api) => api.labChat().state), { timeout: 30_000 }).toBe("ready");
}

for (const path of ["/lab", "/lab.html", "/lab/"]) {
  test(`${path} без входа открывает пример и чат лаборатории, форма входа не показывается`, async ({ page }) => {
    await page.addInitScript(() => {
      const seen = window as unknown as { formSeen?: boolean };
      new MutationObserver(() => {
        if (document.querySelector("[data-testid=login-form]")) seen.formSeen = true;
      }).observe(document, { childList: true, subtree: true });
    });
    await page.goto(`${path}?debug=1`);
    await expectLab(page);
    expect((await account(page)).kind).toBe("guest");
    expect(await page.evaluate(() => (window as unknown as { formSeen?: boolean }).formSeen ?? false)).toBe(false);
  });
}

test("повторное открытие /lab не плодит проекты; перезагрузка оставляет открытый проект и вкладку", async ({
  page,
}) => {
  await page.goto("/lab?debug=1");
  await expectLab(page);
  await page.reload();
  await expectLab(page);
  await page.goto("about:blank");
  await page.goto("/lab?debug=1");
  await expectLab(page);
  expect(await names(page)).toEqual(["blink3"]);
});

test("«Войти» на странице лаборатории ведёт к форме входа, а не снова в гостя", async ({ page }) => {
  await page.goto("/lab?debug=1");
  await expectLab(page);
  await page.getByTestId("back").click();
  await page.getByTestId("account-menu").click();
  await page.getByTestId("account-logout").click();
  await expect(page.getByTestId("login-form")).toBeVisible();
  expect(new URL(page.url()).pathname).toBe("/");
});

test("ссылка судей на /lab входит с ключом", async ({ page }) => {
  await page.goto(`/lab?debug=1#key=${encodeURIComponent(KEY)}`);
  await expectLab(page);
  expect((await account(page)).kind).toBe("key");
  expect(await sim(page, (api) => api.labChat().served)).toBe(true);
});

test("сервер без гостей: /lab показывает форму входа; главная без входа по-прежнему показывает форму", async ({
  page,
}) => {
  await page.goto("/?debug=1");
  await expect(page.getByTestId("login-form")).toBeVisible();
  expect((await account(page)).kind).toBe("none");
  await page.route(`${SERVER}/v1/health`, (route) =>
    route.fulfill({
      json: { status: "ok", guest: false },
      headers: { "Access-Control-Allow-Origin": "*" },
    }),
  );
  await page.goto("/lab?debug=1");
  await expect(page.getByTestId("login-form")).toBeVisible();
  await expect(page.getByTestId("login-guest")).toHaveCount(0);
  expect((await account(page)).kind).toBe("none");
  // A sign-in at this form leads to the lab too.
  await signIn(page, USER.login, USER.password);
  await expectLab(page);
  expect((await account(page)).kind).toBe("session");
});

test("сервер не ответил: после «Повторить» страница открывает лабораторию", async ({ page }) => {
  await page.route(`${SERVER}/v1/health`, (route) => route.abort());
  await page.goto("/lab?debug=1");
  await expect(page.getByTestId("login-problem")).toHaveAttribute("data-problem", "unreachable");
  await page.unroute(`${SERVER}/v1/health`);
  await page.getByTestId("login-retry").click();
  await expectLab(page);
});
