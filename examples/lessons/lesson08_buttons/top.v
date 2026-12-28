// Lesson 8, practice 2: brightness of LED0 with buttons. S1 is brighter, S2 is dimmer.
// 16 brightness levels (0..15); at the ends the level does not change (saturation).
// LED1..LED4 show the level number in binary.
module top #(
    parameter integer CLK_HZ = 27_000_000   // clk frequency; the testbench sets a lower one
) (
    input  wire       clk,      // 27 MHz, pin 4
    input  wire       btn_s1,   // button S1, pin 88: brighter
    input  wire       btn_s2,   // button S2, pin 87: dimmer
    output wire [5:0] led       // LED0..LED5, pins 15..20, lit at 0
);
    // ---------- Input: the buttons, as in lesson 7 (the lock) ----------
    // Button polarity: "pressed = 1", checked on the board.
    localparam PRESSED = 1'b1;
    wire s1_in = (btn_s1 == PRESSED);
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

    // Debouncing divider: a tick every 10 ms, one for both buttons.
    localparam integer DB_LAST = CLK_HZ / 100 - 1;   // 269 999 → 19 bits
    reg  [18:0] db_div = 19'd0;
    wire        db_tick = (db_div == DB_LAST);

    always @(posedge clk) begin
        if (db_tick) db_div <= 19'd0;
        else         db_div <= db_div + 1'b1;
    end

    // Debouncing and edge detectors: s1_press and s2_press are "ticks from the buttons".
    reg s1_db = 1'b0, s2_db = 1'b0, s1_prev = 1'b0, s2_prev = 1'b0;

    always @(posedge clk) begin
        if (db_tick) begin
            s1_db <= s1_sync;
            s2_db <= s2_sync;
        end
        s1_prev <= s1_db;
        s2_prev <= s2_db;
    end

    wire s1_press = s1_db & ~s1_prev;
    wire s2_press = s2_db & ~s2_prev;

    // ---------- Brightness level ----------
    localparam [3:0] MAX = 4'd15;
    reg [3:0] level = 4'd8;               // after flashing: the middle

    always @(posedge clk) begin
        if (s1_press) begin
            if (level != MAX) level <= level + 1'b1;   // stay at 15
        end else if (s2_press) begin
            if (level != 4'd0) level <= level - 1'b1;  // stay at 0
        end
    end

    // Level → duty cycle: 0, 17, 34, …, 255 (15 × 17 = 255).
    wire [7:0] duty = level * 8'd17;

    // ---------- PWM: a counter + a comparator ----------
    reg [7:0] cnt = 8'd0;

    always @(posedge clk)
        cnt <= cnt + 1'b1;

    wire pwm = (cnt < duty);

    // LED0 is PWM, LED1..LED4 are the level number, LED5 is off.
    assign led = ~{1'b0, level, pwm};
endmodule
