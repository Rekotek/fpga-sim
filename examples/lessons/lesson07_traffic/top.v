// Lesson 7, practice 1: a traffic light, a finite state machine of five states.
// Red 3 s → red+yellow 1 s → green 3 s → green blinks 2 s → yellow 1 s → …
// S2 is a synchronous reset: the light starts from red.
module top #(
    parameter integer CLK_HZ = 27_000_000   // clk frequency; the testbench sets a lower one
) (
    input  wire       clk,      // 27 MHz, pin 4
    input  wire       btn_s2,   // button S2, pin 87: reset
    output wire [5:0] led       // LED0..LED5, pins 15..20, lit at 0
);
    // Button polarity: "pressed = 1", checked on the board.
    localparam PRESSED = 1'b1;
    wire s2_in = (btn_s2 == PRESSED);

    // Synchronizer of the reset button (lesson 6). The reset needs no debouncing.
    reg s2_meta = 1'b0, s2_sync = 1'b0;

    always @(posedge clk) begin
        s2_meta <= s2_in;
        s2_sync <= s2_meta;
    end

    // Divider: a tick every second. In the first half of each second half = 1.
    localparam integer SEC_LAST = CLK_HZ - 1;        // 26 999 999
                                                     // < 2^25 = 33 554 432 → 25 bits
    localparam integer HALF     = CLK_HZ / 2;        // 13 500 000 clocks = 0.5 s
    reg  [24:0] div = 25'd0;
    wire        sec_tick = (div == SEC_LAST);
    wire        half     = (div < HALF);             // 1 in the first half second

    always @(posedge clk) begin
        if (sec_tick || s2_sync) div <= 25'd0;   // reset: the second starts over too
        else                     div <= div + 1'b1;
    end

    // States of the machine: names instead of numbers. Five states: 3 bits.
    localparam [2:0] S_RED     = 3'd0,   // red
                     S_RED_YEL = 3'd1,   // red + yellow
                     S_GREEN   = 3'd2,   // green
                     S_BLINK   = 3'd3,   // green blinks
                     S_YELLOW  = 3'd4;   // yellow

    // Phase durations in seconds. The longest is 3 s: 2 bits are enough for the timer sec.
    localparam [1:0] T_RED     = 2'd3,
                     T_RED_YEL = 2'd1,
                     T_GREEN   = 2'd3,
                     T_BLINK   = 2'd2,
                     T_YELLOW  = 2'd1;

    reg  [2:0] state = S_RED;   // state register: the memory of the machine
    reg  [2:0] next;            // next state: a wire from always @(*)
    reg  [1:0] sec = 2'd0;      // how many seconds have passed in the current phase
    reg  [1:0] dur;             // how many seconds the current phase lasts
    reg  [2:0] light;           // {green, yellow, red}, 1 = lit

    // Outputs of the machine: what is lit and how long the phase lasts.
    always @(*) begin
        case (state)
            S_RED:     begin light = 3'b001;           dur = T_RED;     end
            S_RED_YEL: begin light = 3'b011;           dur = T_RED_YEL; end
            S_GREEN:   begin light = 3'b100;           dur = T_GREEN;   end
            S_BLINK:   begin light = {half, 2'b00};    dur = T_BLINK;   end
            S_YELLOW:  begin light = 3'b010;           dur = T_YELLOW;  end
            default:   begin light = 3'b001;           dur = T_RED;     end
        endcase
    end

    wire phase_end = sec_tick && (sec == dur - 1'b1);   // the last second of the phase has passed

    // Transition logic: where we go from each state.
    always @(*) begin
        next = state;                       // by default we stay where we are
        case (state)
            S_RED:     if (phase_end) next = S_RED_YEL;
            S_RED_YEL: if (phase_end) next = S_GREEN;
            S_GREEN:   if (phase_end) next = S_BLINK;
            S_BLINK:   if (phase_end) next = S_YELLOW;
            S_YELLOW:  if (phase_end) next = S_RED;
            default:   next = S_RED;        // 5, 6, 7 are foreign values: go to red
        endcase
    end

    // State register and phase timer. The reset has priority.
    always @(posedge clk) begin
        if (s2_sync) begin
            state <= S_RED;
            sec   <= 2'd0;
        end else begin
            state <= next;
            if (next != state) sec <= 2'd0;          // a new phase: the timer starts from zero
            else if (sec_tick) sec <= sec + 1'b1;
        end
    end

    // LED0 is red, LED1 yellow, LED2 green; LED3..LED5 are off.
    assign led = ~{3'b000, light};
endmodule
