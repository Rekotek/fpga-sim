// Lesson 6, step 3: a counter of S1 presses with debouncing and a synchronous reset from S2.
// S1 → synchronizer → sampling every 10 ms → edge detector → counter +1.
// S2 → synchronizer → counter reset to 0 (while S2 is pressed, the counter stays at 0).
module top #(
    parameter integer CLK_HZ = 27_000_000   // clk frequency; the testbench sets a lower one
) (
    input  wire       clk,      // 27 MHz, pin 4
    input  wire       btn_s1,   // button S1, pin 88: +1
    input  wire       btn_s2,   // button S2, pin 87: reset
    output wire [5:0] led       // LED0..LED5, pins 15..20, lit at 0
);
    // Button polarity: "pressed = 1" (checked on the board, PULL_MODE=DOWN in top.cst).
    // If another board turns out to be "pressed = 0", change 1'b1 to 1'b0 here, and that is all.
    localparam PRESSED = 1'b1;
    wire s1_in = (btn_s1 == PRESSED);        // 1 = pressed, with either polarity
    wire s2_in = (btn_s2 == PRESSED);

    // Synchronizers: two flip-flops for each button.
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
    wire        db_tick = (db_div == DB_LAST);       // 1 for one clock every 10 ms

    always @(posedge clk) begin
        if (db_tick) db_div <= 19'd0;
        else         db_div <= db_div + 1'b1;
    end

    // Debouncing: we look at the button only on the tick, every 10 ms.
    reg s1_db = 1'b0;

    always @(posedge clk)
        if (db_tick) s1_db <= s1_sync;

    // The edge detector now works on the clean signal s1_db.
    reg  s1_prev = 1'b0;
    wire s1_press = s1_db & ~s1_prev;        // 1 for exactly one clock after a press

    always @(posedge clk)
        s1_prev <= s1_db;

    // Press counter with a synchronous reset: the reset has priority, so it is checked first.
    // Bounce of S2 does no harm: resetting to 0 five times in a row is the same as once.
    reg [5:0] cnt = 6'd0;

    always @(posedge clk) begin
        if (s2_sync)       cnt <= 6'd0;
        else if (s1_press) cnt <= cnt + 1'b1;
    end

    assign led = ~cnt;   // LED0 is the lowest bit; the LEDs light at zero
endmodule
