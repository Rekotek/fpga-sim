import { expect, test } from "vitest";
import { listExamples } from "../project/assets";
import { LAB_EXAMPLE, isLabPath, providerReturn } from "./page";

test("страница лаборатории — только /lab, /lab/ и /lab.html", () => {
  for (const path of ["/lab", "/lab/", "/lab.html"]) expect(isLabPath(path)).toBe(true);
  for (const path of ["/", "/label", "/lab/x", "/lab.htm", "/bridge/lab", "/fpga_lab"])
    expect(isLabPath(path)).toBe(false);
});

test("пример страницы лаборатории есть в списке примеров", () => {
  expect(listExamples().map((e) => e.name)).toContain(LAB_EXAMPLE);
});

test("возврат от провайдера узнаётся по коду или отказу вместе с state", () => {
  expect(providerReturn("?code=a&state=b")).toBe(true);
  expect(providerReturn("?error=access_denied&state=b")).toBe(true);
  for (const search of ["", "?debug=1", "?code=a", "?state=b"]) expect(providerReturn(search)).toBe(false);
});
