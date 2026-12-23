// Work without an account in the interface (decision 243). The bench has [guest] on (tools/dev/server.sh).
import { execFileSync } from "node:child_process";
import { expect, test, type Page } from "@playwright/test";
import { freshUser } from "./devices";
import { KEY, SERVER, build, createFromExample, openWithKey, sim, signIn } from "./stand";

const account = (page: Page) => sim(page, (api) => api.account());
const names = (page: Page) => sim(page, (api) => api.projects().map((p) => p.name));
const stored = (page: Page, key: string) => page.evaluate((name) => localStorage.getItem(name), key);

async function enter(page: Page): Promise<void> {
  await page.goto("/?debug=1");
  await page.getByTestId("login-guest").click();
  await expect(page.getByTestId("example-menu")).toBeVisible();
}

// The server's /v1/health with guests on or off, or no answer at all.
async function health(page: Page, guest: boolean | null): Promise<void> {
  await page.unroute(`${SERVER}/v1/health`);
  await page.route(`${SERVER}/v1/health`, (route) =>
    guest === null
      ? route.abort()
      : route.fulfill({ json: { status: "ok", guest }, headers: { "Access-Control-Allow-Origin": "*" } }),
  );
}

test("гость собирает и запускает пример; ни один запрос не несёт Authorization", async ({ page }) => {
  const paths: string[] = [];
  const signed: string[] = [];
  page.on("request", (request) => {
    if (!request.url().startsWith(SERVER)) return;
    paths.push(new URL(request.url()).pathname);
    if ("authorization" in request.headers()) signed.push(request.url());
  });
  await enter(page);
  expect(await account(page)).toMatchObject({ kind: "guest", login: null, name: null });
  await createFromExample(page, "blink3");
  expect(await build(page)).toBe("ok");
  await page.getByTestId("run").click();
  await expect.poll(() => sim(page, (api) => api.state().run)).toBe("running");
  await expect(page.getByTestId("tab-assistant")).toHaveCount(0);
  expect(paths).toContain("/v1/build");
  expect(paths).not.toContain("/v1/info");
  expect(signed).toEqual([]);
});

test("перезагрузка оставляет гостя и открытый проект", async ({ page }) => {
  await enter(page);
  await createFromExample(page, "blink3");
  await page.reload();
  await expect(page.getByTestId("project-name")).toHaveText("blink3");
  expect((await account(page)).kind).toBe("guest");
});

test("тестбенч гостю закрыт с пояснением, запуск в обход кнопки не прерывает работу", async ({ page }) => {
  await enter(page);
  await createFromExample(page, "blink3");
  await page.getByTestId("tab-testbench").click();
  await expect(page.getByTestId("testbench-guest")).toContainText("после входа");
  await expect(page.getByTestId("testbench-run")).toBeDisabled();
  await expect.poll(() => sim(page, (api) => (api.fileRoles().testbenches ?? []).length)).toBeGreaterThan(0);
  const answer = await page.evaluate(() =>
    (window as unknown as { fpgasimLab: { call: (name: string, args: object) => Promise<unknown> } }).fpgasimLab.call(
      "run_testbench",
      {},
    ),
  );
  expect(JSON.stringify(answer)).toContain("после входа");
  expect((await account(page)).kind).toBe("guest");
});

test("«Войти» в меню гостя ведёт к форме; вход забирает проекты гостя в учётную запись", async ({ page, request }) => {
  const user = await freshUser(request, "guest");
  await enter(page);
  await createFromExample(page, "blink3");
  await page.getByTestId("back").click();
  await expect.poll(() => names(page)).toEqual(["blink3"]);
  await expect(page.getByTestId("account-name")).toHaveText("Без входа");
  await page.getByTestId("account-menu").click();
  await page.getByTestId("account-logout").click();
  await expect(page.getByTestId("login-form")).toBeVisible();
  expect(await stored(page, "fpgasim.guest")).toBeNull();
  await signIn(page, user.login, user.password);
  await expect(page.getByTestId("adopted-notice")).toHaveAttribute("data-count", "1");
  expect(await names(page)).toContain("blink3");
});

test("после выхода чат лаборатории не держит прежний ключ: гость запускает его без ключа", async ({ page }) => {
  await openWithKey(page);
  await createFromExample(page, "blink3");
  await page.getByTestId("tab-lab").click();
  const chat = () => sim(page, (api) => api.labChat());
  await expect.poll(async () => (await chat()).state, { timeout: 30_000 }).toBe("ready");
  expect((await chat()).served).toBe(true);
  await page.getByTestId("back").click();
  const reloaded = page.waitForEvent("load");
  await page.getByTestId("account-menu").click();
  await page.getByTestId("account-logout").click();
  await reloaded;
  await page.getByTestId("login-guest").click();
  await createFromExample(page, "blink3");
  await page.getByTestId("tab-lab").click();
  await expect.poll(async () => (await chat()).state, { timeout: 30_000 }).toBe("ready");
  expect((await chat()).served).toBe(false);
});

test("выход при молчащем сервере и отказ в ключе: чат лаборатории не достаётся следующему гостю", async ({
  page,
  request,
}) => {
  const chat = () => sim(page, (api) => api.labChat());
  const startChat = async (served: boolean) => {
    await createFromExample(page, "blink3");
    await page.getByTestId("tab-lab").click();
    await expect.poll(async () => (await chat()).state, { timeout: 30_000 }).toBe("ready");
    expect((await chat()).served).toBe(served);
  };
  // The server never answers the sign-out: the page reloads all the same.
  const user = await freshUser(request, "guest");
  await page.goto("/?debug=1");
  await signIn(page, user.login, user.password);
  await startChat(false);
  await page.route("**/v1/auth/logout", () => undefined);
  await page.getByTestId("back").click();
  let reloaded = page.waitForEvent("load");
  await page.getByTestId("account-menu").click();
  await page.getByTestId("account-logout").click();
  await reloaded;
  await expect(page.getByTestId("login-guest")).toBeVisible();
  // The server refuses the key during the work: the guest gets a new page.
  await page.goto("about:blank"); // a change of the address after # alone does not load the page
  await openWithKey(page);
  await startChat(true);
  await page.route("**/v1/build", (route) =>
    route.fulfill({
      status: 401,
      headers: { "Access-Control-Allow-Origin": "*" },
      json: { error: { code: "UNAUTHORIZED", message: "" } },
    }),
  );
  await page.getByTestId("build").click();
  await expect(page.getByText("Для сборки нужен вход")).toBeVisible();
  await page.getByTestId("back").click();
  reloaded = page.waitForEvent("load");
  await page.getByTestId("login-guest").click();
  await reloaded;
  await startChat(false);
});

test("ссылка с ключом заменяет гостя", async ({ page }) => {
  await enter(page);
  await page.goto("about:blank");
  await page.goto(`/?debug=1#key=${encodeURIComponent(KEY)}`);
  await expect.poll(async () => (await account(page)).kind).toBe("key");
  expect(await stored(page, "fpgasim.guest")).toBeNull();
});

test("сервер без гостей: кнопки нет, сохранённый выбор ведёт к форме входа", async ({ page }) => {
  await enter(page);
  await health(page, false);
  await page.reload();
  await expect(page.getByTestId("login-form")).toBeVisible();
  await expect(page.getByTestId("login-guest")).toHaveCount(0);
  expect((await account(page)).kind).toBe("none");
  expect(await stored(page, "fpgasim.guest")).toBeNull();
});

test("сервер не ответил гостю: «Повторить» возвращает гостя", async ({ page }) => {
  await enter(page);
  await health(page, null);
  await page.reload();
  await expect(page.getByTestId("login-problem")).toHaveAttribute("data-problem", "unreachable");
  expect(await stored(page, "fpgasim.guest")).toBe("1");
  await health(page, true);
  await page.getByTestId("login-retry").click();
  await expect(page.getByTestId("example-menu")).toBeVisible();
  expect((await account(page)).kind).toBe("guest");
});

// Decision 244: the warm-up after a deployment sends the request of the interface, so the cache key is the same.
test("прогретый пример гость получает из кеша", async ({ page }) => {
  execFileSync("node", ["../tools/headless/run.mjs", "--warm", "--server", SERVER, "../examples/shift_chain"], {
    env: { ...process.env, FPGASIM_KEY: KEY },
  });
  await enter(page);
  await createFromExample(page, "shift_chain");
  expect(await build(page)).toBe("ok");
  expect(await sim(page, (api) => api.state().build.cached)).toBe(true);
});
