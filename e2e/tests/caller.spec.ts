// The demo site "Verilog tutor" (decision 245) calls the lab's network from another site: its page on 127.0.0.1, the
// lab on localhost. The models of both networks are scripted here at the visitor's router; the consent card, the
// lab's bridge frame, the guest build and the simulation are real.
import { execFileSync } from "node:child_process";
import { existsSync, mkdtempSync, readFileSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { extname, join } from "node:path";
import { expect, test, type Page } from "@playwright/test";

const port = process.env.FPGASIM_WEB_PORT ?? "";
const LAB = `http://localhost:${port}`;
const CALLER = `http://127.0.0.1:${port}`;
const ROUTER = "https://openrouter.ai/api/v1";
const SERVER = process.env.FPGASIM_SERVER ?? "";
const TYPES: Record<string, string> = {
  ".html": "text/html",
  ".js": "text/javascript",
  ".mjs": "text/javascript",
  ".json": "application/json",
  ".css": "text/css",
};

// As in bridge.spec.ts: the caller's page is fulfilled by the test, so Chromium takes it for a public site.
test.use({ launchOptions: { args: ["--disable-features=LocalNetworkAccessChecks"] } });

let folder = "";
let site = "";
test.beforeAll(() => {
  folder = mkdtempSync(join(tmpdir(), "caller-e2e-"));
  site = join(folder, "site");
  execFileSync("../tools/agentic/build-caller.sh", [LAB, site], { stdio: "pipe" });
});
test.afterAll(() => {
  rmSync(folder, { recursive: true });
});

interface Message {
  role: string;
  content: string | null;
}
interface ModelRequest {
  messages: Message[];
  tools?: { function: { name: string } }[];
}

// One reply of a scripted model: a tool call or a text.
type Reply = { tool: string; args: unknown } | { text: string };

// The tutor reads the exercise, asks the lab with the code, then answers with what the lab said. The lab's front agent
// takes the files out of the request, checks the design and answers with the frequency of pin 15 (led[0]).
function script(request: ModelRequest): Reply {
  const names = (request.tools ?? []).map((t) => t.function.name);
  const results = request.messages.filter((m) => m.role === "tool").map((m) => m.content ?? "");
  const last = results.at(-1) ?? "";
  if (names.includes("website_read_exercise")) {
    if (results.length === 0) return { tool: "website_read_exercise", args: {} };
    if (results.length === 1) {
      const state = JSON.parse(last) as {
        result: { files: { path: string; content: string }[]; question_for_the_lab: string };
      };
      const files = state.result.files.map((f) => `${f.path}\n${f.content}`).join("\n");
      return { tool: "fpga_lab", args: { request: `${state.result.question_for_the_lab}\n${files}` } };
    }
    return { text: `Tutor: ${last}` };
  }
  if (results.length === 0) {
    const asked = request.messages.filter((m) => m.role === "user").at(-1)?.content ?? "";
    const [, top, cst] = /top\.v\n([\s\S]*)\ntop\.cst\n([\s\S]*)$/.exec(asked) ?? [];
    const files = [
      { path: "top.v", content: top },
      { path: "top.cst", content: cst },
    ];
    return { tool: "website_check_design", args: { files, ms: 2000 } };
  }
  const hz = /"pin":15,[^}]*"frequency_hz":([\d.]+)/.exec(last)?.[1];
  return { text: hz ? `led[0] measured ${hz} Hz` : `no frequency: ${last}` };
}

function stream(reply: Reply): string {
  const delta =
    "text" in reply
      ? { content: reply.text }
      : {
          tool_calls: [
            {
              index: 0,
              id: "call-1",
              type: "function",
              function: { name: reply.tool, arguments: JSON.stringify(reply.args) },
            },
          ],
        };
  const finish = "text" in reply ? "stop" : "tool_calls";
  const chunks = [{ choices: [{ index: 0, delta }] }, { choices: [{ index: 0, delta: {}, finish_reason: finish }] }];
  return `${chunks.map((c) => `data: ${JSON.stringify(c)}\n\n`).join("")}data: [DONE]\n\n`;
}

// The caller's page and the visitor's router; returns the page errors and the requests that left for the lab.
async function openCaller(
  page: Page,
): Promise<{ problems: string[]; toLab: string[]; signed: string[]; models: string[] }> {
  const problems: string[] = [];
  const toLab: string[] = [];
  const signed: string[] = [];
  const models: string[] = [];
  const headers = readFileSync(join(site, "_headers"), "utf8");
  const policy = /^\/\*\n {2}Content-Security-Policy: (.*)$/m.exec(headers)?.[1] ?? "";
  expect(policy).toContain(`frame-src ${LAB};`);
  await page.route(`${CALLER}/**`, async (route) => {
    const path = new URL(route.request().url()).pathname;
    const file = join(site, path === "/" ? "index.html" : path);
    if (!existsSync(file)) return route.fulfill({ status: 404, body: "" });
    await route.fulfill({
      body: readFileSync(file),
      contentType: TYPES[extname(file)] ?? "application/octet-stream",
      headers: { "Content-Security-Policy": policy },
    });
  });
  await page.route(`${ROUTER}/**`, async (route) => {
    const cors = { "Access-Control-Allow-Origin": "*", "Access-Control-Allow-Headers": "*" };
    if (route.request().method() === "OPTIONS") return route.fulfill({ status: 204, headers: cors });
    if (!route.request().url().endsWith("/chat/completions")) {
      return route.fulfill({
        json: { data: [{ id: "anthropic/claude-sonnet-5.6" }, { id: "openai/gpt-oss-120b" }] },
        headers: cors,
      });
    }
    const request = route.request().postDataJSON() as ModelRequest & { model: string };
    models.push(request.model);
    const reply = script(request);
    await route.fulfill({ body: stream(reply), contentType: "text/event-stream", headers: cors });
  });
  page.on("pageerror", (error) => problems.push(error.message));
  page.on("console", (message) => {
    if (message.text().includes("Content Security Policy")) problems.push(message.text());
  });
  page.on("request", (request) => {
    if (request.url().startsWith(LAB)) toLab.push(request.url());
    if (request.url().startsWith(SERVER) && request.headers().authorization) signed.push(request.url());
  });
  await page.goto(`${CALLER}/`);
  await expect(page.locator("#assistant-status")).toContainText("needs your AI provider key");
  // The visitor's key goes in by the settings panel; a key with this prefix picks OpenRouter there.
  await page.getByRole("textbox", { name: "API key" }).fill("sk-or-v1-test");
  await page.getByRole("button", { name: "Save and start" }).click();
  await expect(page.locator("#agent-app")).not.toContainText("API key required", { timeout: 30_000 });
  return { problems, toLab, signed, models };
}

async function ask(page: Page, text: string): Promise<void> {
  await page.locator("#ns-input").fill(text);
  await page.locator("#ns-send").click();
}

test("демо-сайт: лаборатория другого сайта собирает код посетителя и меряет частоту", async ({ page }) => {
  test.setTimeout(120_000);
  const { problems, toLab, signed, models } = await openCaller(page);
  const chat = page.locator("#ns-msgs");
  const card = chat.locator(".ns-consent");
  await ask(page, "What is wrong with my code?");
  await expect(card).toContainText("FPGA SIM lab", { timeout: 30_000 });
  // The model the panel filled in for the OpenRouter key (decision 258).
  expect(models[0]).toBe("openai/gpt-oss-120b");
  await expect(card).toContainText("Does led[0] blink at 1 Hz? Simulate 2000 ms.");
  expect(toLab).toEqual([]); // nothing reaches the lab before the visitor answers
  await card.getByRole("button", { name: "Allow", exact: true }).click();
  await expect(chat).toContainText("Tutor:", { timeout: 60_000 });
  await expect(chat).toContainText("led[0] measured 2 Hz"); // the exercise's mistake: twice too fast
  // FPGASIM_SHOTS=<folder>: a picture of the page after an answer, for a look by eye.
  if (process.env.FPGASIM_SHOTS) await page.screenshot({ path: `${process.env.FPGASIM_SHOTS}/caller-answer.png` });

  // The corrected code: the same question gives 1 Hz.
  const code = page.locator("#code");
  await code.fill((await code.inputValue()).replace("CLK_HZ / 4", "CLK_HZ / 2"));
  await ask(page, "And now?");
  await card.getByRole("button", { name: "Allow", exact: true }).click({ timeout: 30_000 });
  await expect(chat).toContainText("led[0] measured 1 Hz", { timeout: 60_000 });
  expect(signed).toEqual([]);
  expect(problems).toEqual([]);
});

test("демо-сайт: отказ на карточке — в лабораторию не ушло ничего", async ({ page }) => {
  const { toLab } = await openCaller(page);
  await ask(page, "What is wrong with my code?");
  await page.locator("#ns-msgs .ns-consent").getByRole("button", { name: "Decline" }).click({ timeout: 30_000 });
  await expect(page.locator("#ns-msgs")).toContainText("The user declined", { timeout: 30_000 });
  expect(toLab).toEqual([]);
});

test("лаборатория проходит проверку партнёра для адреса демо-сайта", () => {
  const check = "../third_party/agentic-web/scripts/check_partner.mjs";
  const text = execFileSync("node", [check, `${LAB}/fpga_lab`, "--origin", CALLER], { encoding: "utf8" });
  expect(text).toContain(`OK: ${LAB}/fpga_lab can be called from ${CALLER}.`);
});
