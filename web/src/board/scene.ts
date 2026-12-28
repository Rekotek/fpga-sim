// Board drawing on a Canvas (spec section 9.4): outline, USB connector, chip, headers with numbers
// and pin states, built-in parts in their own coordinates. The object lives outside React: it is read by
// drawing on every screen frame and by window.__fpgasim. The board itself is one color in both themes; everything
// drawn on the area background (pin labels, the breadboard field, wires) takes theme colors.
import { themeColor } from "../app/theme";
import { localized } from "../i18n";
import { partDescription, type Board, type BoardDevice } from "../project/assets";
import { BREADBOARD_COLUMNS, withDefaults, type PartItem } from "../project/config";
import { createWidget } from "../parts";
import type { HintLine, PartConfig, PartView, PartWidget, SendCommand, StatusValue, WidgetBox } from "../parts/types";
import type { Live } from "../sim/host";
import {
  CELL,
  PAD,
  boardContacts,
  boardExtent,
  breadboardField,
  cellCenter,
  fitBoard,
  pinState,
  type Contact,
  type Field,
  type Fit,
  type PinState,
} from "./layout";

interface ScenePart {
  config: PartConfig;
  widget: PartWidget;
  box: WidgetBox;
  x: number;
  y: number;
  interactive: boolean;
  origin: "board" | "breadboard";
  enabled: boolean;
  cell: Cell | null; // breadboard cell; null for a built-in part
  roles: { role: string; label: Record<string, string> | string }[]; // pins in the order of the description
}

interface Cell {
  x: number;
  y: number;
}

// A pin terminal under a breadboard part (decision 187): a dot and the pin number. The wire of the pin
// starts at the dot; dragging from the terminal binds the pin. Coordinates are in millimeters.
interface Terminal {
  part: ScenePart;
  role: string;
  x: number; // dot center
  y: number;
  left: number; // the terminal box: the dot and the number
  right: number;
}

const TERMINAL_R = 0.38; // dot radius, mm

// The result of a drag on the breadboard: a pin binding (from a terminal to a header pad) or a move
// of a part to another cell (decision 187).
export type DropRequest =
  { kind: "bind"; part: string; role: string; pin: number } | { kind: "move"; part: string; cell: Cell };

export type SendPart = (part: string, cmd: string, args?: Record<string, unknown>) => void;

const PIN_COLORS: Record<PinState, string> = {
  busy: "#3d8bff",
  free: "#3fae5a",
  onboard: "#9aa3ad",
  header: "#9aa3ad",
  clock: "#b07cff",
  forbidden: "#e5484d",
  unknown: "#9aa3ad",
};
const LEVEL_HIGH = "#ffd84a";
const LEVEL_LOW = "#14171c";
const FONT = "system-ui, sans-serif";

// Length of the common start of labels; at least one character of each label stays.
export function commonPrefix(labels: readonly string[]): number {
  const shortest = Math.min(...labels.map((text) => text.length));
  let length = 0;
  while (length < shortest - 1 && labels.every((text) => text[length] === labels[0]?.[length])) length += 1;
  return length;
}

// Labels of a column of parts stand to the right of the parts. The common start goes above the column when a label
// is taller than the pitch or the widest label does not fit before the chip or a device plate (decision 261).
export function columnPrefix(
  labels: readonly string[],
  heightPx: number,
  pitchPx: number,
  widestPx: number,
  roomPx: number,
): number {
  return heightPx + 2 > pitchPx || widestPx + 1 > roomPx ? commonPrefix(labels) : 0;
}

export interface LabelBox {
  text: string;
  left: number;
  right: number;
  top: number;
  bottom: number;
}

export class BoardScene {
  readonly contacts: Contact[];
  private columnLabels: LabelBox[] = []; // labels of part columns of the last frame, in drawing area pixels
  private chipName: LabelBox | null = null; // the chip name of the last frame, in drawing area pixels
  private parts: ScenePart[] = [];
  private field: Field | null = null; // breadboard field; null while it has no parts
  private fit: Fit = { scale: 1, dx: 0, dy: 0 };
  private active: ScenePart | null = null; // the part the mouse is pressed on
  // A drag from a breadboard part: a wire from a terminal or a move of the part.
  private drag: { part: ScenePart; role: string; x: number; y: number } | null = null;
  private moving: { part: ScenePart; dx: number; dy: number; x: number; y: number } | null = null;
  private terminals: Terminal[] = [];
  private hoverPin: number | null = null;
  private hoverTerminal: { part: string; role: string } | null = null; // survives the terminal layout of a frame

  constructor(readonly board: Board) {
    this.contacts = boardContacts(board);
  }

  // Drawing parts: built-in ones in board file coordinates, breadboard parts in field cells.
  // A widget of a part with the same name and type stays: it remembers the press and the smoothed brightness.
  setParts(items: readonly PartItem[]): void {
    const cells = items.flatMap((item) => (item.position ? [item.position] : []));
    const field = cells.length > 0 ? breadboardField(this.board, cells, BREADBOARD_COLUMNS) : null;
    const previous = this.parts;
    this.field = field;
    this.parts = items.map((item) => {
      const desc = partDescription(item.type);
      const config: PartConfig = {
        id: item.id,
        type: item.type,
        label: item.label,
        pins: item.pins,
        settings: withDefaults(desc, item.settings),
      };
      const kept = previous.find((p) => p.config.id === item.id && p.config.type === item.type);
      const widget = kept?.widget ?? createWidget(item.type);
      const box = widget.layout(config, desc);
      const geometry = this.board.parts.find((p) => p.id === item.id)?.geometry;
      const at = item.position && field ? cellCenter(field, item.position) : (geometry ?? { x: 0, y: 0 });
      const roles: ScenePart["roles"] = desc?.pins.map((pin) => ({ role: pin.role, label: pin.label })) ?? [];
      // A role absent from the description (a part type without a description) still gets a terminal.
      for (const role of Object.keys(item.pins))
        if (!roles.some((r) => r.role === role)) roles.push({ role, label: role });
      return {
        config,
        widget,
        box,
        x: at.x,
        y: at.y,
        interactive: "onPointer" in widget && item.enabled,
        origin: item.origin,
        enabled: item.enabled,
        cell: item.origin === "breadboard" ? (item.position ?? null) : null,
        roles,
      };
    });
    if (this.active && !this.parts.includes(this.active)) this.active = null;
    // A drag survives a redraw of the parts (a config write lands later than the next press): it moves
    // over to the new record of the same part.
    const same = (old: ScenePart): ScenePart | undefined =>
      this.parts.find((p) => p.origin === "breadboard" && p.config.id === old.config.id);
    const dragged = this.drag && same(this.drag.part);
    this.drag = this.drag && dragged ? { ...this.drag, part: dragged } : null;
    const moved = this.moving && same(this.moving.part);
    this.moving = this.moving && moved ? { ...this.moving, part: moved } : null;
    this.terminals = [];
    this.hoverTerminal = null;
  }

  // Terminals are laid out under the part name: their width depends on the font, which depends on the scale.
  private layoutTerminals(ctx: CanvasRenderingContext2D, fontPx: number, scale: number): void {
    ctx.font = `${String(fontPx)}px ${FONT}`;
    const gap = 0.3; // between the dot and the number
    const space = 0.8; // between terminals
    const line = (fontPx * 1.2) / scale;
    const terminals: Terminal[] = [];
    for (const part of this.parts) {
      if (part.origin !== "breadboard") continue;
      const items = part.roles.map(({ role }) => {
        const pin = part.config.pins[role];
        const text = pin === undefined ? "—" : String(pin);
        return { role, width: 2 * TERMINAL_R + gap + ctx.measureText(text).width / scale };
      });
      const total = items.reduce((sum, item) => sum + item.width, 0) + space * Math.max(0, items.length - 1);
      const y = this.partLabelY(part) + line;
      let left = this.movedX(part) - total / 2;
      for (const item of items) {
        terminals.push({ part, role: item.role, x: left + TERMINAL_R, y, left, right: left + item.width });
        left += item.width + space;
      }
    }
    this.terminals = terminals;
  }

  // Where a part is drawn: a moving part follows the pointer.
  private movedX(part: ScenePart): number {
    return this.moving?.part === part ? this.moving.x - this.moving.dx : part.x;
  }

  private movedY(part: ScenePart): number {
    return this.moving?.part === part ? this.moving.y - this.moving.dy : part.y;
  }

  private partLabelY(part: ScenePart): number {
    return this.movedY(part) + part.box.y + part.box.h + 0.9;
  }

  // The field cell under a point in millimeters, or null outside the field.
  private cellAt(x: number, y: number): Cell | null {
    const field = this.field;
    if (!field) return null;
    const cx = Math.floor((x - field.x) / CELL);
    const cy = Math.floor((y - field.y) / CELL);
    if (cx < 0 || cy < 0 || cx >= field.columns || cy >= field.rows) return null;
    return { x: cx, y: cy };
  }

  // ---- Drawing ----

  draw(
    ctx: CanvasRenderingContext2D,
    width: number,
    height: number,
    ratio: number,
    live: Live | null,
    nowMs: number,
  ): void {
    const fit = fitBoard(boardExtent(this.board, this.field), width, height);
    this.fit = fit;
    const g = this.board.geometry;
    ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
    ctx.clearRect(0, 0, width, height);
    const toBoard = (): void => {
      ctx.setTransform(ratio * fit.scale, 0, 0, ratio * fit.scale, ratio * fit.dx, ratio * fit.dy);
    };
    // The label is set in millimeters but drawn in pixels: a small font blurs under scaling.
    const size = Math.min(15, Math.max(8, fit.scale * 1.35));
    const label = (text: string, x: number, y: number, align: CanvasTextAlign, color: string, scale = 1): void => {
      ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
      ctx.font = `${String(size * scale)}px ${FONT}`;
      ctx.textAlign = align;
      ctx.textBaseline = "middle";
      ctx.fillStyle = color;
      ctx.fillText(text, fit.dx + x * fit.scale, fit.dy + y * fit.scale);
      toBoard();
    };

    this.layoutTerminals(ctx, size * 0.8, fit.scale);
    toBoard();
    ctx.fillStyle = "#23272e";
    ctx.strokeStyle = "#0e1013";
    ctx.lineWidth = 0.2;
    ctx.beginPath();
    ctx.roundRect(0, 0, g.width, g.height, 1.2);
    ctx.fill();
    ctx.stroke();
    // The USB connector protrudes past the top edge.
    ctx.fillStyle = "#b9bec6";
    ctx.strokeStyle = "#7c838d";
    ctx.beginPath();
    ctx.roundRect(g.usb.x - 4.5, g.usb.y - 1.6, 9, 6.2, 1);
    ctx.fill();
    ctx.stroke();
    const half = g.chip.size / 2;
    ctx.fillStyle = "#0f1114";
    ctx.strokeStyle = "#4a515c";
    ctx.beginPath();
    ctx.roundRect(g.chip.x - half, g.chip.y - half, g.chip.size, g.chip.size, 0.4);
    ctx.fill();
    ctx.stroke();
    // The chip name stays inside the chip outline (decision 265): the font has a floor in pixels, so on a small
    // drawing the name is wider than the chip and runs onto the labels beside it. Then the font shrinks to fit.
    const chipName = this.board.fpga?.ideName ?? "";
    ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
    ctx.font = `${String(size)}px ${FONT}`;
    const nameWidth = ctx.measureText(chipName).width;
    toBoard();
    const nameScale = Math.min(1, (g.chip.size * fit.scale - 4) / Math.max(1, nameWidth));
    label(chipName, g.chip.x, g.chip.y, "center", "#8a9099", nameScale);
    const nameX = fit.dx + g.chip.x * fit.scale;
    const nameY = fit.dy + g.chip.y * fit.scale;
    this.chipName = {
      text: chipName,
      left: nameX - (nameWidth * nameScale) / 2,
      right: nameX + (nameWidth * nameScale) / 2,
      top: nameY - (size * nameScale) / 2,
      bottom: nameY + (size * nameScale) / 2,
    };
    // Devices without a model (decision 195): a gray plate at its place; the label only if it fits the plate.
    for (const device of this.board.devices) {
      const r = device.geometry;
      if (!r) continue;
      ctx.fillStyle = "#3b4049";
      ctx.strokeStyle = "#5c636e";
      ctx.lineWidth = 0.2;
      ctx.beginPath();
      ctx.roundRect(r.x - r.w / 2, r.y - r.h / 2, r.w, r.h, 0.4);
      ctx.fill();
      ctx.stroke();
      const text = localized(device.label);
      ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
      ctx.font = `${String(size * 0.7)}px ${FONT}`;
      const fits = ctx.measureText(text).width + 4 <= r.w * fit.scale && size * 0.7 + 2 <= r.h * fit.scale;
      toBoard();
      if (fits) label(text, r.x, r.y, "center", "#9aa1ab", 0.7);
    }

    for (const contact of this.contacts) {
      const net = contact.pin === null ? undefined : live?.byPin.get(contact.pin);
      const state = contact.pin === null ? null : pinState(this.board, contact.pin, Boolean(net?.port));
      const color = state ? PIN_COLORS[state] : contact.power === "GND" ? "#6d737c" : "#c9772b";
      ctx.fillStyle = net ? (net.level ? LEVEL_HIGH : LEVEL_LOW) : state ? "#2f343c" : color;
      ctx.strokeStyle = color;
      ctx.lineWidth = contact.pin !== null && contact.pin === this.hoverPin ? 0.45 : 0.28;
      ctx.beginPath();
      ctx.rect(contact.x - PAD / 2, contact.y - PAD / 2, PAD, PAD);
      ctx.fill();
      ctx.stroke();
      if (state === "forbidden") {
        ctx.beginPath();
        ctx.moveTo(contact.x - PAD / 2, contact.y - PAD / 2);
        ctx.lineTo(contact.x + PAD / 2, contact.y + PAD / 2);
        ctx.stroke();
      }
      const outside = contact.side === "left" ? contact.x - PAD / 2 - 0.7 : contact.x + PAD / 2 + 0.7;
      label(
        contact.pin === null ? (contact.power ?? "") : String(contact.pin),
        outside,
        contact.y,
        contact.side === "left" ? "right" : "left",
        themeColor(contact.pin === null ? "--board-label" : "--board-pin-label"),
      );
    }

    // Breadboard field: cells and lines from parts to header pads.
    const field = this.field;
    if (field) {
      ctx.fillStyle = themeColor("--board-field");
      ctx.strokeStyle = themeColor("--board-field-line");
      ctx.lineWidth = 0.15;
      ctx.beginPath();
      ctx.roundRect(field.x, field.y, field.columns * CELL, field.rows * CELL, 0.8);
      ctx.fill();
      ctx.stroke();
      ctx.fillStyle = themeColor("--board-field-dot");
      for (let cx = 0; cx < field.columns; cx += 1) {
        for (let cy = 0; cy < field.rows; cy += 1) {
          const c = cellCenter(field, { x: cx, y: cy });
          ctx.beginPath();
          ctx.arc(c.x, c.y, 0.25, 0, 2 * Math.PI);
          ctx.fill();
        }
      }
      // The target cell of a moving part.
      const target = this.moving ? this.cellAt(this.moving.x, this.moving.y) : null;
      if (target) {
        const c = cellCenter(field, target);
        ctx.strokeStyle = themeColor("--board-active");
        ctx.lineWidth = 0.25;
        ctx.setLineDash([0.6, 0.4]);
        ctx.beginPath();
        ctx.roundRect(c.x - CELL / 2 + 0.3, c.y - CELL / 2 + 0.3, CELL - 0.6, CELL - 0.6, 0.6);
        ctx.stroke();
        ctx.setLineDash([]);
      }
      ctx.lineWidth = 0.22;
      for (const terminal of this.terminals) {
        const pin = terminal.part.config.pins[terminal.role];
        const contact = pin === undefined ? undefined : this.contacts.find((c) => c.pin === pin);
        if (!contact || pin === undefined) continue;
        ctx.strokeStyle = themeColor(live?.byPin.get(pin)?.level ? "--board-wire-high" : "--board-wire");
        ctx.beginPath();
        ctx.moveTo(terminal.x, terminal.y);
        ctx.lineTo(contact.x, contact.y);
        ctx.stroke();
      }
      const drag = this.drag;
      const from = drag && this.terminals.find((t) => t.part === drag.part && t.role === drag.role);
      if (drag && from) {
        ctx.strokeStyle = themeColor("--board-active");
        ctx.setLineDash([0.6, 0.4]);
        ctx.beginPath();
        ctx.moveTo(from.x, from.y);
        ctx.lineTo(drag.x, drag.y);
        ctx.stroke();
        ctx.setLineDash([]);
      }
    }

    // Parts: built-in and on the breadboard. A disabled built-in part is drawn pale.
    for (const part of this.parts) {
      ctx.save();
      ctx.translate(this.movedX(part), this.movedY(part));
      if (!part.enabled) ctx.globalAlpha = 0.25;
      part.widget.draw(ctx, this.view(part, part.enabled ? live : null, nowMs));
      ctx.restore();
    }
    // Part labels. A part without its own widget gets its label on a gray plate of its size.
    ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
    ctx.font = `${String(size * 0.8)}px ${FONT}`;
    const rows = new Map<string, ScenePart[]>();
    for (const part of this.parts) {
      if (part.origin === "breadboard") {
        // Under a breadboard part go its name and, one line below, the pin terminals: on one line the labels
        // of neighboring cells would overlap.
        // For a probe the label is the label setting (spec section 6.5), if it is set.
        const own = part.config.type === "probe" ? part.config.settings.label : "";
        const title = typeof own === "string" && own !== "" ? own : part.config.label;
        const color = themeColor("--board-label");
        label(title, this.movedX(part), this.partLabelY(part), "center", color, 0.8);
        toBoard();
        for (const terminal of this.terminals) {
          if (terminal.part !== part) continue;
          const pin = part.config.pins[terminal.role];
          const lit =
            (this.hoverTerminal?.part === part.config.id && this.hoverTerminal.role === terminal.role) ||
            (this.drag?.role === terminal.role && this.drag.part === part);
          // An unconnected pin is a ring: a filled dot of a pale color is lost on the dark field.
          ctx.beginPath();
          ctx.arc(terminal.x, terminal.y, pin === undefined ? TERMINAL_R * 0.8 : TERMINAL_R, 0, 2 * Math.PI);
          if (pin === undefined && !lit) {
            ctx.strokeStyle = themeColor("--board-wire");
            ctx.lineWidth = 0.15;
            ctx.stroke();
          } else {
            ctx.fillStyle = themeColor(lit ? "--board-active" : "--board-wire");
            ctx.fill();
          }
          const text = pin === undefined ? "—" : String(pin);
          label(text, terminal.x + TERMINAL_R + 0.3, terminal.y, "left", color, 0.8);
        }
        ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
        if (!part.widget.plain) continue;
      }
      if (!part.widget.plain) {
        const row = `${part.config.type}:${String(part.y)}`;
        rows.set(row, [...(rows.get(row) ?? []), part]);
        continue;
      }
      const w = ctx.measureText(part.config.label).width + 10;
      const h = size * 0.8 + 6;
      ctx.fillStyle = "#737a84";
      ctx.beginPath();
      const px = this.movedX(part);
      const py = this.movedY(part);
      ctx.roundRect(fit.dx + px * fit.scale - w / 2, fit.dy + py * fit.scale - h / 2, w, h, 3);
      ctx.fill();
      label(part.config.label, px, py, "center", "#f2f3f5", 0.8);
      ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
    }
    // Parts of one type in a column (the LEDs of the 20K, decision 195): labels go to the right of the parts. If a
    // label is taller than the pitch, the common start is written once above the column, the endings stay at the parts.
    const columns = new Map<string, ScenePart[]>();
    this.columnLabels = [];
    for (const row of rows.values()) {
      const only = row.length === 1 ? row[0] : undefined;
      if (!only) continue;
      const column = `${only.config.type}:${String(only.x)}`;
      columns.set(column, [...(columns.get(column) ?? []), only]);
    }
    for (const column of columns.values()) {
      if (column.length < 2) continue;
      for (const part of column) rows.delete(`${part.config.type}:${String(part.y)}`);
      column.sort((a, b) => a.y - b.y);
      const top = column[0];
      const pitch = Math.min(...column.slice(1).map((part, i) => part.y - (column[i]?.y ?? 0))) * fit.scale;
      const texts = column.map((part) => part.config.label);
      const start = Math.max(...column.map((part) => part.x + part.box.x + part.box.w + 0.4));
      const bottom = column[column.length - 1];
      // What stands to the right of the column at its height: the chip and the device plates.
      const blocks = [{ x: g.chip.x, y: g.chip.y, w: g.chip.size, h: g.chip.size }];
      for (const device of this.board.devices) if (device.geometry) blocks.push(device.geometry);
      const lefts = blocks
        .filter((r) => r.x > start && r.y + r.h / 2 > (top?.y ?? 0) - 1 && r.y - r.h / 2 < (bottom?.y ?? 0) + 1)
        .map((r) => r.x - r.w / 2);
      const room = (Math.min(g.width, ...lefts) - start) * fit.scale;
      const font = size * 0.8;
      ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
      ctx.font = `${String(font)}px ${FONT}`;
      const widths = new Map(texts.map((text) => [text, ctx.measureText(text).width]));
      const prefix = columnPrefix(texts, font, pitch, Math.max(...widths.values()), room);
      toBoard();
      for (const part of column) {
        const right = part.x + part.box.x + part.box.w + 0.4;
        const text = part.config.label.slice(prefix);
        label(text, right, part.y, "left", "#c9ccd1", 0.8);
        const left = fit.dx + right * fit.scale;
        const middle = fit.dy + part.y * fit.scale;
        ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
        const width = ctx.measureText(text).width;
        toBoard();
        this.columnLabels.push({ text, left, right: left + width, top: middle - font / 2, bottom: middle + font / 2 });
      }
      if (prefix > 0 && top) {
        const above = top.y + top.box.y - 0.9;
        label(top.config.label.slice(0, prefix), top.x, above, "center", "#c9ccd1", 0.8);
      }
    }
    // Parts of one type in a row (LEDs): if labels do not fit the pitch, the common start
    // of the label is written once to the left of the row, and the differing endings stay under the parts.
    for (const row of rows.values()) {
      row.sort((a, b) => a.x - b.x);
      const labels = row.map((part) => part.config.label);
      const first = row[0];
      const second = row[1];
      let prefix = 0;
      if (first && second) {
        const pitch = (second.x - first.x) * fit.scale;
        const widest = Math.max(...labels.map((text) => ctx.measureText(text).width));
        if (widest + 4 > pitch) prefix = commonPrefix(labels);
      }
      for (const part of row) {
        const below = part.y + part.box.y + part.box.h + 0.9;
        label(part.config.label.slice(prefix), part.x, below, "center", "#c9ccd1", 0.8);
      }
      if (prefix > 0 && first) {
        const below = first.y + first.box.y + first.box.h + 0.9;
        label(first.config.label.slice(0, prefix), first.x + first.box.x - 0.5, below, "right", "#c9ccd1", 0.8);
      }
    }
    ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
  }

  private view(part: ScenePart, live: Live | null, nowMs: number): PartView {
    const nets: PartView["nets"] = {};
    for (const [role, pin] of Object.entries(part.config.pins)) nets[role] = live?.byPin.get(pin);
    return {
      config: part.config,
      nets,
      state: live?.parts.get(part.config.id),
      running: live?.running ?? false,
      nowMs,
    };
  }

  // ---- Mouse and keyboard ----

  private toMm(px: number, py: number): { x: number; y: number } {
    return { x: (px - this.fit.dx) / this.fit.scale, y: (py - this.fit.dy) / this.fit.scale };
  }

  private partAt(px: number, py: number): ScenePart | undefined {
    const { x, y } = this.toMm(px, py);
    return this.parts.find((part) => {
      const lx = x - part.x;
      const ly = y - part.y;
      if (part.widget.hitTest) return part.widget.hitTest(lx, ly);
      return lx >= part.box.x && lx <= part.box.x + part.box.w && ly >= part.box.y && ly <= part.box.y + part.box.h;
    });
  }

  private deviceAt(px: number, py: number): BoardDevice | undefined {
    const { x, y } = this.toMm(px, py);
    return this.board.devices.find((d) => {
      const r = d.geometry;
      return r !== undefined && Math.abs(x - r.x) <= r.w / 2 && Math.abs(y - r.y) <= r.h / 2;
    });
  }

  private contactAt(px: number, py: number): Contact | undefined {
    const { x, y } = this.toMm(px, py);
    const reach = PAD / 2 + 0.3;
    return this.contacts.find((c) => Math.abs(x - c.x) <= reach && Math.abs(y - c.y) <= reach);
  }

  private sender(part: ScenePart, send: SendPart): SendCommand {
    return (cmd, args) => {
      send(part.config.id, cmd, args);
    };
  }

  private terminalAt(px: number, py: number): Terminal | undefined {
    const { x, y } = this.toMm(px, py);
    const reach = Math.max(TERMINAL_R + 0.25, 0.8);
    return this.terminals.find((t) => x >= t.left - 0.25 && x <= t.right + 0.25 && Math.abs(y - t.y) <= reach);
  }

  // The breadboard part whose cell holds the point: the empty area of a cell also moves its part.
  private cellPartAt(px: number, py: number): ScenePart | undefined {
    const { x, y } = this.toMm(px, py);
    const cell = this.cellAt(x, y);
    if (!cell) return undefined;
    return this.parts.find((p) => p.origin === "breadboard" && p.cell?.x === cell.x && p.cell.y === cell.y);
  }

  // A press on the drawing (decision 187). Order: a pin terminal starts a wire; a part driven by the
  // mouse (button, switch) gets the press; any other breadboard part, or the empty area of its cell,
  // starts a move. Returns true if the press was taken.
  pointerDown(px: number, py: number, shift: boolean, send: SendPart): boolean {
    const terminal = this.terminalAt(px, py);
    if (terminal) {
      this.drag = { part: terminal.part, role: terminal.role, ...this.toMm(px, py) };
      return true;
    }
    const part = this.partAt(px, py);
    if (part?.interactive && part.widget.onPointer) {
      this.active = part;
      part.widget.onPointer({ kind: "down", shift }, this.sender(part, send));
      return true;
    }
    const moved = part?.origin === "breadboard" ? part : this.cellPartAt(px, py);
    if (!moved) return false;
    const at = this.toMm(px, py);
    this.moving = { part: moved, dx: at.x - moved.x, dy: at.y - moved.y, ...at };
    return true;
  }

  pointerMove(px: number, py: number): void {
    const at = this.toMm(px, py);
    if (this.drag) this.drag = { ...this.drag, ...at };
    if (this.moving) this.moving = { ...this.moving, ...at };
  }

  // Mouse release. A wire released on a header pad with an FPGA pin gives a binding request; a part
  // released on another field cell gives a move request.
  pointerUp(kind: "up" | "cancel", shift: boolean, send: SendPart): DropRequest | null {
    const part = this.active;
    this.active = null;
    part?.widget.onPointer?.({ kind, shift }, this.sender(part, send));
    const drag = this.drag;
    const moving = this.moving;
    this.drag = null;
    this.moving = null;
    if (kind !== "up") return null;
    if (drag) {
      const reach = PAD / 2 + 0.3;
      const contact = this.contacts.find((c) => Math.abs(drag.x - c.x) <= reach && Math.abs(drag.y - c.y) <= reach);
      if (!contact || contact.pin === null) return null;
      return { kind: "bind", part: drag.part.config.id, role: drag.role, pin: contact.pin };
    }
    if (moving) {
      const cell = this.cellAt(moving.x, moving.y);
      const from = moving.part.cell;
      if (!cell || (from && from.x === cell.x && from.y === cell.y)) return null;
      return { kind: "move", part: moving.part.config.id, cell };
    }
    return null;
  }

  // The part under the pointer whose click opens a bottom panel tab (UART terminal).
  tabAt(px: number, py: number): { part: string; tab: "terminal" } | null {
    const part = this.partAt(px, py);
    return part?.enabled && part.widget.tab ? { part: part.config.id, tab: part.widget.tab } : null;
  }

  key(event: KeyboardEvent, send: SendPart): void {
    // A disabled built-in part does not go to the core: it gets no keys.
    for (const part of this.parts) if (part.enabled) part.widget.onKey?.(event, this.sender(part, send));
  }

  // The window lost focus: a key or mouse release will not reach it.
  drop(send: SendPart): void {
    this.active = null;
    this.drag = null;
    this.moving = null;
    for (const part of this.parts) part.widget.drop?.(this.sender(part, send));
  }

  // The simulation restarted: the core reset the parts, widgets forget presses.
  reset(): void {
    this.active = null;
    for (const part of this.parts) part.widget.reset?.();
  }

  // What is under the pointer: tooltip lines and the pointer shape.
  hover(px: number, py: number, live: Live | null, nowMs: number): { lines: HintLine[]; cursor: string } | null {
    this.hoverPin = null;
    this.hoverTerminal = null;
    if (this.moving) return { lines: [], cursor: "grabbing" };
    const terminal = this.drag ? undefined : this.terminalAt(px, py);
    if (terminal) {
      this.hoverTerminal = { part: terminal.part.config.id, role: terminal.role };
      const pin = terminal.part.config.pins[terminal.role];
      const label = terminal.part.roles.find((r) => r.role === terminal.role)?.label ?? terminal.role;
      return {
        lines: [
          pin === undefined
            ? { key: "hint.terminal.none", args: { label } }
            : { key: "hint.terminal", args: { label, pin } },
          { key: "hint.terminal.drag" },
        ],
        cursor: "crosshair",
      };
    }
    const part = this.partAt(px, py) ?? this.cellPartAt(px, py);
    if (part) {
      const at = this.toMm(px, py);
      const local = { x: at.x - part.x, y: at.y - part.y };
      // A copy: the move line must not go into an array the widget may keep.
      const lines = [
        ...(part.widget.hint?.(this.view(part, live, nowMs), local) ?? [
          { key: "hint.partOnly", args: { label: part.config.label } },
        ]),
      ];
      const opens = part.widget.tab !== undefined && part.enabled;
      // A button body presses, the rest of a breadboard part and its cell move it.
      const onBody = this.partAt(px, py) === part;
      const cursor =
        onBody && part.interactive ? "pointer" : part.origin === "breadboard" ? "grab" : opens ? "pointer" : "default";
      if (part.origin === "breadboard" && cursor === "grab") lines.push({ key: "hint.partMove" });
      return { lines, cursor };
    }
    const contact = this.contactAt(px, py);
    if (!contact) {
      const device = this.deviceAt(px, py);
      if (!device) return null;
      const lines: HintLine[] = [{ key: "hint.partOnly", args: { label: localized(device.label) } }];
      lines.push(
        device.since === null
          ? { key: "board.device.never" }
          : { key: "board.device.since", args: { version: device.since } },
      );
      return { lines, cursor: "default" };
    }
    if (contact.pin === null)
      return { lines: [{ key: "hint.power", args: { name: contact.power } }], cursor: "default" };
    this.hoverPin = contact.pin;
    const info = this.board.pins[String(contact.pin)];
    const net = live?.byPin.get(contact.pin);
    const lines: HintLine[] = [{ key: "hint.pin", args: { pin: contact.pin, name: info?.name ?? "" } }];
    lines.push({ key: `hint.state.${pinState(this.board, contact.pin, Boolean(net?.port))}` });
    if (info?.note) lines.push({ key: "hint.note", args: { note: localized(info.note) } });
    if (net?.port) lines.push({ key: "hint.port", args: { port: net.name ?? net.port } });
    if (net) lines.push({ key: "hint.level", args: { level: net.level } });
    return { lines, cursor: "default" };
  }

  leave(): void {
    this.hoverPin = null;
  }

  // ---- Data for window.__fpgasim ----

  partStatus(id: string, live: Live | null): Record<string, StatusValue> | null {
    const part = this.parts.find((p) => p.config.id === id);
    if (!part) return null;
    return part.widget.status?.(this.view(part, part.enabled ? live : null, performance.now())) ?? {};
  }

  // Drawing parts: name, type, pins, place (board or breadboard), whether enabled.
  partList(): { id: string; type: string; pins: Record<string, number>; origin: string; enabled: boolean }[] {
    return this.parts.map((p) => ({
      id: p.config.id,
      type: p.config.type,
      pins: p.config.pins,
      origin: p.origin,
      enabled: p.enabled,
    }));
  }

  // Part center in drawing area pixels: an end-to-end test clicks at this point.
  partCenter(id: string): { x: number; y: number } | null {
    const part = this.parts.find((p) => p.config.id === id);
    if (!part) return null;
    return { x: this.fit.dx + part.x * this.fit.scale, y: this.fit.dy + part.y * this.fit.scale };
  }

  // A breadboard part: its cell and the centers of its pin terminals in drawing area pixels.
  breadboardPlace(id: string): { cell?: Cell; terminals?: Record<string, { x: number; y: number }> } {
    const part = this.parts.find((p) => p.config.id === id);
    if (!part?.cell) return {};
    const terminals: Record<string, { x: number; y: number }> = {};
    for (const t of this.terminals) {
      if (t.part === part)
        terminals[t.role] = { x: this.fit.dx + t.x * this.fit.scale, y: this.fit.dy + t.y * this.fit.scale };
    }
    return { cell: { ...part.cell }, terminals };
  }

  cellPoint(cell: Cell): { x: number; y: number } | null {
    if (!this.field) return null;
    const c = cellCenter(this.field, cell);
    return { x: this.fit.dx + c.x * this.fit.scale, y: this.fit.dy + c.y * this.fit.scale };
  }

  // Labels of part columns and the rectangles they must not touch (the chip, the device plates), and the chip name,
  // in drawing area pixels of the last frame. The chip is the first block.
  labelLayout(): {
    labels: LabelBox[];
    blocks: { left: number; right: number; top: number; bottom: number }[];
    chipName: LabelBox | null;
  } {
    const chip = this.board.geometry.chip;
    const rects = [{ x: chip.x, y: chip.y, w: chip.size, h: chip.size }];
    for (const device of this.board.devices) if (device.geometry) rects.push(device.geometry);
    const blocks = rects.map((r) => ({
      left: this.fit.dx + (r.x - r.w / 2) * this.fit.scale,
      right: this.fit.dx + (r.x + r.w / 2) * this.fit.scale,
      top: this.fit.dy + (r.y - r.h / 2) * this.fit.scale,
      bottom: this.fit.dy + (r.y + r.h / 2) * this.fit.scale,
    }));
    return { labels: this.columnLabels, blocks, chipName: this.chipName };
  }

  // Devices without a model: whether a device is drawn, and its center in drawing area pixels.
  devices(): { id: string; drawn: boolean; point: { x: number; y: number } | null }[] {
    return this.board.devices.map((d) => {
      const r = d.geometry;
      const point = r ? { x: this.fit.dx + r.x * this.fit.scale, y: this.fit.dy + r.y * this.fit.scale } : null;
      return { id: d.id, drawn: r !== undefined, point };
    });
  }

  // Header pads; point is the pad center in drawing area pixels.
  pins(live: Live | null): { pin: number; state: PinState; level: number | null; point: { x: number; y: number } }[] {
    return this.contacts.flatMap((c) => {
      if (c.pin === null) return [];
      const net = live?.byPin.get(c.pin);
      const point = { x: this.fit.dx + c.x * this.fit.scale, y: this.fit.dy + c.y * this.fit.scale };
      return [
        { pin: c.pin, state: pinState(this.board, c.pin, Boolean(net?.port)), level: net ? net.level : null, point },
      ];
    });
  }
}
