// The mask of keys in the output and the reports of make e2e-prod (decision 256). Playwright writes the whole failed
// request into the error, with the header "Authorization: Bearer <key>", and an agent session keeps what it prints.
// The mask works at the moment of writing: a run that is killed leaves no file with a key.
import fs from "node:fs";
import { syncBuiltinESMExports } from "node:module";

const MASK = "***";
// Playwright's compiled tests: one folder for all runs on the machine. A changed file there breaks the next run.
const CACHE = "playwright-transform-cache";
let installed = false;

export function maskSecrets(values: (string | undefined)[]): void {
  // A second call would wrap the functions again.
  if (installed) return;
  installed = true;
  const known = values
    .filter((v): v is string => v !== undefined && v !== "")
    .flatMap((v) => [v, encodeURIComponent(v), JSON.stringify(v).slice(1, -1)])
    // A longer form first: a shorter one inside it would leave its tail.
    .sort((a, b) => b.length - a.length);

  const mask = (text: string): string => {
    let out = text;
    for (const value of known) out = out.replaceAll(value, MASK);
    // The session token of the account is not known in advance.
    return out
      .replace(/(Bearer\s+)[\w.~+/=-]+/g, `$1${MASK}`)
      .replace(/(\\*"token\\*"\s*:\s*\\*")[^"\\]+/g, `$1${MASK}`);
  };
  // Pictures and archives stay as they are: only bytes that are valid UTF-8 text are looked through.
  const masked = <T>(data: T): T | string => {
    if (typeof data === "string") return mask(data);
    if (!(data instanceof Uint8Array)) return data;
    const bytes = Buffer.from(data.buffer, data.byteOffset, data.byteLength);
    const text = bytes.toString("utf8");
    return Buffer.from(text, "utf8").equals(bytes) ? mask(text) : data;
  };

  // The first argument of a stream's write is the data; for a file it is the second one, after the path.
  const wrap = (owner: object, name: string, index: number): void => {
    const target = owner as Record<string, (...args: unknown[]) => unknown>;
    const original = target[name];
    if (original === undefined) throw new Error(`нет функции ${name}: маска ключей не поставлена`);
    target[name] = function (this: unknown, ...args: unknown[]) {
      if (index === 0 || !String(args[0]).includes(CACHE)) args[index] = masked(args[index]);
      return original.apply(this, args);
    };
  };
  wrap(process.stdout, "write", 0);
  wrap(process.stderr, "write", 0);
  for (const name of ["writeFile", "appendFile"]) {
    wrap(fs, name, 1);
    wrap(fs, `${name}Sync`, 1);
    wrap(fs.promises, name, 1);
  }
  // The named imports of node:fs get the wrapped functions too.
  syncBuiltinESMExports();
}
