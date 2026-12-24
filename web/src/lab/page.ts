// The lab's own page (decision 254): /lab opens an example with the "Agent lab" tab at once, without the sign-in
// form when the server takes guests. "/lab.html" is the same page: the organizers' check of the agentic web challenge
// reads an address with a file name as a page of the site root.
export const LAB_EXAMPLE = "blink3";

export const isLabPath = (path: string): boolean => /^\/lab(\/|\.html)?$/.test(path);

export const onLabPage = (): boolean => isLabPath(location.pathname);

// The address has done its work, or the visitor asked for the sign-in form: it would make them a guest again.
export function leaveLabPage(): void {
  if (onLabPage()) history.replaceState(null, "", `/${location.search}${location.hash}`);
}

// The project of the lab opened by its address in this browser tab: a reload shows the lab with it again. "Save and
// start" of the chat's AI model settings reloads the page. It says nothing about who is signed in. Storage may be
// unavailable: then the reload shows the "Messages" tab.
const VISIT = "fpgasim.labVisit";

export function rememberLabVisit(project: string | null): void {
  try {
    if (project !== null) sessionStorage.setItem(VISIT, project);
    else sessionStorage.removeItem(VISIT);
  } catch {
    // nothing to remember it in
  }
}

export function labVisit(): string | null {
  try {
    return sessionStorage.getItem(VISIT);
  } catch {
    return null;
  }
}

// "Connect with OpenRouter" and "Connect with Otari" of the same settings come back to the page's path with a code
// for the chat and without the project's "#p=".
export function providerReturn(search: string): boolean {
  const query = new URLSearchParams(search);
  return query.has("state") && (query.has("code") || query.has("error"));
}
