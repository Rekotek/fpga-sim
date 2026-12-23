// The visitor's own AI provider key (decision 247). The lab chat's runtime keeps the provider setups, with their
// keys, in this browser (third_party/agentic-web/runtime/byok.js). A sign-out erases them: the next person in the
// same browser, a guest too, would spend the key. The runtime is a copy that is not changed (decision 219) and is
// not loaded before the lab tab opens, so the records are removed here by name; providerKey.test.ts reads the
// runtime and fails when it uses a name that is in neither list.

// localStorage: the saved setups (STORE_KEY of byok.js). A key from the OpenRouter or Otari sign-in is saved as a
// setup too (saveKey of openrouter-connect.js and otari-connect.js); the runtime stores no other token.
export const PROVIDER_LOCAL_ITEMS = ["nsweb-byok-profiles-v1"] as const;

// sessionStorage: the setup applied in this tab (byok.js) and the unfinished sign-in at a provider (PENDING_ITEM of
// openrouter-connect.js and otari-connect.js: a PKCE verifier that a reply still in the address bar could redeem).
export const PROVIDER_TAB_ITEMS = [
  "nsweb-byok-tab-key",
  "nsweb-byok-key",
  "nsweb-byok-router",
  "nsweb-byok-model",
  "nsweb-openrouter-pending",
  "nsweb-otari-pending",
] as const;

// The copy of the setups in a cookie, which the runtime writes on localhost only (COOKIE_NAME of byok.js).
export const PROVIDER_COOKIE = "nsweb_byok_profiles_v1";

// The mark of the last erasing, in localStorage and, as this tab's copy, in sessionStorage. Another tab cannot be
// reached otherwise: it hears the change of the mark (the "storage" event) and erases its own tab records; a tab
// that did not hear it (it was closed and restored, or asleep) sees at its start that its copy differs.
export const ERASED_MARK = "fpgasim.lab.erased";

function cookiePresent(): boolean {
  if (typeof document === "undefined") return false;
  return document.cookie.split("; ").some((c) => c.startsWith(`${PROVIDER_COOKIE}=`));
}

function read(storage: () => Storage, name: string): string | null {
  try {
    return storage().getItem(name);
  } catch {
    return null; // the storage is blocked: nothing is saved there
  }
}

function write(storage: () => Storage, name: string, value: string): void {
  try {
    storage().setItem(name, value);
  } catch {
    // as above
  }
}

function remove(storage: () => Storage, names: readonly string[]): void {
  // Each record separately: one failure does not keep the others.
  for (const name of names) {
    try {
      storage().removeItem(name);
    } catch {
      // as above
    }
  }
}

const local = (): Storage => localStorage;
const tab = (): Storage => sessionStorage;

// Erases this tab's records only (the setup someone applied in it), and notes that the tab has seen the current mark.
export function forgetProviderTab(): void {
  remove(tab, PROVIDER_TAB_ITEMS);
  const mark = read(local, ERASED_MARK);
  if (mark === null) remove(tab, [ERASED_MARK]);
  else write(tab, ERASED_MARK, mark);
}

// Erases every record of the visitor's provider setup in this browser and tells the other tabs. A runtime that is
// already loaded still holds the key in memory until the page reloads. quiet: the other tabs are not told (a page
// that starts with no sign-in data: whatever ended the sign-in has told them).
export function forgetProviderKey(quiet = false): void {
  remove(local, PROVIDER_LOCAL_ITEMS);
  try {
    // The attributes the runtime itself removes the cookie with (writeCookieStore of byok.js).
    if (cookiePresent()) document.cookie = `${PROVIDER_COOKIE}=; Path=/; Max-Age=0; SameSite=Lax`;
  } catch {
    // a blocked cookie store holds nothing
  }
  if (quiet) {
    forgetProviderTab();
    return;
  }
  // A new value each time: an equal value raises no event in the other tabs.
  write(local, ERASED_MARK, `${String(Date.now())}-${String(Math.random()).slice(2)}`);
  forgetProviderTab();
}

// Erases what an erasing in another tab, or while this tab was away, left in this tab. True when there was such
// an erasing since the tab last looked: a chat that runs here then holds an erased key.
export function followErasedProviderKey(): boolean {
  if (read(local, ERASED_MARK) === read(tab, ERASED_MARK)) return false;
  forgetProviderTab();
  return true;
}

// Calls back when another tab erased the key; this tab's records are gone by then.
export function watchErasedProviderKey(onErased: () => void): void {
  window.addEventListener("storage", (event) => {
    if (event.storageArea !== localStorage || (event.key !== ERASED_MARK && event.key !== null)) return;
    if (followErasedProviderKey()) onErased();
  });
}

// The names of the records that are present, never their values: for the debug object and the tests.
export function providerRecords(): string[] {
  const found: string[] = [];
  for (const name of PROVIDER_LOCAL_ITEMS) if (read(local, name) !== null) found.push(name);
  for (const name of PROVIDER_TAB_ITEMS) if (read(tab, name) !== null) found.push(name);
  try {
    if (cookiePresent()) found.push(PROVIDER_COOKIE);
  } catch {
    // a blocked cookie store holds nothing
  }
  return found.sort();
}
