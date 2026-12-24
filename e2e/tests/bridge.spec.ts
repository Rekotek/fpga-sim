// The agent lab's bridge (decision 221) as another site sees it: a page on 127.0.0.1 (another site than localhost)
// loads the bridge frame of localhost with the runtime's own client, reads the shared catalog and runs the actions.
// The frame builds as a guest (decision 220): no request it sends has an Authorization header.
import { expect, test } from "@playwright/test";

const port = process.env.FPGASIM_WEB_PORT ?? "";
const SITE = `http://localhost:${port}`;
const CALLER = `http://127.0.0.1:${port}`;
const SERVER = process.env.FPGASIM_SERVER ?? "";

type Catalog = { name: string; effect: string }[];

// The caller's page is fulfilled by the test, so Chromium counts it as a public site, and its Local Network Access
// check refuses a frame from localhost. On the web both sites are public and the check does not apply.
test.use({ launchOptions: { args: ["--disable-features=LocalNetworkAccessChecks"] } });

test("мост лаборатории: другой сайт читает примеры и проверяет проект гостем", async ({ page }) => {
  test.setTimeout(180_000);
  // The caller's page has no content policy; its other files are this site's, fetched from localhost.
  await page.route(`${CALLER}/**`, async (route) => {
    const url = new URL(route.request().url());
    if (url.pathname === "/caller.html") {
      await route.fulfill({ contentType: "text/html", body: "<!doctype html><title>caller</title><body></body>" });
      return;
    }
    const response = await route.fetch({ url: SITE + url.pathname + url.search });
    await route.fulfill({ response });
  });
  const scripts: string[] = [];
  page.on("request", (request) => {
    if (request.resourceType() === "script") scripts.push(request.url());
  });
  const toServer: { url: string; authorization: string | null }[] = [];
  page.on("request", (request) => {
    if (SERVER && request.url().startsWith(SERVER)) {
      toServer.push({ url: request.url(), authorization: request.headers().authorization ?? null });
    }
  });
  // The bridge has the site's content policy without frame-ancestors (decision 236): other sites frame it.
  const policy = async (path: string) =>
    (await page.request.get(SITE + path)).headers()["content-security-policy"] ?? "";
  const sitePolicy = await policy("/");
  expect(sitePolicy).toContain("frame-ancestors 'none'");
  expect(await policy("/bridge/action-bridge.html")).toBe(sitePolicy.replace("; frame-ancestors 'none'", ""));
  // A path under /bridge/ that is no file is a 404 page, never the application framed under the bridge's policy.
  const missing = await page.request.get(`${SITE}/bridge/no-such-page`);
  expect(missing.status()).toBe(404);
  expect(await missing.text()).not.toContain('id="root"');
  expect(await policy("/bridge/no-such-page")).toBe(await policy("/bridge/action-bridge.html"));
  await page.goto(`${CALLER}/caller.html`);
  const run = (name: string | null, args: unknown = {}) =>
    page.evaluate(
      async ([bridge, action, input]) => {
        const { ActionBridgeClient } = (await import(
          /* @vite-ignore */ `${location.origin}/runtime/action-transport.js`
        )) as {
          ActionBridgeClient: new (
            url: string,
            brand?: unknown,
          ) => {
            connect(popup?: boolean): Promise<void>;
            request(type: string, payload?: unknown): Promise<unknown>;
            dispose(): void;
          };
        };
        const client = new ActionBridgeClient(bridge);
        try {
          await client.connect(false);
          return action === null
            ? await client.request("catalog")
            : await client.request("execute", { name: action, args: input, requestId: crypto.randomUUID() });
        } finally {
          client.dispose();
        }
      },
      [`${SITE}/bridge/action-bridge.html`, name, args] as const,
    );

  const catalog = (await run(null)) as Catalog;
  expect(catalog.map((a) => a.name).sort()).toEqual(["check_design", "list_examples", "read_example"]);
  expect(new Set(catalog.map((a) => a.effect))).toEqual(new Set(["read"]));

  const listed = (await run("list_examples")) as { ok: boolean; examples: { name: string; description: string }[] };
  expect(listed.ok).toBe(true);
  expect(listed.examples.find((e) => e.name === "blink3")?.description).toContain("led[0]");
  const read = (await run("read_example", { name: "blink3" })) as { ok: boolean; files: { path: string }[] };
  expect(read.files.map((f) => f.path)).toContain("top.v");
  expect(await run("read_example", { name: "nope" })).toEqual({
    ok: false,
    reason: "Unknown example; call list_examples",
  });

  // blink3: led[0] at 1 Hz, led[1] at 2 Hz, led[2] at 4 Hz (the comment at the top of its top.v).
  const checked = (await run("check_design", { example: "blink3", ms: 1000 })) as {
    ok: boolean;
    built: boolean;
    pins: { port: string | null; bit: number | null; frequency_hz: number | null }[];
  };
  expect(checked).toMatchObject({ ok: true, built: true });
  const led = (bit: number) => checked.pins.find((p) => p.port === "led" && p.bit === bit)?.frequency_hz;
  expect(led(0)).toBeCloseTo(1, 0);
  expect(led(1)).toBeCloseTo(2, 0);
  expect(led(2)).toBeCloseTo(4, 0);

  // A broken design: the build errors come back with file and line.
  const files = read.files.map((f) => f as { path: string; content: string });
  const broken = files.map((f) => (f.path === "top.v" ? { ...f, content: f.content.replace("endmodule", "") } : f));
  const failed = (await run("check_design", { files: broken, ms: 10 })) as { built: boolean; errors: unknown[] };
  expect(failed.built).toBe(false);
  expect(failed.errors.length).toBeGreaterThan(0);

  // A press: buttons lights led[0] (pin 15, lit at zero) while S1 is held.
  type Pin = { pin: number; level: number; toggles: number; active_level: number; lit_at_end: boolean };
  const pin15 = async (presses: unknown[]) => {
    const r = (await run("check_design", { example: "buttons", ms: 4, presses })) as { pins: Pin[] };
    return r.pins.find((p) => p.pin === 15);
  };
  expect(await pin15([])).toMatchObject({ toggles: 0, level: 1, active_level: 0, lit_at_end: false });
  expect(await pin15([{ button: "s1", at_ms: 1, for_ms: 2 }])).toMatchObject({ toggles: 2, level: 1 });
  expect(
    await run("check_design", { example: "buttons", ms: 4, presses: [{ button: "s9", at_ms: 1, for_ms: 1 }] }),
  ).toMatchObject({ ok: false });
  // The UART: uart_hello sends its line at the first clock and every second.
  const hello = (await run("check_design", { example: "uart_hello", ms: 1100 })) as { uart: string };
  expect(hello.uart).toBe("Hello, FPGA SIM!\r\nHello, FPGA SIM!\r\n");

  // Wall time of the longest check on a lesson: a turn of the caller's runtime has 90 s.
  const started = Date.now();
  expect(await run("check_design", { example: "lesson10_uart", ms: 2000 })).toMatchObject({ ok: true, built: true });
  const wallMs = Date.now() - started;
  console.log(`check_design lesson10_uart 2000 ms: ${String(wallMs)} ms of wall time`);
  expect(wallMs).toBeLessThan(30_000);

  // The frame never loads the page's own entry: it has no app, store or saved credential.
  expect(scripts.filter((url) => /\/assets\/index-[^/]*\.js$/.test(url))).toEqual([]);
  expect(toServer.length).toBeGreaterThan(0);
  expect(toServer.filter((r) => r.authorization !== null)).toEqual([]);
});
