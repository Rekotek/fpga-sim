#!/usr/bin/env node
// A load run of builds without an account (decisions 220, 234, 246): many guests at once ask the build server for
// checks and builds, and the run says whether the server answered each of them with a result or with one of its two
// refusals, 429 RATE_LIMITED and 503 BUSY, and stayed reachable for the others.
//
//   node tools/load/guests.mjs --server https://build.example.org [--guests 10] [--edits 1] [--patience 600]
//                              [--project examples/blink3] [--address-header X-Real-IP] [--key KEY]
//
// A guest is an address (decision 220), so a run from one machine through the public address is one guest whatever
// --guests says: it shows the limits of one guest (two jobs, 30 checks and 3 builds a minute). Many guests need the
// service's own port, where the address comes in a header that nginx normally writes:
//
//   ssh -N -L 18090:127.0.0.1:8090 <host> &
//   node tools/load/guests.mjs --server http://127.0.0.1:18090 --address-header X-Real-IP --guests 10
//
// Each guest then gets an address of its own from 198.51.100.0/24 and 203.0.113.0/24 (documentation ranges). The
// service keeps their counters in memory until the UTC day ends or it restarts.
//
// What one guest does: a check and a build of the unchanged example (after `make warm` both are answered from a ready
// build and take no job), then --edits times a check and a build of a copy with a new comment, which takes a job. A
// refusal is waited out (Retry-After, otherwise 5 s) and the request is repeated until --patience seconds have passed
// for that guest.
//
// Meanwhile /v1/health is asked every 2 s. With a key (--key or FPGASIM_KEY) a build of a new copy is sent with the
// key every 15 s: a key must not wait behind guests (decision 228).
//
// The run fails (exit code 1) on an answer other than 200, 429 and 503, on a network failure, on a build or check
// that did not end with the status "ok", on a guest that did not finish in time, on a failed health request and on a
// keyed build that was refused.
import { readFile, readdir } from "node:fs/promises";
import { dirname, join, relative, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), "../..");
const REFUSALS = new Set([429, 503]);

function parseArgs(argv) {
  const args = {
    server: process.env.FPGASIM_SERVER ?? "http://localhost:8080",
    key: process.env.FPGASIM_KEY ?? "",
    guests: 10,
    edits: 1,
    patience: 600,
    project: join(ROOT, "examples/blink3"),
    addressHeader: "",
  };
  const numbers = { "--guests": "guests", "--edits": "edits", "--patience": "patience" };
  for (let i = 0; i < argv.length; i += 1) {
    const name = argv[i];
    if (name === "--server") args.server = argv[++i];
    else if (name === "--key") args.key = argv[++i];
    else if (name === "--project") args.project = resolve(argv[++i]);
    else if (name === "--address-header") args.addressHeader = argv[++i];
    else if (name in numbers) args[numbers[name]] = Number(argv[++i]);
    else throw new Error(`неизвестный параметр: ${name}`);
  }
  if (!Number.isInteger(args.guests) || args.guests < 1 || args.guests > 500) throw new Error("--guests: от 1 до 500");
  if (!Number.isInteger(args.edits) || args.edits < 0) throw new Error("--edits: целое число от 0");
  if (!(args.patience > 0)) throw new Error("--patience: число секунд больше 0");
  args.server = args.server.replace(/\/+$/, "");
  return args;
}

async function walk(dir, base = dir) {
  const out = [];
  for (const entry of await readdir(dir, { withFileTypes: true })) {
    const path = join(dir, entry.name);
    if (entry.isDirectory()) out.push(...(await walk(path, base)));
    else out.push(relative(base, path).split("\\").join("/"));
  }
  return out.sort();
}

// The request of the interface (web/src/build/client.ts): the files and options, the cache key depends on them.
async function loadProject(dir) {
  const files = [];
  let config = null;
  for (const path of await walk(dir)) {
    if (path === "expect.json") continue;
    const content = await readFile(join(dir, path), "utf8");
    if (path === "fpgasim.json") config = JSON.parse(content);
    else files.push({ path, content });
  }
  if (!files.some((file) => file.path.endsWith(".v"))) throw new Error(`в ${dir} нет файлов Verilog`);
  return { files, config, options: { visibility: null } };
}

// A copy that the server has not built: a comment at the end of each Verilog file changes the input hash (a testbench
// is not a source of the build, so one file is not enough).
function edited(project, mark) {
  const files = project.files.map((file) =>
    file.path.endsWith(".v") ? { ...file, content: `${file.content}\n// load ${mark}\n` } : file,
  );
  return { ...project, files };
}

// Guest number n as an address: 198.51.100.1 … 198.51.100.250, then 203.0.113.1 … 203.0.113.250.
function addressOf(n) {
  return n < 250 ? `198.51.100.${n + 1}` : `203.0.113.${n - 249}`;
}

const sleep = (seconds) => new Promise((done) => setTimeout(done, seconds * 1000));

class Tally {
  constructor() {
    this.statuses = new Map(); // "check 200" → count
    this.times = new Map(); // "check" → seconds of the answers with a result
    this.problems = [];
    this.cached = 0;
    this.jobs = 0;
  }

  status(op, status) {
    const name = `${op} ${status}`;
    this.statuses.set(name, (this.statuses.get(name) ?? 0) + 1);
  }

  time(op, seconds) {
    if (!this.times.has(op)) this.times.set(op, []);
    this.times.get(op).push(seconds);
  }

  problem(text) {
    this.problems.push(text);
    console.log(`СБОЙ  ${text}`);
  }
}

function quantile(sorted, q) {
  return sorted[Math.min(sorted.length - 1, Math.floor(q * sorted.length))];
}

// One request; null when the network failed (already written as a problem).
async function send(args, tally, op, who, headers, body) {
  const started = performance.now();
  let response;
  let answer;
  try {
    response = await fetch(`${args.server}/v1/${op}`, {
      method: "POST",
      headers: { "Content-Type": "application/json", ...headers },
      body: JSON.stringify(body),
    });
    const text = await response.text();
    try {
      answer = JSON.parse(text);
    } catch {
      answer = { raw: text.slice(0, 120) };
    }
  } catch (e) {
    tally.status(op, "сеть");
    tally.problem(`${who}: ${op}: сеть: ${e.cause?.code ?? e.message}`);
    return null;
  }
  const seconds = (performance.now() - started) / 1000;
  tally.status(op, response.status);
  return { status: response.status, answer, seconds, retryAfter: Number(response.headers.get("retry-after")) };
}

// One step of a guest: the request is repeated over the refusals until the guest's time is over.
async function step(args, tally, op, who, headers, body, deadline) {
  for (;;) {
    const got = await send(args, tally, op, who, headers, body);
    if (got === null) return false;
    if (got.status === 200) {
      tally.time(op, got.seconds);
      if (got.answer.status !== "ok") {
        tally.problem(`${who}: ${op}: состояние ${got.answer.status ?? JSON.stringify(got.answer).slice(0, 120)}`);
        return false;
      }
      if (op === "build") {
        if (got.answer.cached) tally.cached += 1;
        else tally.jobs += 1;
      }
      return true;
    }
    if (!REFUSALS.has(got.status)) {
      const code = got.answer?.error?.code ?? got.answer?.raw ?? "";
      tally.problem(`${who}: ${op}: ответ ${got.status} ${code}`);
      return false;
    }
    const wait = got.retryAfter > 0 ? Math.min(got.retryAfter, 60) : 5;
    if (performance.now() + wait * 1000 > deadline) {
      tally.problem(`${who}: ${op}: не дождался за ${args.patience} с, последний ответ ${got.status}`);
      return false;
    }
    await sleep(wait);
  }
}

async function guest(args, tally, project, run, n) {
  const who = `гость ${n + 1}`;
  const headers = args.addressHeader ? { [args.addressHeader]: addressOf(n) } : {};
  const started = performance.now();
  const deadline = started + args.patience * 1000;
  const steps = [project, ...Array.from({ length: args.edits }, (_, i) => edited(project, `${run} ${n} ${i}`))];
  for (const body of steps) {
    if (!(await step(args, tally, "check", who, headers, body, deadline))) return null;
    if (!(await step(args, tally, "build", who, headers, body, deadline))) return null;
  }
  return (performance.now() - started) / 1000;
}

// /v1/health every 2 s while the guests work.
async function health(args, tally, state) {
  while (!state.done) {
    const started = performance.now();
    try {
      const response = await fetch(`${args.server}/v1/health`, { signal: AbortSignal.timeout(20000) });
      await response.arrayBuffer();
      tally.status("health", response.status);
      if (response.status === 200) tally.time("health", (performance.now() - started) / 1000);
      else tally.problem(`health: ответ ${response.status}`);
    } catch (e) {
      tally.status("health", "сеть");
      tally.problem(`health: ${e.name === "TimeoutError" ? "нет ответа за 20 с" : (e.cause?.code ?? e.message)}`);
    }
    await sleep(2);
  }
}

// A build with the key every 15 s: a key does not wait behind guests (decision 228).
async function keyed(args, tally, project, run, state) {
  const headers = { Authorization: `Bearer ${args.key}` };
  for (let i = 0; !state.done; i += 1) {
    const got = await send(args, tally, "build", "ключ", headers, edited(project, `${run} key ${i}`));
    if (got !== null) {
      // The statuses of the key are counted apart from the guests'.
      tally.statuses.set(`build ${got.status}`, tally.statuses.get(`build ${got.status}`) - 1);
      tally.status("build с ключом", got.status);
      if (got.status === 200 && got.answer.status === "ok") tally.time("build с ключом", got.seconds);
      else tally.problem(`ключ: build: ответ ${got.status} ${got.answer?.error?.code ?? got.answer?.status ?? ""}`);
    }
    for (let waited = 0; waited < 15 && !state.done; waited += 1) await sleep(1);
  }
}

async function main() {
  const args = parseArgs(process.argv.slice(2));
  const project = await loadProject(args.project);
  const run = `${Date.now().toString(36)}`;
  const tally = new Tally();
  const state = { done: false };

  const first = await fetch(`${args.server}/v1/health`).then((r) => r.json());
  if (first.guest !== true) throw new Error(`сервер ${args.server} гостей не принимает: ${JSON.stringify(first)}`);
  console.log(
    `сервер ${args.server}; проект ${relative(ROOT, args.project)}; гостей ${args.guests}, правок ${args.edits}, ` +
      `ждать до ${args.patience} с; ` +
      (args.addressHeader
        ? `адрес гостя в заголовке ${args.addressHeader}`
        : "адрес общий: для сервера это один гость") +
      `; ключ ${args.key ? "есть" : "не задан"}`,
  );

  const started = performance.now();
  const watchers = [health(args, tally, state)];
  if (args.key) watchers.push(keyed(args, tally, project, run, state));
  const finished = await Promise.all(
    Array.from({ length: args.guests }, (_, n) => guest(args, tally, project, run, n)),
  );
  state.done = true;
  await Promise.all(watchers);
  const total = (performance.now() - started) / 1000;

  console.log("\nответы:");
  for (const name of [...tally.statuses.keys()].sort()) {
    if (tally.statuses.get(name) > 0) console.log(`  ${name}\t${tally.statuses.get(name)}`);
  }
  console.log("\nвремя ответов с результатом, с (число, медиана, 95 %, наибольшее):");
  for (const [op, list] of [...tally.times.entries()].sort()) {
    const sorted = list.slice().sort((a, b) => a - b);
    const cells = [quantile(sorted, 0.5), quantile(sorted, 0.95), sorted[sorted.length - 1]].map((v) => v.toFixed(2));
    console.log(`  ${op}\t${sorted.length}\t${cells.join("\t")}`);
  }
  const done = finished.filter((seconds) => seconds !== null).sort((a, b) => a - b);
  console.log(
    `\nгостей закончили: ${done.length} из ${args.guests}` +
      (done.length
        ? `; время гостя, с: медиана ${quantile(done, 0.5).toFixed(1)}, наибольшее ${done.at(-1).toFixed(1)}`
        : ""),
  );
  console.log(
    `сборок гостей из готового: ${tally.cached}, с заданием: ${tally.jobs}; весь прогон ${total.toFixed(1)} с`,
  );
  console.log(tally.problems.length ? `\nСБОЕВ: ${tally.problems.length}` : "\nсбоев нет");
  process.exit(tally.problems.length ? 1 : 0);
}

main().catch((e) => {
  console.error(e.message);
  process.exit(2);
});
