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

function lab(
  page: Page,
  name: string,
  args: Record<string, unknown> = {},
): Promise<Answer> {
  return page.evaluate(
    ([n, a]) => window.fpgasimLab?.call(n, a) as Promise<Answer>,
    [name, args] as const,
  );
}

test("лаборатория: пример, сборка, прогон, выходы, правка и отказы", async ({
  page,
}) => {
  test.setTimeout(120_000);
  await openWithKey(page);
  expect(await page.evaluate(() => window.fpgasimLab?.operations.length)).toBe(
    17,
  );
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
  const leds = (
    ran.outputs as { id: string; frequency_hz: number | null }[]
  ).filter((o) => o.id.startsWith("led"));
  expect(leds.find((l) => l.id === "led0")?.frequency_hz).toBeCloseTo(1, 0);
  expect(leds.find((l) => l.id === "led2")?.frequency_hz).toBeCloseTo(4, 0);
  expect(await lab(page, "press", { button: "s1", ms: 50 })).toMatchObject({
    ok: true,
  });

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
  expect(await sim(page, (api) => api.file("top.v"))).toContain(
    "reg [2:0]  q = 0\n",
  );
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
  const calls = await sim(page, (api) =>
    api.lab().map((c) => `${c.name}:${String(c.ok)}`),
  );
  expect(calls).toEqual([
    "build:false",
    "open_example:true",
    "run:false",
    "build:true",
    "run:true",
    "press:true",
    "apply_edit:true",
    "run:false",
    "build:false",
    "nope:false",
  ]);
});
