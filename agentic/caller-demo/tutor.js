// The "Verilog tutor" page: a few exercises with a mistake in each, an editor and the state the assistant reads.
// The page builds and simulates nothing itself: its assistant asks the FPGA SIM lab, another site's agent network.

const CONSTRAINTS_HEAD = `IO_LOC "led[0]" 15;
IO_LOC "led[1]" 16;
IO_LOC "led[2]" 17;
IO_LOC "led[3]" 18;
IO_LOC "led[4]" 19;
IO_LOC "led[5]" 20;
`;

/**
 * The exercises and the visitor's text, with one method per operation: the page's buttons and the assistant's
 * actions call the same methods.
 */
export class Tutor {
  static EXERCISES = [
    {
      id: "blink",
      title: "Blink once a second",
      task: "LED 0 must blink at 1 Hz: on for half a second, off for half a second. The other LEDs stay off. The board's clock is 27 MHz, and an LED is lit when its pin is 0.",
      ask: "Does led[0] blink at 1 Hz? Simulate 2000 ms.",
      top: `module top (
    input  wire       clk,
    output wire [5:0] led
);
    localparam integer CLK_HZ = 27_000_000;

    reg [24:0] count = 0;
    reg        on = 0;

    always @(posedge clk) begin
        if (count == CLK_HZ / 4 - 1) begin
            count <= 0;
            on    <= ~on;
        end else begin
            count <= count + 1'b1;
        end
    end

    assign led = {5'b11111, ~on};
endmodule
`,
      cst: `IO_LOC "clk" 4;\n${CONSTRAINTS_HEAD}`,
    },
    {
      id: "button",
      title: "Light while the button is held",
      task: "LED 0 must be lit only while button S1 is held. The other LEDs stay off. The button gives 1 while it is held, and an LED is lit when its pin is 0.",
      ask: "Is led[0] at 0 only while s1 is held? Simulate 4 ms, press s1 at 1 ms for 1 ms.",
      top: `module top (
    input  wire       s1,
    output wire [5:0] led
);
    assign led[0]   = s1;
    assign led[5:1] = 5'b11111;
endmodule
`,
      cst: `IO_LOC "s1" 88;\nIO_PORT "s1" IO_TYPE=LVCMOS33 PULL_MODE=DOWN;\n${CONSTRAINTS_HEAD}`,
    },
  ];

  static MAX_CODE = 16000;

  constructor() {
    // The visitor's text of each exercise and the text that the last setCode() replaced.
    this.texts = new Map(Tutor.EXERCISES.map((e) => [e.id, { code: e.top, previous: null }]));
    this.exercise = Tutor.EXERCISES[0];
    this.changed = () => {};
  }

  get text() {
    return this.texts.get(this.exercise.id);
  }

  /**
   * What the assistant reads: the exercise, the visitor's text and the question for the lab.
   */
  getState() {
    const { id, title, task, ask, cst } = this.exercise;
    return {
      exercise: { id, title, task },
      exercises: Tutor.EXERCISES.map((e) => ({ id: e.id, title: e.title })),
      files: [
        { path: "top.v", content: this.text.code },
        { path: "top.cst", content: cst },
      ],
      question_for_the_lab: ask,
      lab_page: Tutor.LAB_PAGE,
    };
  }

  /**
   * Open an exercise. The visitor's text of each exercise is kept.
   */
  open(id) {
    const exercise = Tutor.EXERCISES.find((e) => e.id === id);
    if (!exercise) return { ok: false, reason: `No exercise "${id}"` };
    this.exercise = exercise;
    this.changed();
    return { ok: true, ...this.getState() };
  }

  /**
   * Replace top.v. The text before it can be taken back by undo().
   */
  setCode(code) {
    if (typeof code !== "string" || !code.trim()) return { ok: false, reason: "The code is empty" };
    if (code.length > Tutor.MAX_CODE) return { ok: false, reason: `The code is longer than ${Tutor.MAX_CODE} characters` };
    this.texts.set(this.exercise.id, { code, previous: this.text.code });
    this.changed();
    return { ok: true, files: this.getState().files };
  }

  /**
   * Take back the last setCode() of the open exercise. A second undo() brings its text back, with later edits.
   */
  undo() {
    const { code, previous } = this.text;
    if (previous === null) return { ok: false, reason: "Nothing to undo" };
    this.texts.set(this.exercise.id, { code: previous, previous: code });
    this.changed();
    return { ok: true, ...this.getState() };
  }

  /**
   * Connect the tutor to the page's elements.
   */
  mount(root) {
    const list = root.querySelector("#exercises");
    const code = root.querySelector("#code");
    const undo = root.querySelector("#undo");
    for (const { id, title } of Tutor.EXERCISES) {
      const button = root.createElement("button");
      button.type = "button";
      button.textContent = title;
      button.dataset.exercise = id;
      button.addEventListener("click", () => this.open(id));
      list.append(button);
    }
    code.addEventListener("input", () => {
      this.text.code = code.value;
    });
    undo.addEventListener("click", () => this.undo());
    root.querySelector("#restart").addEventListener("click", () => this.setCode(this.exercise.top));
    this.changed = () => {
      root.querySelector("#title").textContent = this.exercise.title;
      root.querySelector("#task").textContent = this.exercise.task;
      code.value = this.text.code;
      undo.disabled = this.text.previous === null;
      for (const button of list.children) {
        button.setAttribute("aria-pressed", String(button.dataset.exercise === this.exercise.id));
      }
    };
    this.changed();
  }

  /** The lab's page for visitors. The build writes the address (decision 173). */
  static LAB_PAGE = "__LAB_ORIGIN__/";
}

export const tutor = new Tutor();
if (typeof window !== "undefined") tutor.mount(document);
