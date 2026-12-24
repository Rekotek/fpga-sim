// The agent lab's operations (decision 217): what the agents of the agentic web runtime may do on the page.
// Each operation wraps the function a button or the assistant already uses, so a model and a person follow the
// same rules. An operation never throws: a refusal is { ok: false, reason } with an English reason for the model
// (like the assistant's tool errors, these are not interface strings), and it changes nothing before refusing.
import { runTool, type ToolSource } from "../assistant/tools";
import { ledLevel } from "../parts/led";

export const MAX_RESULT_BYTES = 60_000; // the runtime takes at most 64 KB of an action result
export const MAX_RUN_MS = 5_000; // simulated time of one run_for, record or press: a turn must fit 90 s
export const STEP_TIMEOUT_MS = 30_000; // wall time a step of the simulation may take
const STOPPED_MS = 2_000; // wall time without a step after which a run short of its end counts as stopped
const ANSWER_MS = 5_000; // wall time for the core to answer
export const MAX_RECORD_SIGNALS = 16;
export const MAX_EDIT_BYTES = 256_000;
// Calls of an operation in one turn (one message of the visitor), decision 239. The runtime runs these without a
// question, so a text in a project that steers the agent could otherwise fill the visitor's project list and spend
// their build limits.
export const TURN_LIMITS: Readonly<Record<string, number>> = { open_example: 3, build: 5, run_testbench: 5 };
const MAX_STDOUT = 8_000;
const MAX_UART_SEND = 256;

export type LabResult = { ok: true } & Record<string, unknown>;
export type LabRefusal = { ok: false; reason: string } & Record<string, unknown>;
export type LabAnswer = LabResult | LabRefusal;

type Args = Record<string, unknown>;

// Everything the operations read and drive; the tests give a fixture, the page gives liveDriver().
export interface LabDriver {
  tools: ToolSource;
  project(): { name: string; kind: string; view?: string } | null;
  examples(): { name: string; lesson: boolean }[];
  exampleFiles(name: string): { path: string; content: string }[] | null;
  changedFiles(): string[];
  state(): {
    run: string;
    loaded: boolean;
    time: string; // of the last frame: the outputs belong to this moment
    stateTime: string; // of the last state message; the frame comes after it
    stepping: boolean;
    stale: boolean;
    build: { status: string; errorCode: string | null };
  };
  buildError(): string | null;
  openExample(name: string): Promise<void>;
  build(): Promise<void>;
  run(): void;
  pause(): void;
  reset(): void;
  settle(): Promise<void>; // ends when the page has all that the core sent for the commands before it
  step(ps: bigint): void;
  partState(id: string): {
    brightness?: number;
    pressed?: boolean;
    latched?: boolean;
    on?: boolean;
    level?: number;
    colors?: string[];
    received?: number;
    sent?: number;
    terminal?: number[];
  } | null;
  net(pin: number): { level: number; flags: number; toggles: number; duty: number } | null;
  partCommand(id: string, cmd: string, args?: Args): void;
  signals(): { path: string; width: number; kind: string }[];
  startRecord(signals: string[]): Promise<string | null>;
  stopRecord(): void;
  recordState(): { state: string; error: string | null } | null;
  testbench(): {
    files: string[] | null;
    status: string;
    exitCode: number | null;
    durationMs: number | null;
    stdout: string;
    truncated: boolean;
    diagnostics: { severity: string; code: string; file?: string | null; line?: number | null; message?: string }[];
    error: string | null;
  };
  runTestbench(file: string): Promise<void>;
  writeFile(path: string, text: string): Promise<string | null>;
  wait(ms: number): Promise<void>;
  now(): number;
}

export const refuse = (reason: string, extra: Args = {}): LabRefusal => ({ ok: false, reason, ...extra });
const done = (value: Args = {}): LabResult => ({ ok: true, ...value });

const encoder = new TextEncoder();
export const bytes = (text: string): number => encoder.encode(text).length;

// The first part of a text that fits in a number of UTF-8 bytes (Russian comments take two bytes a letter).
export function cutBytes(text: string, limit: number): { text: string; cut: boolean } {
  if (bytes(text) <= limit) return { text, cut: false };
  let low = 0;
  let high = text.length;
  while (low < high) {
    const mid = Math.ceil((low + high) / 2);
    if (bytes(text.slice(0, mid)) <= limit) low = mid;
    else high = mid - 1;
  }
  return { text: text.slice(0, low), cut: true };
}

// An assistant tool as a lab read: the same output, with the error as a refusal.
function tool(name: string, args: Args, driver: LabDriver): LabAnswer {
  const answer = runTool(name, args, driver.tools);
  let value: unknown;
  try {
    value = JSON.parse(answer.text);
  } catch {
    return refuse("The result is too large; ask for less (fewer signals or changes)");
  }
  if (answer.error) {
    const error = (value as { error?: unknown }).error;
    return refuse(typeof error === "string" ? error : "refused");
  }
  return done(value as Args);
}

const text = (args: Args, key: string): string | null => (typeof args[key] === "string" ? args[key] : null);
const number = (args: Args, key: string): number | null =>
  typeof args[key] === "number" && Number.isFinite(args[key]) ? args[key] : null;

function needProject(driver: LabDriver): LabRefusal | null {
  return driver.project() ? null : refuse("No project is open; call open_example first");
}

function needSimulation(driver: LabDriver): LabRefusal | null {
  const state = driver.state();
  if (!driver.project()) return refuse("No project is open; call open_example first");
  if (!state.loaded) return refuse("The design is not built; call build first");
  if (state.stale) return refuse("The files changed after the last build; call build first");
  if (state.build.status === "building") return refuse("A build is running; wait for it");
  return null;
}

async function until(driver: LabDriver, ready: () => boolean, timeoutMs: number): Promise<boolean> {
  const end = driver.now() + timeoutMs;
  while (!ready()) {
    if (driver.now() > end) return false;
    await driver.wait(20);
  }
  return true;
}

// Simulated milliseconds from the arguments, bounded so that a turn fits the runtime's 90 s.
function runMs(args: Args, fallback: number): number | LabRefusal {
  const ms = number(args, "ms") ?? fallback;
  if (ms <= 0 || ms > MAX_RUN_MS) return refuse(`ms must be between 0 and ${String(MAX_RUN_MS)}`);
  return ms;
}

// The state and the frame of a pause, a reset or a finish are on the page.
async function settled(driver: LabDriver): Promise<LabRefusal | null> {
  const answer: { ok: boolean | null } = { ok: null };
  driver.settle().then(
    () => (answer.ok = true),
    () => (answer.ok = false),
  );
  await until(driver, () => answer.ok !== null, ANSWER_MS);
  return answer.ok ? null : refuse("The simulation does not answer; call build to start it again");
}

const FINISHED = "The simulation finished ($finish); call run with action reset";

async function paused(driver: LabDriver): Promise<LabRefusal | null> {
  const state = driver.state();
  if (state.run === "finished") return refuse(FINISHED);
  if (state.run === "running") {
    driver.pause();
    const silent = await settled(driver);
    if (silent) return silent;
  }
  const ok = await until(driver, () => driver.state().run !== "running" && !driver.state().stepping, 5_000);
  if (!ok) return refuse("The simulation did not pause");
  return driver.state().run === "finished" ? refuse(FINISHED) : null;
}

// Advance simulated time on pause and wait for the end of the step.
async function advance(driver: LabDriver, ms: number): Promise<LabRefusal | null> {
  const refused = await paused(driver);
  if (refused) return refused;
  const before = BigInt(driver.state().time);
  const length = BigInt(Math.round(ms * 1_000)) * 1_000_000n;
  driver.step(length);
  const started = await until(driver, () => driver.state().stepping || BigInt(driver.state().time) > before, 2_000);
  if (!started) return refuse("The simulation did not start the step");
  // Any state message of the core clears `stepping`, a speed change's too, and the frame comes after the state: only
  // the time of the frame proves the end. A stopped step shows no step and a frame later than the start, as late as the
  // last state; a speed change before the first tick has the time of the start too, so that one waits for the limit.
  const reached = () => driver.state().run === "finished" || BigInt(driver.state().time) >= before + length;
  let moving = driver.now();
  const stopped = () => {
    const now = driver.state();
    if (now.stepping || now.stateTime !== now.time || BigInt(now.time) === before) moving = driver.now();
    return driver.now() - moving > STOPPED_MS;
  };
  await until(driver, () => reached() || stopped(), STEP_TIMEOUT_MS);
  if (!reached()) {
    const late = !stopped();
    driver.pause(); // no step may go on behind the answer
    const silent = await settled(driver);
    if (silent) return silent;
    if (reached()) return null; // the core came to the end before it took the pause
    return refuse(
      late
        ? `The step did not finish in ${String(STEP_TIMEOUT_MS / 1000)} s; ask for fewer milliseconds`
        : "The step stopped before the end of the asked time",
      { time_ps: driver.state().time },
    );
  }
  if (driver.state().run === "finished") return settled(driver);
  return null;
}

export function labState(driver: LabDriver): LabResult {
  const project = driver.project();
  const state = driver.state();
  return done({
    project: project
      ? { name: project.name, kind: project.kind, board: driver.tools.board(), other_user: project.view ?? null }
      : null,
    files: driver.tools.files().map((f) => f.path),
    top: driver.tools.topFile(),
    testbenches: driver.tools.testbenches(),
    changed_files: driver.changedFiles(),
    build: { status: state.build.status, error: driver.buildError() },
    simulation: { run: state.run, loaded: state.loaded, time_ps: state.time, stale: state.stale },
  });
}

function readFile(args: Args, driver: LabDriver): LabAnswer {
  const path = text(args, "path");
  const file = driver.tools.files().find((f) => f.path === path);
  if (!file) return refuse("No such file; call list_files");
  const part = cutBytes(file.content, MAX_RESULT_BYTES - 1_000);
  return done({ path: file.path, content: part.text, truncated: part.cut });
}

export function readOutputs(driver: LabDriver): LabAnswer {
  const missing = needProject(driver);
  if (missing) return missing;
  const state = driver.state();
  const seconds = Number(BigInt(state.time)) / 1e12;
  const out: Args[] = [];
  for (const part of driver.tools.parts().filter((p) => p.enabled)) {
    const s = driver.partState(part.id);
    const row: Args = { id: part.id, type: part.type, label: part.label };
    const pin = Object.values(part.pins)[0];
    if (part.type === "led" && pin !== undefined) {
      const net = driver.net(pin);
      row.pin = pin;
      row.level = net?.level ?? null;
      // The board's LEDs light at 0: from the level alone an agent took a dark LED for a lit one (decision 253).
      row.active_level = part.settings.activeLevel === 0 ? 0 : 1;
      row.lit_now = net ? ledLevel(part.settings.activeLevel, net) === 1 : null;
      row.toggles = net?.toggles ?? 0;
      row.duty = net?.duty ?? null;
      row.brightness = s?.brightness ?? null;
      // Frequency from the toggles since the start: two toggles a period.
      row.frequency_hz = net && seconds > 0 ? Math.round((net.toggles / 2 / seconds) * 1000) / 1000 : null;
    } else if (part.type === "button") {
      row.pressed = s?.pressed ?? false;
      row.latched = s?.latched ?? false;
    } else if (part.type === "switch") row.on = s?.on ?? null;
    else if (part.type === "probe") row.level = s?.level ?? null;
    else if (part.type === "ws2812") row.colors = s?.colors ?? [];
    else if (part.type === "uart") {
      const log = new TextDecoder().decode(new Uint8Array(s?.terminal ?? []));
      row.received = s?.received ?? 0;
      row.sent = s?.sent ?? 0;
      row.terminal = log.slice(-2_000);
    } else continue;
    out.push(row);
  }
  return done({ time_ps: state.time, run: state.run, outputs: out });
}

async function openExample(args: Args, driver: LabDriver): Promise<LabAnswer> {
  const name = text(args, "name");
  if (!name || !driver.examples().some((e) => e.name === name)) return refuse("Unknown example; call list_examples");
  // The same example already open and untouched: no second project in the visitor's list.
  const project = driver.project();
  const files = driver.exampleFiles(name) ?? [];
  const same =
    project?.name === name &&
    driver.changedFiles().length === 0 &&
    files.every((f) => driver.tools.files().some((g) => g.path === f.path && g.content === f.content));
  if (!same) await driver.openExample(name);
  if (driver.project()?.name !== name) return refuse("The example did not open");
  return done({ reused: same, ...labState(driver) });
}

async function build(driver: LabDriver): Promise<LabAnswer> {
  const missing = needProject(driver);
  if (missing) return missing;
  if (driver.state().build.status === "building") return refuse("A build is running; wait for it");
  await driver.build();
  const state = driver.state();
  const messages = driver.tools.messages() as { level?: string }[];
  const errors = messages.filter((m) => m.level === "error").slice(0, 20);
  if (state.build.status === "ok") {
    return done({ top: driver.tools.topFile(), warnings: messages.length - errors.length, loaded: state.loaded });
  }
  if (state.build.status === "failed") return refuse("The build failed", { errors });
  return refuse(driver.buildError() ?? `The build did not finish (${state.build.status})`);
}

async function run(args: Args, driver: LabDriver): Promise<LabAnswer> {
  const action = text(args, "action");
  const missing = needSimulation(driver);
  if (missing) return missing;
  if (action === "run") driver.run();
  else if (action === "pause") driver.pause();
  else if (action === "reset") driver.reset();
  else if (action === "run_for") {
    const ms = runMs(args, 1_000);
    if (typeof ms !== "number") return ms;
    const failed = await advance(driver, ms);
    if (failed) return failed;
    return readOutputs(driver);
  } else return refuse("action must be run, pause, reset or run_for");
  if (action !== "run") {
    const silent = await settled(driver);
    if (silent) return silent;
  }
  const want = action === "run" ? "running" : "paused";
  await until(driver, () => driver.state().run === want || driver.state().run === "finished", 2_000);
  return done({ run: driver.state().run, time_ps: driver.state().time });
}

async function press(args: Args, driver: LabDriver): Promise<LabAnswer> {
  const missing = needSimulation(driver);
  if (missing) return missing;
  const name = text(args, "button");
  const buttons = driver.tools.parts().filter((p) => p.enabled && p.type === "button");
  const button = buttons.find((b) => b.id === name || b.label === name);
  if (!button) return refuse(`Unknown button; one of ${buttons.map((b) => b.id).join(", ") || "none"}`);
  const action = text(args, "action") ?? "click";
  if (action === "press" || action === "release") {
    driver.partCommand(button.id, action);
    await driver.wait(50);
    return readOutputs(driver);
  }
  if (action !== "click") return refuse("action must be click, press or release");
  const ms = runMs(args, 100);
  if (typeof ms !== "number") return ms;
  // A click on pause holds the button for the simulated time, so a debouncer sees a real press.
  const stopped = await paused(driver);
  if (stopped) return stopped;
  driver.partCommand(button.id, "press");
  await driver.wait(50);
  const held = await advance(driver, ms);
  driver.partCommand(button.id, "release");
  if (held) return held;
  await driver.wait(50);
  const after = await advance(driver, Math.min(ms, 100));
  return after ?? readOutputs(driver);
}

async function uartSend(args: Args, driver: LabDriver): Promise<LabAnswer> {
  const missing = needSimulation(driver);
  if (missing) return missing;
  const line = text(args, "text");
  if (line === null || line === "") return refuse("text is empty");
  const data = encoder.encode(line);
  if (data.length > MAX_UART_SEND) return refuse(`At most ${String(MAX_UART_SEND)} bytes at a time`);
  const uart = driver.tools.parts().find((p) => p.enabled && p.type === "uart");
  if (!uart) return refuse("The board has no UART part enabled");
  const ms = runMs(args, 50);
  if (typeof ms !== "number") return ms;
  const stopped = await paused(driver);
  if (stopped) return stopped;
  driver.partCommand(uart.id, "send", { bytes: [...data] });
  const failed = await advance(driver, ms);
  return failed ?? readOutputs(driver);
}

async function record(args: Args, driver: LabDriver): Promise<LabAnswer> {
  const missing = needSimulation(driver);
  if (missing) return missing;
  // Recording writes the signal list into fpgasim.json (decision 239), as an edit does.
  if (driver.project()?.view)
    return refuse("This is a copy of another user's project; its recording cannot be changed here");
  const wanted = Array.isArray(args.signals) ? args.signals.filter((s): s is string => typeof s === "string") : [];
  if (wanted.length === 0) return refuse("signals is empty; call list_signals");
  if (wanted.length > MAX_RECORD_SIGNALS) return refuse(`At most ${String(MAX_RECORD_SIGNALS)} signals`);
  const known = new Set(driver.signals().map((s) => s.path));
  const unknown = wanted.filter((s) => !known.has(s));
  if (unknown.length > 0) return refuse(`Unknown signals: ${unknown.join(", ")}; call list_signals`);
  const ms = runMs(args, 1_000);
  if (typeof ms !== "number") return ms;
  const stopped = await paused(driver);
  if (stopped) return stopped;
  const error = await driver.startRecord(wanted);
  if (error) return refuse(error);
  const failed = await advance(driver, ms);
  driver.stopRecord();
  if (failed) return failed;
  await until(driver, () => driver.recordState()?.state !== "recording", 5_000);
  await until(driver, () => (driver.tools.wave()?.signals.length ?? 0) > 0, 5_000);
  return tool("get_waveform", { signals: wanted, max_changes: number(args, "max_changes") ?? 100 }, driver);
}

async function runTestbench(args: Args, driver: LabDriver): Promise<LabAnswer> {
  const missing = needProject(driver);
  if (missing) return missing;
  const files = driver.tools.testbenches() ?? [];
  const file = text(args, "file") ?? (files.length === 1 ? files[0] : null);
  if (!file || !files.includes(file)) {
    return refuse(`Name a testbench: ${files.join(", ") || "the project has none (build first to find them)"}`);
  }
  if (driver.testbench().status === "running") return refuse("A testbench is running; wait for it");
  await driver.runTestbench(file);
  const result = driver.testbench();
  if (result.error) return refuse(result.error);
  const stdout = cutBytes(result.stdout, MAX_STDOUT);
  return done({
    file,
    status: result.status,
    exit_code: result.exitCode,
    duration_ms: result.durationMs,
    stdout: stdout.text,
    truncated: result.truncated || stdout.cut,
    errors: result.diagnostics.filter((d) => d.severity === "error").slice(0, 20),
  });
}

// The read-only check of apply_edit: the dialog runs it before asking, and the edit runs it again.
export function checkEdit(args: Args, driver: LabDriver): LabRefusal | { ok: true; path: string; text: string } {
  const project = driver.project();
  if (!project) return refuse("No project is open");
  // Decision 214: the visitor's own projects only; a view copy of another user's project is not theirs.
  if (project.view) return refuse("This is a copy of another user's project; it cannot be edited here");
  const path = text(args, "path");
  const before = text(args, "old_text");
  const after = text(args, "new_text");
  if (!path || before === null || after === null) return refuse("path, old_text and new_text are required");
  const file = driver.tools.files().find((f) => f.path === path);
  if (!file) return refuse("No such file; call list_files");
  if (before === "") return refuse("old_text is empty; quote the text to replace");
  if (before === after) return refuse("old_text and new_text are the same");
  const first = file.content.indexOf(before);
  if (first < 0) return refuse("old_text is not in the file; read it again", { field: "old_text" });
  if (file.content.indexOf(before, first + 1) >= 0) {
    return refuse("old_text occurs more than once; quote more lines", { field: "old_text" });
  }
  const next = file.content.slice(0, first) + after + file.content.slice(first + before.length);
  if (bytes(next) > MAX_EDIT_BYTES) return refuse("The file would be too large");
  return { ok: true, path, text: next };
}

async function applyEdit(args: Args, driver: LabDriver): Promise<LabAnswer> {
  const check = checkEdit(args, driver);
  if (!check.ok) return check;
  const error = await driver.writeFile(check.path, check.text);
  if (error) return refuse(error);
  return done({ path: check.path, bytes: bytes(check.text), stale: driver.state().stale });
}

// The operations by name; writes run one at a time.
export const READS = [
  "lab_state",
  "list_files",
  "read_file",
  "get_messages",
  "get_board",
  "get_waveform",
  "list_examples",
  "list_signals",
  "read_outputs",
] as const;
export const WRITES = ["open_example", "build", "run", "press", "uart_send", "record", "run_testbench"] as const;
export const IRREVERSIBLE = ["apply_edit"] as const;
export const OPERATIONS: readonly string[] = [...READS, ...WRITES, ...IRREVERSIBLE];

function read(name: string, args: Args, driver: LabDriver): LabAnswer {
  switch (name) {
    case "lab_state":
      return labState(driver);
    case "read_file":
      return readFile(args, driver);
    case "list_examples":
      return done({ examples: driver.examples() });
    case "list_signals":
      return done({ signals: driver.signals().map((s) => ({ path: s.path, width: s.width, kind: s.kind })) });
    case "read_outputs":
      return readOutputs(driver);
    default:
      return tool(name, args, driver);
  }
}

function write(name: string, args: Args, driver: LabDriver): Promise<LabAnswer> {
  switch (name) {
    case "open_example":
      return openExample(args, driver);
    case "build":
      return build(driver);
    case "run":
      return run(args, driver);
    case "press":
      return press(args, driver);
    case "uart_send":
      return uartSend(args, driver);
    case "record":
      return record(args, driver);
    case "run_testbench":
      return runTestbench(args, driver);
    default:
      return applyEdit(args, driver);
  }
}

export interface LabCall {
  name: string;
  ok: boolean;
  reason: string | null;
  ms: number;
}

// The entry point: validates the name, keeps writes one at a time, turns a throw into a refusal, caps the size.
export class Lab {
  private busy: string | null = null;
  readonly calls: LabCall[] = [];
  private readonly used = new Map<string, number>();

  constructor(private readonly driver: LabDriver) {}

  readonly operations: readonly string[] = OPERATIONS;

  // A new message of the visitor: site.js calls it before each turn of the runtime.
  startTurn(): void {
    this.used.clear();
  }

  // Counts a call against TURN_LIMITS; the refusal once the turn has no calls left.
  private spend(name: string): LabRefusal | null {
    const limit = TURN_LIMITS[name];
    if (limit === undefined) return null;
    const used = this.used.get(name) ?? 0;
    if (used >= limit) {
      return refuse(
        `At most ${String(limit)} ${name} calls for one message of the visitor; report what you have and let them ask to go on`,
      );
    }
    this.used.set(name, used + 1);
    return null;
  }

  async call(name: string, args: unknown = {}): Promise<LabAnswer> {
    const start = this.driver.now();
    const answer = await this.answer(name, typeof args === "object" && args !== null ? (args as Args) : {});
    this.calls.push({ name, ok: answer.ok, reason: answer.ok ? null : answer.reason, ms: this.driver.now() - start });
    if (this.calls.length > 200) this.calls.splice(0, this.calls.length - 200);
    return answer;
  }

  check(args: unknown): LabAnswer {
    try {
      const check = checkEdit(typeof args === "object" && args !== null ? (args as Args) : {}, this.driver);
      return check.ok ? done({ path: check.path }) : check;
    } catch (e) {
      return refuse(`Unexpected failure: ${e instanceof Error ? e.message : String(e)}`);
    }
  }

  private async answer(name: string, args: Args): Promise<LabAnswer> {
    if (!OPERATIONS.includes(name)) return refuse(`Unknown operation ${name}`);
    try {
      let answer: LabAnswer;
      if ((READS as readonly string[]).includes(name)) answer = read(name, args, this.driver);
      else {
        if (this.busy) return refuse(`${this.busy} is still running; wait for its result`);
        const spent = this.spend(name);
        if (spent) return spent;
        this.busy = name;
        try {
          answer = await write(name, args, this.driver);
        } finally {
          this.busy = null;
        }
      }
      return bytes(JSON.stringify(answer)) > MAX_RESULT_BYTES
        ? refuse("The result is too large; ask for less (fewer signals or changes, one file)")
        : answer;
    } catch (e) {
      return refuse(`Unexpected failure: ${e instanceof Error ? e.message : String(e)}`);
    }
  }
}
