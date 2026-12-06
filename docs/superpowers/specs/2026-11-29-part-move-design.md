# Moving breadboard parts and wiring parts with several pins

Date: 2026-11-29. Items 14 and 15 of "Open: deferred → Interface" in `docs/progress.md`. Status: implemented and
deployed (decision 187, commit `3722296`). An archive of the design: the current behavior is in decision 187.

## Intent

The author wants to rearrange breadboard parts with the mouse (now only in `fpgasim.json`) and to wire a
part with several pins (UART) by dragging (now only in the dialog). Both need one gesture model, because
today dragging a part body draws a wire (decision 67).

## Approaches (the author chose A on 2026-11-29)

- A. Pin terminals and moving by the cell. Each breadboard part shows a terminal per pin; dragging from a
  terminal draws the wire of that pin; dragging the part or the empty part of its cell moves the part.
- B. A "Wiring" mode switch: in the mode the body moves and terminals draw wires; outside it, as now.
  Rejected: an extra click and a hidden state.
- C. Option + drag moves; a pin list pops up after a wire drop on a part with several pins. Rejected: the
  gesture is hidden.

## Design

- The text line under a breadboard part with pin numbers becomes a row of terminals: a dot and the pin
  number (a dash for an unconnected pin), one per pin in the order of the part description. Wires start
  at the terminal of their pin. The tooltip of a terminal names the pin (the `label` of the part
  description) and its FPGA pin. (Implementer's call: the row replaces the text line, so the cell holds no
  more text than before; the role name is in the tooltip, because a short role label does not fit 9 mm.)
- Press on a terminal and release on a header contact with an FPGA pin: that pin is bound. Works for every
  breadboard part, the button and the switch included.
- Press on a button or switch body: a part command, as now. Press on the body of any other breadboard
  part or on the empty area of any breadboard part's cell: a move. While moving, the part follows the
  pointer and the target cell is outlined. Release on a field cell: the part takes the cell; if another
  part held it, the two parts swap cells. Release outside the field or on the same cell: no change.
- A move writes `position` in `fpgasim.json` and does not start a build. No format change.
- A click on UART still opens its terminal tab.
- `window.__fpgasim`: `part(id).terminals` (role → point) and `cell(x, y)` (the center of a field cell
  in drawing area pixels); `parts()` entries get `position`.

## Non-goals

Moving built-in board parts; growing the field by dropping past its edge; touch gestures beyond what
pointer events give.

## Checks

The end-to-end test of decision 67 drags from the terminal; new end-to-end tests: a move, a swap, both
UART pins wired by dragging, a button pin wired by dragging while a body press still presses.
