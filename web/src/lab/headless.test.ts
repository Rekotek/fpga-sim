// The bridge's input checks (decision 221): a refusal says what to change, and nothing is sent before it.
import { describe, expect, it } from "vitest";
import { MAX_CHECK_MS, checkInput, examples, headerComment, readExample } from "./headless";

describe("лаборатория без страницы", () => {
  it("описание примера — комментарий в начале top.v", () => {
    const files = [
      { path: "a.v", content: "module a; endmodule\n" },
      {
        path: "top.v",
        content: "// Ожидаемое поведение: мигает led[0],\n//   1 Гц.\nmodule top;\n// не это\nendmodule\n",
      },
    ];
    expect(headerComment(files)).toBe("Ожидаемое поведение: мигает led[0], 1 Гц.");
    const blink3 = (examples().examples as { name: string; description: string }[]).find((e) => e.name === "blink3");
    expect(blink3?.description).toContain("led[0]");
    expect(readExample({ name: "nope" })).toEqual({ ok: false, reason: "Unknown example; call list_examples" });
  });

  it("вход проверки: пример или файлы, время, нажатия", () => {
    expect(checkInput({})).toEqual({ ok: false, reason: "Give an example name or files" });
    expect(checkInput({ example: "nope" })).toEqual({ ok: false, reason: "Unknown example; call list_examples" });
    expect(checkInput({ files: [{ path: "a.cst", content: "" }] })).toEqual({ ok: false, reason: "No Verilog file" });
    expect(checkInput({ files: [{ path: "top.v" }] })).toEqual({
      ok: false,
      reason: "Each file needs a path and a content string",
    });
    const big = [{ path: "top.v", content: "x".repeat(64 * 1024 + 1) }];
    expect(checkInput({ files: big })).toEqual({ ok: false, reason: "The files are over 64 KB" });
    expect(checkInput({ example: "blink3", ms: MAX_CHECK_MS + 1 })).toMatchObject({ ok: false });
    expect(checkInput({ example: "blink3", ms: 100, presses: [{ button: "s1", at_ms: 90, for_ms: 20 }] })).toEqual({
      ok: false,
      reason: "A press must end within ms",
    });
    const fine = checkInput({ example: "blink3", ms: 100, presses: [{ button: "s1", at_ms: 10, for_ms: 20 }] });
    expect(fine).toMatchObject({ ms: 100, presses: [{ button: "s1", at_ms: 10, for_ms: 20 }] });
    expect("ok" in fine).toBe(false);
  });
});
