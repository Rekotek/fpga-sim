// The pin label in choice lists: a clock pin names its source by clocks[].label of the board file.
import { afterEach, describe, expect, it } from "vitest";
import { setLanguageForTests } from "../i18n/language";
import { boardById } from "../project/assets";
import { pinLabel } from "./Modal";

describe("подпись вывода в списке выбора", () => {
  afterEach(() => {
    setLanguageForTests("ru");
  });

  it("тактовый вывод 20K называет генератор на языке интерфейса", () => {
    const board = boardById("tang-nano-20k");
    const info = board?.pins["4"];
    if (!board || !info) throw new Error("нет вывода 4 платы 20K");
    expect(pinLabel("4", info, board)).toBe("4 CLK_27M — такт 27 МГц");
    setLanguageForTests("en");
    expect(pinLabel("4", info, board)).toBe("4 CLK_27M — clock 27 MHz");
  });

  it("тактовый вывод 9K — вывод 52", () => {
    const board = boardById("tang-nano-9k");
    const info = board?.pins["52"];
    if (!board || !info) throw new Error("нет вывода 52 платы 9K");
    expect(pinLabel("52", info, board)).toBe("52 CLK_27M — такт 27 МГц");
  });

  it("без подписи в файле платы остаётся одно состояние", () => {
    const info = { name: "CLK", status: "clock" };
    expect(pinLabel("4", info, { clocks: [{ id: "osc", pin: 4, hz: 27_000_000 }] })).toBe("4 CLK — такт");
    expect(pinLabel("4", info, undefined)).toBe("4 CLK — такт");
  });

  it("обычный вывод не трогает подпись такта", () => {
    const board = boardById("tang-nano-20k");
    const info = board?.pins["15"];
    if (!board || !info) throw new Error("нет вывода 15 платы 20K");
    expect(pinLabel("15", info, board)).toBe("15 LED0 — деталь платы");
  });
});
