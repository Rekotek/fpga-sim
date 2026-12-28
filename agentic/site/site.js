// Mounts the agent lab's assistant in the simulator page (decision 218). Made from the skill's templates/site.js.
// The page's lab tab imports this module and calls AssistantMount.start() with the mount element and, for the
// visitors the build server serves (the judges' key, the author's session), the key and the router /v1/llm.
// Everyone else uses their own provider key in AI model settings.
import { SiteActions } from "./site-actions.js";

/**
 * Boots the browser runtime in the page's assistant section.
 *
 * It points the runtime at this folder, so the manifest, network and actions load from
 * the same place as the page. Before each irreversible action, it shows its own
 * confirmation dialog, written for the visitor.
 */
export class AssistantMount {
  /**
   * The first chat message once the visitor has a key: what the assistant can do here.
   */
  static GREETING =
    "I can open examples and lessons, build and run your design, press buttons, read the LEDs and UART, record waveforms and run testbenches. I change a file only when you ask and confirm it.";

  /**
   * The first chat message while the visitor has no key. The settings beside the chat hold the
   * buttons and the key field, so the runtime's longer text would say it a second time.
   */
  static NO_KEY =
    "Connect an AI provider in AI model settings to start: Connect with Otari, Connect with OpenRouter, or your own key. Then ask, for example: build this design, run it for 2000 ms and report each LED's frequency.";

  /**
   * The confirmation dialog's words for each irreversible action. Name each button after
   * what it does, so that "Cancel" never has two meanings. With no irreversible action,
   * leave this empty.
   */
  static DIALOGS = {
    apply_edit: {
      title: "Change this file?",
      sentence: "The assistant will replace the text below in your project file and save it. The editor's undo does not bring it back.",
      confirm: "Change the file",
      decline: "Keep the file",
    },
  };

  /**
   * Boot the runtime and report the result in the status line.
   *
   * :return: The runtime engine, or null when boot failed.
   */
  static async start(options = {}) {
    const status = options.status ?? document.querySelector("#assistant-status");
    const siteBase = new URL("./", import.meta.url).href;
    try {
      // Load the runtime here, so a missing or broken runtime is reported too.
      const { boot } = await import("./runtime/index.js");
      // A key and router from the page win over the visitor's saved setup (runtime/index.js): only the visitors
      // the build server's /v1/llm serves get them.
      const served = options.byokKey && options.router ? { byokKey: options.byokKey, router: options.router } : {};
      if (!served.router) await AssistantMount.guardSiteRoute(siteBase);
      const booted = await boot(options.mount ?? "#agent-app", {
        originUrl: siteBase,
        sandboxWorkerUrl: new URL("runtime/sandbox-worker.js", siteBase).href,
        ...served,
      });
      AssistantMount.engine = booted.engine;
      if (!served.router) AssistantMount.keepFieldOffSite();
      AssistantMount.countTurns(booted.engine);
      AssistantMount.defaultReview = booted.engine.onActionConfirm;
      booted.engine.onActionConfirm = AssistantMount.review;
      AssistantMount.defaultConsent = booted.engine.onConsent;
      booted.engine.onConsent = AssistantMount.consent;
      // Without a key the chat cannot answer yet. This is the same test as the
      // runtime's "API key required" badge in runtime/ui.js.
      const needsKey = !booted.engine.mockLLM
        && (!booted.engine.byokKey || booted.engine.byokKey === "demo");
      AssistantMount.greet(needsKey ? AssistantMount.NO_KEY : AssistantMount.GREETING);
      if (status) {
        status.textContent = needsKey
          ? "Assistant needs your AI provider key. Add it in AI model settings."
          : "Assistant connected to this page.";
      }
      return booted.engine;
    } catch (error) {
      // The page must keep working without the assistant.
      if (status) status.textContent = "The assistant could not load. You can still use the page directly.";
      console.error("Assistant startup failed", error);
      return null;
    }
  }

  /**
   * Tell the page when a turn starts, so that it can limit the actions one message of the visitor may run
   * (decision 239). Every way to start a turn (the chat box, a form, a choice) goes through engine.runTurn.
   *
   * :param engine: The runtime engine.
   */
  static countTurns(engine) {
    const runTurn = engine.runTurn.bind(engine);
    engine.runTurn = (...args) => {
      window.fpgasimLab?.startTurn();
      return runTurn(...args);
    };
  }

  /**
   * Keep a visitor's own key away from this site's /v1/llm (decision 237). The route serves only the visitors the
   * page boots with a key and router; for everyone else the runtime still offers it: the Provider URL field shows
   * the manifest's base_url while there is no key, a key it does not recognise keeps that field, and saved or
   * selected setups, the model check and a later chat turn all send the key with the route they hold. So the page
   * refuses every request to the route before it leaves, whatever path in the runtime made it, and the key is
   * never sent.
   *
   * :param siteBase: The folder of this site's agent-manifest.json.
   */
  static async guardSiteRoute(siteBase) {
    if (AssistantMount.siteRoute) return;
    // Without the route the runtime must not start: it reads the manifest again on its own, and a second read that
    // succeeds would run it with no guard. The error stops this start; the next start tries again.
    const manifest = await (await fetch(new URL("agent-manifest.json", siteBase), { cache: "no-store" })).json();
    AssistantMount.siteRoute = new URL(manifest.llm_router.base_url, siteBase);
    const pageFetch = window.fetch.bind(window);
    window.fetch = (input, init) => {
      // A Request of another realm (a frame) fails instanceof but has the same url field.
      const url = input !== null && typeof input === "object" && "url" in input ? input.url : input;
      if (AssistantMount.isSiteRoute(String(url))) {
        return Promise.reject(
          new TypeError(
            "This site's AI route serves only signed-in visitors with access. Your key was not sent; use your provider's URL or leave Provider URL empty.",
          ),
        );
      }
      return pageFetch(input, init);
    };
  }

  /**
   * True when a request URL reaches this site's /v1/llm: the same origin (the URL parser lowers the host) and a
   * path under the route's, compared after decoding and merging repeated slashes, as the server's proxy does.
   */
  static isSiteRoute(url) {
    const route = AssistantMount.siteRoute;
    if (!route) return false;
    let target;
    try {
      target = new URL(url, document.baseURI);
    } catch {
      return false;
    }
    if (target.origin !== route.origin) return false;
    const path = (value) => {
      let text = value;
      try {
        text = decodeURIComponent(value);
      } catch {
        // A malformed escape is compared as it is.
      }
      return text.replace(/\/{2,}/g, "/").replace(/\/+$/, "");
    };
    const base = path(route.pathname);
    const asked = path(target.pathname);
    return asked === base || asked.startsWith(`${base}/`);
  }

  /**
   * Do not offer the site's route in the Provider URL field (decision 237): an empty field means the configured
   * default, which with a key is the manifest's byok_router. The request guard above is what keeps the key away;
   * this only keeps the visitor from saving a route that would be refused.
   */
  static keepFieldOffSite() {
    const field = document.querySelector("#ns-router");
    if (field && AssistantMount.isSiteRoute(field.value.trim())) field.value = "";
    if (AssistantMount.savingGuard) return;
    // Capture on the document runs before the button's own listener, which saves the field.
    AssistantMount.savingGuard = true;
    document.addEventListener(
      "click",
      (event) => {
        if (event.target instanceof Element && event.target.closest("#ns-apply")) {
          const current = document.querySelector("#ns-router");
          if (current && AssistantMount.isSiteRoute(current.value.trim())) current.value = "";
        }
      },
      true,
    );
  }

  /**
   * Replace the runtime's general first chat message. "New chat" keeps the first message,
   * so the greeting stays for the whole visit.
   *
   * :param text: GREETING, or NO_KEY while the visitor has no key.
   */
  static greet(text) {
    const first = document.querySelector("#ns-msgs .ns-msg.bot");
    if (first) {
      first.textContent = text;
    }
  }

  /**
   * Ask the visitor to confirm actions before they run. One of this page's actions listed
   * in DIALOGS gets this page's dialog. Anything else, such as a partner site's action,
   * gets the runtime's own dialog.
   *
   * :param items: The actions waiting for confirmation, each with action, origin, effect
   *   and arguments.
   * :return: True when the visitor confirms.
   * :raises Error: The site's reason, when its own check refuses the action, or when a
   *   chat form bundles one of this page's DIALOGS actions with other actions.
   */
  static async review(items) {
    let confirmed = false;
    const pageOrigin = new URL(document.URL).origin;
    // This page's dialog shows one action with its details and runs the site's own check.
    // A chat form that bundles such an action with others would skip both, so nothing
    // runs.
    if (items.length > 1) {
      for (const item of items) {
        if (item.origin === pageOrigin && Object.hasOwn(AssistantMount.DIALOGS, item.action)) {
          throw new Error(`Nothing ran. "${AssistantMount.DIALOGS[item.action].confirm}" needs its own confirmation, so ask the assistant to do that on its own.`);
        }
      }
    }
    // A partner's action can have the same name as one of this page's. It gets the
    // runtime's dialog, which names the partner's origin, and this page's check never runs.
    const own = items.length === 1 && items[0].origin === pageOrigin;
    if (own && Object.hasOwn(AssistantMount.DIALOGS, items[0].action)) {
      const content = AssistantMount.dialogContent(items[0]);
      if (content.refusal) {
        // A dialog would offer a button that cannot work. The runtime runs nothing
        // and gives the agent this reason as an "Error from tool" message.
        throw new Error(content.refusal);
      }
      confirmed = await new Promise(AssistantMount.openDialog.bind(null, content));
    } else {
      confirmed = await AssistantMount.defaultReview(items);
    }
    AssistantMount.keepFocusInChat();
    return confirmed;
  }

  /**
   * Ask the visitor, with the runtime's consent card, whether to contact a partner site.
   * Focus the card while it waits, then put focus back in the chat.
   *
   * :param info: What the card shows, such as the partner's label and host and the request.
   * :return: The card's answer, unchanged: "allow", "always" or "decline". The runtime
   *   allows the call when this returns nothing.
   */
  static async consent(info) {
    // defaultConsent() adds the card at once. The card has no role, and the stylesheet
    // hides the status line while it waits, so name the card and focus its title.
    const answer = AssistantMount.defaultConsent(info);
    AssistantMount.focusConsentCard();
    const decision = await answer;
    // Answering the card removes its buttons, so focus may fall to the page body.
    AssistantMount.keepFocusInChat();
    return decision;
  }

  /**
   * Name the newest consent card after its title, for screen readers. Move focus to that
   * title when focus is in the chat or on the page body, not from the page's own form.
   */
  static focusConsentCard() {
    const cards = document.querySelectorAll("#ns-msgs .ns-consent");
    const card = cards[cards.length - 1];
    const title = card ? card.querySelector(".ns-consent-title") : null;
    if (!title) {
      return;
    }
    card.setAttribute("role", "group");
    card.setAttribute("aria-label", title.textContent);
    // A visitor typing in the page's own form keeps focus, and their keystrokes.
    const active = document.activeElement;
    if (active && active !== document.body && !active.closest("#agent-app")) {
      return;
    }
    // tabIndex -1 lets the title take focus. Enter cannot activate a title, so a stray
    // Enter answers nothing.
    title.tabIndex = -1;
    title.focus();
  }

  /**
   * Work out what the dialog says for one action: its words from DIALOGS, the readable
   * details and the exact call. This is plain data, so tests can check it.
   *
   * :param item: An action waiting for confirmation, with action, origin, effect and
   *   arguments.
   * :return: The title, sentence, button labels, details, exact call text and the
   *   site's refusal, if any.
   */
  static dialogContent(item) {
    let details = {};
    try {
      details = AssistantMount.reviewDetails(item.action, item.arguments) || {};
    } catch (error) {
      // The dialog then opens the exact call, and the visitor decides.
      console.error("Could not add details to the confirmation dialog", error);
    }
    return {
      ...AssistantMount.DIALOGS[item.action],
      details: details,
      refusal: details.refusal,
      exact: `${item.action} on ${item.origin} (${item.effect})\n${JSON.stringify(item.arguments, null, 2)}`,
    };
  }

  /**
   * Give the readable details of one irreversible action, such as items, total, name,
   * email and what undoing it would cost, from the page's own read-only operations, so
   * no rule is copied here. When the operation's own check refuses the call, return
   * {refusal: reason}, and review() opens no dialog.
   *
   * :param action: The action name.
   * :param args: The action's arguments.
   * :return: Details by label, {refusal: reason}, or {} when the action has none.
   */
  static reviewDetails(action, args) {
    if (action === "apply_edit") {
      const check = SiteActions.checkEdit(args);
      if (!check.ok) {
        return { refusal: check.reason };
      }
      return {
        File: check.path,
        Replace: String(args.old_text),
        With: String(args.new_text) || "(nothing: the text is removed)",
      };
    }
    return {};
  }

  /**
   * Open the confirmation dialog: a question, a plain sentence, the readable details,
   * the exact call under "Technical details", and two buttons.
   *
   * :param content: What the dialog says, from dialogContent().
   * :param resolve: Receives true when the visitor confirms, and false otherwise.
   */
  static openDialog(content, resolve) {
    const dialog = document.createElement("dialog");
    dialog.className = "assistant-review";
    dialog.setAttribute("aria-labelledby", "assistant-review-title");
    const heading = document.createElement("h2");
    heading.id = "assistant-review-title";
    heading.textContent = content.title;
    // Start on the heading, which Enter cannot activate, so a stray Enter confirms nothing.
    heading.tabIndex = -1;
    heading.autofocus = true;
    const sentence = document.createElement("p");
    sentence.textContent = content.sentence;
    dialog.append(heading, sentence);
    const exact = document.createElement("details");
    const exactLabel = document.createElement("summary");
    exactLabel.textContent = "Technical details";
    const exactText = document.createElement("pre");
    exactText.textContent = content.exact;
    exact.append(exactLabel, exactText);
    const entries = Object.entries(content.details);
    if (entries.length) {
      const list = document.createElement("dl");
      for (const [label, value] of entries) {
        const term = document.createElement("dt");
        term.textContent = label;
        const description = document.createElement("dd");
        description.textContent = String(value);
        // A long text scrolls inside its field; the keyboard can reach it too.
        description.tabIndex = 0;
        list.append(term, description);
      }
      dialog.append(list);
    } else {
      // Without readable details, open the exact call, so the visitor still sees it.
      exact.open = true;
    }
    const confirmButton = document.createElement("button");
    confirmButton.textContent = content.confirm;
    confirmButton.addEventListener("click", dialog.close.bind(dialog, "confirm"));
    const declineButton = document.createElement("button");
    declineButton.className = "assistant-decline";
    declineButton.textContent = content.decline;
    declineButton.addEventListener("click", dialog.close.bind(dialog, "decline"));
    // Escape also closes the dialog, without "confirm".
    dialog.addEventListener("close", AssistantMount.finishDialog.bind(null, dialog, resolve));
    dialog.append(exact, confirmButton, declineButton);
    document.body.append(dialog);
    dialog.showModal();
    // Some systems hide scroll bars, and a cut text would look whole.
    for (const field of dialog.querySelectorAll("dd")) {
      if (field.scrollHeight <= field.clientHeight + 1) continue;
      const note = document.createElement("dd");
      note.className = "assistant-more";
      note.textContent = `The text goes on: scroll the field above to read all ${field.textContent.length} characters.`;
      field.after(note);
    }
  }

  /**
   * Remove the closed dialog and report the visitor's choice.
   *
   * :param dialog: The dialog that just closed.
   * :param resolve: Receives true when the visitor pressed the confirm button.
   */
  static finishDialog(dialog, resolve) {
    dialog.remove();
    resolve(dialog.returnValue === "confirm");
  }

  /**
   * Put focus back in the chat input when a dialog or the consent card left it on the
   * page body. A chat form disables its controls when it is sent, so focus can fall to
   * the body, and the next Tab would start at the top of the page.
   */
  static keepFocusInChat() {
    if (document.activeElement === document.body || document.activeElement === null) {
      document.querySelector("#ns-input")?.focus();
    }
  }
}
