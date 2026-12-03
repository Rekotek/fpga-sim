// Writing a signal value in the chosen radix (spec section 2.2: bin, hex, dec, sdec).
export type Radix = "bin" | "hex" | "dec" | "sdec";

export const RADIXES: readonly Radix[] = ["bin", "hex", "dec", "sdec"];

export const isRadix = (value: unknown): value is Radix => RADIXES.includes(value as Radix);

// A value from 32-bit words, least significant word first.
export function wordsToBigInt(words: ArrayLike<number>, offset = 0, count = words.length - offset): bigint {
  let value = 0n;
  for (let k = count - 1; k >= 0; k -= 1) value = (value << 32n) | BigInt((words[offset + k] ?? 0) >>> 0);
  return value;
}

// Binary and hexadecimal output is padded with zeros to the width; signed decimal
// reads the value as two's complement. A one-bit signal is 0 or 1 in every radix.
export function formatValue(value: bigint, width: number, radix: Radix): string {
  if (width <= 1) return value === 0n ? "0" : "1";
  if (radix === "bin") return value.toString(2).padStart(width, "0");
  if (radix === "hex")
    return value
      .toString(16)
      .toUpperCase()
      .padStart(Math.ceil(width / 4), "0");
  if (radix === "sdec" && (value >> BigInt(width - 1)) & 1n) return (value - (1n << BigInt(width))).toString();
  return value.toString();
}

// A value with X and Z bits (decision 200): unknown marks them, the value bit tells which (0: X, 1: Z).
// Binary shows each bit; hexadecimal shows x or z for a digit of only X or only Z bits and X or Z for a digit
// with some of them; decimal shows z if all bits are Z, otherwise x.
export function formatState(value: bigint, unknown: bigint, width: number, radix: Radix): string {
  if (unknown === 0n) return formatValue(value, width, radix);
  const size = Math.max(1, width);
  const all = (1n << BigInt(size)) - 1n;
  const z = unknown & value;
  if (size === 1 || (radix !== "bin" && radix !== "hex"))
    return (unknown & all) === all && (z & all) === all ? "z" : "x";
  const step = radix === "bin" ? 1 : 4;
  let text = "";
  for (let low = Math.ceil(size / step) * step - step; low >= 0; low -= step) {
    const bits = Math.min(step, size - low);
    const mask = ((1n << BigInt(bits)) - 1n) << BigInt(low);
    const u = unknown & mask;
    if (u === 0n) text += ((value & mask) >> BigInt(low)).toString(16).toUpperCase();
    else if (u === mask && (z & mask) === mask) text += "z";
    else if (u === mask && (z & mask) === 0n) text += "x";
    else text += (z & mask) === u ? "Z" : "X";
  }
  return text;
}
