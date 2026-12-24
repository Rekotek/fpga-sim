// The live page for the lab's operations (decision 217): the same functions the buttons and the assistant use.
import {
  build,
  changedFiles,
  command,
  createFromExample,
  partCommand,
  pause,
  resetSimulation,
  run,
  runTestbench,
  selectTestbench,
  setRecordSettings,
  startRecord,
  step,
  stopRecord,
  writeFileText,
} from "../app/actions";
import { useApp } from "../app/state";
import { liveSource } from "../assistant/live";
import { api } from "../debug/fpgasim";
import { listExamples } from "../project/assets";
import { Lab, type LabDriver } from "./ops";

export function liveDriver(): LabDriver {
  return {
    tools: liveSource(),
    project: () => api.project(),
    examples: () => api.examples(),
    exampleFiles: (name) => listExamples().find((e) => e.name === name)?.files ?? null,
    changedFiles: () => changedFiles().map((f) => f.path),
    state: () => {
      const s = api.state();
      return {
        run: s.run,
        loaded: s.loaded,
        time: s.time,
        stateTime: useApp.getState().sim.time,
        stepping: s.stepping,
        stale: s.stale,
        build: { status: s.build.status, errorCode: s.build.errorCode },
      };
    },
    buildError: () => useApp.getState().build.errorText,
    openExample: createFromExample,
    build: () => build(),
    run,
    pause,
    reset: resetSimulation,
    // The core answers commands in order, and the state and the frame of a pause or a reset are sent before the next
    // command: the answer to a read means the page already has both.
    settle: async () => {
      await command({ t: "signals" });
    },
    step: (ps) => {
      step({ unit: "time", ps: ps.toString() });
    },
    partState: (id) => api.part(id),
    net: (pin) => api.net(pin),
    partCommand,
    signals: () => api.signals(),
    startRecord: async (signals) => {
      if (!(await setRecordSettings({ signals, trigger: null }))) return "The recording settings were not saved";
      await startRecord();
      return useApp.getState().recordError;
    },
    stopRecord,
    recordState: () => {
      const r = api.record();
      return r ? { state: r.state, error: r.error } : null;
    },
    testbench: () => {
      const t = api.testbench();
      return {
        files: t.files,
        status: t.status,
        exitCode: t.exitCode,
        durationMs: t.durationMs,
        stdout: t.stdout,
        truncated: t.truncated,
        diagnostics: t.diagnostics.map((d) => ({
          severity: d.severity,
          code: d.code,
          file: d.file ?? null,
          line: d.line ?? null,
          message: d.original,
        })),
        error: t.error,
      };
    },
    runTestbench: async (file) => {
      selectTestbench(file);
      await runTestbench();
    },
    writeFile: writeFileText,
    wait: (ms) => new Promise((resolve) => setTimeout(resolve, ms)),
    now: () => performance.now(),
  };
}

declare global {
  interface Window {
    // The agent lab's operations for the agentic web runtime (decision 217): site-actions.js calls them.
    fpgasimLab?: {
      version: 1;
      operations: readonly string[];
      call(name: string, args?: unknown): Promise<unknown>;
      check(args: unknown): unknown;
      startTurn(): void;
    };
  }
}

export const lab = new Lab(liveDriver());

// Installed in every build: the runtime's site actions reach the page through it (the bundle names are hashed).
export function installLab(): void {
  window.fpgasimLab = {
    version: 1,
    operations: lab.operations,
    call: (name, args) => lab.call(name, args),
    check: (args) => lab.check(args),
    startTurn: () => {
      lab.startTurn();
    },
  };
}
