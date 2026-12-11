// Project files from outside (spec section 9.2): a .zip archive, single files and a folder on disk.
// Here are the rules for which files go into a project, and archive packing; storage and disk are in other modules.
import { Inflate, Unzip, UnzipPassThrough, zipSync } from "fflate";
import type { AsyncFlateStreamHandler, FlateError, UnzipDecoder } from "fflate";
import type { ProjectFile } from "../build/types";
import { filePathProblem } from "../app/speed";
import { CONFIG_FILE } from "./config";

// Limits of spec section 8.5: the server would not accept a larger project anyway.
export const MAX_FILES = 200;
export const MAX_FILE_BYTES = 512 * 1024;
export const MAX_PROJECT_BYTES = 2 * 1024 * 1024;
// What an archive may inflate to before the project limits choose among its files (decision 233): files that are
// not text or have a wrong name are inflated and then left out, so the room is wider than a project.
export const MAX_ARCHIVE_BYTES = 4 * MAX_PROJECT_BYTES;
export const MAX_ARCHIVE_FILES = 10 * MAX_FILES;
// An archive file over this size is not read at all.
export const MAX_ARCHIVE_FILE_BYTES = 4 * MAX_ARCHIVE_BYTES;
// The archive goes to the unpacker in pieces of this size: a piece of packed data inflates at most about a
// thousand times, so the work done past a limit is bounded by one piece.
const ARCHIVE_STEP = 4096;
// Rows of the import report an archive may add for entries it did not inflate.
const MAX_ARCHIVE_SKIPPED = 50;

// Files that a project in a folder takes from disk (decision 96): the design, the binding, memory data
// and fpgasim.json in the root. The rest in a lesson folder is build output for the board (top.json, top.fs,
// logs, VCD): not part of the project, and its change must not trigger a rebuild.
const FOLDER_TYPES = /\.(v|sv|vh|svh|cst|hex|mem)$/i;

export function folderFileWanted(path: string): boolean {
  return path === CONFIG_FILE || FOLDER_TYPES.test(path);
}

// Folders a project in a folder does not enter: hidden ones (.git, .vscode) and Gowin build output.
export function folderDirWanted(name: string): boolean {
  return !name.startsWith(".") && name !== "node_modules" && name !== "impl";
}

// A path a project in a folder takes from disk: the file kind, folders on the path and a non-hidden name.
export function folderPathWanted(path: string): boolean {
  const parts = path.split("/");
  const name = parts.pop() ?? path;
  return !name.startsWith(".") && parts.every(folderDirWanted) && folderFileWanted(path);
}

// The reason a file is not taken into the project. folder: a project in a folder does not store such files,
// read: the file cannot be read (for example, a dropped folder).
// archive: the archive holds more files or bytes than an archive may inflate to.
export type SkipReason = "name" | "binary" | "size" | "count" | "total" | "folder" | "read" | "archive";

export interface Skipped {
  path: string;
  reason: SkipReason;
}

export interface Imported {
  files: ProjectFile[];
  skipped: Skipped[];
}

const decoder = new TextDecoder("utf-8", { fatal: true, ignoreBOM: true });
const encoder = new TextEncoder();

// The file text in UTF-8 or null if it is not text. The byte order mark stays in the text:
// an export must return the file byte for byte the same.
export function decodeText(bytes: Uint8Array): string | null {
  if (bytes.includes(0)) return null;
  try {
    return decoder.decode(bytes);
  } catch {
    return null;
  }
}

export const encodeText = (text: string): Uint8Array => encoder.encode(text);

// Selecting files by project rules: the name by the rule of decision 61, UTF-8 text, server limits.
// Files go in path order, so that selection over the limits does not depend on the archive order.
export function importFiles(entries: readonly { path: string; bytes: Uint8Array }[]): Imported {
  const files: ProjectFile[] = [];
  const skipped: Skipped[] = [];
  let total = 0;
  const sorted = [...entries].sort((a, b) => a.path.localeCompare(b.path));
  for (const { path, bytes } of sorted) {
    if (filePathProblem(path, []) !== null) skipped.push({ path, reason: "name" });
    else if (bytes.length > MAX_FILE_BYTES) skipped.push({ path, reason: "size" });
    else if (files.some((f) => f.path === path)) skipped.push({ path, reason: "name" });
    else if (files.length >= MAX_FILES) skipped.push({ path, reason: "count" });
    else if (total + bytes.length > MAX_PROJECT_BYTES) skipped.push({ path, reason: "total" });
    else {
      const content = decodeText(bytes);
      if (content === null) skipped.push({ path, reason: "binary" });
      else {
        files.push({ path, content });
        total += bytes.length;
      }
    }
  }
  return { files, skipped };
}

// Service content of macOS archives: the __MACOSX folder, .DS_Store and ._* files.
const archiveNoise = (path: string): boolean =>
  path.split("/").some((part) => part === "__MACOSX" || part === ".DS_Store" || part.startsWith("._"));

// Parsing a .zip archive. If all files lie in one top-level folder named like the archive itself
// (this is how macOS and Windows pack a folder: lesson.zip with a lesson folder), that folder is stripped from the paths.
// A project archive where all files are in one subfolder thus comes back with the same paths.
// An invalid archive is an exception.
//
// The archive is unpacked as a stream and the limits count the bytes that really come out, not the sizes the
// archive declares: a small archive can hold gigabytes, and its headers can lie (decision 233). An entry stops
// inflating once it passes the file limit; after MAX_ARCHIVE_FILES entries or MAX_ARCHIVE_BYTES the rest is not
// inflated at all. What was left out is reported like the files importFiles leaves out.
export function readArchive(data: Uint8Array, name = ""): Imported {
  const entries: { path: string; bytes: Uint8Array }[] = [];
  const left: Skipped[] = [];
  const names: string[] = []; // every file of the archive, also those left out: the top folder is judged by all
  let inflated = 0;
  // In an object: the callbacks set it, and a plain variable would look never assigned to the type checker.
  const state: { failure: FlateError | null } = { failure: null };
  const leave = (path: string, reason: SkipReason): void => {
    if (left.length < MAX_ARCHIVE_SKIPPED) left.push({ path, reason });
  };

  // Deflate that stops working once its entry is over the file limit: the packed bytes still arrive and are dropped.
  class BoundedInflate implements UnzipDecoder {
    static compression = 8;
    ondata: AsyncFlateStreamHandler = () => undefined;
    private out = 0;
    private readonly inner = new Inflate((chunk, final) => {
      this.out += chunk.length;
      this.ondata(null, chunk, final);
    });
    push(chunk: Uint8Array, final: boolean): void {
      if (this.out > MAX_FILE_BYTES) {
        if (final) this.ondata(null, new Uint8Array(0), true);
        return;
      }
      try {
        this.inner.push(chunk, final);
      } catch (e) {
        state.failure ??= e as FlateError;
      }
    }
  }

  const unzip = new Unzip((file) => {
    if (file.name.endsWith("/") || archiveNoise(file.name)) return;
    const path = file.name.replace(/^\/+/, "");
    names.push(path);
    if (names.length > MAX_ARCHIVE_FILES || inflated >= MAX_ARCHIVE_BYTES) {
      leave(path, "archive");
      return; // not started: its bytes are passed over
    }
    const chunks: Uint8Array[] = [];
    let size = 0;
    file.ondata = (error, chunk, final) => {
      if (error) state.failure ??= error;
      else if (size <= MAX_FILE_BYTES) {
        size += chunk.length;
        if (size <= MAX_FILE_BYTES) chunks.push(chunk);
      }
      if (!final || state.failure) return;
      inflated += Math.min(size, MAX_FILE_BYTES);
      if (size > MAX_FILE_BYTES) {
        leave(path, "size");
        return;
      }
      const bytes = new Uint8Array(size);
      let at = 0;
      for (const part of chunks) {
        bytes.set(part, at);
        at += part.length;
      }
      entries.push({ path, bytes });
    };
    file.start();
  });
  unzip.register(BoundedInflate);
  unzip.register(UnzipPassThrough);
  for (let at = 0; at < data.length && state.failure === null; at += ARCHIVE_STEP) {
    unzip.push(data.subarray(at, at + ARCHIVE_STEP), at + ARCHIVE_STEP >= data.length);
  }
  if (state.failure !== null) throw new Error(`invalid archive: ${String(state.failure)}`);
  // A file that is not an archive has no entries and no end record ("PK\x05\x06" in its last bytes).
  if (names.length === 0 && !hasEndRecord(data)) throw new Error("not a zip archive");

  const first = names[0]?.split("/")[0];
  const nested =
    first !== undefined && first === name.replace(/\.zip$/i, "") && names.every((n) => n.startsWith(`${first}/`));
  const strip = (path: string): string => (nested ? path.slice(first.length + 1) : path);
  const imported = importFiles(entries.map((e) => ({ ...e, path: strip(e.path) })));
  return { files: imported.files, skipped: [...imported.skipped, ...left.map((s) => ({ ...s, path: strip(s.path) }))] };
}

// The end-of-central-directory record lies in the last 64 KB of a .zip file.
function hasEndRecord(data: Uint8Array): boolean {
  for (let at = data.length - 22; at >= Math.max(0, data.length - 65_557); at--) {
    if (data[at] === 0x50 && data[at + 1] === 0x4b && data[at + 2] === 0x05 && data[at + 3] === 0x06) return true;
  }
  return false;
}

// A project archive: files as is, in UTF-8, project paths.
export function writeArchive(files: readonly ProjectFile[]): Uint8Array {
  const entries: Record<string, Uint8Array> = {};
  for (const file of files) entries[file.path] = encodeText(file.content);
  return zipSync(entries, { level: 6 });
}

// An export file name from the project name: without characters that file systems dislike.
export function downloadName(name: string, suffix: string): string {
  const base = name.trim().replace(/[\\/:*?"<>|\p{Cc}]+/gu, "_") || "project";
  return `${base}${suffix}`;
}
