// The lab's own page (decision 254): /lab opens an example with the "Agent lab" tab at once, without the sign-in
// form when the server takes guests. "/lab.html" is the same page: the organizers' check of the agentic web challenge
// reads an address with a file name as a page of the site root.
export const LAB_EXAMPLE = "blink3";

export const isLabPath = (path: string): boolean => /^\/lab(\/|\.html)?$/.test(path);

export const onLabPage = (): boolean => isLabPath(location.pathname);

// The visitor asked for the sign-in form: the address of the lab would make them a guest again.
export function leaveLabPage(): void {
  if (onLabPage()) history.replaceState(null, "", `/${location.search}`);
}
