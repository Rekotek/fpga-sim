// In-memory waveform model (spec section 9.6): a signal list and sorted changes.
// Both sources are reduced to it: a core record (TRACE messages) and a VCD file.
//
// Time is stored as a number of picoseconds (Float64Array): it is exact up to 2^53 ps, which is 2.5 hours of
// simulation time. This way drawing and time search work without bigint (decision 83).
import type { Trace } from "../sim/protocol";
import { formatState, wordsToBigInt, type Radix } from "./format";

export interface WaveSignal {
  name: string; // signal path or pin:N
  width: number;
  words: number; // 32-bit words per value
  times: Float64Array; // times[0] is the span start, then change times in ascending order
  values: Uint32Array; // `words` words per times entry, least significant word first
  // Bits in the states X and Z (a testbench VCD file only, decision 200): the same layout as values. A set bit
  // is unknown; its bit in values tells which: 0 is X, 1 is Z. Absent: the signal has only 0 and 1.
  unknown?: Uint32Array;
}

export interface WaveModel {
  source: "record" | "vcd";
  fromPs: number;
  toPs: number;
  signals: WaveSignal[];
}

export interface TraceInfo {
  index: number;
  name: string;
  width: number;
}

export const wordsFor = (width: number): number => Math.max(1, Math.ceil(width / 32));

// The number of signal changes, not counting the value at the span start.
export const signalChanges = (signal: WaveSignal): number => signal.times.length - 1;

export const modelChanges = (model: WaveModel): number =>
  model.signals.reduce((sum, signal) => sum + signalChanges(signal), 0);

export const valueAt = (signal: WaveSignal, index: number): bigint =>
  wordsToBigInt(signal.values, index * signal.words, signal.words);

// The X and Z bits of an entry (decision 200); 0n if all bits are 0 or 1.
export const unknownAt = (signal: WaveSignal, index: number): bigint =>
  signal.unknown ? wordsToBigInt(signal.unknown, index * signal.words, signal.words) : 0n;

// The text of an entry in the radix, with x and z (decision 200).
export const entryText = (signal: WaveSignal, index: number, radix: Radix): string =>
  formatState(valueAt(signal, index), unknownAt(signal, index), signal.width, radix);

// Index of the last entry with a time not later than t; 0 if t is before the span start.
export function indexAt(signal: WaveSignal, t: number): number {
  const times = signal.times;
  let low = 0;
  let high = times.length - 1;
  while (low < high) {
    const middle = (low + high + 1) >> 1;
    if ((times[middle] ?? 0) <= t) low = middle;
    else high = middle - 1;
  }
  return low;
}

// Accumulator of one signal: arrays grow as the source is read. unknown: the X and Z bits (decision 200).
export class SignalBuilder {
  private readonly times: number[] = [];
  private readonly values: number[] = [];
  // Created with the first X or Z bit: a core recording never has them.
  private unknown: number[] | null = null;
  readonly words: number;

  constructor(
    readonly name: string,
    readonly width: number,
  ) {
    this.words = wordsFor(width);
  }

  get length(): number {
    return this.times.length;
  }

  add(time: number, words: ArrayLike<number>, unknown?: ArrayLike<number>): void {
    const at = this.values.length;
    this.times.push(time);
    for (let k = 0; k < this.words; k += 1) this.values.push((words[k] ?? 0) >>> 0);
    if (!unknown && !this.unknown) return;
    let any = this.unknown !== null;
    for (let k = 0; k < this.words && !any; k += 1) any = (unknown?.[k] ?? 0) >>> 0 !== 0;
    if (!any) return;
    this.unknown ??= new Array<number>(at).fill(0);
    for (let k = 0; k < this.words; k += 1) this.unknown.push((unknown?.[k] ?? 0) >>> 0);
  }

  // Whether the value equals the last recorded one.
  sameAsLast(words: ArrayLike<number>, unknown?: ArrayLike<number>): boolean {
    const at = this.values.length - this.words;
    if (at < 0) return false;
    for (let k = 0; k < this.words; k += 1) {
      if (this.values[at + k] !== (words[k] ?? 0) >>> 0) return false;
      if ((this.unknown?.[at + k] ?? 0) !== (unknown?.[k] ?? 0) >>> 0) return false;
    }
    return true;
  }

  build(name = this.name): WaveSignal {
    const signal: WaveSignal = {
      name,
      width: this.width,
      words: this.words,
      times: Float64Array.from(this.times),
      values: Uint32Array.from(this.values),
    };
    if (this.unknown) signal.unknown = Uint32Array.from(this.unknown);
    return signal;
  }
}

// A core record: the recordFetch response (info field) and TRACE messages in order. Each message
// starts with the values of all signals at its start (decision 25): in the first it is the span start,
// in the following ones they repeat what is known and are skipped.
export function modelFromTraces(info: readonly TraceInfo[], traces: readonly Trace[]): WaveModel {
  const builders = info.map((item) => new SignalBuilder(item.name, item.width));
  traces.forEach((trace, n) => {
    trace.changes.forEach((change, i) => {
      if (n > 0 && i < builders.length) return;
      builders[change.index]?.add(Number(change.timePs), change.words);
    });
  });
  const fromPs = Number(traces[0]?.fromPs ?? 0n);
  const toPs = Number(traces[traces.length - 1]?.toPs ?? 0n);
  for (const builder of builders) if (builder.length === 0) builder.add(fromPs, [0]);
  return { source: "record", fromPs, toPs, signals: builders.map((b) => b.build()) };
}

// A running core record extended by a request from the end of the model (decision 199). The reply starts
// at `cut` with the values of all signals just before the changes at `cut`; the model entries from `cut` on
// are replaced by the reply, so changes at exactly `cut` are not doubled. `startPs` is the start of the span
// the core still keeps: in the ring mode older changes are pushed out, and the model drops them too.
// If the core no longer has `cut` (the ring pushed it out), the reply starts at the start of the kept span
// and is the whole record. null: the reply has other signals, and the caller requests the whole record.
export function extendModel(
  model: WaveModel,
  info: readonly TraceInfo[],
  traces: readonly Trace[],
  cut: number,
  startPs: number,
): WaveModel | null {
  const first = traces[0];
  const last = traces[traces.length - 1];
  if (!first || !last || cut <= model.fromPs) return null;
  if (Number(first.fromPs) > cut) return modelFromTraces(info, traces);
  if (info.length !== model.signals.length) return null;
  if (info.some((item, i) => item.name !== model.signals.at(i)?.name || item.width !== model.signals.at(i)?.width))
    return null;
  // The new entries of each signal: the start values of the first message unless they repeat the model,
  // then every change; later messages start with values that are already known.
  const added: { times: number[]; values: number[] }[] = info.map(() => ({ times: [], values: [] }));
  traces.forEach((trace, n) => {
    trace.changes.forEach((change, i) => {
      if (n > 0 && i < info.length) return;
      const entry = added[change.index];
      if (entry) {
        entry.times.push(Number(change.timePs));
        for (const word of change.words) entry.values.push(word >>> 0);
      }
    });
  });
  const from = Math.max(model.fromPs, Math.min(startPs, cut));
  const signals = model.signals.map((signal, s) => {
    const entry = added[s] ?? { times: [], values: [] };
    const words = signal.words;
    // Entries before `cut` stay. When the ring moved the span start, the value just before `from` becomes the
    // start, and the changes at exactly `from` follow it.
    let keepFrom = 0;
    if (from > model.fromPs)
      while (keepFrom + 1 < signal.times.length && (signal.times[keepFrom + 1] ?? 0) < from) keepFrom += 1;
    let keepTo = keepFrom + 1;
    while (keepTo < signal.times.length && (signal.times[keepTo] ?? 0) < cut) keepTo += 1;
    let skip = 0;
    // The start value of the reply repeats the value in effect before `cut`.
    if (entry.times.length > 0 && entry.times[0] === cut) {
      let same = true;
      for (let k = 0; k < words; k += 1)
        if ((entry.values[k] ?? 0) !== signal.values[(keepTo - 1) * words + k]) same = false;
      if (same) skip = 1;
    }
    const kept = keepTo - keepFrom;
    const count = kept + entry.times.length - skip;
    const times = new Float64Array(count);
    const values = new Uint32Array(count * words);
    times.set(signal.times.subarray(keepFrom, keepTo), 0);
    times[0] = from;
    values.set(signal.values.subarray(keepFrom * words, keepTo * words), 0);
    for (let j = skip; j < entry.times.length; j += 1) times[kept + j - skip] = entry.times[j] ?? 0;
    values.set(entry.values.slice(skip * words), kept * words);
    return { ...signal, times, values };
  });
  return { source: "record", fromPs: from, toPs: Number(last.toPs), signals };
}
