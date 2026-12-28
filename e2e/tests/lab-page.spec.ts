// The lab's own page /lab (decision 254): a visitor without an account gets the open example and the agents' chat
// at once; the organizers' check of the agentic web challenge drives the page the same way.
import { expect, test, type Page } from "@playwright/test";
import { editAndSave, freshUser, serverProjects, serverToken } from "./devices";
import { KEY, SERVER, createFromExample, openAs, sim, signOut } from "./stand";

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

test("адрес /lab срабатывает один раз: перезагрузка оставляет проект, новое открытие берёт его же с правками", async ({
  page,
}) => {
  await page.goto("/lab?debug=1");
  await expectLab(page);
  await expect.poll(() => page.url()).toMatch(/\/\?debug=1#p=[0-9a-f-]+$/);
  await editAndSave(page, "top.v", "// правка посетителя");
  // The write to storage ends a little after the "unsaved" mark is cleared (as in stage4.spec.ts).
  await page.waitForTimeout(600);
  await page.reload();
  await expectLab(page);
  // The visitor's own key: the button reloads the page, and the chat comes back with the key.
  await page.locator("#ns-key").fill("stand-in-key");
  const reloaded = page.waitForEvent("load");
  await page.locator("#ns-apply").click();
  await reloaded;
  await expectLab(page);
  expect(await sim(page, (api) => api.labProvider())).not.toEqual([]);
  await page.goto("about:blank");
  await page.goto("/lab?debug=1");
  await expectLab(page);
  await expect(page.getByTestId("editor")).toContainText("правка посетителя");
  expect(await names(page)).toEqual(["blink3"]);
});

test("возврат от OpenRouter без адреса проекта открывает лабораторию; закрытый проект она не открывает", async ({
  page,
}) => {
  await page.goto("/lab?debug=1");
  await expectLab(page);
  await page.goto("about:blank");
  await page.goto("/?debug=1&code=stand-in&state=stand-in");
  await expectLab(page);
  await page.getByTestId("back").click();
  await expect(page.getByTestId("example-menu")).toBeVisible();
  await page.goto("about:blank");
  await page.goto("/?debug=1&code=stand-in&state=stand-in");
  await expect(page.getByTestId("example-menu")).toBeVisible();
  expect(await sim(page, (api) => api.labChat().state)).toBe("idle");
});

test("проект лаборатории открыт в другой вкладке: список с пояснением, второй проект не заводится", async ({
  page,
  context,
  request,
}) => {
  await openAs(page, await freshUser(request, "labbusy"));
  await createFromExample(page, "blink3");
  const lab = await context.newPage();
  await lab.goto("/lab?debug=1");
  await expect(lab.getByTestId("project-busy")).toBeVisible();
  expect(await names(lab)).toEqual(["blink3"]);
});

test("выход в другой вкладке ведёт вкладку лаборатории к форме, а не в гостя", async ({ page, context, request }) => {
  const user = await freshUser(request, "labtab");
  await openAs(page, user);
  const lab = await context.newPage();
  await lab.goto("/lab?debug=1");
  await expectLab(lab);
  await signOut(page);
  await expect(lab.getByTestId("login-form")).toBeVisible();
  expect((await account(lab)).kind).toBe("none");
});

test("проект учётной записи с сервера открывается, а не заводится второй раз", async ({ page, browser, request }) => {
  const user = await freshUser(request, "labdup");
  await openAs(page, user);
  await createFromExample(page, "blink3");
  const token = await serverToken(request, user);
  const onServer = async () => (await serverProjects(request, token)).map((p) => p.name);
  await expect.poll(onServer).toEqual(["blink3"]);
  // Another browser of the account, where the project has never been.
  const other = await browser.newContext({ baseURL: new URL(page.url()).origin });
  const lab = await other.newPage();
  await lab.addInitScript(
    (session) => {
      localStorage.setItem("fpgasim.session", session.token);
      localStorage.setItem("fpgasim.login", session.login);
    },
    { token, login: user.login },
  );
  await lab.goto("/lab?debug=1");
  await expectLab(lab);
  await sim(lab, (api) => api.syncNow());
  expect(await names(lab)).toEqual(["blink3"]);
  expect(await onServer()).toEqual(["blink3"]);
  await other.close();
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
  request,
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
  const user = await freshUser(request, "labform");
  await page.getByTestId("login-name").fill(user.login);
  await page.getByTestId("login-password").fill(user.password);
  await page.getByTestId("login-submit").click();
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

test("без ключа видны сразу поле ключа и поле вопроса; настройки прокручиваются в своей колонке", async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 700 });
  await page.goto("/lab?debug=1");
  await expectLab(page);
  // The settings stand beside the chat, from their start (decision 266): nothing has to be scrolled to connect a
  // provider or to see where a question goes.
  const key = page.locator("#ns-key");
  // FPGASIM_SHOTS=<folder>: pictures of the lab without a key in both themes, for a look by eye.
  if (process.env.FPGASIM_SHOTS) {
    await page.screenshot({ path: `${process.env.FPGASIM_SHOTS}/lab-no-key.png` });
    await page.emulateMedia({ colorScheme: "dark" });
    await page.screenshot({ path: `${process.env.FPGASIM_SHOTS}/lab-no-key-dark.png` });
    await page.emulateMedia({ colorScheme: "light" });
  }
  await expect(page.getByText("In use: no key yet")).toBeInViewport({ ratio: 1 });
  await expect(key).toBeInViewport({ ratio: 1 });
  await expect(page.locator("#ns-apply")).toBeInViewport({ ratio: 1 });
  await expect(page.locator("#ns-send")).toBeInViewport({ ratio: 1 });
  // The mouse wheel moves the settings column only: the question field stays where it is.
  await key.hover();
  await page.mouse.wheel(0, 3000);
  await expect(page.locator(".ns-settings-advanced > summary")).toBeInViewport({ ratio: 1 });
  await expect(page.locator("#ns-send")).toBeInViewport({ ratio: 1 });
  await page.mouse.wheel(0, -3000);
  await expect(page.getByText("In use: no key yet")).toBeInViewport({ ratio: 1 });
  // Another tab and back: the node is moved, and a moved node loses its scroll position.
  await page.getByTestId("tab-messages").click();
  await page.getByTestId("tab-lab").click();
  await expect(key).toBeInViewport({ ratio: 1 });
});
