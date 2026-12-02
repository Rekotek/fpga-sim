import { describe, expect, it } from "vitest";
import { EMPTY_WAVE_MEMORY, parseWaveMemory } from "./memory";

describe("память осциллограмм в браузере", () => {
  it("читает основания строк и свёрнутые группы", () => {
    const text = JSON.stringify({ radix: { "top.cnt": "bin", "top.q": "sdec" }, closed: ["top.u1", "pins"] });
    expect(parseWaveMemory(text)).toEqual({ radix: { "top.cnt": "bin", "top.q": "sdec" }, closed: ["top.u1", "pins"] });
  });

  it("неверное значение и чужие поля отбрасываются", () => {
    expect(parseWaveMemory(null)).toEqual(EMPTY_WAVE_MEMORY);
    expect(parseWaveMemory("{")).toEqual(EMPTY_WAVE_MEMORY);
    expect(parseWaveMemory("[1]")).toEqual(EMPTY_WAVE_MEMORY);
    const text = JSON.stringify({ radix: { a: "oct", b: "hex", c: 3 }, closed: ["x", 5, null], extra: 1 });
    expect(parseWaveMemory(text)).toEqual({ radix: { b: "hex" }, closed: ["x"] });
    expect(parseWaveMemory(JSON.stringify({ radix: ["hex"], closed: "x" }))).toEqual(EMPTY_WAVE_MEMORY);
  });
});
