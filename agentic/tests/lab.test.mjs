// The agent lab's site files (decision 218): the actions match the manifest and the page's operations
// (web/src/lab/ops.ts), each action calls window.fpgasimLab, and the apply_edit dialog runs the page's check first.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

import { BridgeActions } from "../site/bridge/bridge-actions.js";
import { SiteActions } from "../site/site-actions.js";
import { AssistantMount } from "../site/site.js";

const manifest = JSON.parse(readFileSync(new URL("../site/agent-manifest.json", import.meta.url), "utf8"));
const ops = readFileSync(new URL("../../web/src/lab/ops.ts", import.meta.url), "utf8");

function names(list) {
  const body = ops.match(new RegExp(`export const ${list} = \\[([^\\]]*)\\]`))[1];
  return [...body.matchAll(/"([a-z_]+)"/g)].map((m) => m[1]);
}

function fakeLab(answer = { ok: true }) {
  const calls = [];
  globalThis.window = {
    fpgasimLab: {
      call: async (name, args) => {
        calls.push([name, args]);
        return answer;
      },
      check: (args) =>
        args.old_text === "stale" ? { ok: false, reason: "old_text is not in the file; read it again" } : { ok: true, path: args.path },
    },
  };
  return calls;
}

test("действия совпадают с манифестом и с операциями страницы", () => {
  const actions = SiteActions.DEFINITIONS.map((d) => d.name);
  // The manifest also lists the bridge's actions that the page lacks (decision 221).
  assert.deepEqual(manifest.actions.agentTools, [...actions, "read_example", "check_design"]);
  assert.deepEqual(actions, [...names("READS"), ...names("WRITES"), ...names("IRREVERSIBLE")]);
  const effects = Object.fromEntries(SiteActions.DEFINITIONS.map((d) => [d.name, d.effect]));
  for (const name of names("READS")) assert.equal(effects[name], "read", name);
  for (const name of names("WRITES")) assert.equal(effects[name], "write", name);
  assert.equal(effects.apply_edit, "irreversible");
  for (const d of SiteActions.DEFINITIONS) {
    assert.equal(d.inputSchema.type, "object", d.name);
    assert.equal(d.inputSchema.additionalProperties, false, d.name);
    assert.ok(d.description.length > 40, d.name);
  }
});

test("схемы действий — только из подмножества JSON Schema рантайма", () => {
  const runtime = readFileSync(new URL("../../third_party/agentic-web/runtime/actions.js", import.meta.url), "utf8");
  const allowed = new Set(JSON.parse(runtime.match(/const keywords = new Set\((\[[^\]]*\])\)/)[1]));
  const check = (schema, where) => {
    for (const [key, value] of Object.entries(schema)) {
      assert.ok(allowed.has(key), `${where}: ${key}`);
      if (key === "properties") for (const [name, inner] of Object.entries(value)) check(inner, `${where}.${name}`);
      if (key === "items") check(value, `${where}[]`);
    }
  };
  for (const d of SiteActions.DEFINITIONS) check(d.inputSchema, d.name);
  for (const d of bridgeDefinitions(["https://caller.example"])) check(d.inputSchema, `bridge ${d.name}`);
});

function bridgeDefinitions(callers) {
  const saved = BridgeActions.CALLERS;
  BridgeActions.CALLERS = callers;
  const out = [];
  try {
    BridgeActions.registerActions({ register: (d) => out.push(d) });
  } finally {
    BridgeActions.CALLERS = saved;
  }
  return out;
}

test("мост: примеры — всем сайтам, check_design — только сайтам из настроек", () => {
  assert.deepEqual(BridgeActions.origins("__LAB_CALLERS__"), []);
  assert.deepEqual(BridgeActions.origins(""), []);
  assert.deepEqual(BridgeActions.origins(" https://a.example/x , http://127.0.0.1:5173 "), [
    "https://a.example",
    "http://127.0.0.1:5173",
  ]);
  assert.deepEqual(BridgeActions.CALLERS, []); // the repository's file has no site: nobody gets check_design
  assert.deepEqual(
    bridgeDefinitions([]).map((d) => d.name),
    ["list_examples", "read_example"],
  );
  const shared = bridgeDefinitions(["https://caller.example"]);
  assert.deepEqual(
    shared.map((d) => [d.name, d.effect, d.callerOrigins]),
    [
      ["list_examples", "read", ["*"]],
      ["read_example", "read", ["*"]],
      ["check_design", "read", ["https://caller.example"]],
    ],
  );
  for (const d of shared) assert.ok(d.timeoutMs >= 100 && d.timeoutMs <= 300000, d.name);
  // The page's own list_examples and the bridge's have the same name and input, so one instruction fits both.
  const page = SiteActions.DEFINITIONS.find((d) => d.name === "list_examples");
  assert.deepEqual(page.inputSchema, shared[0].inputSchema);
});

test("каждое действие вызывает операцию страницы с теми же аргументами", async () => {
  const calls = fakeLab({ ok: false, reason: "No project is open; call open_example first" });
  const registered = [];
  SiteActions.registerActions({ register: (definition) => registered.push(definition) });
  assert.equal(registered.length, 17);
  const build = registered.find((d) => d.name === "build");
  assert.deepEqual(await build.execute({}), { ok: false, reason: "No project is open; call open_example first" });
  const run = registered.find((d) => d.name === "run");
  await run.execute({ action: "run_for", ms: 250 });
  assert.deepEqual(calls, [
    ["build", {}],
    ["run", { action: "run_for", ms: 250 }],
  ]);
});

test("без страницы симулятора действия отказывают, а не бросают", async () => {
  globalThis.window = {};
  assert.deepEqual(await SiteActions.execute("lab_state", {}), { ok: false, reason: "The simulator page is not loaded here" });
  assert.equal(SiteActions.checkEdit({}).ok, false);
});

test("диалог правки: проверка страницы до диалога, отказ без диалога", () => {
  fakeLab();
  const item = (args) => ({ action: "apply_edit", origin: "https://lab.example", effect: "irreversible", arguments: args });
  const ok = AssistantMount.dialogContent(item({ path: "top.v", old_text: "1'b0", new_text: "1'b1" }));
  assert.equal(ok.refusal, undefined);
  assert.equal(ok.title, "Change this file?");
  assert.equal(ok.confirm, "Change the file");
  assert.deepEqual(ok.details, { File: "top.v", Replace: "1'b0", With: "1'b1" });
  const removed = AssistantMount.dialogContent(item({ path: "top.v", old_text: "x", new_text: "" }));
  assert.equal(removed.details.With, "(nothing: the text is removed)");
  const stale = AssistantMount.dialogContent(item({ path: "top.v", old_text: "stale", new_text: "x" }));
  assert.equal(stale.refusal, "old_text is not in the file; read it again");
  // The dialog shows the whole text, not its start (decision 239).
  const long = `${"a".repeat(5000)} the end`;
  const whole = AssistantMount.dialogContent(item({ path: "top.v", old_text: long, new_text: long }));
  assert.equal(whole.details.Replace, long);
  assert.equal(whole.details.With, long);
});

test("каждый ход рантайма сообщает странице о новом вопросе", async () => {
  let turns = 0;
  globalThis.window = { fpgasimLab: { startTurn: () => (turns += 1) } };
  const engine = { name: "e", runTurn(text, options) { return Promise.resolve([this.name, text, options]); } };
  AssistantMount.countTurns(engine);
  assert.deepEqual(await engine.runTurn("hi", { a: 1 }), ["e", "hi", { a: 1 }]);
  await engine.runTurn("again");
  assert.equal(turns, 2);
});

// Decision 258. Both manifests name OpenRouter as `byok_router`, so the organizers' Stage 1 check
// (`conformance/check_site.mjs` of cognizant-ai-labs/agentic-web) types an OpenRouter key into the settings panel,
// and the panel fills in this model. The check answers the panel's `/models` request with the site's network model
// names and the models below (`panelModel` in its `key_vault.mjs`, read at `2775370`); "Save and start" refuses a
// model that is not in that answer, and the page then does not run.
test("модель для ключа OpenRouter есть в списке моделей проверки организаторов", () => {
  const listed = [
    "alibaba/qwen3.8-flash",
    "gpt-5.5",
    "google/gemma-4-31b-it:free",
    "models/gemini-3.8-flash",
    "claude-sonnet-4-6",
    "openai/gpt-oss-120b",
  ];
  const source = readFileSync(
    new URL("../../third_party/agentic-web/runtime/openrouter-connect.js", import.meta.url),
    "utf8",
  );
  const [, model] = /static MODEL = "([^"]+)";/.exec(source) ?? [];
  assert.ok(listed.includes(model), `модели «${model}» нет в списке проверки`);
  assert.doesNotMatch(model, /:free$/, "бесплатная модель OpenRouter отвечает 429 из общего лимита");
});
