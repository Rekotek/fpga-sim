// The visitor's own provider key leaves the browser with a sign-out (decision 247). The second part reads the
// copied runtime: a record it starts to write must be named here, as erased or as kept.
import { readFileSync, readdirSync } from "node:fs";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import { beforeEach, describe, expect, test } from "vitest";
import {
  ERASED_MARK,
  followErasedProviderKey,
  PROVIDER_COOKIE,
  PROVIDER_LOCAL_ITEMS,
  PROVIDER_TAB_ITEMS,
  forgetProviderKey,
  providerRecords,
} from "./providerKey";

function storage(): Storage {
  const items = new Map<string, string>();
  return {
    getItem: (k: string) => items.get(k) ?? null,
    setItem: (k: string, v: string) => {
      items.set(k, v);
    },
    removeItem: (k: string) => {
      items.delete(k);
    },
    clear: () => {
      items.clear();
    },
    key: () => null,
    get length() {
      return items.size;
    },
  };
}

// A document whose cookie property works as in a browser: an assignment sets or (Max-Age=0) removes one cookie.
function cookieDocument(): { cookie: string } {
  const cookies = new Map<string, string>();
  return {
    get cookie() {
      return [...cookies].map(([k, v]) => `${k}=${v}`).join("; ");
    },
    set cookie(text: string) {
      const [pair = "", ...attrs] = text.split(";").map((p) => p.trim());
      const eq = pair.indexOf("=");
      const name = pair.slice(0, eq);
      if (attrs.some((a) => /^max-age=0$/i.test(a))) cookies.delete(name);
      else cookies.set(name, pair.slice(eq + 1));
    },
  };
}

describe("свой ключ провайдера в браузере", () => {
  beforeEach(() => {
    globalThis.localStorage = storage();
    globalThis.sessionStorage = storage();
    (globalThis as { document?: unknown }).document = cookieDocument();
  });

  test("стирается всё, что записала среда чата; чужие записи остаются", () => {
    for (const name of PROVIDER_LOCAL_ITEMS) localStorage.setItem(name, "x");
    for (const name of PROVIDER_TAB_ITEMS) sessionStorage.setItem(name, "x");
    document.cookie = `${PROVIDER_COOKIE}=x; Path=/; Max-Age=100`;
    document.cookie = "other=1; Path=/";
    localStorage.setItem("fpgasim.key", "k");
    localStorage.setItem("nsweb-dev", "1");
    expect(providerRecords()).toEqual([...PROVIDER_LOCAL_ITEMS, ...PROVIDER_TAB_ITEMS, PROVIDER_COOKIE].sort());
    forgetProviderKey();
    expect(providerRecords()).toEqual([]);
    for (const name of PROVIDER_LOCAL_ITEMS) expect(localStorage.getItem(name)).toBeNull();
    for (const name of PROVIDER_TAB_ITEMS) expect(sessionStorage.getItem(name)).toBeNull();
    expect(document.cookie).toBe("other=1");
    expect(localStorage.getItem("fpgasim.key")).toBe("k");
    expect(localStorage.getItem("nsweb-dev")).toBe("1");
  });

  test("отказ одного хранилища не мешает стереть остальные", () => {
    const [saved] = PROVIDER_LOCAL_ITEMS;
    localStorage.setItem(saved, "x");
    const blocked = storage();
    blocked.removeItem = () => {
      throw new Error("blocked");
    };
    globalThis.sessionStorage = blocked;
    forgetProviderKey();
    expect(localStorage.getItem(saved)).toBeNull();
  });

  test("стирание оставляет метку: другая вкладка по ней стирает свои записи, сохранённые настройки не трогает", () => {
    forgetProviderKey();
    const first = localStorage.getItem(ERASED_MARK);
    expect(first).not.toBeNull();
    expect(sessionStorage.getItem(ERASED_MARK)).toBe(first);
    expect(followErasedProviderKey()).toBe(false); // the tab that erased has seen its own mark
    forgetProviderKey();
    expect(localStorage.getItem(ERASED_MARK)).not.toBe(first); // a new value each time, or no event is raised
    // Another tab: its own sessionStorage with an applied setup and the old copy of the mark.
    const tab = storage();
    tab.setItem(ERASED_MARK, first ?? "");
    for (const name of PROVIDER_TAB_ITEMS) tab.setItem(name, "x");
    globalThis.sessionStorage = tab;
    const [saved] = PROVIDER_LOCAL_ITEMS;
    localStorage.setItem(saved, "the next visitor's setup");
    expect(followErasedProviderKey()).toBe(true);
    expect(providerRecords()).toEqual([saved]);
    expect(followErasedProviderKey()).toBe(false);
  });

  test("вкладка без метки при стёртом ключе стирает свои записи; тихое стирание другим вкладкам не сообщает", () => {
    forgetProviderKey(true);
    expect(localStorage.getItem(ERASED_MARK)).toBeNull();
    expect(followErasedProviderKey()).toBe(false);
    localStorage.setItem(ERASED_MARK, "m");
    sessionStorage.setItem(PROVIDER_TAB_ITEMS[0], "x");
    expect(followErasedProviderKey()).toBe(true);
    expect(providerRecords()).toEqual([]);
    forgetProviderKey(true);
    expect(localStorage.getItem(ERASED_MARK)).toBe("m");
  });
});

describe("скопированная среда чата (third_party/agentic-web/runtime)", () => {
  const root = fileURLToPath(new URL("../../../", import.meta.url));
  const files = (dir: string): string[] =>
    readdirSync(join(root, dir), { withFileTypes: true }).flatMap((entry) => {
      const path = `${dir}/${entry.name}`;
      if (entry.isDirectory()) return files(path);
      return /\.(js|mjs)$/.test(entry.name) ? [path] : [];
    });
  const sources = [...files("third_party/agentic-web/runtime"), ...files("agentic/site")].map((path) => ({
    path,
    text: readFileSync(join(root, path), "utf8"),
  }));

  // Names with the runtime's prefixes that hold no key: an interface choice, the address of a linked network,
  // and names that are not browser records at all (a message type, a form attribute).
  const KEPT = [
    "nsweb-dev",
    "nsweb-railw",
    "nsdeploy-link-v1",
    "nsdeploy-actions-v1",
    "nsdeploy-effect",
    "nsdeploy-ignore",
    "nsdeploy-ui",
  ];

  test("каждое имя записи среды названо: стирается при выходе или оставлено намеренно", () => {
    const erased = [...PROVIDER_LOCAL_ITEMS, ...PROVIDER_TAB_ITEMS, PROVIDER_COOKIE];
    const found = new Set<string>();
    for (const { text } of sources) {
      for (const match of text.matchAll(/\b(?:nsweb|nsdeploy)[-_][A-Za-z0-9_-]+/g)) found.add(match[0]);
    }
    expect(found.size).toBeGreaterThan(0);
    expect([...found].filter((name) => !erased.includes(name) && !KEPT.includes(name))).toEqual([]);
    // And the other way: a name the runtime dropped does not stay in our list unnoticed.
    expect(erased.filter((name) => !found.has(name))).toEqual([]);
  });

  test("в хранилища браузера пишут только известные файлы", () => {
    const writers = sources
      .filter(({ text }) => /localStorage|sessionStorage|document\.cookie|indexedDB|\bcaches\b|cookieStore/.test(text))
      .map(({ path }) => path)
      .sort();
    expect(writers).toEqual([
      "third_party/agentic-web/runtime/byok.js",
      "third_party/agentic-web/runtime/engine.js",
      "third_party/agentic-web/runtime/openrouter-connect.js",
      "third_party/agentic-web/runtime/otari-connect.js",
      "third_party/agentic-web/runtime/ui.js",
    ]);
  });

  test("ключи storage в этих файлах — только названные имена, а не собранные на ходу", () => {
    // engine.js builds the one composed name (a linked network's address, kept); every other access takes a constant.
    const calls: string[] = [];
    for (const { path, text } of sources) {
      for (const match of text.matchAll(/(?:Storage|store\??)\.(?:setItem|getItem|removeItem)\(([^,)]+)/g)) {
        calls.push(`${path.split("/").at(-1) ?? ""}: ${(match[1] ?? "").trim()}`);
      }
    }
    expect([...new Set(calls)].sort()).toEqual([
      "byok.js: LOOSE_KEY_ITEM",
      "byok.js: STORE_KEY",
      "byok.js: TAB_KEY_ITEM",
      "byok.js: TAB_MODEL_ITEM",
      "byok.js: TAB_ROUTER_ITEM",
      "byok.js: name",
      "engine.js: this._linkKey(base",
      "openrouter-connect.js: OpenRouterConnect.PENDING_ITEM",
      "otari-connect.js: OtariConnect.PENDING_ITEM",
      'ui.js: "nsweb-dev"',
      "ui.js: RAIL_KEY",
    ]);
  });
});
