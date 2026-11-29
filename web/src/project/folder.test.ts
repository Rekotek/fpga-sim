// Folder comparison of a project in a folder (decision 189).
import { expect, test } from "vitest";
import { findSameFolder } from "./folder";

type Handle = FileSystemDirectoryHandle;

// A handle whose isSameEntry answers with the given result.
const handle = (name: string, same: (other: Handle) => Promise<boolean>): Handle =>
  ({ name, kind: "directory", isSameEntry: same }) as unknown as Handle;

const picked = handle("color", () => Promise.resolve(false));

test("папка, которую сохранили раньше, находится среди проектов", async () => {
  const known = handle("color", (other) => Promise.resolve(other === picked));
  const other = handle("blink", () => Promise.resolve(false));
  expect(await findSameFolder([other, known], picked)).toBe(known);
});

test("зависшая сохранённая папка не держит открытие новой папки", async () => {
  // Chrome does not answer isSameEntry for a stored handle of a folder moved on disk.
  const stale = handle("lesson10_rainbow", () => new Promise<boolean>(() => undefined));
  const started = Date.now();
  expect(await findSameFolder([stale], picked, 50)).toBeUndefined();
  expect(Date.now() - started).toBeLessThan(1000);
});

test("зависшая папка не мешает найти известную", async () => {
  const stale = handle("lesson10_rainbow", () => new Promise<boolean>(() => undefined));
  const known = handle("color", (other) => Promise.resolve(other === picked));
  expect(await findSameFolder([stale, known], picked, 50)).toBe(known);
});

test("ошибка сравнения считается другой папкой", async () => {
  const broken = handle("gone", () => Promise.reject(new DOMException("gone", "NotFoundError")));
  expect(await findSameFolder([broken], picked, 50)).toBeUndefined();
});
