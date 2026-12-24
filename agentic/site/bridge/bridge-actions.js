// The actions FPGA SIM shares with other agent sites, through its action bridge (decision 221).
// The build names this file in bridge/agent-manifest.json. When another site's assistant calls this
// site, the bridge loads it in a hidden frame on this site's origin, which has no page. Only the
// names in the manifest's "actions.agentTools" reach a partner's agents.
//
// The frame runs as no one: the headless module builds as a guest of the build server, with no key,
// session or project of this site's visitor. It is imported only when an action runs, so listing the
// actions loads neither the examples nor the simulator.

/**
 * Shares the examples, and a check of a design, with the partner sites that call the lab's network.
 */
class BridgeActions {
  /**
   * Every site on the web: the examples and lessons are public files of this site.
   */
  static EVERY_SITE = ["*"];

  /**
   * The sites that may run check_design: FPGASIM_LAB_CALLERS of the site settings, exact origins
   * separated by commas, written here by the build. A check builds on this site's server, so it is
   * not shared with every site until the guest limits are tried under load (decision 221).
   */
  static CALLERS = BridgeActions.origins("__LAB_CALLERS__");

  /**
   * The headless module the build writes next to this file.
   */
  static HEADLESS = new URL("./headless.js", import.meta.url).href;

  /**
   * Parse the build's list of origins. An unreplaced mark or an empty value gives no origin.
   *
   * :param list: Origins separated by commas.
   * :return: The exact origins.
   */
  static origins(list) {
    if (list.startsWith("__")) return [];
    return list
      .split(",")
      .map((origin) => origin.trim())
      .filter(Boolean)
      .map((origin) => new URL(origin).origin);
  }

  /**
   * Register the shared reads; check_design only when the site names its callers.
   *
   * :param actions: The runtime registry facade with a register(definition) method.
   */
  static registerActions(actions) {
    actions.register(BridgeActions.listExamplesAction());
    actions.register(BridgeActions.readExampleAction());
    if (BridgeActions.CALLERS.length) actions.register(BridgeActions.checkDesignAction());
  }

  /**
   * Load the headless module once, when the first action runs.
   *
   * :return: A promise of the module.
   */
  static headless() {
    BridgeActions.loading ||= import(BridgeActions.HEADLESS);
    return BridgeActions.loading;
  }

  static listExamplesAction() {
    return {
      name: "list_examples",
      description:
        "List FPGA SIM's Verilog examples and lessons for the Sipeed Tang Nano 20K and 9K boards: name, whether it is a lesson, and what it does (the comment at the top of top.v). Changes nothing.",
      effect: "read",
      availability: "bridge",
      callerOrigins: BridgeActions.EVERY_SITE,
      timeoutMs: 15000,
      inputSchema: { type: "object", properties: {}, additionalProperties: false },
      execute: async () => (await BridgeActions.headless()).examples(),
    };
  }

  static readExampleAction() {
    return {
      name: "read_example",
      description:
        "Read the files of one FPGA SIM example or lesson by its name from list_examples: Verilog, the pin constraints (.cst) and fpgasim.json, with what it does. Changes nothing.",
      effect: "read",
      availability: "bridge",
      callerOrigins: BridgeActions.EVERY_SITE,
      timeoutMs: 15000,
      inputSchema: {
        type: "object",
        properties: { name: { type: "string", minLength: 1, maxLength: 100, description: "The example's name" } },
        required: ["name"],
        additionalProperties: false,
      },
      execute: async (args) => (await BridgeActions.headless()).readExample(args),
    };
  }

  static checkDesignAction() {
    return {
      name: "check_design",
      description:
        "Build a Verilog design for the Tang Nano board on FPGA SIM's build server and simulate it for up to 2000 ms. Give an example name, or files (top.v and a .cst, at most 64 KB; fpgasim.json may choose the board). Buttons can be pressed: at_ms and for_ms. Returns, for each pin of the design, the last level, toggles, the share of time at 1 (duty) and frequency_hz, for an LED also the level it lights at (active_level) and whether it is lit at the end (lit_at_end), and the UART text; or the build errors with file and line. Changes nothing on FPGA SIM.",
      effect: "read",
      availability: "bridge",
      callerOrigins: BridgeActions.CALLERS,
      timeoutMs: 170000,
      inputSchema: {
        type: "object",
        properties: {
          example: { type: "string", minLength: 1, maxLength: 100, description: "An example name from list_examples" },
          files: {
            type: "array",
            maxItems: 20,
            items: {
              type: "object",
              properties: {
                path: { type: "string", minLength: 1, maxLength: 200 },
                content: { type: "string", maxLength: 65536 },
              },
              required: ["path", "content"],
              additionalProperties: false,
            },
          },
          ms: { type: "number", minimum: 1, maximum: 2000, description: "Simulated milliseconds, 1000 by default" },
          presses: {
            type: "array",
            maxItems: 20,
            items: {
              type: "object",
              properties: {
                button: { type: "string", minLength: 1, maxLength: 40, description: "A board button, such as s1" },
                at_ms: { type: "number", minimum: 0, maximum: 2000 },
                for_ms: { type: "number", minimum: 1, maximum: 2000 },
              },
              required: ["button", "at_ms", "for_ms"],
              additionalProperties: false,
            },
          },
        },
        additionalProperties: false,
      },
      execute: async (args) => (await BridgeActions.headless()).checkDesign(args),
    };
  }
}

// The bridge calls the module's registerActions export.
export const registerActions = BridgeActions.registerActions;
export { BridgeActions };
