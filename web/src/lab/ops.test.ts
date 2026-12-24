import { describe, expect, test } from "vitest";
import type { ToolSource } from "../assistant/tools";
import { Lab, MAX_RESULT_BYTES, MAX_RUN_MS, TURN_LIMITS, cutBytes, type LabDriver } from "./ops";

// A fixture page: a blink design on the 20K, paused at 1 s, LED 0 toggled 4 times (2 Hz).
function page(over: Partial<LabDriver> = {}) {
  const files = [
    { path: "top.v", content: "module top(output led);\n  // мигаем\n  assign led = 1'b0;\nendmodule\n" },
    { path: "tb.v", content: "module tb; endmodule\n" },
  ];
  const sent: string[] = [];
  const written: { path: string; text: string }[] = [];
  let time = 1_000_000_000_000n;
  let stepping = false;
  let run = "paused";
  const state = {
    project: { name: "blink3", kind: "browser" } as { name: string; kind: string; view?: string } | null,
    loaded: true,
    stale: false,
    build: "ok",
    opened: [] as string[],
  };
  const tools: ToolSource = {
    files: () => files,
    topFile: () => "top.v",
    testbenches: () => ["tb.v"],
    build: () => ({ status: state.build }),
    messages: () => [],
    notices: () => [],
    board: () => "tang-nano-20k",
    parts: () => [
      {
        id: "led0",
        type: "led",
        label: "LED0",
        origin: "board",
        enabled: true,
        pins: { a: 15 },
        settings: { activeLevel: 0 },
      },
      { id: "s1", type: "button", label: "S1", origin: "board", enabled: true, pins: { a: 88 }, settings: {} },
      { id: "uart", type: "uart", label: "UART", origin: "board", enabled: true, pins: {}, settings: {} },
    ],
    binding: () => ({ source: "pins", file: null, rows: [], pins: [], problems: [] }),
    pins: () => [],
    run: () => ({ run, loaded: state.loaded, time: time.toString() }),
    wave: () => null,
    waveChanges: () => [],
    signals: () => [{ path: "top.led" }],
  };
  const driver: LabDriver = {
    tools,
    project: () => state.project,
    examples: () => [
      { name: "blink3", lesson: false },
      { name: "uart_echo", lesson: false },
    ],
    exampleFiles: (name) => (name === "blink3" ? files : []),
    changedFiles: () => [],
    state: () => ({
      run,
      loaded: state.loaded,
      time: time.toString(),
      stepping,
      stale: state.stale,
      build: { status: state.build, errorCode: null },
    }),
    buildError: () => null,
    openExample: (name) => {
      state.opened.push(name);
      state.project = { name, kind: "browser" };
      return Promise.resolve();
    },
    build: () => Promise.resolve(),
    run: () => {
      run = "running";
    },
    pause: () => {
      run = "paused";
    },
    // As on the page: the state message of the reset clears `stepping`, the frame with time 0 comes after it, and the
    // promise ends once both are in.
    reset: async () => {
      await new Promise((resolve) => setTimeout(resolve, 3));
      stepping = false;
      await new Promise((resolve) => setTimeout(resolve, 1));
      time = 0n;
    },
    step: (ps) => {
      stepping = true;
      setTimeout(() => {
        time += ps;
        stepping = false;
      }, 5);
    },
    partState: (id) => (id === "uart" ? { received: 3, sent: 0, terminal: [104, 105, 10] } : { brightness: 0.5 }),
    net: () => ({ level: 1, flags: 1, toggles: 4, duty: 0.5 }),
    partCommand: (id, cmd) => {
      sent.push(`${id}:${cmd}`);
    },
    signals: () => [{ path: "top.led", width: 1, kind: "wire" }],
    startRecord: () => Promise.resolve(null),
    stopRecord: () => undefined,
    recordState: () => null,
    testbench: () => ({
      files: ["tb.v"],
      status: "ok",
      exitCode: 0,
      durationMs: 10,
      stdout: "PASS\n",
      truncated: false,
      diagnostics: [],
      error: null,
    }),
    runTestbench: () => Promise.resolve(),
    writeFile: (path, text) => {
      written.push({ path, text });
      return Promise.resolve(null);
    },
    wait: (ms) => new Promise((resolve) => setTimeout(resolve, Math.min(ms, 5))),
    now: () => performance.now(),
    ...over,
  };
  // A state message that is not the end of the step (a speed change), or the visitor's pause in the middle of it.
  const stateMessage = () => {
    stepping = false;
  };
  return { lab: new Lab(driver), state, sent, written, time: () => time, stateMessage };
}

describe("лаборатория агентов", () => {
  test("действия без вопроса ограничены за один ход, новый ход начинает счёт заново", async () => {
    const { lab } = page();
    const args = { open_example: { name: "blink3" }, build: {}, run_testbench: { file: "tb.v" } };
    for (const [name, limit] of Object.entries(TURN_LIMITS)) {
      for (let i = 0; i < limit; i++) expect((await lab.call(name, args[name as keyof typeof args])).ok).toBe(true);
      const refused = await lab.call(name, args[name as keyof typeof args]);
      expect(refused.ok).toBe(false);
      expect(refused.reason).toContain(`At most ${String(limit)} ${name} calls`);
    }
    expect((await lab.call("read_outputs")).ok).toBe(true);
    lab.startTurn();
    expect((await lab.call("open_example", { name: "blink3" })).ok).toBe(true);
    expect((await lab.call("build")).ok).toBe(true);
  });

  test("запись в копии чужого проекта отклоняется: она меняет fpgasim.json", async () => {
    let started = 0;
    const { lab, state } = page({
      startRecord: () => {
        started += 1;
        return Promise.resolve("stop here");
      },
    });
    state.project = { name: "чужой", kind: "browser", view: "student" };
    expect((await lab.call("record", { signals: ["top.led"] })).reason).toContain("copy of another user's project");
    expect(started).toBe(0);
    state.project = { name: "свой", kind: "browser" };
    await lab.call("record", { signals: ["top.led"] });
    expect(started).toBe(1);
  });

  test("состояние и выходы: частота светодиода по переключениям, журнал UART", async () => {
    const { lab } = page();
    const state = await lab.call("lab_state");
    expect(state).toMatchObject({ ok: true, project: { name: "blink3", board: "tang-nano-20k" }, top: "top.v" });
    const outputs = await lab.call("read_outputs");
    expect(outputs.ok).toBe(true);
    expect(outputs.outputs).toEqual([
      {
        id: "led0",
        type: "led",
        label: "LED0",
        pin: 15,
        level: 1,
        active_level: 0,
        lit_now: false,
        toggles: 4,
        duty: 0.5,
        brightness: 0.5,
        frequency_hz: 2,
      },
      { id: "s1", type: "button", label: "S1", pressed: false, latched: false },
      { id: "uart", type: "uart", label: "UART", received: 3, sent: 0, terminal: "hi\n" },
    ]);
  });

  test("светодиод, который горит при нуле: уровень 1 без переключений — не горит", async () => {
    const read = async (net: { level: number; flags: number; toggles: number; duty: number }) =>
      ((await page({ net: () => net }).lab.call("read_outputs")).outputs as Record<string, unknown>[])[0];
    expect(await read({ level: 1, flags: 1, toggles: 0, duty: 1 })).toMatchObject({ level: 1, lit_now: false });
    expect(await read({ level: 0, flags: 1, toggles: 0, duty: 0 })).toMatchObject({ level: 0, lit_now: true });
    // Nothing drives the pin: the LED is off at any level.
    expect(await read({ level: 0, flags: 0, toggles: 0, duty: 0 })).toMatchObject({ lit_now: false });
  });

  test("чтение файла — как у помощника; русский текст режется по байтам", async () => {
    const { lab } = page();
    expect(await lab.call("read_file", { path: "top.v" })).toMatchObject({ ok: true, truncated: false });
    expect(await lab.call("read_file", { path: "nope.v" })).toEqual({
      ok: false,
      reason: "No such file; call list_files",
    });
    const cut = cutBytes("яяяя", 5);
    expect(cut).toEqual({ text: "яя", cut: true });
  });

  test("отказы без исключений: неизвестная операция, нет сборки, файлы изменены, исключение страницы", async () => {
    const { lab, state } = page();
    expect(await lab.call("format_disk")).toMatchObject({ ok: false, reason: "Unknown operation format_disk" });
    state.stale = true;
    expect(await lab.call("run", { action: "run" })).toMatchObject({
      ok: false,
      reason: "The files changed after the last build; call build first",
    });
    state.loaded = false;
    expect(await lab.call("press", { button: "s1" })).toMatchObject({
      ok: false,
      reason: "The design is not built; call build first",
    });
    state.project = null;
    expect(await lab.call("build")).toMatchObject({ ok: false, reason: "No project is open; call open_example first" });
    const broken = page({
      build: () => Promise.reject(new Error("boom")),
    });
    expect(await broken.lab.call("build")).toEqual({ ok: false, reason: "Unexpected failure: boom" });
    expect(lab.calls.map((c) => [c.name, c.ok])).toEqual([
      ["format_disk", false],
      ["run", false],
      ["press", false],
      ["build", false],
    ]);
  });

  test("прогон на N мс двигает время симуляции и ограничен", async () => {
    const { lab, time } = page();
    const before = time();
    const answer = await lab.call("run", { action: "run_for", ms: 250 });
    expect(answer.ok).toBe(true);
    expect(time() - before).toBe(250_000_000_000n);
    expect(await lab.call("run", { action: "run_for", ms: MAX_RUN_MS + 1 })).toMatchObject({ ok: false });
    expect(await lab.call("run", { action: "jump" })).toMatchObject({ ok: false });
  });

  test("прогон сразу после сброса ждёт конца прогона и считает время от нуля", async () => {
    const { lab, time } = page();
    expect(await lab.call("run", { action: "reset" })).toEqual({ ok: true, run: "paused", time_ps: "0" });
    expect(await lab.call("run", { action: "run_for", ms: 2000 })).toMatchObject({
      ok: true,
      time_ps: "2000000000000",
    });
    expect(time()).toBe(2_000_000_000_000n);
  });

  test("прогон не кончается на постороннем состоянии, а прерванный — отказ, а не выходы", async () => {
    const early = page();
    const answer = early.lab.call("run", { action: "run_for", ms: 250 });
    await new Promise((resolve) => setTimeout(resolve, 1)); // the step has started
    early.stateMessage();
    expect(await answer).toMatchObject({ ok: true, time_ps: "1250000000000" });

    // Paused in the middle: `stepping` clears and the time never reaches the end. The page's clock runs fast here.
    let clock = 0;
    let pauses = 0;
    let stepping = false;
    const cut = page({
      state: () => ({
        run: "paused",
        loaded: true,
        time: "7",
        stepping,
        stale: false,
        build: { status: "ok", errorCode: null },
      }),
      step: () => {
        stepping = true;
      },
      pause: () => {
        pauses += 1;
      },
      wait: (ms) => {
        clock += ms;
        if (clock > 100) stepping = false;
        return Promise.resolve();
      },
      now: () => clock,
    });
    const refused = await cut.lab.call("run", { action: "run_for", ms: 250 });
    expect(refused).toMatchObject({ ok: false, time_ps: "7" });
    expect(refused.reason).toContain("stopped before the end");
    expect(pauses).toBe(1);
  });

  test("нажатие кнопки: нажать, подержать, отпустить; чужая кнопка — отказ", async () => {
    const { lab, sent } = page();
    expect((await lab.call("press", { button: "S1", ms: 20 })).ok).toBe(true);
    expect(sent).toEqual(["s1:press", "s1:release"]);
    expect(await lab.call("press", { button: "s9" })).toMatchObject({ ok: false, reason: "Unknown button; one of s1" });
  });

  test("записи идут по одной: вторая во время первой — отказ", async () => {
    const { lab } = page();
    const first = lab.call("run", { action: "run_for", ms: 10 });
    const second = await lab.call("build");
    expect(second).toEqual({ ok: false, reason: "run is still running; wait for its result" });
    expect((await first).ok).toBe(true);
  });

  test("пример: открытый нетронутый не открывается второй раз", async () => {
    const { lab, state } = page();
    expect(await lab.call("open_example", { name: "blink3" })).toMatchObject({ ok: true, reused: true });
    expect(await lab.call("open_example", { name: "uart_echo" })).toMatchObject({ ok: true, reused: false });
    expect(state.opened).toEqual(["uart_echo"]);
    expect(await lab.call("open_example", { name: "nope" })).toMatchObject({ ok: false });
  });

  test("запись сигналов: только известные сигналы", async () => {
    const { lab } = page();
    expect(await lab.call("record", { signals: ["top.nope"] })).toMatchObject({
      ok: false,
      reason: "Unknown signals: top.nope; call list_signals",
    });
  });

  test("правка: проверка без изменений, затем запись; чужой проект и неоднозначный текст — отказ", async () => {
    const { lab, written, state } = page();
    const edit = { path: "top.v", old_text: "1'b0", new_text: "1'b1" };
    expect(lab.check(edit)).toEqual({ ok: true, path: "top.v" });
    expect(written).toEqual([]);
    expect(await lab.call("apply_edit", edit)).toMatchObject({ ok: true, path: "top.v" });
    expect(written[0]?.text).toContain("assign led = 1'b1;");
    expect(lab.check({ path: "top.v", old_text: "e", new_text: "E" })).toMatchObject({ ok: false, field: "old_text" });
    expect(lab.check({ path: "top.v", old_text: "absent", new_text: "x" })).toMatchObject({ ok: false });
    state.project = { name: "blink3", kind: "server", view: "ann" };
    expect(await lab.call("apply_edit", edit)).toMatchObject({
      ok: false,
      reason: "This is a copy of another user's project; it cannot be edited here",
    });
  });

  test("тестбенч и слишком большой результат", async () => {
    const { lab } = page();
    expect(await lab.call("run_testbench")).toMatchObject({ ok: true, file: "tb.v", status: "ok", stdout: "PASS\n" });
    const huge = page({
      examples: () => Array.from({ length: 5_000 }, (_, i) => ({ name: `example_${String(i)}`, lesson: false })),
    });
    const answer = await huge.lab.call("list_examples");
    expect(answer.ok).toBe(false);
    expect(JSON.stringify(answer).length).toBeLessThan(MAX_RESULT_BYTES);
  });
});
