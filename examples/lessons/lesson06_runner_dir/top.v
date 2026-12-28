// Lesson 6, "Turn around" task: the running light from lesson 5 with two buttons.
// S1 turns the light around (on a press), S2 resets: the light is on LED0 and runs toward LED5.
module top #(
    parameter integer CLK_HZ = 27_000_000   // clk frequency; the testbench sets a lower one
) (
    input  wire       clk,      // 27 MHz, pin 4
    input  wire       btn_s1,   // button S1, pin 88: turn around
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

    // Running light divider: 8 steps a second (as in lesson 5).
    localparam integer LAST = CLK_HZ / 8 - 1;        // 3 374 999 → 22 bits
    reg  [21:0] div = 22'd0;
    wire        tick = (div == LAST);

    always @(posedge clk) begin
        if (tick) div <= 22'd0;
        else      div <= div + 1'b1;
    end

    // Direction: 0 is toward LED5, 1 is toward LED0. Each press of S1 reverses it.
    reg dir = 1'b0;

    always @(posedge clk) begin
        if (s2_sync)       dir <= 1'b0;
        else if (s1_press) dir <= ~dir;
    end

    // A ring of 6 flip-flops, turning in the direction dir.
    reg [5:0] sr = 6'b000001;

    always @(posedge clk) begin
        if (s2_sync)
            sr <= 6'b000001;
        else if (tick) begin
            if (dir == 1'b0) sr <= {sr[4:0], sr[5]};   // toward LED5
            else             sr <= {sr[0], sr[5:1]};   // toward LED0
        end
    end

    assign led = ~sr;   // the LEDs light at zero
endmodule
