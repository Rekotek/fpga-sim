// A key must not get into the output and the reports of make e2e-prod (decision 256). On 2026-12-25 an interrupted run
// left the request with the key in error-context.md. The check starts the production configuration with made-up
// secrets and a server that never answers.
import { spawn } from "node:child_process";
import { readFileSync, readdirSync, statSync } from "node:fs";
import { createServer } from "node:http";
import type { AddressInfo } from "node:net";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import { expect, test } from "@playwright/test";

const E2E = fileURLToPath(new URL("..", import.meta.url));
const KEY = "made-up/key+0123456789_abcdefghij";
const PASSWORD = "made-up password 42";
const SECRETS = [KEY, encodeURIComponent(KEY), PASSWORD, "session-token-of-the-account"];

// All text files of a folder.
const readAll = (folder: string) =>
  readdirSync(folder, { recursive: true, encoding: "utf8" })
    .map((name) => join(folder, name))
    .filter((path) => statSync(path).isFile())
    .map((path) => readFileSync(path, "utf8"))
    .join("\n");

async function run(out: string, cache: string, interrupt: boolean): Promise<{ output: string; reports: string }> {
  const server = createServer();
  await new Promise<void>((done) => server.listen(0, "127.0.0.1", done));
  const env = Object.fromEntries(
    Object.entries(process.env).filter(([name]) => !/^(TEST_|PLAYWRIGHT|PW_|FORCE_COLOR|FPGASIM_)/.test(name)),
  );
  const url = `http://127.0.0.1:${String((server.address() as AddressInfo).port)}`;
  const child = spawn(process.execPath, ["node_modules/@playwright/test/cli.js", "test", "-c", "prod-mask"], {
    cwd: E2E,
    env: {
      ...env,
      FPGASIM_KEY: KEY,
      FPGASIM_USER_PASSWORD: PASSWORD,
      FPGASIM_WEB_URL: url,
      FPGASIM_SERVER: url,
      MASK_OUT: out,
      PWTEST_CACHE_DIR: cache,
      MASK_TIMEOUT: interrupt ? "60000" : "500",
    },
  });
  let output = "";
  child.stdout.on("data", (part: Buffer) => (output += part.toString()));
  child.stderr.on("data", (part: Buffer) => (output += part.toString()));
  // As on 2026-12-25: the main process dies, the worker loses its channel and still writes its report.
  if (interrupt) server.on("request", () => child.kill("SIGKILL"));
  await new Promise((done) => child.on("exit", done));
  // The worker outlives a killed main process for a moment.
  await expect.poll(() => readAll(out), { timeout: 10_000 }).toContain("/v1/build");
  server.closeAllConnections();
  server.close();
  const reports = readAll(out);
  return { output, reports };
}

for (const interrupt of [false, true]) {
  test(`ключ не попадает в вывод и отчёты make e2e-prod: ${interrupt ? "прогон прерван" : "тесты упали"}`, async ({}, info) => {
    const cache = info.outputPath("playwright-transform-cache");
    const { output, reports } = await run(info.outputPath("reports"), cache, interrupt);
    // The request is in the reports: without this the check would pass on empty ones.
    expect(reports).toContain("Bearer ***");
    if (!interrupt) expect(output).toContain("log ***");
    // The compiled tests are shared by all runs on the machine: the mask must not touch them.
    expect(readAll(cache)).toContain("Bearer in-the-source");
    for (const secret of SECRETS) {
      expect(output.includes(secret), `вывод содержит ${secret}`).toBe(false);
      expect(reports.includes(secret), `отчёт содержит ${secret}`).toBe(false);
    }
  });
}
