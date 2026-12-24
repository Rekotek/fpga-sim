// The agent lab's site actions (decisions 217, 218). agent-manifest.json loads this module through
// "actions.module"; the names in "actions.agentTools" become the model tools website_<name>.
//
// Each action wraps one operation of window.fpgasimLab, which the simulator page installs (web/src/lab/). The
// rules live there: an operation refuses with { ok: false, reason } and changes nothing, and never throws. This
// file only describes the operations to the model. It loads beside the page, not from the page's bundle, so it
// reaches the page through the global.

const BOARD_BUTTONS = "s1 or s2 (the board buttons), or the id of a breadboard button from website_get_board";

/**
 * The operations of the simulator page as runtime actions.
 */
export class SiteActions {
  /**
   * The action definitions without execute: name, effect, description, input schema.
   */
  static DEFINITIONS = [
    {
      name: "lab_state",
      effect: "read",
      description:
        "Read the lab's current state: the open project and board, its files, the top file, testbenches, unsaved files, the last build and the simulation (run state, simulated time in ps, whether the files changed after the build). Call it first in each turn: the visitor also uses the page.",
      inputSchema: { type: "object", properties: {}, additionalProperties: false },
    },
    {
      name: "list_files",
      effect: "read",
      description: "List the files of the open project with their sizes, the top file and the testbenches.",
      inputSchema: { type: "object", properties: {}, additionalProperties: false },
    },
    {
      name: "read_file",
      effect: "read",
      description:
        "Read one file of the open project. Lesson designs describe their expected behavior in the comment at the top of top.v. Long files come back cut, with truncated true.",
      inputSchema: {
        type: "object",
        additionalProperties: false,
        required: ["path"],
        properties: { path: { type: "string", description: "A path from website_list_files, such as top.v." } },
      },
    },
    {
      name: "get_messages",
      effect: "read",
      description: "Read the build status, the compiler messages and the simulation notices (pin conflicts, devices without a model).",
      inputSchema: { type: "object", properties: {}, additionalProperties: false },
    },
    {
      name: "get_board",
      effect: "read",
      description: "Read the board, its parts (LEDs, buttons, UART, breadboard parts), the pin binding of the design's ports and the pin levels.",
      inputSchema: { type: "object", properties: {}, additionalProperties: false },
    },
    {
      name: "get_waveform",
      effect: "read",
      description:
        "Read the waveform already recorded: with no signals, which signals are recorded and available; with signals, their value changes (time in ps, value). To record new ones, use website_record.",
      inputSchema: {
        type: "object",
        additionalProperties: false,
        properties: {
          signals: { type: "array", items: { type: "string" }, maxItems: 16, description: "Recorded signal names." },
          max_changes: { type: "integer", minimum: 1, maximum: 500, description: "Changes per signal, 50 by default." },
        },
      },
    },
    {
      name: "list_examples",
      effect: "read",
      description: "List the examples and the author's lessons (lesson true) that website_open_example can open.",
      inputSchema: { type: "object", properties: {}, additionalProperties: false },
    },
    {
      name: "list_signals",
      effect: "read",
      description: "List the signals of the built design (path, width, kind), for website_record.",
      inputSchema: { type: "object", properties: {}, additionalProperties: false },
    },
    {
      name: "read_outputs",
      effect: "read",
      description:
        "Read what the board shows now: for each LED its pin's level, the level it lights at (active_level), whether it is lit now (lit_now), the pin's toggles and blink frequency in Hz since the start and the share of time the pin was 1 in the last step (duty), button states, WS2812 colors and the UART terminal text, at the current simulated time.",
      inputSchema: { type: "object", properties: {}, additionalProperties: false },
    },
    {
      name: "open_example",
      effect: "write",
      description:
        "Open an example or lesson by its name from website_list_examples. Opens it as a new project in the visitor's list; the same example already open and unchanged is reused. Call it only when the visitor asks for that example or no project is open.",
      inputSchema: {
        type: "object",
        additionalProperties: false,
        required: ["name"],
        properties: { name: { type: "string", description: "The example name from website_list_examples." } },
      },
    },
    {
      name: "build",
      effect: "write",
      description:
        "Build the open project on the server and load it into the simulation, as the Build button does; unsaved edits are saved first. Returns ok with the top file, or ok false with the compiler errors.",
      inputSchema: { type: "object", properties: {}, additionalProperties: false },
    },
    {
      name: "run",
      effect: "write",
      description:
        "Control the simulation. action run_for advances simulated time by ms milliseconds on pause and returns the outputs, as website_read_outputs does; run, pause and reset act like the page's buttons. Build first.",
      inputSchema: {
        type: "object",
        additionalProperties: false,
        required: ["action"],
        properties: {
          action: { type: "string", enum: ["run_for", "run", "pause", "reset"] },
          ms: { type: "number", minimum: 1, maximum: 5000, description: "Simulated milliseconds for run_for, 1000 by default." },
        },
      },
    },
    {
      name: "press",
      effect: "write",
      description: `Press a button of the board. action click holds it for ms simulated milliseconds and releases it, then returns the outputs; press and release change it and leave it. button is ${BOARD_BUTTONS}.`,
      inputSchema: {
        type: "object",
        additionalProperties: false,
        required: ["button"],
        properties: {
          button: { type: "string" },
          action: { type: "string", enum: ["click", "press", "release"] },
          ms: { type: "number", minimum: 1, maximum: 5000, description: "How long a click holds, 100 by default." },
        },
      },
    },
    {
      name: "uart_send",
      effect: "write",
      description:
        "Send text to the design over the board's UART, then advance ms simulated milliseconds (50 by default) and return the outputs with the terminal text.",
      inputSchema: {
        type: "object",
        additionalProperties: false,
        required: ["text"],
        properties: {
          text: { type: "string", maxLength: 256 },
          ms: { type: "number", minimum: 1, maximum: 5000 },
        },
      },
    },
    {
      name: "record",
      effect: "write",
      description:
        "Record chosen signals from website_list_signals over ms simulated milliseconds and return their value changes. It replaces the recording settings of the project, as the Record panel does.",
      inputSchema: {
        type: "object",
        additionalProperties: false,
        required: ["signals"],
        properties: {
          signals: { type: "array", items: { type: "string" }, minItems: 1, maxItems: 16 },
          ms: { type: "number", minimum: 1, maximum: 5000, description: "1000 by default." },
          max_changes: { type: "integer", minimum: 1, maximum: 500, description: "Changes per signal, 100 by default." },
        },
      },
    },
    {
      name: "run_testbench",
      effect: "write",
      description: "Run a testbench of the project on the server (Icarus Verilog) and return its status, exit code, output and errors.",
      inputSchema: {
        type: "object",
        additionalProperties: false,
        properties: { file: { type: "string", description: "A testbench from website_lab_state; may be left out when there is one." } },
      },
    },
    {
      name: "apply_edit",
      effect: "irreversible",
      description:
        "Change one file of the visitor's own project: replace old_text, which must occur exactly once (quote it from website_read_file), with new_text, and save. The visitor confirms it in a dialog. Then build again. Call it only when the visitor asks for a change.",
      inputSchema: {
        type: "object",
        additionalProperties: false,
        required: ["path", "old_text", "new_text"],
        properties: {
          path: { type: "string" },
          old_text: { type: "string", minLength: 1, maxLength: 20000 },
          new_text: { type: "string", maxLength: 20000 },
        },
      },
    },
  ];

  /**
   * The page's operations, or null when the page is not the simulator.
   *
   * :return: window.fpgasimLab or null.
   */
  static lab() {
    return globalThis.window?.fpgasimLab ?? null;
  }

  /**
   * Run one operation of the page.
   *
   * :param name: The operation name.
   * :param args: The arguments the runtime checked against the schema.
   * :return: The operation's answer: { ok: true, ... } or { ok: false, reason }.
   */
  static async execute(name, args) {
    const lab = SiteActions.lab();
    if (!lab) return { ok: false, reason: "The simulator page is not loaded here" };
    return lab.call(name, args ?? {});
  }

  /**
   * The read-only check of apply_edit, run before the dialog opens.
   *
   * :param args: The arguments of apply_edit.
   * :return: { ok: true, path } or { ok: false, reason }.
   */
  static checkEdit(args) {
    const lab = SiteActions.lab();
    if (!lab) return { ok: false, reason: "The simulator page is not loaded here" };
    return lab.check(args);
  }

  /**
   * Register every action with the runtime.
   *
   * :param actions: The runtime registry facade with a register(definition) method.
   */
  static registerActions(actions) {
    for (const definition of SiteActions.DEFINITIONS) {
      actions.register({ ...definition, execute: (args) => SiteActions.execute(definition.name, args) });
    }
  }
}

export function registerActions(actions) {
  SiteActions.registerActions(actions);
}
