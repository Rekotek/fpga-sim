// The agent lab's operations (decision 217) on the local bench: window.fpgasimLab drives the page through the same
// functions as the buttons, refuses with { ok: false, reason } and never throws; __fpgasim.lab() lists the calls.
import { expect, test, type Page } from "@playwright/test";
import { openWithKey, sim } from "./stand";

type Answer = { ok: boolean; reason?: string } & Record<string, unknown>;

declare global {
  interface Window {
    fpgasimLab?: {
      operations: string[];
      call(name: string, args?: unknown): Promise<unknown>;
      check(args: unknown): unknown;
    };
  }
}

function lab(page: Page, name: string, args: Record<string, unknown> = {}): Promise<Answer> {
  return page.evaluate(([n, a]) => window.fpgasimLab?.call(n, a) as Promise<Answer>, [name, args] as const);
}

test("лаборатория: пример, сборка, прогон, выходы, правка и отказы", async ({ page }) => {
  test.setTimeout(120_000);
  await openWithKey(page);
  expect(await page.evaluate(() => window.fpgasimLab?.operations.length)).toBe(17);
  expect(await lab(page, "build")).toEqual({
    ok: false,
    reason: "No project is open; call open_example first",
  });

  const opened = await lab(page, "open_example", { name: "blink3" });
  expect(opened).toMatchObject({
    ok: true,
    reused: false,
    project: { name: "blink3" },
  });
  expect(await lab(page, "run", { action: "run_for", ms: 100 })).toMatchObject({
    ok: false,
    reason: "The design is not built; call build first",
  });
  expect(await lab(page, "build")).toMatchObject({
    ok: true,
    top: "top.v",
    loaded: true,
  });

  // blink3: led[0] at 1 Hz, led[2] at 4 Hz (the comment at the top of top.v).
  const ran = await lab(page, "run", { action: "run_for", ms: 1000 });
  expect(ran.ok).toBe(true);
  const leds = (ran.outputs as { id: string; frequency_hz: number | null }[]).filter((o) => o.id.startsWith("led"));
  expect(leds.find((l) => l.id === "led0")?.frequency_hz).toBeCloseTo(1, 0);
  expect(leds.find((l) => l.id === "led2")?.frequency_hz).toBeCloseTo(4, 0);
  expect(await lab(page, "press", { button: "s1", ms: 50 })).toMatchObject({
    ok: true,
  });

  // record: the signals of the built design over simulated time; the recording settings do not make the build stale.
  const signals = (await lab(page, "list_signals")).signals as { path: string; width: number }[];
  const wanted = signals
    .filter((x) => x.width === 1)
    .slice(0, 2)
    .map((x) => x.path);
  expect(wanted.length).toBeGreaterThan(0);
  const recorded = await lab(page, "record", { signals: wanted, ms: 300 });
  expect(recorded.ok).toBe(true);
  expect(Object.keys(recorded).filter((k) => k !== "ok")).toEqual(wanted);
  expect(await lab(page, "lab_state")).toMatchObject({ simulation: { stale: false } });
  const sent = await lab(page, "uart_send", { text: "hi", ms: 10 });
  expect(sent).toMatchObject({ ok: true });
  const uart = (sent.outputs as { type: string; sent: number }[]).find((o) => o.type === "uart");
  expect(uart?.sent).toBe(2);
  const bench = await lab(page, "run_testbench", { file: "tb_top.v" });
  expect(bench).toMatchObject({ ok: true, file: "tb_top.v" });
  expect(["ok", "failed"]).toContain(bench.status);

  // apply_edit: the check refuses stale text without a change; a broken line makes the build fail with errors.
  const check = await page.evaluate(() =>
    window.fpgasimLab?.check({
      path: "top.v",
      old_text: "no such text",
      new_text: "x",
    }),
  );
  expect(check).toMatchObject({ ok: false, field: "old_text" });
  const edit = {
    path: "top.v",
    old_text: "reg [2:0]  q = 0;",
    new_text: "reg [2:0]  q = 0",
  };
  expect(await lab(page, "apply_edit", edit)).toMatchObject({
    ok: true,
    path: "top.v",
    stale: true,
  });
  expect(await sim(page, (api) => api.file("top.v"))).toContain("reg [2:0]  q = 0\n");
  expect(await lab(page, "run", { action: "run" })).toMatchObject({
    ok: false,
    reason: "The files changed after the last build; call build first",
  });
  const failed = await lab(page, "build");
  expect(failed).toMatchObject({ ok: false, reason: "The build failed" });
  expect((failed.errors as unknown[]).length).toBeGreaterThan(0);

  expect(await lab(page, "nope")).toEqual({
    ok: false,
    reason: "Unknown operation nope",
  });
  const calls = await sim(page, (api) => api.lab().map((c) => `${c.name}:${String(c.ok)}`));
  expect(calls).toEqual([
    "build:false",
    "open_example:true",
    "run:false",
    "build:true",
    "run:true",
    "press:true",
    "list_signals:true",
    "record:true",
    "lab_state:true",
    "uart_send:true",
    "run_testbench:true",
    "apply_edit:true",
    "run:false",
    "build:false",
    "nope:false",
  ]);
});

// The runtime calls the operations of one model answer back to back. The late `state` of a reset ended the wait for
// the step that came after it: run_for answered with the outputs at 0 ps.
test("лаборатория: прогон сразу после сброса даёт выходы в конце прогона", async ({ page }) => {
  test.setTimeout(120_000);
  await openWithKey(page);
  expect(await lab(page, "open_example", { name: "blink3" })).toMatchObject({ ok: true });
  expect(await lab(page, "build")).toMatchObject({ ok: true, loaded: true });
  for (let i = 0; i < 3; i++) {
    const [reset, ran] = await page.evaluate(async () => {
      const call = (args: unknown) => window.fpgasimLab?.call("run", args) as Promise<Answer>;
      return [await call({ action: "reset" }), await call({ action: "run_for", ms: 2000 })] as const;
    });
    expect(reset).toEqual({ ok: true, run: "paused", time_ps: "0" });
    expect(ran).toMatchObject({ ok: true, run: "paused", time_ps: "2000000000000" });
    const leds = (ran.outputs as { id: string; frequency_hz: number | null }[]).filter((o) => o.id.startsWith("led"));
    expect(leds.map((l) => l.frequency_hz)).toEqual([1, 2, 4, 0, 0, 0]);
  }
});
