// Tests that fail on purpose with secrets in the error (started only by e2e/tests/prod-mask.spec.ts).
import { expect, test } from "@playwright/test";
import { IN_SOURCE } from "./source";

const KEY = process.env.FPGASIM_KEY ?? "";
const PASSWORD = process.env.FPGASIM_USER_PASSWORD ?? "";
const SERVER = process.env.FPGASIM_SERVER ?? "";
// In parts: the reports quote this file.
const SESSION = ["session", "token", "of", "the", "account"].join("-");

// The open page is a part of the case: while it closes, the error of the interrupted request gets into the report.
test("request", async ({ page, request }) => {
  await page.goto("about:blank");
  // The server never answers: the parent interrupts the run, or the request ends by its time limit.
  await request.post(`${SERVER}/v1/build`, {
    headers: { Authorization: `Bearer ${KEY}` },
    data: {},
    timeout: Number(process.env.MASK_TIMEOUT),
  });
});

test("texts", () => {
  expect(IN_SOURCE).not.toBe("");
  console.log(`log ${KEY}`);
  console.error(`log ${PASSWORD}`);
  expect.soft(`/#key=${encodeURIComponent(KEY)}`).toBe("");
  expect.soft(JSON.stringify({ token: SESSION, password: PASSWORD })).toBe("");
  expect(`Authorization: Bearer ${SESSION}`).toBe("");
});
