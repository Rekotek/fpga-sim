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

// The lab was opened by its address in this browser tab: a reload shows its tab again. "Save and start" of the chat's
// AI model settings reloads the page. It says nothing about who is signed in. Storage may be unavailable: then the
// reload shows the "Messages" tab.
const VISIT = "fpgasim.labVisit";

export function rememberLabVisit(on: boolean): void {
  try {
    if (on) sessionStorage.setItem(VISIT, "1");
    else sessionStorage.removeItem(VISIT);
  } catch {
    // nothing to remember it in
  }
}

export function labVisited(): boolean {
  try {
    return sessionStorage.getItem(VISIT) === "1";
  } catch {
    return false;
  }
}
