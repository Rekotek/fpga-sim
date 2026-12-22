// The page's operations as actions of its assistant (agentify-website skill). Only the names in the manifest's
// "actions.agentTools" become tools, called website_<name>.
import { tutor } from "./tutor.js";

const NO_INPUT = { type: "object", properties: {}, additionalProperties: false };

export class SiteActions {
  static DEFINITIONS = [
    {
      name: "read_exercise",
      description:
        "Read the open exercise: its task, the visitor's current top.v and top.cst, the question to ask the lab, the list of exercises and the address of the lab's page. Call it in every turn before you speak about the code: the visitor edits it.",
      effect: "read",
      inputSchema: NO_INPUT,
      execute: () => tutor.getState(),
    },
    {
      name: "open_exercise",
      description:
        "Open another exercise with its starting code. Call it only when the visitor asks. The page's Undo button takes it back.",
      effect: "write",
      inputSchema: {
        type: "object",
        properties: { id: { type: "string", enum: ["blink", "button"], description: "The exercise's id" } },
        required: ["id"],
        additionalProperties: false,
      },
      execute: ({ id }) => tutor.open(id),
    },
    {
      name: "write_code",
      description:
        "Replace the whole top.v in the page's editor. Call it only when the visitor asks you to change the code. The page's Undo button takes it back.",
      effect: "write",
      inputSchema: {
        type: "object",
        properties: { code: { type: "string", minLength: 1, maxLength: 16000, description: "The whole new top.v" } },
        required: ["code"],
        additionalProperties: false,
      },
      execute: ({ code }) => tutor.setCode(code),
    },
  ];

  static registerActions(actions) {
    for (const definition of SiteActions.DEFINITIONS) actions.register(definition);
  }
}

// The runtime calls the module's registerActions export.
export const registerActions = SiteActions.registerActions;
