#!/usr/bin/env node
// A load run of builds without an account (decisions 220, 234, 246): many guests at once ask the build server for
// checks and builds, and the run says whether the server answered each of them with a result or with one of its two
// refusals, 429 RATE_LIMITED and 503 BUSY, and stayed reachable for the others.
//
//   node tools/load/guests.mjs --server https://build.example.org [--guests 10] [--edits 1] [--patience 600]
//                              [--project examples/blink3] [--own-addresses] [--key KEY]
//
// A guest is an address (decision 220), so a run from one machine through the public address is one guest whatever
// --guests says: it shows the limits of one guest (two jobs, 30 checks and 3 builds a minute). Many guests need the
// service's own port, where the address comes in the header X-Real-IP that nginx normally writes:
//
//   ssh -N -L 18090:127.0.0.1:8090 <host> &
//   node tools/load/guests.mjs --server http://127.0.0.1:18090 --own-addresses --guests 10
//
// Each guest then gets an address of its own from 10.0.0.0/8, new in every run, so a run does not meet the day
// counts of an earlier one. The service keeps the counters in memory until the UTC day ends or it restarts. This
// way goes past nginx and Cloudflare: it does not show that the public address tells guests apart.
//
// What one guest does: a check and a build of the unchanged project (after `make warm` both are answered from a ready
// build and take no job), then --edits times a check and a build of a copy with a new comment, which the server has
// not built. After each build the guest fetches both build files. A refusal is waited out (Retry-After, otherwise
// about 5 s) and the request is repeated until --patience seconds have passed for that guest. The project must be a
// valid one that builds: any other end than the status "ok" is a failure of the run.
//
// Meanwhile /v1/health is asked every 2 s. With a key (--key or FPGASIM_KEY; a key nobody else uses) a build of a new
// copy is timed before the guests start and then every 15 s: a key must not wait behind guests (decision 228), so a
// keyed build under load that takes more than three times the first one and 20 s more is a failure.
//
// The run fails (exit code 1) on: an answer other than 200, 429 RATE_LIMITED and 503 BUSY in the server's own shape;
// a network failure or a request longer than the guest's time; a build or check that did not end with "ok"; a build
// id that is missing or repeats between copies; a build file that does not come; a copy answered from a ready build;
// the day limit of a guest (it does not pass by waiting); a guest that did not finish in time; a failed health
// request; a keyed build refused or slow.
// What it does not check: the limits at their bounds, the order of the queue, the content of the build files.
import { readFile, readdir } from "node:fs/promises";
import { dirname, join, relative, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), "../..");
const REFUSALS = { 429: "RATE_LIMITED", 503: "BUSY" };
const DAY_REASONS = new Set(["guestBuilds", "guestChecks"]);
const VERILOG = /\.s?v$/;

function parseArgs(argv) {
  const args = {
    server: process.env.FPGASIM_SERVER ?? "http://localhost:8080",
    key: process.env.FPGASIM_KEY ?? "",
    guests: 10,
    edits: 1,
    patience: 600,
    project: join(ROOT, "examples/blink3"),
    ownAddresses: false,
  };
  const numbers = { "--guests": "guests", "--edits": "edits", "--patience": "patience" };
  for (let i = 0; i < argv.length; i += 1) {
    const name = argv[i];
    if (name === "--server") args.server = argv[++i];
    else if (name === "--key") args.key = argv[++i];
    else if (name === "--project") args.project = resolve(argv[++i]);
    else if (name === "--own-addresses") args.ownAddresses = true;
    else if (name in numbers) args[numbers[name]] = Number(argv[++i]);
    else throw new Error(`неизвестный параметр: ${name}`);
  }
  if (!Number.isInteger(args.guests) || args.guests < 1 || args.guests > 500) throw new Error("--guests: от 1 до 500");
  if (!Number.isInteger(args.edits) || args.edits < 0) throw new Error("--edits: целое число от 0");
  if (!(args.patience > 0 && args.patience <= 86400)) throw new Error("--patience: число секунд от 0 до 86400");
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
  if (!files.some((file) => VERILOG.test(file.path))) throw new Error(`в ${dir} нет файлов Verilog`);
  return { files, config, options: { visibility: null } };
}

// A copy that the server has not built: a comment at the end of each Verilog file changes the input hash (a testbench
// is not a source of the build, so one file is not enough).
function edited(project, mark) {
  const files = project.files.map((file) =>
    VERILOG.test(file.path) ? { ...file, content: `${file.content}\n// load ${mark}\n` } : file,
  );
  return { ...project, files };
}

const sleep = (seconds) => new Promise((done) => setTimeout(done, seconds * 1000));

class Tally {
  constructor() {
    this.statuses = new Map(); // "check 200" → count
    this.times = new Map(); // "check" → seconds of the answers with a result
    this.problems = [];
    this.ready = 0;
    this.fresh = 0;
    this.ids = new Map(); // build id → the copy it belongs to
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

function networkProblem(e) {
  return e.name === "TimeoutError" ? "нет ответа за отведённое время" : `сеть: ${e.cause?.code ?? e.message}`;
}

// One POST, not longer than `limit` seconds with its body; null when it failed (already written as a problem).
async function send(args, tally, name, op, who, headers, body, limit) {
  const started = performance.now();
  let response;
  let answer;
  try {
    response = await fetch(`${args.server}/v1/${op}`, {
      method: "POST",
      headers: { "Content-Type": "application/json", ...headers },
      body: JSON.stringify(body),
      signal: AbortSignal.timeout(Math.max(1, Math.ceil(limit * 1000))),
    });
    const text = await response.text();
    try {
      answer = JSON.parse(text);
    } catch {
      answer = { raw: text.slice(0, 120) };
    }
  } catch (e) {
    tally.status(name, "сеть");
    tally.problem(`${who}: ${op}: ${networkProblem(e)}`);
    return null;
  }
  if (answer === null || typeof answer !== "object") answer = { raw: JSON.stringify(answer) };
  const seconds = (performance.now() - started) / 1000;
  tally.status(name, response.status);
  return { status: response.status, answer, seconds, retryAfter: Number(response.headers.get("retry-after")) };
}

function describe(got) {
  const a = got.answer;
  return `${got.status} ${a.error?.code ?? a.status ?? a.raw ?? JSON.stringify(a).slice(0, 120)}`.trim();
}

// One build file, without a key: a guest gets the files of a build whose id it knows (decision 220).
async function artifact(args, tally, who, headers, path, limit) {
  try {
    const response = await fetch(`${args.server}${path}`, {
      headers,
      signal: AbortSignal.timeout(Math.ceil(limit * 1000)),
    });
    const bytes = (await response.arrayBuffer()).byteLength;
    tally.status("файл сборки", response.status);
    if (response.status === 200 && bytes > 0) return true;
    tally.problem(`${who}: ${path}: ответ ${response.status}, байт ${bytes}`);
  } catch (e) {
    tally.status("файл сборки", "сеть");
    tally.problem(`${who}: ${path}: ${networkProblem(e)}`);
  }
  return false;
}

// One step of a guest: the request is repeated over the refusals until the guest's time is over. Returns the answer
// with the status "ok", or null.
async function step(args, tally, op, who, headers, body, deadline) {
  for (;;) {
    const left = (deadline - performance.now()) / 1000;
    if (left <= 0) {
      tally.problem(`${who}: ${op}: время гостя ${args.patience} с вышло`);
      return null;
    }
    const got = await send(args, tally, op, op, who, headers, body, left);
    if (got === null) return null;
    if (got.status === 200) {
      tally.time(op, got.seconds);
      if (got.answer.status === "ok") return got.answer;
      tally.problem(`${who}: ${op}: ответ ${describe(got)}`);
      return null;
    }
    // A refusal is the server's own only in its shape (protocol section 8.3); a proxy's 503 page is a failure.
    if (got.answer.error?.code !== REFUSALS[got.status]) {
      tally.problem(`${who}: ${op}: ответ ${describe(got)}`);
      return null;
    }
    const reason = got.answer.error.args?.reason;
    if (DAY_REASONS.has(reason)) {
      tally.problem(`${who}: ${op}: дневной предел гостя (${reason}), ожидание не поможет`);
      return null;
    }
    // The same pause for everyone would send all refused guests back at the same moment.
    const wait = (got.retryAfter > 0 ? got.retryAfter : 4) + Math.random() * 2;
    if (performance.now() + wait * 1000 > deadline) {
      tally.problem(`${who}: ${op}: не дождался за ${args.patience} с, последний ответ ${describe(got)}`);
      return null;
    }
    await sleep(wait);
  }
}

async function guest(args, tally, project, run, n) {
  const who = `гость ${n + 1}`;
  const headers = args.ownAddresses ? { "X-Real-IP": run.address(n) } : {};
  const started = performance.now();
  const deadline = started + args.patience * 1000;
  const copies = [
    { body: project, name: "исходный проект" },
    ...Array.from({ length: args.edits }, (_, i) => ({
      body: edited(project, `${run.mark} ${n} ${i}`),
      name: `${who}, правка ${i + 1}`,
    })),
  ];
  for (const copy of copies) {
    const checked = await step(args, tally, "check", who, headers, copy.body, deadline);
    if (checked === null) return null;
    const built = await step(args, tally, "build", who, headers, copy.body, deadline);
    if (built === null) return null;
    const id = built.buildId;
    if (typeof id !== "string" || !/^[0-9a-f]{64}$/.test(id)) {
      tally.problem(`${who}: build: нет номера сборки`);
      return null;
    }
    const owner = tally.ids.get(id) ?? copy.name;
    tally.ids.set(id, owner);
    if (owner !== copy.name) tally.problem(`${who}: build: номер сборки копии «${copy.name}» тот же, что у «${owner}»`);
    if (built.cached === true) tally.ready += 1;
    else tally.fresh += 1;
    // Only this guest knows its copy, so a ready build of it means the edit did not reach the build.
    if (copy.body !== project && built.cached === true) tally.problem(`${who}: build: правка отдана из готового`);
    for (const path of [built.artifacts?.wasm, built.artifacts?.js]) {
      const left = (deadline - performance.now()) / 1000;
      if (typeof path !== "string" || left <= 0) {
        tally.problem(`${who}: build: ${typeof path === "string" ? "время гостя вышло" : "нет адреса файла сборки"}`);
        return null;
      }
      if (!(await artifact(args, tally, who, headers, path, left))) return null;
    }
  }
  return (performance.now() - started) / 1000;
}

async function healthOnce(args) {
  const response = await fetch(`${args.server}/v1/health`, { signal: AbortSignal.timeout(20000) });
  const body = await response.json().catch(() => null);
  return { status: response.status, ok: response.status === 200 && body?.status === "ok" && body?.guest === true };
}

// /v1/health with a pause of 2 s while the guests work. A restart of the service would clear the guests' counters;
// the answer does not show it, the service log does.
async function health(args, tally, state) {
  while (!state.done) {
    const started = performance.now();
    try {
      const got = await healthOnce(args);
      tally.status("health", got.status);
      if (got.ok) tally.time("health", (performance.now() - started) / 1000);
      else tally.problem(`health: ответ ${got.status} без status ok и guest true`);
    } catch (e) {
      tally.status("health", "сеть");
      tally.problem(`health: ${networkProblem(e)}`);
    }
    await sleep(2);
  }
}

// One build with the key; the seconds it took, or null (already written as a problem).
async function keyedBuild(args, tally, project, run, i) {
  const headers = { Authorization: `Bearer ${args.key}` };
  const name = "build с ключом";
  const got = await send(args, tally, name, "build", "ключ", headers, edited(project, `${run.mark} key ${i}`), 300);
  if (got === null) return null;
  if (got.status === 200 && got.answer.status === "ok") {
    tally.time(name, got.seconds);
    return got.seconds;
  }
  tally.problem(`ключ: build: ответ ${describe(got)}`);
  return null;
}

// A build with the key every 15 s after the guests started: a key does not wait behind guests (decision 228).
async function keyed(args, tally, project, run, state, alone) {
  const allowed = alone * 3 + 20;
  for (let i = 1; ; i += 1) {
    for (let waited = 0; waited < (i === 1 ? 3 : 15) && !state.done; waited += 1) await sleep(1);
    if (state.done) return;
    const seconds = await keyedBuild(args, tally, project, run, i);
    if (seconds !== null && seconds > allowed) {
      tally.problem(`ключ: build: ${seconds.toFixed(1)} с под нагрузкой, без гостей ${alone.toFixed(1)} с`);
    }
  }
}

async function main() {
  const args = parseArgs(process.argv.slice(2));
  const project = await loadProject(args.project);
  // Addresses 10.a.b.1 … 10.a.b+1.250, the pair a, b new in every run.
  const [a, b] = [Math.floor(Math.random() * 256), Math.floor(Math.random() * 250)];
  const run = {
    mark: Date.now().toString(36),
    address: (n) => `10.${a}.${b + Math.floor(n / 250)}.${(n % 250) + 1}`,
  };
  const tally = new Tally();
  const state = { done: false };

  const first = await healthOnce(args);
  if (!first.ok) throw new Error(`сервер ${args.server} не отвечает или гостей не принимает (ответ ${first.status})`);
  console.log(
    `сервер ${args.server}; проект ${relative(ROOT, args.project)}; гостей ${args.guests}, правок ${args.edits}, ` +
      `ждать до ${args.patience} с; ` +
      (args.ownAddresses
        ? `адреса гостей ${run.address(0)} … ${run.address(args.guests - 1)} в X-Real-IP`
        : "адрес общий: для сервера это один гость") +
      `; ключ ${args.key ? "есть" : "не задан"}`,
  );

  const watchers = [];
  if (args.key) {
    const alone = await keyedBuild(args, tally, project, run, 0);
    if (alone !== null) {
      console.log(`сборка с ключом без гостей: ${alone.toFixed(1)} с`);
      watchers.push(keyed(args, tally, project, run, state, alone));
    }
  }
  const started = performance.now();
  watchers.push(health(args, tally, state));
  const finished = await Promise.all(
    Array.from({ length: args.guests }, (_, n) => guest(args, tally, project, run, n)),
  );
  state.done = true;
  await Promise.all(watchers);
  const total = (performance.now() - started) / 1000;

  console.log("\nответы:");
  for (const name of [...tally.statuses.keys()].sort()) console.log(`  ${name}\t${tally.statuses.get(name)}`);
  console.log("\nвремя ответов с результатом, с (число, медиана, 95 %, наибольшее):");
  for (const [op, list] of [...tally.times.entries()].sort()) {
    const sorted = list.slice().sort((x, y) => x - y);
    const cells = [quantile(sorted, 0.5), quantile(sorted, 0.95), sorted[sorted.length - 1]].map((v) => v.toFixed(2));
    console.log(`  ${op}\t${sorted.length}\t${cells.join("\t")}`);
  }
  const done = finished.filter((seconds) => seconds !== null).sort((x, y) => x - y);
  console.log(
    `\nгостей закончили: ${done.length} из ${args.guests}` +
      (done.length
        ? `; время гостя, с: медиана ${quantile(done, 0.5).toFixed(1)}, наибольшее ${done.at(-1).toFixed(1)}`
        : ""),
  );
  console.log(
    `сборок гостей из готового: ${tally.ready}, не из готового: ${tally.fresh}; гости работали ${total.toFixed(1)} с`,
  );
  console.log(tally.problems.length ? `\nСБОЕВ: ${tally.problems.length}` : "\nсбоев нет");
  process.exit(tally.problems.length ? 1 : 0);
}

main().catch((e) => {
  console.error(e.message);
  process.exit(2);
});
