// Lesson 7, homework: a code lock on buttons S1 and S2.
// Code: S1, S2, S2, S1. Each correct press lights one more LED,
// a wrong one resets to the start. After the fourth correct press all six are lit: "open".
// Any press in the "open" state locks it again.
module top #(
    parameter integer CLK_HZ = 27_000_000   // clk frequency; the testbench sets a lower one
) (
    input  wire       clk,      // 27 MHz, pin 4
    input  wire       btn_s1,   // button S1, pin 88
    input  wire       btn_s2,   // button S2, pin 87
    output wire [5:0] led       // LED0..LED5, pins 15..20, lit at 0
);
    // ---------- Inputs: all from lesson 6, now for both buttons ----------
    // Button polarity: "pressed = 1", checked on the board.
    localparam PRESSED = 1'b1;
    wire s1_in = (btn_s1 == PRESSED);
    wire s2_in = (btn_s2 == PRESSED);

    // Synchronizers: two flip-flops per button.
    reg s1_meta = 1'b0, s1_sync = 1'b0;
    reg s2_meta = 1'b0, s2_sync = 1'b0;

    always @(posedge clk) begin
        s1_meta <= s1_in;
        s1_sync <= s1_meta;
        s2_meta <= s2_in;
        s2_sync <= s2_meta;
    end

    // Debouncing divider: a tick every 10 ms (100 times a second).
    localparam integer DB_LAST = CLK_HZ / 100 - 1;   // 269 999 at 27 MHz
                                                     // 269 999 < 2^19 = 524 288 → 19 bits
    reg  [18:0] db_div = 19'd0;
    wire        db_tick = (db_div == DB_LAST);

    always @(posedge clk) begin
        if (db_tick) db_div <= 19'd0;
        else         db_div <= db_div + 1'b1;
    end

    // Debouncing of both buttons on one shared tick.
    reg s1_db = 1'b0, s2_db = 1'b0;

    always @(posedge clk)
        if (db_tick) begin
            s1_db <= s1_sync;
            s2_db <= s2_sync;
        end

    // Edge detectors: "a tick from the button".
    reg  s1_prev = 1'b0, s2_prev = 1'b0;
    wire s1_press = s1_db & ~s1_prev;
    wire s2_press = s2_db & ~s2_prev;

    always @(posedge clk) begin
        s1_prev <= s1_db;
        s2_prev <= s2_db;
    end

    // ---------- Lock state machine ----------
    localparam [2:0] S_0    = 3'd0,   // nothing entered
                     S_1    = 3'd1,   // entered: S1
                     S_12   = 3'd2,   // entered: S1 S2
                     S_122  = 3'd3,   // entered: S1 S2 S2
                     S_OPEN = 3'd4;   // open

    reg [2:0] state = S_0;      // state register
    reg [2:0] next;             // next state

    // Transition logic. No press: we stay (the default line).
    always @(*) begin
        next = state;
        case (state)
            S_0: begin
                if (s1_press)      next = S_1;      // correct
                else if (s2_press) next = S_0;      // wrong: from the start
            end
            S_1: begin
                if (s2_press)      next = S_12;     // correct
                else if (s1_press) next = S_0;      // wrong
            end
            S_12: begin
                if (s2_press)      next = S_122;    // correct
                else if (s1_press) next = S_0;      // wrong
            end
            S_122: begin
                if (s1_press)      next = S_OPEN;   // correct: open!
                else if (s2_press) next = S_0;      // wrong
            end
            S_OPEN: begin
                if (s1_press || s2_press) next = S_0;   // any press locks it
            end
            default: next = S_0;                    // 5, 6, 7 are not our states
        endcase
        if (s1_press && s2_press) next = S_0;       // both at once is a mistake (the last assignment wins)
    end

    // State register: only "state <= next".
    always @(posedge clk)
        state <= next;

    // Outputs: how many LEDs are lit depends only on the state.
    reg [5:0] on;               // 1 = lit

    always @(*) begin
        case (state)
            S_0:     on = 6'b000000;
            S_1:     on = 6'b000001;
            S_12:    on = 6'b000011;
            S_122:   on = 6'b000111;
            S_OPEN:  on = 6'b111111;
            default: on = 6'b000000;
        endcase
    end

    assign led = ~on;   // the LEDs light at zero
endmodule
