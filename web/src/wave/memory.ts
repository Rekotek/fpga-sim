// The waveform view of a project between sessions (decision 198): the radix of each waveform row and the
// collapsed groups of the signal tree. Stored per project in the browser's localStorage, like the workspace
// layout (decision 57): not in fpgasim.json, so the project format and its modification time do not change.
import { isRadix, type Radix } from "./format";

export interface WaveMemory {
  radix: Record<string, Radix>; // waveform row name → radix; a row without an entry takes WAVE_RADIX
  closed: string[]; // keys of collapsed tree groups
}

export const EMPTY_WAVE_MEMORY: WaveMemory = { radix: {}, closed: [] };

// Memory from a saved value: entries of a wrong shape are dropped.
export function parseWaveMemory(text: string | null): WaveMemory {
  let saved: unknown;
  try {
    saved = text === null ? null : (JSON.parse(text) as unknown);
  } catch {
    saved = null;
  }
  if (typeof saved !== "object" || saved === null || Array.isArray(saved)) return EMPTY_WAVE_MEMORY;
  const fields = saved as Record<string, unknown>;
  const radix: Record<string, Radix> = {};
  if (typeof fields.radix === "object" && fields.radix !== null && !Array.isArray(fields.radix)) {
    for (const [name, value] of Object.entries(fields.radix)) if (isRadix(value)) radix[name] = value;
  }
  const closed = Array.isArray(fields.closed)
    ? fields.closed.filter((key): key is string => typeof key === "string")
    : [];
  return { radix, closed };
}

const storageKey = (project: string): string => `fpgasim.waves.${project}`;

// Storage may be unavailable (private browser mode): then the view lives until the page closes.
export function loadWaveMemory(project: string): WaveMemory {
  try {
    return parseWaveMemory(localStorage.getItem(storageKey(project)));
  } catch {
    return EMPTY_WAVE_MEMORY;
  }
}

export function saveWaveMemory(project: string, memory: WaveMemory): void {
  try {
    localStorage.setItem(storageKey(project), JSON.stringify(memory));
  } catch {
    // The view will not be saved; this does not hinder work.
  }
}

export function dropWaveMemory(project: string): void {
  try {
    localStorage.removeItem(storageKey(project));
  } catch {
    // Nothing to erase.
  }
}
