// Lesson 6, step 1: a counter of S1 presses on six LEDs.
// Button → synchronizer (2 flip-flops) → edge detector → counter +1.
// No debouncing yet: we add it in session 2.
module top #(
    parameter integer CLK_HZ = 27_000_000   // clk frequency; the debouncer will need it
) (
    input  wire       clk,      // 27 MHz, pin 4
    input  wire       btn_s1,   // button S1, pin 88
    output wire [5:0] led       // LED0..LED5, pins 15..20, lit at 0
);
    // Button polarity: "pressed = 1" (checked on the board, PULL_MODE=DOWN in top.cst).
    // If another board turns out to be "pressed = 0", change 1'b1 to 1'b0 here, and that is all.
    localparam PRESSED = 1'b1;
    wire s1_in = (btn_s1 == PRESSED);        // 1 = pressed, with either polarity

    // Synchronizer: two flip-flops in a row. s1_meta can "hang",
    // s1_sync is already clean and lives on our clock.
    reg s1_meta = 1'b0, s1_sync = 1'b0;

    always @(posedge clk) begin
        s1_meta <= s1_in;
        s1_sync <= s1_meta;
    end

    // Edge detector: we remember the value from the previous clock.
    reg  s1_prev = 1'b0;
    wire s1_press = s1_sync & ~s1_prev;      // 1 for exactly one clock after a press

    always @(posedge clk)
        s1_prev <= s1_sync;

    // Press counter: +1 on each s1_press pulse.
    reg [5:0] cnt = 6'd0;

    always @(posedge clk)
        if (s1_press) cnt <= cnt + 1'b1;

    assign led = ~cnt;   // LED0 is the lowest bit; the LEDs light at zero
endmodule
