// A running record continued by requests from the end of the model (decision 199): the result must equal
// the model of the whole record requested at the same moment.
import { describe, expect, it } from "vitest";
import type { Trace, TraceChange } from "../sim/protocol";
import { extendModel, modelFromTraces, type TraceInfo, type WaveModel } from "./model";

const INFO: TraceInfo[] = [
  { index: 0, name: "top.cnt", width: 8 },
  { index: 1, name: "top.wide", width: 40 },
  { index: 2, name: "pin:15", width: 1 },
];
const WORDS = [1, 2, 1];

interface Change {
  t: number;
  index: number;
  words: number[];
}

// The core recorder as spec section 5.5 describes it: a ring of `depth` changes, the values at the start of
// the kept span, and a request that starts with the values of all signals at its own start.
class Core {
  private changes: Change[] = [];
  private base: number[][] = WORDS.map((n) => new Array<number>(n).fill(0));
  from = 0;

  constructor(private readonly depth: number) {}

  add(change: Change): void {
    this.changes.push(change);
    if (this.changes.length > this.depth) {
      const old = this.changes.shift() as Change;
      this.base[old.index] = old.words;
      this.from = old.t;
    }
  }

  fetch(now: number, fromPs?: number): Trace[] {
    const from = Math.max(fromPs ?? this.from, this.from);
    const vals = this.base.map((words) => [...words]);
    for (const c of this.changes) if (c.t < from) vals[c.index] = c.words;
    const out: TraceChange[] = vals.map((words, index) => ({ timePs: BigInt(from), index, words: [...words] }));
    for (const c of this.changes)
      if (c.t >= from && c.t <= now) out.push({ timePs: BigInt(c.t), index: c.index, words: c.words });
    return [{ record: 1, fromPs: BigInt(from), toPs: BigInt(now), changes: out }];
  }
}

const plain = (model: WaveModel) => ({
  fromPs: model.fromPs,
  toPs: model.toPs,
  signals: model.signals.map((s) => ({ name: s.name, times: [...s.times], values: [...s.values] })),
});

// The value in effect after each moment: several entries at one moment give the last one. The ring start is
// compared this way: the core keeps part of the changes at the moment it pushed out, the model keeps all.
const settled = (model: WaveModel) => ({
  fromPs: model.fromPs,
  toPs: model.toPs,
  signals: model.signals.map((s) => {
    const out: { t: number; v: number[] }[] = [];
    for (let i = 0; i < s.times.length; i += 1) {
      const v = [...s.values.subarray(i * s.words, (i + 1) * s.words)];
      if (out.at(-1)?.t === s.times[i]) out.pop();
      out.push({ t: s.times[i] ?? 0, v });
    }
    return { name: s.name, out };
  }),
});

// Changes every 10 ps; at times divisible by 30 two changes of one signal at the same moment (a glitch).
function feed(core: Core, from: number, to: number): void {
  for (let t = from; t < to; t += 10) {
    const n = t / 10;
    core.add({ t, index: 0, words: [n & 0xff] });
    if (n % 3 === 0) core.add({ t, index: 0, words: [(n + 1) & 0xff] });
    if (n % 4 === 0) core.add({ t, index: 1, words: [n * 7, n & 0x3] });
    if (n % 5 === 0) core.add({ t, index: 2, words: [n % 2] });
  }
}

// Returns how many requests continued the model.
function run(depth: number, steps: number[], same: (m: WaveModel) => unknown): number {
  const core = new Core(depth);
  let continued = 0;
  let model = modelFromTraces(INFO, core.fetch(0));
  let fed = 0;
  for (const now of steps) {
    feed(core, fed, now + 10);
    fed = now + 10;
    // The request continues the model from its end; the span start comes from recordState.
    const next = extendModel(model, INFO, core.fetch(now, model.toPs), model.toPs, core.from);
    if (next) continued += 1;
    model = next ?? modelFromTraces(INFO, core.fetch(now));
    expect(same(model)).toEqual(same(modelFromTraces(INFO, core.fetch(now))));
  }
  return continued;
}

describe("продолжение идущей записи", () => {
  it("без вытеснения: совпадает с полной записью, изменения на границе не удваиваются", () => {
    expect(run(1_000_000, [90, 300, 310, 600, 1200, 1500], plain)).toBe(5);
  });

  it("кольцо вытесняет старые изменения: модель отбрасывает их так же", () => {
    expect(run(40, [90, 100, 110, 130, 300, 310, 320, 330, 600, 610, 620], settled)).toBeGreaterThanOrEqual(7);
  });

  it("кольцо вытеснило конец модели: ответ — вся хранимая запись", () => {
    const core = new Core(5);
    const model = modelFromTraces(INFO, core.fetch(10));
    feed(core, 0, 600);
    // The request starts later than asked: the core no longer has the end of the model.
    expect(core.from).toBeGreaterThan(10);
    expect(plain(extendModel(model, INFO, core.fetch(590, 10), 10, core.from) as WaveModel)).toEqual(
      plain(modelFromTraces(INFO, core.fetch(590))),
    );
  });

  it("в ответе другие сигналы: null, нужна полная запись", () => {
    const core = new Core(1000);
    feed(core, 0, 600);
    const full = modelFromTraces(INFO, core.fetch(590));
    const other = INFO.map((item) => ({ ...item, name: `${item.name}_x` }));
    feed(core, 600, 610);
    expect(extendModel(full, other, core.fetch(600, 590), 590, core.from)).toBeNull();
  });
});
