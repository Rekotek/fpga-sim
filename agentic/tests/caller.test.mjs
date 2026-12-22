// The demo site that calls the lab from another origin (agentic/caller-demo/, decision 245): it builds for a given
// lab address, its actions match the manifest, and its page operations refuse bad input.
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { mkdtempSync, readFileSync, readdirSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { test } from "node:test";

import { SiteActions } from "../caller-demo/site-actions.js";
import { Tutor } from "../caller-demo/tutor.js";

const ROOT = new URL("../../", import.meta.url).pathname;
const LAB = "https://lab.example";

test("демо-сайт собирается для адреса лаборатории: сеть зовёт её, меток не остаётся", () => {
  const folder = mkdtempSync(join(tmpdir(), "caller-"));
  try {
    const out = join(folder, "site");
    execFileSync(join(ROOT, "tools/agentic/build-caller.sh"), [LAB, out], { stdio: "pipe" });
    const read = (name) => readFileSync(join(out, name), "utf8");
    const network = JSON.parse(read("verilog_tutor.network.json"));
    assert.deepEqual(network.tools[0].tools, [`${LAB}/fpga_lab`]);
    assert.deepEqual(JSON.parse(read("agent-manifest.json")).allowed_peers, [LAB]);
    assert.match(read("bridge/404.html"), /Not found/); // else Pages serves the page there, framed by any site
    assert.match(read("_headers"), new RegExp(`frame-src ${LAB};`));
    for (const name of readdirSync(out, { withFileTypes: true })) {
      if (name.isFile()) assert.doesNotMatch(read(name.name), /__LAB_ORIGIN__["/;]/, name.name);
    }
  } finally {
    rmSync(folder, { recursive: true });
  }
});

test("в исходниках демо-сайта нет имени хоста лаборатории", () => {
  const manifest = JSON.parse(readFileSync(new URL("../caller-demo/agent-manifest.json", import.meta.url), "utf8"));
  assert.deepEqual(manifest.allowed_peers, ["__LAB_ORIGIN__"]);
  assert.deepEqual(manifest.actions.agentTools, SiteActions.DEFINITIONS.map((d) => d.name));
});

test("действия страницы: смена упражнения, правка и отмена", () => {
  const tutor = new Tutor();
  assert.equal(tutor.undo().ok, false);
  assert.equal(tutor.setCode(" ").ok, false);
  assert.equal(tutor.setCode("x".repeat(Tutor.MAX_CODE + 1)).ok, false);
  assert.equal(tutor.open("nope").ok, false);
  const before = tutor.getState().files[0].content;
  assert.equal(tutor.setCode("module top; endmodule").ok, true);
  assert.equal(tutor.getState().files[0].content, "module top; endmodule");
  assert.equal(tutor.undo().ok, true);
  assert.equal(tutor.getState().files[0].content, before);
  assert.equal(tutor.undo().files[0].content, "module top; endmodule");
  assert.equal(tutor.open("button").exercise.id, "button");
  assert.equal(tutor.undo().ok, false);
  assert.equal(tutor.open("blink").files[0].content, "module top; endmodule"); // the visitor's text is kept
  tutor.open("button");
  assert.match(tutor.getState().files[1].content, /IO_LOC "s1" 88;\nIO_PORT/);
});

test("вопросы для лаборатории видны на карточке согласия целиком", () => {
  for (const exercise of Tutor.EXERCISES) assert.ok(exercise.ask.length <= 140, exercise.id);
});
