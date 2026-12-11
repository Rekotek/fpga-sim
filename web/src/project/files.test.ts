// Rules for moving files into a project and a .zip archive (spec section 9.2, decision 96).
import { unzipSync, zipSync } from "fflate";
import { expect, test } from "vitest";
import {
  MAX_FILE_BYTES,
  decodeText,
  downloadName,
  encodeText,
  folderDirWanted,
  folderFileWanted,
  folderPathWanted,
  importFiles,
  readArchive,
  writeArchive,
} from "./files";

const bytes = (text: string): Uint8Array => encodeText(text);

test("архив, выгруженный и прочитанный обратно, даёт те же файлы побайтно", () => {
  const files = [
    { path: "fpgasim.json", content: '{\n  "format": 1\n}\n' },
    { path: "rtl/top.v", content: "﻿module top;\r\n// Привет\r\nendmodule\r\n" },
    { path: "top.cst", content: "" },
    { path: "README.md", content: "без перевода строки в конце" },
  ];
  const back = readArchive(writeArchive(files));
  expect(back.skipped).toEqual([]);
  expect(back.files).toEqual([...files].sort((a, b) => a.path.localeCompare(b.path)));
  for (const file of back.files) {
    const original = files.find((f) => f.path === file.path);
    expect(encodeText(file.content)).toEqual(encodeText(original?.content ?? "?"));
  }
});

test("папка верхнего уровня с именем архива и служебные файлы macOS снимаются", () => {
  const data = zipSync({
    "lesson/top.v": bytes("module top; endmodule\n"),
    "lesson/sub/a.vh": bytes("`define A 1\n"),
    "lesson/.gitignore": bytes("*.fs\n"),
    "lesson/.DS_Store": bytes("x"),
    "lesson/._top.v": bytes("x"),
    "__MACOSX/lesson/._top.v": bytes("x"),
    "lesson/": new Uint8Array(),
  });
  expect(readArchive(data, "lesson.zip").files.map((f) => f.path)).toEqual([".gitignore", "sub/a.vh", "top.v"]);
});

test("проект, где все файлы в одной подпапке, возвращается из архива с теми же путями", () => {
  const files = [
    { path: "rtl/a.v", content: "1" },
    { path: "rtl/top.v", content: "2" },
  ];
  expect(readArchive(writeArchive(files), "project-changed.zip").files).toEqual(files);
});

test("два файла в разных папках верхнего уровня оставляют пути как есть", () => {
  const result = readArchive(zipSync({ "a/top.v": bytes("1"), "b/top.v": bytes("2") }), "a.zip");
  expect(result.files.map((f) => f.path)).toEqual(["a/top.v", "b/top.v"]);
});

test("не текст, неверное имя и слишком большой файл не берутся, с причиной", () => {
  const result = importFiles([
    { path: "top.v", bytes: bytes("module top; endmodule\n") },
    { path: "top.fs", bytes: new Uint8Array([0x30, 0x00, 0x31]) },
    { path: "bad.bin", bytes: new Uint8Array([0xff, 0xfe, 0xfd]) },
    { path: "имя.v", bytes: bytes("") },
    { path: "big.v", bytes: new Uint8Array(MAX_FILE_BYTES + 1).fill(0x41) },
  ]);
  expect(result.files.map((f) => f.path)).toEqual(["top.v"]);
  expect(result.skipped).toEqual([
    { path: "bad.bin", reason: "binary" },
    { path: "big.v", reason: "size" },
    { path: "top.fs", reason: "binary" },
    { path: "имя.v", reason: "name" },
  ]);
});

test("больше 200 файлов: лишние не берутся", () => {
  const entries = Array.from({ length: 205 }, (_, i) => ({
    path: `f${String(i).padStart(3, "0")}.v`,
    bytes: bytes(""),
  }));
  const result = importFiles(entries);
  expect(result.files).toHaveLength(200);
  expect(result.skipped.map((s) => s.reason)).toEqual(Array(5).fill("count"));
});

test("проект больше 2 МБ: файлы сверх предела не берутся", () => {
  const big = new Uint8Array(500 * 1024).fill(0x41);
  const result = importFiles(Array.from({ length: 5 }, (_, i) => ({ path: `m${String(i)}.hex`, bytes: big })));
  expect(result.files).toHaveLength(4);
  expect(result.skipped).toEqual([{ path: "m4.hex", reason: "total" }]);
});

test("неверный архив — исключение", () => {
  expect(() => readArchive(bytes("это не архив"))).toThrow();
});

test("текст UTF-8 с меткой порядка байтов сохраняет метку", () => {
  expect(decodeText(new Uint8Array([0xef, 0xbb, 0xbf, 0x41]))).toBe("﻿A");
  expect(decodeText(new Uint8Array([0xc3]))).toBeNull();
});

test("проект в папке берёт схему, привязку, данные памяти и fpgasim.json в корне", () => {
  for (const path of ["top.v", "rtl/a.sv", "inc.vh", "x.svh", "top.cst", "rom.hex", "ram.mem", "fpgasim.json"]) {
    expect(folderFileWanted(path)).toBe(true);
  }
  for (const path of ["top.json", "top_pnr.json", "top.fs", "tb_top.vcd", "pnr.log", "Makefile", "sub/fpgasim.json"]) {
    expect(folderFileWanted(path)).toBe(false);
  }
  expect([".git", ".vscode", "impl", "node_modules", "rtl"].map(folderDirWanted)).toEqual([
    false,
    false,
    false,
    false,
    true,
  ]);
});

test("путь файла проекта в папке: вид, папки по пути, скрытое имя", () => {
  expect(["top.v", "rtl/a.sv", "fpgasim.json"].map(folderPathWanted)).toEqual([true, true, true]);
  expect(["notes.txt", "impl/x.v", ".git/a.v", "rtl/.x.v", "top.v.bak"].map(folderPathWanted)).toEqual([
    false,
    false,
    false,
    false,
    false,
  ]);
});

test("имя файла выгрузки без запретных знаков", () => {
  expect(downloadName("blink3", ".zip")).toBe("blink3.zip");
  expect(downloadName('a/b:c*"d', "-changed.zip")).toBe("a_b_c_d-changed.zip");
  expect(downloadName("  ", ".zip")).toBe("project.zip");
});

// The uncompressed size a local header declares: the unpacker must not trust it (decision 233).
function declareSize(archive: Uint8Array, entry: string, size: number): Uint8Array {
  const copy = archive.slice();
  const view = new DataView(copy.buffer);
  for (let at = 0; at + 30 < copy.length; at++) {
    if (view.getUint32(at, true) !== 0x04034b50) continue;
    const nameLength = view.getUint16(at + 26, true);
    if (new TextDecoder().decode(copy.subarray(at + 30, at + 30 + nameLength)) === entry) {
      view.setUint32(at + 22, size, true);
      return copy;
    }
  }
  throw new Error(`no entry ${entry}`);
}

test("архив: записи сверх пределов не распаковываются целиком и названы среди не взятых (решение 233)", () => {
  // 64 MB of zeros pack into about 60 KB: the entry stops inflating when it passes the file limit.
  const bomb = zipSync({ "top.v": bytes("module top; endmodule\n"), "big.v": new Uint8Array(64 * 1024 * 1024) });
  expect(bomb.length).toBeLessThan(200 * 1024);
  const whole = performance.now();
  const sizes = Object.values(unzipSync(bomb)).map((b) => b.length);
  const wholeMs = performance.now() - whole;
  expect(Math.max(...sizes)).toBe(64 * 1024 * 1024);
  for (const archive of [bomb, declareSize(bomb, "big.v", 10)]) {
    const started = performance.now();
    const result = readArchive(archive, "lesson.zip");
    // Far less work than inflating everything: the bound is the file limit plus one piece of the archive.
    expect(performance.now() - started).toBeLessThan(wholeMs / 2);
    expect(result.files.map((f) => f.path)).toEqual(["top.v"]);
    expect(result.skipped).toEqual([{ path: "big.v", reason: "size" }]);
  }

  // The archive's own bound: 30 files of 500 KB that are not text. 8 MB is 17 of them; the rest is not inflated.
  const many: Record<string, Uint8Array> = {};
  for (let i = 0; i < 30; i++) many[`lesson/f${String(i).padStart(2, "0")}.bin`] = new Uint8Array(500 * 1024).fill(255);
  many["lesson/top.v"] = bytes("module top; endmodule\n"); // the last entry of the archive, after the bound
  const wide = readArchive(zipSync(many), "lesson.zip");
  const by = (reason: string): string[] => wide.skipped.filter((s) => s.reason === reason).map((s) => s.path);
  expect(by("binary").length).toBe(17);
  expect(by("archive").length).toBe(14); // 13 of the 30 and top.v
  // The top folder is judged by every file of the archive, also those left out, and is stripped from all paths.
  expect(wide.skipped.every((s) => !s.path.startsWith("lesson/"))).toBe(true);
  // top.v comes after the bound: it is left out, and named.
  expect(wide.files).toEqual([]);
  expect(by("archive")).toContain("top.v");

  // A file left out does not change the paths of the others (decision 96): no top folder is stripped here.
  const mixed = zipSync({
    "lesson/top.v": bytes("module top; endmodule\n"),
    "assets/big.txt": new Uint8Array(600 * 1024),
  });
  const kept = readArchive(mixed, "lesson.zip");
  expect(kept.files.map((f) => f.path)).toEqual(["lesson/top.v"]);
  expect(kept.skipped).toEqual([{ path: "assets/big.txt", reason: "size" }]);

  // More entries than an archive may hold: the report has a bounded number of rows.
  const tiny: Record<string, Uint8Array> = {};
  for (let i = 0; i < 2500; i++) tiny[`f${String(i).padStart(4, "0")}.v`] = bytes("x");
  const crowd = readArchive(zipSync(tiny), "crowd.zip");
  expect(crowd.files.length).toBe(200);
  expect(crowd.skipped.filter((s) => s.reason === "archive").length).toBe(50);

  // Not an archive, and an archive without entries.
  expect(() => readArchive(bytes("just text, not an archive"), "a.zip")).toThrow();
  expect(readArchive(zipSync({}), "empty.zip")).toEqual({ files: [], skipped: [] });
});
