// The agent lab without a page (decision 221): what the bridge frame shares with other agent sites. It builds as a
// guest (decision 220) and runs the core in the frame, with no React, no store, no saved key or session and no
// project storage: another site drives the frame, so nothing here may act as the visitor of this site.
// The protocol host follows tools/headless/core.mjs; the configure message is the interface's own.
import { BUILD_URL } from "../build/client";
import { boardById, listExamples, partTypes } from "../project/assets";
import { bindResolved, parseConfig, projectParts, type PartItem } from "../project/config";
import type { Resolved } from "../build/types";
import { ledLevel } from "../parts/led";
import { makeConfigure } from "../sim/configure";
import { KIND_FRAME, KIND_PART_DATA, PROTOCOL, decodeFrame, decodeHeader, decodePartData } from "../sim/protocol";

export const MAX_CHECK_MS = 2_000; // simulated time of one check: a guest build may wait, the turn has 90 s
export const MAX_FILES_BYTES = 64 * 1024;
const MAX_PRESSES = 20;
const DESCRIPTION_CHARS = 600;

type Answer = { ok: true } & Record<string, unknown>;
type Refusal = { ok: false; reason: string };

const refuse = (reason: string): Refusal => ({ ok: false, reason });

interface File {
  path: string;
  content: string;
}

// The comment at the top of top.v: what the example is expected to do (the lessons' convention).
export function headerComment(files: readonly File[]): string {
  const top = files.find((f) => f.path === "top.v") ?? files.find((f) => f.path.endsWith(".v"));
  const lines: string[] = [];
  for (const line of (top?.content ?? "").split("\n")) {
    const m = /^\s*\/\/\s?(.*)$/.exec(line);
    if (!m) break;
    lines.push(m[1] ?? "");
  }
  return lines.join(" ").replace(/\s+/g, " ").trim().slice(0, DESCRIPTION_CHARS);
}

export function examples(): Answer {
  return {
    ok: true,
    examples: listExamples().map((e) => ({ name: e.name, lesson: e.lesson, description: headerComment(e.files) })),
  };
}

export function readExample(args: { name?: unknown }): Answer | Refusal {
  const example = listExamples().find((e) => e.name === args.name);
  if (!example) return refuse("Unknown example; call list_examples");
  return { ok: true, name: example.name, description: headerComment(example.files), files: example.files };
}

export interface CheckArgs {
  example?: unknown;
  files?: unknown;
  ms?: unknown;
  presses?: unknown;
}

interface Press {
  button: string;
  at_ms: number;
  for_ms: number;
}

// The input, checked before anything is sent: a refusal says what to change.
export function checkInput(args: CheckArgs): { files: File[]; ms: number; presses: Press[] } | Refusal {
  let files: File[];
  if (typeof args.example === "string") {
    const example = listExamples().find((e) => e.name === args.example);
    if (!example) return refuse("Unknown example; call list_examples");
    files = example.files;
  } else if (Array.isArray(args.files)) {
    files = [];
    for (const f of args.files as unknown[]) {
      const file = f as Partial<File> | null;
      if (typeof file?.path !== "string" || typeof file.content !== "string") {
        return refuse("Each file needs a path and a content string");
      }
      files.push({ path: file.path, content: file.content });
    }
    const bytes = files.reduce((n, f) => n + new TextEncoder().encode(f.content).length, 0);
    if (bytes > MAX_FILES_BYTES) return refuse(`The files are over ${String(MAX_FILES_BYTES / 1024)} KB`);
  } else return refuse("Give an example name or files");
  if (!files.some((f) => f.path.endsWith(".v") || f.path.endsWith(".sv"))) return refuse("No Verilog file");
  const ms = typeof args.ms === "number" ? args.ms : 1_000;
  if (!(ms > 0 && ms <= MAX_CHECK_MS)) return refuse(`ms must be above 0 and at most ${String(MAX_CHECK_MS)}`);
  const presses: Press[] = [];
  const given = args.presses === undefined ? [] : args.presses;
  if (!Array.isArray(given) || given.length > MAX_PRESSES) {
    return refuse(`presses is a list of at most ${String(MAX_PRESSES)}`);
  }
  for (const p of given as unknown[]) {
    const press = p as Partial<Press> | null;
    const at = press?.at_ms ?? 0;
    const hold = press?.for_ms ?? 50;
    if (typeof press?.button !== "string" || typeof at !== "number" || typeof hold !== "number") {
      return refuse("Each press needs a button, at_ms and for_ms");
    }
    if (at < 0 || hold <= 0 || at + hold > ms) return refuse("A press must end within ms");
    presses.push({ button: press.button, at_ms: at, for_ms: hold });
  }
  return { files, ms, presses };
}

// ---- The guest build: no Authorization header at all ----

interface BuildBody {
  status: string;
  resolved?: Resolved;
  artifacts?: { wasm: string; js: string };
  diagnostics?: { severity: string; code: string; file?: string; line?: number; original: string }[];
}

const SERVER_REFUSALS: Record<number, string> = {
  401: "The simulator's build server does not take builds from other sites now",
  413: "The project is too large for a build from another site",
  429: "Too many builds from this visitor; wait a minute",
  503: "The build server is busy; try again in a minute",
};

async function guestFetch(path: string, init: RequestInit = {}): Promise<Response> {
  return fetch(`${BUILD_URL}${path}`, { ...init, credentials: "omit", cache: "no-store" });
}

// ---- The core in this frame ----

interface CoreModule {
  _fs_init(): void;
  _fs_alloc(size: number): number;
  _fs_free(ptr: number): void;
  _fs_json(ptr: number, size: number): void;
  _fs_tick(nowMs: number): void;
  HEAPU8: Uint8Array;
}
type CreateModule = (options: {
  instantiateWasm(imports: WebAssembly.Imports, done: (instance: WebAssembly.Instance) => void): object;
  onJson(text: string): void;
  onBinary(bytes: Uint8Array): void;
}) => Promise<CoreModule>;

type Message = { t: string; id?: number } & Record<string, unknown>;

class Core {
  private nextId = 1;
  readonly messages: Message[] = [];
  readonly totals = new Map<number, { toggles: number; highPs: number; level: number; flags: number }>();
  spanPs = 0n;
  frames = 0;
  readonly partData = new Map<number, number[]>();
  private replies = new Map<number, Message>();

  constructor(private readonly module: CoreModule) {}

  static async load(mjs: ArrayBuffer, wasm: ArrayBuffer): Promise<Core> {
    const url = URL.createObjectURL(new Blob([mjs], { type: "text/javascript" }));
    try {
      const { default: create } = (await import(/* @vite-ignore */ url)) as { default: CreateModule };
      let core: Core | null = null;
      const module = await create({
        instantiateWasm: (imports, done) => {
          void WebAssembly.instantiate(wasm, imports).then((r) => {
            done(r.instance);
          });
          return {};
        },
        onJson: (text) => core?.onJson(JSON.parse(text) as Message),
        onBinary: (bytes) => core?.onBinary(bytes),
      });
      core = new Core(module);
      module._fs_init();
      return core;
    } finally {
      URL.revokeObjectURL(url);
    }
  }

  private onJson(msg: Message): void {
    this.messages.push(msg);
    if ((msg.t === "ok" || msg.t === "error") && msg.id !== undefined) this.replies.set(msg.id, msg);
  }

  private onBinary(bytes: Uint8Array): void {
    const header = decodeHeader(bytes);
    if (header?.kind === KIND_FRAME) {
      const frame = decodeFrame(bytes);
      this.frames += 1;
      this.spanPs += frame.spanPs;
      frame.nets.forEach((net, i) => {
        const t = this.totals.get(i) ?? { toggles: 0, highPs: 0, level: 0, flags: 0 };
        t.toggles += net.toggles;
        t.highPs += net.duty * Number(frame.spanPs);
        t.level = net.level;
        t.flags = net.flags;
        this.totals.set(i, t);
      });
    } else if (header?.kind === KIND_PART_DATA) {
      const data = decodePartData(bytes);
      if (data.channel === 0) {
        const list = this.partData.get(data.part) ?? [];
        list.push(...data.bytes);
        this.partData.set(data.part, list);
      }
    }
  }

  command(msg: Message): Message {
    const id = this.nextId++;
    const text = new TextEncoder().encode(JSON.stringify({ ...msg, id }));
    const ptr = this.module._fs_alloc(text.length);
    this.module.HEAPU8.set(text, ptr);
    this.module._fs_json(ptr, text.length);
    this.module._fs_free(ptr);
    const reply = this.replies.get(id);
    this.replies.delete(id);
    if (!reply) throw new Error(`The simulator did not answer ${msg.t}`);
    if (reply.t === "error") throw new Error(`The simulator refused ${msg.t}: ${String(reply.text)}`);
    return reply;
  }

  last(type: string): Message | undefined {
    for (let i = this.messages.length - 1; i >= 0; i -= 1) if (this.messages[i]?.t === type) return this.messages[i];
    return undefined;
  }

  // Simulated time in one step; the core sends a frame at its end.
  stepPs(ps: bigint): void {
    if (ps <= 0n) return;
    const before = this.frames;
    this.command({ t: "step", unit: "time", ps: ps.toString() });
    for (let i = 0; this.frames === before; i += 1) {
      if (i > 1_000_000) throw new Error("The simulator did not finish the step");
      this.module._fs_tick(performance.now());
    }
  }
}

// ---- check_design ----

export async function checkDesign(args: CheckArgs): Promise<Answer | Refusal> {
  const input = checkInput(args);
  if ("ok" in input) return input;
  const config = parseConfig(input.files.find((f) => f.path === "fpgasim.json")?.content);
  const files = input.files.filter((f) => f.path !== "fpgasim.json");
  let response: Response;
  try {
    response = await guestFetch("/v1/build", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ files, config }),
    });
  } catch {
    return refuse("The simulator's build server did not answer");
  }
  const refusal = SERVER_REFUSALS[response.status];
  if (refusal) return refuse(refusal);
  if (!response.ok) return refuse(`The build server answered ${String(response.status)}`);
  const body = (await response.json()) as BuildBody;
  if (body.status !== "ok" || !body.resolved || !body.artifacts) {
    const errors = (body.diagnostics ?? [])
      .filter((d) => d.severity === "error")
      .slice(0, 20)
      .map((d) => ({ file: d.file ?? null, line: d.line ?? null, code: d.code, message: d.original.slice(0, 300) }));
    return { ok: true, built: false, status: body.status, errors };
  }
  const board = boardById(body.resolved.board ?? "");
  if (!board) return refuse(`Unknown board ${body.resolved.board ?? ""}`);
  const [js, wasm] = await Promise.all(
    [body.artifacts.js, body.artifacts.wasm].map(async (path) => {
      const file = await guestFetch(path);
      if (!file.ok) throw new Error(`build file ${path}: ${String(file.status)}`);
      return file.arrayBuffer();
    }),
  );
  if (!js || !wasm) return refuse("The build files did not arrive");
  const core = await Core.load(js, wasm);
  core.command({ t: "hello", protocol: PROTOCOL });
  const ready = core.last("ready") as { partTypes?: string[] } | undefined;
  const items: PartItem[] = projectParts(board, config);
  const configure = makeConfigure(board, bindResolved(board, body.resolved), items, ready?.partTypes ?? partTypes());
  core.command(configure);

  // Presses: each button goes down at at_ms and up after for_ms; events in time order.
  const events: { ps: bigint; part: string; cmd: string }[] = [];
  for (const p of input.presses) {
    const part = configure.parts.find((x) => x.id === p.button && x.type === "button");
    if (!part) return refuse(`No button ${p.button}; the board's buttons: ${buttons(configure.parts)}`);
    events.push({ ps: msToPs(p.at_ms), part: part.id, cmd: "press" });
    events.push({ ps: msToPs(p.at_ms + p.for_ms), part: part.id, cmd: "release" });
  }
  events.sort((a, b) => (a.ps < b.ps ? -1 : a.ps > b.ps ? 1 : 0));
  let now = 0n;
  for (const e of events) {
    core.stepPs(e.ps - now);
    now = e.ps > now ? e.ps : now;
    core.command({ t: "part", part: e.part, cmd: e.cmd });
  }
  core.stepPs(msToPs(input.ms) - now);

  const seconds = Number(core.spanPs) / 1e12;
  const pins = configure.nets.map((net, i) => {
    const t = core.totals.get(i) ?? { toggles: 0, highPs: 0, level: 0, flags: 0 };
    const led = configure.parts.find((p) => p.type === "led" && Object.values(p.pins).includes(net.pin));
    return {
      pin: net.pin,
      port: net.port ?? null,
      bit: net.bit ?? null,
      part: led?.id ?? null,
      level: t.level,
      // An LED may light at 0 (decision 253).
      ...(led && {
        active_level: led.settings.activeLevel === 0 ? 0 : 1,
        lit_at_end: ledLevel(led.settings.activeLevel, t) === 1,
      }),
      toggles: t.toggles,
      duty: seconds > 0 ? Math.round((t.highPs / Number(core.spanPs)) * 1000) / 1000 : t.level,
      frequency_hz: seconds > 0 ? Math.round((t.toggles / 2 / seconds) * 1000) / 1000 : null,
    };
  });
  const uartIndex = configure.parts.findIndex((p) => p.type === "uart");
  const uart = uartIndex >= 0 ? new TextDecoder().decode(new Uint8Array(core.partData.get(uartIndex) ?? [])) : null;
  return {
    ok: true,
    built: true,
    board: board.id,
    simulated_ms: input.ms,
    pins: pins.filter((p) => p.port !== null || p.part !== null),
    uart: uart === null ? null : uart.slice(-2_000),
    notices: core.messages.filter((m) => m.t === "notice").map((m) => String(m.code)),
  };
}

// Milliseconds to picoseconds, by whole microseconds.
const msToPs = (ms: number): bigint => BigInt(Math.round(ms * 1_000)) * 1_000_000n;

function buttons(parts: readonly { id: string; type: string }[]): string {
  return (
    parts
      .filter((p) => p.type === "button")
      .map((p) => p.id)
      .join(", ") || "none"
  );
}
