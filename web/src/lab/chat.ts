// The agent lab's chat (decision 219): the agentic web runtime with the network of agentic/site/, booted once in
// a node that lives outside React. A tab switch, or a failed build that opens the "Messages" tab, moves the node
// to a hidden holder instead of destroying it, so a turn in progress goes on.
import { followSavedSignIn, serverClient, signedInAs } from "../app/actions";
import { BUILD_URL } from "../build/client";

export interface LabChatState {
  // "idle" before the tab was opened, "booting", "ready" (the runtime is up) or "failed".
  state: string;
  // The build server's /v1/llm serves this visitor with their key or session (decision 216); otherwise the
  // visitor sets their own provider in the runtime's AI model settings.
  served: boolean;
  error: string | null;
}

export const labChat: LabChatState = { state: "idle", served: false, error: null };

// Who the chat was started by (signedInAs of app/actions): the chat cannot be stopped, so whoever signs in next in
// this page is compared with it (decision 247).
let startedBy: string | null = null;
export const labStartedBy = (): string | null => startedBy;

let root: HTMLDivElement | null = null;
let hidden: HTMLDivElement | null = null;

function node(): HTMLDivElement {
  if (root) return root;
  root = document.createElement("div");
  root.className = "lab-chat";
  root.dataset.testid = "lab-chat";
  const status = document.createElement("p");
  status.className = "lab-chat-status";
  status.dataset.testid = "lab-status";
  const app = document.createElement("div");
  app.id = "agent-app";
  root.append(status, app);
  return root;
}

function holder(): HTMLDivElement {
  if (hidden) return hidden;
  hidden = document.createElement("div");
  hidden.hidden = true;
  document.body.append(hidden);
  return hidden;
}

// Without a key the chat opens at the key field: the settings above it fill the bottom panel, and Safari shows no
// scroll bar. Only the chat scrolls: scrollIntoView would also move the clipped areas of the page around it.
function showKeyField(chat: HTMLDivElement): void {
  const box = chat.querySelector(".ns-chat");
  const key = chat.querySelector<HTMLInputElement>(".ns-settings[open] #ns-key");
  if (!box || !key || key.value !== "") return;
  const field = key.getBoundingClientRect();
  box.scrollTop += field.top - box.getBoundingClientRect().top - (box.clientHeight - field.height) / 2;
}

interface Mount {
  AssistantMount: {
    start(options: { mount: Element; status: Element; byokKey?: string; router?: string }): Promise<unknown>;
  };
}

async function boot(chat: HTMLDivElement): Promise<void> {
  const status = chat.querySelector(".lab-chat-status");
  const app = chat.querySelector("#agent-app");
  if (!status || !app) return;
  labChat.state = "booting";
  startedBy = signedInAs();
  try {
    // The chat asks /v1/info itself with the current credential: the state's copy may not have arrived yet, and a
    // sign-in by password does not renew it.
    const current = serverClient();
    // A guest has no credential, and /v1/info refuses a request without one.
    const allowed = current?.token ? (await current.info().catch(() => null))?.llm?.allowed === true : false;
    const client = allowed ? current : null;
    labChat.served = client !== null;
    // site.js is a file of the site, not of the bundle (decision 218): the browser loads it by its address.
    const url = new URL("/site.js", location.origin).href;
    const mount = (await import(/* @vite-ignore */ url)) as Mount;
    const engine = await mount.AssistantMount.start({
      mount: app,
      status,
      ...(client?.token ? { byokKey: client.token, router: `${BUILD_URL}/v1/llm` } : {}),
    });
    labChat.state = engine ? "ready" : "failed";
    if (!engine) labChat.error = status.textContent;
    showKeyField(chat);
  } catch (e) {
    labChat.state = "failed";
    labChat.error = e instanceof Error ? e.message : String(e);
    status.textContent = labChat.error;
  }
}

// The lab tab shows the chat in parent; the returned function hides it again.
export function showLabChat(parent: HTMLElement): () => void {
  const chat = node();
  parent.append(chat);
  showKeyField(chat); // a moved node loses its scroll position
  // A chat is not started under a sign-in that another tab has replaced: it would take the saved provider setup of
  // whoever signed in there (decision 247). The page reloads and follows the saved sign-in.
  if (labChat.state === "idle" && !followSavedSignIn()) void boot(chat);
  return () => {
    holder().append(chat);
  };
}
