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
      stateTime: time.toString(),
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
    // As on the page: the state message of the reset clears `stepping`, the frame with time 0 comes after it.
    reset: () => {
      setTimeout(() => {
        stepping = false;
        setTimeout(() => {
          time = 0n;
        }, 1);
      }, 3);
    },
    settle: () => new Promise((resolve) => setTimeout(resolve, 8)),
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
  return { lab: new Lab(driver), state, sent, written, time: () => time };
}

// A page whose messages of the core arrive one by one, as the test says: at `at` ms of its own clock, after the command
// that caused them. A state message and the frame after it are separate, as in the browser.
function slowPage(
  script: Partial<Record<"step" | "pause" | "reset", [at: number, change: Partial<Shown>][]>>,
  start: Partial<Shown> = {},
) {
  const shown: Shown = { run: "paused", time: "0", stateTime: "0", stepping: false, ...start };
  const commands: string[] = [];
  let clock = 0;
  let coming: { at: number; change: Partial<Shown> }[] = [];
  const send = (name: "step" | "pause" | "reset") => () => {
    commands.push(name);
    if (name === "step") shown.stepping = true;
    coming.push(...(script[name] ?? []).map(([at, change]) => ({ at: clock + at, change })));
  };
  const { lab, sent } = page({
    state: () => ({ ...shown, loaded: true, stale: false, build: { status: "ok", errorCode: null } }),
    step: send("step"),
    pause: send("pause"),
    reset: send("reset"),
    // Answered after everything that a pause or a reset sends.
    settle: async () => {
      const end = clock + 100;
      while (clock < end) await Promise.resolve();
    },
    wait: (ms) => {
      clock += ms;
      for (const m of coming.filter((c) => c.at <= clock)) Object.assign(shown, m.change);
      coming = coming.filter((c) => c.at > clock);
      return Promise.resolve();
    },
    now: () => clock,
  });
  return { lab, sent, commands, clock: () => clock };
}
interface Shown {
  run: string;
  time: string;
  stateTime: string;
  stepping: boolean;
}

// A clock that runs a second at every look.
function fast(): () => number {
  let clock = 0;
  return () => (clock += 1_000);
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

  const MS = 1_000_000_000;
  const at = (ms: number) => String(ms * MS);
  const RUN = { action: "run_for", ms: 250 };

  test("конец прогона — кадр после состояния, в том числе при $finish", async () => {
    const end = slowPage({
      step: [
        [30, { stepping: false, stateTime: at(250) }],
        [90, { time: at(250) }],
      ],
    });
    expect(await end.lab.call("run", RUN)).toMatchObject({ ok: true, time_ps: at(250) });
    const finish = slowPage({
      step: [
        [30, { stepping: false, run: "finished", stateTime: at(50) }],
        [90, { time: at(50) }],
      ],
    });
    expect(await finish.lab.call("run", RUN)).toMatchObject({ ok: true, run: "finished", time_ps: at(50) });
  });

  test("смена скорости во время долгого прогона его не кончает", async () => {
    const { lab, commands } = slowPage({
      step: [
        [30, { stepping: false, stateTime: at(10) }],
        [9_000, { stateTime: at(250) }],
        [9_050, { time: at(250) }],
      ],
    });
    expect(await lab.call("run", RUN)).toMatchObject({ ok: true, time_ps: at(250) });
    expect(commands).toEqual(["step"]);
  });

  test("смена скорости до первого такта прогона его не кончает", async () => {
    const { lab, commands } = slowPage({
      step: [
        [5, { stepping: false, stateTime: at(0) }],
        [9_000, { stateTime: at(250) }],
        [9_050, { time: at(250) }],
      ],
    });
    expect(await lab.call("run", RUN)).toMatchObject({ ok: true, time_ps: at(250) });
    expect(commands).toEqual(["step"]);
  });

  test("прогон дошёл до конца раньше, чем ядро приняло паузу по сроку: выходы, а не отказ", async () => {
    const { lab, commands } = slowPage({
      step: [],
      pause: [[40, { stepping: false, stateTime: at(250), time: at(250) }]],
    });
    expect(await lab.call("run", RUN)).toMatchObject({ ok: true, time_ps: at(250) });
    expect(commands).toEqual(["step", "pause"]);
  });

  test("прогон, остановленный посетителем на середине, — отказ, а не выходы", async () => {
    const { lab, commands, clock } = slowPage({
      step: [
        [30, { stepping: false, stateTime: at(10) }],
        [50, { time: at(10) }],
      ],
    });
    const refused = await lab.call("run", RUN);
    expect(refused).toMatchObject({ ok: false, time_ps: at(10) });
    expect(refused.reason).toContain("stopped before the end");
    expect(commands).toEqual(["step", "pause"]);
    expect(clock()).toBeLessThan(5_000);
  });

  test("прогон из хода считает время от кадра паузы, а не от прежнего кадра", async () => {
    const { lab } = slowPage(
      {
        pause: [
          [30, { run: "paused", stateTime: at(1000) }],
          [70, { time: at(1000) }],
        ],
        step: [
          [200, { stepping: false, stateTime: at(1250) }],
          [240, { time: at(1250) }],
        ],
      },
      { run: "running", time: at(100) },
    );
    expect(await lab.call("run", RUN)).toMatchObject({ ok: true, time_ps: at(1250) });
  });

  test("ядро не отвечает на сброс: отказ, лаборатория не занята навсегда", async () => {
    const { lab } = page({ settle: () => new Promise(() => undefined), now: fast() });
    expect(await lab.call("run", { action: "reset" })).toMatchObject({ ok: false });
    expect(await lab.call("build")).toMatchObject({ ok: true });
  });

  test("UART: неверное время — отказ до отправки", async () => {
    const { lab, sent } = page();
    expect(await lab.call("uart_send", { text: "hi", ms: MAX_RUN_MS + 1 })).toMatchObject({ ok: false });
    expect(sent).toEqual([]);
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
