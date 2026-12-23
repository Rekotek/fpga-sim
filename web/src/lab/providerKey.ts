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

function cookiePresent(): boolean {
  if (typeof document === "undefined") return false;
  return document.cookie.split("; ").some((c) => c.startsWith(`${PROVIDER_COOKIE}=`));
}

// Erases every record of the visitor's provider setup. Each record separately: a storage the browser blocks does
// not keep the others. A runtime that is already loaded still holds the key in memory until the page reloads.
export function forgetProviderKey(): void {
  for (const name of PROVIDER_LOCAL_ITEMS) {
    try {
      localStorage.removeItem(name);
    } catch {
      // the storage is blocked: nothing was saved there either
    }
  }
  for (const name of PROVIDER_TAB_ITEMS) {
    try {
      sessionStorage.removeItem(name);
    } catch {
      // as above
    }
  }
  try {
    // The attributes the runtime itself removes the cookie with (writeCookieStore of byok.js).
    if (cookiePresent()) document.cookie = `${PROVIDER_COOKIE}=; Path=/; Max-Age=0; SameSite=Lax`;
  } catch {
    // as above
  }
}

// The names of the records that are present, never their values: for the debug object and the tests.
export function providerRecords(): string[] {
  const found: string[] = [];
  const has = (storage: () => Storage, name: string): boolean => {
    try {
      return storage().getItem(name) !== null;
    } catch {
      return false;
    }
  };
  for (const name of PROVIDER_LOCAL_ITEMS) if (has(() => localStorage, name)) found.push(name);
  for (const name of PROVIDER_TAB_ITEMS) if (has(() => sessionStorage, name)) found.push(name);
  try {
    if (cookiePresent()) found.push(PROVIDER_COOKIE);
  } catch {
    // a blocked cookie store holds nothing
  }
  return found.sort();
}
