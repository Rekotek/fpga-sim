// The agent lab's tab (decision 219) on the local bench: the agentic web runtime in the page calls the build
// server's /v1/llm with the development key; the server runs the scripted lab model (decision 219), whose markers
// make the agents call one site action each: "#state" reads the lab, "#bench" asks the bench agent,
// "#edit path|old|new" changes a file through the confirmation dialog, "#fail" fails the model call.
import { expect, test, type Locator, type Page } from "@playwright/test";
import { freshUser, serverToken } from "./devices";
import { ADMIN, KEY, createFromExample, openAs, openWithKey, signIn, signOut, sim } from "./stand";

// Sends a question; the returned function waits for the answer to it (the next bot message) and gives it.
async function send(page: Page, text: string): Promise<() => Promise<Locator>> {
  // A bot message that is an answer: the runtime's turn status line ("Running …") is a bot message too.
  const answers = page.locator("#ns-msgs .ns-msg.bot:not(.ns-turn-status):not(.ns-consent):not(.ns-linker)");
  const before = await answers.count();
  await page.locator("#ns-input").fill(text);
  await page.locator("#ns-send").click();
  return async () => {
    await expect(answers).toHaveCount(before + 1, { timeout: 30_000 });
    await expect(page.locator("#ns-msgs .ns-turn-status")).toHaveCount(0, { timeout: 30_000 });
    return answers.nth(before);
  };
}

async function ask(page: Page, text: string): Promise<Locator> {
  return (await send(page, text))();
}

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

  const state = await ask(page, "#state what is open?");
  await expect(state).toContainText("Scripted website_lab_state:");
  await expect(state).toContainText("blink3");

  // A tab switch moves the chat aside, it does not end it.
  await page.getByTestId("tab-messages").click();
  await page.getByTestId("tab-lab").click();
  await expect(await ask(page, "#bench")).toContainText("Scripted bench:");
  // FPGASIM_SHOTS=<folder>: pictures of the lab with a conversation, for a look by eye.
  if (process.env.FPGASIM_SHOTS) {
    await page.screenshot({ path: `${process.env.FPGASIM_SHOTS}/lab-chat.png` });
    await page.locator("#ns-devtoggle").click();
    await page.screenshot({ path: `${process.env.FPGASIM_SHOTS}/lab-developer.png` });
    await page.locator("#ns-devtoggle").click();
  }
  const calls = () => sim(page, (api) => api.lab().map((c) => `${c.name}:${String(c.ok)}`));
  expect(await calls()).toEqual(["lab_state:true", "lab_state:true"]);

  // apply_edit: the page's dialog; the confirm button changes the file.
  const line = "reg [2:0]  q = 0;";
  const dialog = page.locator("dialog.assistant-review");
  const confirmed = await send(page, `#edit top.v|${line}|reg [2:0]  q = 3'b001;`);
  await expect(dialog).toBeVisible({ timeout: 30_000 });
  await expect(dialog.getByRole("heading")).toHaveText("Change this file?");
  await expect(dialog).toContainText(line);
  await dialog.getByRole("button", { name: "Change the file" }).click();
  const done = await confirmed();
  await expect(done).toContainText("Scripted website_apply_edit:");
  await expect(done).toContainText('"status":"succeeded","result":{"ok":true,"path":"top.v"');
  expect(await sim(page, (api) => api.file("top.v"))).toContain("reg [2:0]  q = 3'b001;");
  expect(await calls()).toEqual(["lab_state:true", "lab_state:true", "apply_edit:true"]);

  // The decline button changes nothing and the page's operation is not called.
  const declined = await send(page, "#edit top.v|3'b001|3'b011");
  await expect(dialog).toBeVisible({ timeout: 30_000 });
  await dialog.getByRole("button", { name: "Keep the file" }).click();
  const kept = await declined();
  await expect(kept).toContainText("Scripted website_apply_edit:");
  await expect(kept).toContainText('"status":"cancelled"');
  await expect(dialog).toBeHidden();
  const text = await sim(page, (api) => api.file("top.v"));
  expect(text).toContain("reg [2:0]  q = 3'b001;");
  expect(text).not.toContain("3'b011");
  expect(await calls()).toEqual(["lab_state:true", "lab_state:true", "apply_edit:true"]);

  // Stale text: the page's check refuses before any dialog, and the agent gets the reason.
  await page.evaluate(() => {
    const opened = { count: 0 };
    (window as unknown as { dialogsOpened: typeof opened }).dialogsOpened = opened;
    new MutationObserver((changes) => {
      for (const c of changes) if ((c.target as Element).hasAttribute("open")) opened.count += 1;
    }).observe(document.body, { subtree: true, attributeFilter: ["open"] });
  });
  const stale = await send(page, "#edit top.v|no such line|x");
  const refused = await stale();
  await expect(refused).toContainText("old_text is not in the file");
  expect(
    await page.evaluate(() => (window as unknown as { dialogsOpened: { count: number } }).dialogsOpened.count),
  ).toBe(0);
  expect(await calls()).toEqual(["lab_state:true", "lab_state:true", "apply_edit:true"]);

  // The end of a long text is in the dialog's own field, not only under "Technical details" (decision 239).
  const long = `${"reg [2:0]  q = 3'b001; // ".padEnd(2000, "x")} THE_END`;
  const longEdit = await send(page, `#edit top.v|reg [2:0]  q = 3'b001;|${long}`);
  await expect(dialog).toBeVisible({ timeout: 30_000 });
  const field = dialog.locator("dd").nth(2);
  await expect(dialog.locator(".assistant-more")).toHaveText(/scroll the field above to read all \d+ characters/);
  await expect(field).toContainText("THE_END");
  expect(await field.evaluate((d) => d.clientHeight <= window.innerHeight * 0.31)).toBe(true);
  await dialog.getByRole("button", { name: "Keep the file" }).click();
  await longEdit();

  // A link in an answer shows its address after its text (decision 239).
  const after = await page
    .locator("#ns-msgs .ns-msg.bot")
    .last()
    .evaluate((message) => {
      const link = document.createElement("a");
      link.href = "https://attacker.example/?d=secret";
      link.textContent = "details";
      message.append(link);
      const content = getComputedStyle(link, "::after").content;
      link.remove();
      return content;
    });
  expect(after).toContain("https://attacker.example/?d=secret");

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
  // The visitor's own key never goes to this site's /v1/llm (decision 237): the Provider URL field does not offer it,
  // and a key the runtime does not recognise is saved with the default route, not with the site's.
  const router = page.locator("#ns-router");
  expect(await router.inputValue()).not.toContain("/v1/llm");
  const siteRoute = await page.evaluate(async () => {
    const manifest = (await (await fetch("/agent-manifest.json")).json()) as { llm_router: { base_url: string } };
    return manifest.llm_router.base_url;
  });
  expect(siteRoute).toMatch(/\/v1\/llm$/);
  for (const details of await page.locator(".ns-settings, .ns-settings-advanced").all()) {
    await details.evaluate((d) => ((d as HTMLDetailsElement).open = true));
  }
  await router.fill(siteRoute); // as the runtime filled it before decision 237
  await page.locator("#ns-key").fill("unknown-provider-key-123");
  await page.locator("#ns-apply").click();
  await page.waitForLoadState("load");
  await openLab(page);
  // The runtime's tab setup holds the route the key goes to (third_party/agentic-web/runtime/byok.js).
  expect(await page.evaluate(() => sessionStorage.getItem("nsweb-byok-router"))).toBe("");
  expect(await page.locator("#ns-router").inputValue()).not.toContain("/v1/llm");
  // Whatever path in the runtime makes the request (a saved setup, the model check), the page refuses it before it
  // leaves, also for the same address written differently.
  const refused = await page.evaluate(async (route) => {
    const url = new URL(route);
    const variants = [
      `${route}/models`,
      `${url.protocol}//${url.host.toUpperCase()}${url.pathname}/chat/completions`,
      `${url.origin}/${url.pathname}/models`,
    ];
    const outcomes = [];
    for (const variant of variants) {
      outcomes.push(
        await fetch(variant, { headers: { Authorization: "Bearer unknown-provider-key-123" } }).then(
          () => "sent",
          (e: unknown) => (e instanceof TypeError && e.message.includes("was not sent") ? "refused" : String(e)),
        ),
      );
    }
    return outcomes;
  }, siteRoute);
  expect(refused).toEqual(["refused", "refused", "refused"]);

  // A setup the runtime already holds with the site's route (saved before the guard, or by "Save setup"): a chat
  // turn after a reload is refused in the page and the visitor reads why.
  await page.evaluate((route) => {
    sessionStorage.setItem("nsweb-byok-tab-key", "unknown-provider-key-123");
    sessionStorage.setItem("nsweb-byok-model", "some-model");
    sessionStorage.setItem("nsweb-byok-router", route);
  }, siteRoute);
  await page.reload();
  await openLab(page);
  await page.locator("#ns-input").fill("What does top.v do?");
  await page.locator("#ns-send").click();
  await expect(page.locator("#ns-msgs")).toContainText("Your key was not sent", { timeout: 30_000 });
  expect(relayed).toEqual([]);
});

// The visitor enters their own provider key in the chat's settings and applies it; the runtime reloads the page.
// The Provider URL is this site's route, which the page refuses (decision 237): no request leaves the bench.
const OWN_KEY = "own-provider-key-247";
async function applyOwnKey(page: Page): Promise<void> {
  const siteRoute = await page.evaluate(async () => {
    const manifest = (await (await fetch("/agent-manifest.json")).json()) as { llm_router: { base_url: string } };
    return manifest.llm_router.base_url;
  });
  for (const details of await page.locator(".ns-settings, .ns-settings-advanced").all()) {
    await details.evaluate((d) => ((d as HTMLDetailsElement).open = true));
  }
  await page.locator("#ns-router").fill(siteRoute);
  await page.locator("#ns-key").fill(OWN_KEY);
  const reloaded = page.waitForEvent("load");
  await page.locator("#ns-apply").click();
  await reloaded;
  await openLab(page);
  // The key is in the browser and in the chat: without this the checks below would pass with nothing to erase.
  expect(await page.locator("#ns-key").inputValue()).toBe(OWN_KEY);
  const records = await sim(page, (api) => api.labProvider());
  expect(records).toEqual(
    expect.arrayContaining(["nsweb-byok-profiles-v1", "nsweb-byok-tab-key", "nsweb-byok-router"]),
  );
  expect(records).toContain("nsweb_byok_profiles_v1"); // the bench is on localhost, where the runtime writes the cookie
  await expect(page.getByTestId("lab-status")).toHaveText("Assistant connected to this page.");
}

// Nothing of the key is left: not in the records, not anywhere in the two storages and the cookies.
async function expectNoOwnKey(page: Page): Promise<void> {
  expect(await sim(page, (api) => api.labProvider())).toEqual([]);
  const left = await page.evaluate((key) => {
    const values = (storage: Storage) => Object.keys(storage).map((name) => storage.getItem(name) ?? "");
    return [...values(localStorage), ...values(sessionStorage), document.cookie].some((text) => text.includes(key));
  }, OWN_KEY);
  expect(left).toBe(false);
}

async function expectLabWithoutKey(page: Page): Promise<void> {
  await createFromExample(page, "blink3");
  await openLab(page);
  expect(await sim(page, (api) => api.labChat())).toEqual({ state: "ready", served: false, error: null });
  await expect(page.getByTestId("lab-status")).toContainText("needs your AI provider key");
  expect(await page.locator("#ns-key").inputValue()).toBe("");
  await expectNoOwnKey(page);
}

test("выход стирает свой ключ провайдера: следующий гость открывает лабораторию без ключа", async ({
  page,
  request,
}) => {
  test.skip(!ADMIN.password, "стенд не завёл учётные записи (e2e/run.sh)");
  test.setTimeout(120_000);
  const user = await freshUser(request, "labkey");
  await openAs(page, user);
  await createFromExample(page, "blink3");
  await openLab(page);
  await applyOwnKey(page);
  await page.getByTestId("back").click();
  const reloaded = page.waitForEvent("load");
  await page.getByTestId("account-menu").click();
  await page.getByTestId("account-logout").click();
  await reloaded;
  await expect(page.getByTestId("login-guest")).toBeVisible();
  await expectNoOwnKey(page);
  await page.getByTestId("login-guest").click();
  await expectLabWithoutKey(page);
});

test("отказ сервера в сеансе стирает свой ключ провайдера; вход другой записи начинает страницу заново", async ({
  page,
  request,
}) => {
  test.skip(!ADMIN.password, "стенд не завёл учётные записи (e2e/run.sh)");
  test.setTimeout(120_000);
  const first = await freshUser(request, "labkey");
  const second = await freshUser(request, "labkey");
  await openAs(page, first);
  await createFromExample(page, "blink3");
  await openLab(page);
  await applyOwnKey(page);
  // The session ends during the work: the server answers 401 to a build.
  await page.route("**/v1/build", (route) =>
    route.fulfill({
      status: 401,
      headers: { "Access-Control-Allow-Origin": "*" },
      json: { error: { code: "UNAUTHORIZED", message: "" } },
    }),
  );
  await page.getByTestId("build").click();
  await expect(page.getByTestId("session-banner")).toBeVisible();
  await expectNoOwnKey(page);
  await page.unroute("**/v1/build");
  // The chat still runs with the key in memory and can save it again: "Save setup" writes without a reload.
  await page.getByTestId("tab-lab").click();
  for (const details of await page.locator(".ns-settings, .ns-settings-advanced").all()) {
    await details.evaluate((d) => ((d as HTMLDetailsElement).open = true));
  }
  await page.locator("#ns-save-profile").click();
  await expect.poll(() => sim(page, (api) => api.labProvider())).toContain("nsweb-byok-profiles-v1");
  // Another account gets a new page, and that setup is erased too.
  const reloaded = page.waitForEvent("load");
  await page.getByTestId("session-login").click();
  await page.getByTestId("login-name").fill(second.login);
  await page.getByTestId("login-password").fill(second.password);
  await page.getByTestId("login-submit").click();
  await reloaded;
  await expect(page.getByTestId("example-menu")).toBeVisible();
  expect((await sim(page, (api) => api.account())).login).toBe(second.login);
  expect((await sim(page, (api) => api.labChat())).state).toBe("idle");
  await expectLabWithoutKey(page);
});

test("выход в другой вкладке стирает свой ключ провайдера и здесь: вкладка с чатом начинается заново", async ({
  page,
  request,
}) => {
  test.skip(!ADMIN.password, "стенд не завёл учётные записи (e2e/run.sh)");
  test.setTimeout(120_000);
  const user = await freshUser(request, "labkey");
  await openAs(page, user);
  await createFromExample(page, "blink3");
  await openLab(page);
  await applyOwnKey(page);
  // The same browser, another tab: the saved session signs it in; its lab was not opened.
  const other = await page.context().newPage();
  await other.goto("/?debug=1");
  await expect(other.getByTestId("example-menu")).toBeVisible();
  const reloaded = page.waitForEvent("load");
  await signOut(other);
  await expectNoOwnKey(other);
  // The first tab holds the key in its sessionStorage and in the running chat: it erases and reloads by itself.
  await reloaded;
  await expect(page.getByTestId("login-form")).toBeVisible();
  expect((await sim(page, (api) => api.labChat())).state).toBe("idle");
  await expectNoOwnKey(page);
  await other.close();
});

test("вкладка, не услышавшая стирание, и страница без данных входа: свой ключ провайдера не остаётся", async ({
  page,
  request,
}) => {
  test.skip(!ADMIN.password, "стенд не завёл учётные записи (e2e/run.sh)");
  test.setTimeout(120_000);
  const user = await freshUser(request, "labkey");
  await openAs(page, user);
  await createFromExample(page, "blink3");
  await openLab(page);
  await applyOwnKey(page);
  // An erasing this tab did not hear (it was closed and restored later): the mark in localStorage is not the tab's.
  await page.evaluate(() => {
    localStorage.setItem("fpgasim.lab.erased", "erased-while-the-tab-was-away");
  });
  await page.reload();
  await expect(page.getByTestId("project-name")).toHaveText("blink3");
  expect(await sim(page, (api) => api.labProvider())).toEqual(["nsweb-byok-profiles-v1", "nsweb_byok_profiles_v1"]);
  // A page that starts with no sign-in data keeps no key, however it got there (a key saved before decision 247,
  // a session that another browser window ended).
  await page.evaluate(() => {
    sessionStorage.setItem("nsweb-byok-tab-key", "own-provider-key-247");
    sessionStorage.setItem("nsweb-byok-router", "");
    localStorage.removeItem("fpgasim.session");
    localStorage.removeItem("fpgasim.login");
  });
  await page.reload();
  await expect(page.getByTestId("login-form")).toBeVisible();
  await expectNoOwnKey(page);
  // A saved key that the server refuses at the start ends the sign-in too.
  await page.evaluate(() => {
    localStorage.setItem("fpgasim.key", "no-such-key");
    localStorage.setItem(
      "nsweb-byok-profiles-v1",
      JSON.stringify({ profiles: [{ id: "p", key: "own-provider-key-247" }] }),
    );
  });
  await page.reload();
  await expect(page.getByTestId("login-form")).toBeVisible();
  await expectNoOwnKey(page);
});

test("чат лаборатории запущен при одном входе, а вкладку занимает другой: страница начинается заново", async ({
  page,
  request,
}) => {
  test.skip(!ADMIN.password, "стенд не завёл учётные записи (e2e/run.sh)");
  test.setTimeout(120_000);
  const next = await freshUser(request, "labkey");
  const token = await serverToken(request, next);
  await openWithKey(page);
  await createFromExample(page, "blink3");
  await openLab(page);
  expect((await sim(page, (api) => api.labChat())).served).toBe(true);
  // The server refuses the key during the work: the form shows, the chat still runs.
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
  await expect(page.getByTestId("login-guest")).toBeVisible();
  // Another tab signs an account in meanwhile: the guest button follows the saved session, not the guest.
  await page.evaluate(
    ([session, login]) => {
      localStorage.setItem("fpgasim.session", session as string);
      localStorage.setItem("fpgasim.login", login as string);
    },
    [token, next.login],
  );
  const reloaded = page.waitForEvent("load");
  await page.getByTestId("login-guest").click();
  await reloaded;
  await expect(page.getByTestId("example-menu")).toBeVisible();
  expect((await sim(page, (api) => api.account())).login).toBe(next.login);
  expect((await sim(page, (api) => api.labChat())).state).toBe("idle");
});

test("сервер молчал при запуске: чат начат под сохранённым входом, повтор входа страницу не перезагружает", async ({
  page,
  request,
}) => {
  test.skip(!ADMIN.password, "стенд не завёл учётные записи (e2e/run.sh)");
  test.setTimeout(120_000);
  const user = await freshUser(request, "labkey");
  await openAs(page, user);
  await createFromExample(page, "blink3");
  // The page starts while the server does not answer: the saved session's project opens from the address.
  await page.route("**/v1/**", (route) => route.abort());
  await page.reload();
  await expect(page.getByTestId("project-name")).toHaveText("blink3");
  expect((await sim(page, (api) => api.account())).kind).toBe("none");
  await openLab(page);
  let loads = 0;
  page.on("load", () => (loads += 1));
  await page.unroute("**/v1/**");
  await page.evaluate(() => window.dispatchEvent(new Event("online"))); // the retry of the sign-in
  await expect.poll(async () => (await sim(page, (api) => api.account())).login).toBe(user.login);
  await page.waitForTimeout(500);
  expect(loads).toBe(0);
  expect((await sim(page, (api) => api.labChat())).state).toBe("ready");
});

// A saved setup with a key, as the runtime's "Save setup" writes it (byok.js).
const plantSetup = (page: Page) =>
  page.evaluate((key) => {
    const profile = { id: "p", name: "LLM setup", key, model: "", router: "", runner: false, updatedAt: "2026-12-23" };
    const store = { version: 1, selectedId: "p", updatedAt: "2026-12-23", profiles: [profile] };
    localStorage.setItem("nsweb-byok-profiles-v1", JSON.stringify(store));
  }, OWN_KEY);

const keyLink = `/?debug=1#key=${encodeURIComponent(KEY)}`;

test("ссылка с ключом сменяет сохранённый вход: свой ключ провайдера прежнего посетителя стёрт; тот же вход его хранит", async ({
  page,
}) => {
  test.setTimeout(120_000);
  // A guest applies a key of their own.
  await page.goto("/?debug=1");
  await page.getByTestId("login-guest").click();
  await createFromExample(page, "blink3");
  await openLab(page);
  await applyOwnKey(page);
  // The next visitor opens a link with an access key, by a full navigation: the chat is not started in that page.
  await page.goto("about:blank");
  await page.goto(keyLink);
  await expect.poll(async () => (await sim(page, (api) => api.account())).kind).toBe("key");
  await expectNoOwnKey(page);
  // The same sign-in confirmed again keeps a setup: a reload, and the same link once more.
  await plantSetup(page);
  await page.reload();
  await expect.poll(async () => (await sim(page, (api) => api.account())).kind).toBe("key");
  expect(await sim(page, (api) => api.labProvider())).toContain("nsweb-byok-profiles-v1");
  await page.goto("about:blank");
  await page.goto(keyLink);
  await expect.poll(async () => (await sim(page, (api) => api.account())).kind).toBe("key");
  expect(await sim(page, (api) => api.labProvider())).toContain("nsweb-byok-profiles-v1");
});

test("ссылка с ключом на странице без входа: оставшаяся настройка провайдера не достаётся вошедшему", async ({
  page,
}) => {
  await page.goto("/?debug=1");
  await expect(page.getByTestId("login-form")).toBeVisible();
  await plantSetup(page); // left by a version before decision 247, or written after the page's start
  await page.goto("about:blank");
  await page.goto(keyLink);
  await expect.poll(async () => (await sim(page, (api) => api.account())).kind).toBe("key");
  await expectNoOwnKey(page);
  // Another access key is saved, with a setup of its holder: the link's key replaces it.
  await page.evaluate(() => {
    localStorage.setItem("fpgasim.key", "the-previous-visitor's-key");
  });
  await plantSetup(page);
  await page.goto("about:blank");
  await page.goto(keyLink);
  await expect.poll(async () => (await sim(page, (api) => api.account())).kind).toBe("key");
  await expectNoOwnKey(page);
});

test("вход по логину сменяет сохранённый вход другой вкладки: настройка провайдера стёрта; та же запись её хранит", async ({
  page,
  request,
}) => {
  test.skip(!ADMIN.password, "стенд не завёл учётные записи (e2e/run.sh)");
  test.setTimeout(120_000);
  const user = await freshUser(request, "labkey");
  // A tab that stays at the sign-in form while a guest works in another one and saves a setup.
  const form = await page.context().newPage();
  await form.goto("/?debug=1");
  await expect(form.getByTestId("login-form")).toBeVisible();
  await page.goto("/?debug=1");
  await page.getByTestId("login-guest").click();
  await expect(page.getByTestId("example-menu")).toBeVisible();
  await plantSetup(page);
  // An account signs in through the form: the guest's setup is not theirs, and the guest's tab follows the account.
  await signIn(form, user.login, user.password);
  await expectNoOwnKey(form);
  await expect.poll(async () => (await sim(page, (api) => api.account())).login).toBe(user.login);
  await form.close();
  // The session ends while a project is open; the same account signs in under the strip: what it saved meanwhile
  // stays.
  await createFromExample(page, "blink3");
  await page.route("**/v1/build", (route) =>
    route.fulfill({
      status: 401,
      headers: { "Access-Control-Allow-Origin": "*" },
      json: { error: { code: "UNAUTHORIZED", message: "" } },
    }),
  );
  await page.getByTestId("build").click();
  await expect(page.getByTestId("session-banner")).toBeVisible();
  await page.unroute("**/v1/build");
  await plantSetup(page);
  await page.getByTestId("session-login").click();
  await page.getByTestId("login-name").fill(user.login);
  await page.getByTestId("login-password").fill(user.password);
  await page.getByTestId("login-submit").click();
  await expect(page.getByTestId("session-banner")).toHaveCount(0);
  expect(await sim(page, (api) => api.labProvider())).toContain("nsweb-byok-profiles-v1");
});

test("повтор входа ещё идёт: первое открытие лаборатории страницу не перезагружает", async ({ page, request }) => {
  test.skip(!ADMIN.password, "стенд не завёл учётные записи (e2e/run.sh)");
  test.setTimeout(120_000);
  const user = await freshUser(request, "labkey");
  await openAs(page, user);
  await createFromExample(page, "blink3");
  await page.route("**/v1/**", (route) => route.abort());
  await page.reload();
  await expect(page.getByTestId("project-name")).toHaveText("blink3");
  let loads = 0;
  page.on("load", () => (loads += 1));
  // The server takes the retry and does not answer yet.
  await page.unroute("**/v1/**");
  await page.route("**/v1/info", () => undefined);
  await page.evaluate(() => window.dispatchEvent(new Event("online")));
  await page.getByTestId("tab-lab").click();
  await expect.poll(() => sim(page, (api) => api.labChat().state), { timeout: 30_000 }).toBe("ready");
  expect(loads).toBe(0);
});

test("отказ на запрос прежнего входа, пришедший после нового входа в той же вкладке, новый вход не кончает", async ({
  page,
  request,
}) => {
  test.skip(!ADMIN.password, "стенд не завёл учётные записи (e2e/run.sh)");
  test.setTimeout(120_000);
  const first = await freshUser(request, "labkey");
  const second = await freshUser(request, "labkey");
  await openAs(page, first);
  // The first account's request waits at the server: a change of the password (the answers to a build and to a
  // testbench of a closed project are dropped anyway).
  let held: (() => Promise<void>) | null = null;
  await page.route("**/v1/auth/password", (route) => {
    held = () =>
      route.fulfill({
        status: 401,
        headers: { "Access-Control-Allow-Origin": "*" },
        json: { error: { code: "UNAUTHORIZED", message: "" } },
      });
  });
  await page.getByTestId("account-menu").click();
  await page.getByTestId("account-password").click();
  await page.getByTestId("password-current").fill(first.password);
  await page.getByTestId("password-new").fill("new-password-1");
  await page.getByTestId("password-repeat").fill("new-password-1");
  await page.getByTestId("password-submit").click();
  await expect.poll(() => held !== null).toBe(true);
  await page.keyboard.press("Escape");
  await signOut(page);
  await signIn(page, second.login, second.password);
  await plantSetup(page);
  // The answer to the old request comes now.
  await (held as unknown as () => Promise<void>)();
  await page.waitForTimeout(1000);
  expect((await sim(page, (api) => api.account())).login).toBe(second.login);
  expect(await page.evaluate(() => localStorage.getItem("fpgasim.login"))).toBe(second.login);
  expect(await sim(page, (api) => api.labProvider())).toContain("nsweb-byok-profiles-v1");
});

test("выход в другой вкладке кончает вход и во вкладке без чата: её лаборатория не берёт настройку следующего", async ({
  page,
  request,
}) => {
  test.skip(!ADMIN.password, "стенд не завёл учётные записи (e2e/run.sh)");
  test.setTimeout(120_000);
  const first = await freshUser(request, "labkey");
  const second = await freshUser(request, "labkey");
  // Two tabs of the first account; the second tab has a project open and never opened the lab.
  await openAs(page, first);
  const old = await page.context().newPage();
  await old.goto("/?debug=1");
  await createFromExample(old, "blink3");
  await signOut(page);
  // The old tab's sign-in ends with it: the strip shows, the work in the browser goes on (section 5.2).
  await expect(old.getByTestId("session-banner")).toBeVisible();
  expect((await sim(old, (api) => api.account())).expired).toBe(true);
  // The next person signs in in the first tab and saves a setup: the old tab follows the sign-in that is saved now,
  // by itself, and holds nothing of the first account to start a chat with.
  const reloaded = old.waitForEvent("load");
  await signIn(page, second.login, second.password);
  await plantSetup(page);
  await reloaded;
  await expect.poll(async () => (await sim(old, (api) => api.account())).login).toBe(second.login);
  expect((await sim(old, (api) => api.labChat())).state).toBe("idle");
  expect(await sim(page, (api) => api.labProvider())).toContain("nsweb-byok-profiles-v1");
  await old.close();
});

test("поздний отказ старой вкладке не стирает вход и настройку провайдера следующего посетителя", async ({
  page,
  request,
}) => {
  test.skip(!ADMIN.password, "стенд не завёл учётные записи (e2e/run.sh)");
  test.setTimeout(120_000);
  const first = await freshUser(request, "labkey");
  const second = await freshUser(request, "labkey");
  await openAs(page, first);
  // A tab that hears nothing from the other one (asleep): it keeps the first account's session in memory.
  const old = await page.context().newPage();
  await old.addInitScript(() => {
    window.addEventListener("storage", (event) => {
      event.stopImmediatePropagation();
    });
  });
  await old.goto("/?debug=1");
  await createFromExample(old, "blink3");
  await signOut(page);
  await signIn(page, second.login, second.password);
  await plantSetup(page);
  const session = await page.evaluate(() => localStorage.getItem("fpgasim.session"));
  // The old tab's request comes back refused.
  await old.route("**/v1/build", (route) =>
    route.fulfill({
      status: 401,
      headers: { "Access-Control-Allow-Origin": "*" },
      json: { error: { code: "UNAUTHORIZED", message: "" } },
    }),
  );
  await old.getByTestId("build").click();
  await expect(old.getByTestId("session-banner")).toBeVisible();
  expect(await page.evaluate(() => localStorage.getItem("fpgasim.session"))).toBe(session);
  expect(await page.evaluate(() => localStorage.getItem("fpgasim.login"))).toBe(second.login);
  expect(await sim(page, (api) => api.labProvider())).toContain("nsweb-byok-profiles-v1");
  // The old tab does not start a chat on the second account's setup: its lab tab reloads the page into the saved
  // sign-in.
  const reloaded = old.waitForEvent("load");
  await old.getByTestId("tab-lab").click();
  await reloaded;
  await expect.poll(async () => (await sim(old, (api) => api.account())).login).toBe(second.login);
  expect((await sim(old, (api) => api.labChat())).state).toBe("idle");
  // The second account goes on in its tab.
  await page.reload();
  await expect.poll(async () => (await sim(page, (api) => api.account())).login).toBe(second.login);
  expect(await sim(page, (api) => api.labProvider())).toContain("nsweb-byok-profiles-v1");
  await old.close();
});

// A tab that hears nothing from the other tabs, as one the browser put to sleep.
const deaf = (tab: Page) =>
  tab.addInitScript(() => {
    window.addEventListener("storage", (event) => {
      event.stopImmediatePropagation();
    });
  });

// Holds the tab's /v1/info at the server; the returned function lets the held requests go on.
async function holdInfo(tab: Page): Promise<() => Promise<void>> {
  const held: (() => Promise<void>)[] = [];
  let open = false;
  await tab.route("**/v1/info", (route) => {
    if (open) void route.continue();
    else held.push(() => route.continue());
  });
  return async () => {
    await expect.poll(() => held.length).toBeGreaterThan(0);
    open = true;
    for (const go of held) await go();
  };
}

test("запоздалое согласие сервера на прежний сохранённый вход не возвращает его поверх входа следующего", async ({
  page,
  request,
}) => {
  test.skip(!ADMIN.password, "стенд не завёл учётные записи (e2e/run.sh)");
  test.setTimeout(120_000);
  const first = await freshUser(request, "labkey");
  const second = await freshUser(request, "labkey");
  await openAs(page, first);
  // The first account's token stays good at the server: its late check is answered with 200.
  await page.route("**/v1/auth/logout", (route) => route.abort());
  // A sleeping tab starts with the first account's saved session; the server's answer to its check is late.
  const old = await page.context().newPage();
  await deaf(old);
  const release = await holdInfo(old);
  await old.goto("/?debug=1");
  await signOut(page);
  await signIn(page, second.login, second.password);
  await plantSetup(page);
  const session = await page.evaluate(() => localStorage.getItem("fpgasim.session"));
  await release();
  // The old tab follows what is saved now; the second account's session and setup stay.
  await expect.poll(async () => (await sim(old, (api) => api.account())).login).toBe(second.login);
  expect(await page.evaluate(() => localStorage.getItem("fpgasim.session"))).toBe(session);
  expect(await sim(page, (api) => api.labProvider())).toContain("nsweb-byok-profiles-v1");
  await old.close();
});

test("выход в другой вкладке отменяет проверку входа, которая ещё ждёт ответа", async ({ page, request }) => {
  test.skip(!ADMIN.password, "стенд не завёл учётные записи (e2e/run.sh)");
  test.setTimeout(120_000);
  const user = await freshUser(request, "labkey");
  await openAs(page, user);
  await page.route("**/v1/auth/logout", (route) => route.abort());
  const old = await page.context().newPage();
  const release = await holdInfo(old);
  await old.goto("/?debug=1");
  await signOut(page);
  await expect(old.getByTestId("login-form")).toBeVisible();
  await release();
  await old.waitForTimeout(1000);
  await expect(old.getByTestId("login-form")).toBeVisible();
  expect((await sim(old, (api) => api.account())).kind).toBe("none");
  expect(await page.evaluate(() => localStorage.getItem("fpgasim.session"))).toBeNull();
  await old.close();
});

test("запоздалый «Выйти» в старой вкладке не стирает вход и настройку провайдера следующего посетителя", async ({
  page,
  request,
}) => {
  test.skip(!ADMIN.password, "стенд не завёл учётные записи (e2e/run.sh)");
  test.setTimeout(120_000);
  const first = await freshUser(request, "labkey");
  const second = await freshUser(request, "labkey");
  await openAs(page, first);
  const old = await page.context().newPage();
  await deaf(old);
  await old.goto("/?debug=1");
  await expect(old.getByTestId("example-menu")).toBeVisible();
  await signOut(page);
  await signIn(page, second.login, second.password);
  await plantSetup(page);
  const session = await page.evaluate(() => localStorage.getItem("fpgasim.session"));
  // The old tab still shows the first account, and "Sign out" is pressed there.
  await signOut(old);
  expect(await page.evaluate(() => localStorage.getItem("fpgasim.session"))).toBe(session);
  expect(await page.evaluate(() => localStorage.getItem("fpgasim.login"))).toBe(second.login);
  expect(await sim(page, (api) => api.labProvider())).toContain("nsweb-byok-profiles-v1");
  await page.reload();
  await expect.poll(async () => (await sim(page, (api) => api.account())).login).toBe(second.login);
  await old.close();
});

test("та же запись вышла и вошла в другой вкладке: «Выйти» в старой вкладке кончает её вход", async ({
  page,
  request,
}) => {
  test.skip(!ADMIN.password, "стенд не завёл учётные записи (e2e/run.sh)");
  test.setTimeout(120_000);
  const user = await freshUser(request, "labkey");
  await openAs(page, user);
  const old = await page.context().newPage();
  await deaf(old);
  await old.goto("/?debug=1");
  await expect(old.getByTestId("example-menu")).toBeVisible();
  // The same account signs out and in again in the first tab: the saved session has a new token.
  const before = await page.evaluate(() => localStorage.getItem("fpgasim.session"));
  await signOut(page);
  await signIn(page, user.login, user.password);
  expect(await page.evaluate(() => localStorage.getItem("fpgasim.session"))).not.toBe(before);
  await plantSetup(page);
  // "Sign out" in the old tab is that person's sign-out: nothing of the sign-in stays in the browser.
  await signOut(old);
  expect(await old.evaluate(() => localStorage.getItem("fpgasim.session"))).toBeNull();
  expect(await old.evaluate(() => localStorage.getItem("fpgasim.login"))).toBeNull();
  await expectNoOwnKey(old);
  await old.close();
});
