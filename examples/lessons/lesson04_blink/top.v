// Lesson 4: blink. LED0 blinks once a second: lit for 0.5 s, off for 0.5 s.
// The circuit: 24 counter flip-flops + a "+1" adder + a comparison + 1 state flip-flop.
module top #(
    parameter integer CLK_HZ = 27_000_000   // clk frequency; the testbench sets a lower one
) (
    input  wire clk,     // 27 MHz, pin 4
    output wire led0     // LED0, pin 15, lit at 0
);
    // 0.5 s = CLK_HZ / 2 clocks; we count from 0, so up to CLK_HZ / 2 - 1.
    localparam integer HALF = CLK_HZ / 2 - 1;   // 13 499 999 at 27 MHz

    // 13 499 999 < 2^24 = 16 777 216, so 24 bits are enough.
    reg [23:0] cnt   = 24'd0;   // clock counter: 24 flip-flops
    reg        state = 1'b0;    // 1 = the LED must be lit

    always @(posedge clk) begin
        if (cnt == HALF) begin
            cnt   <= 24'd0;     // reached the end: start again...
            state <= ~state;    // ...and toggle the LED
        end else begin
            cnt <= cnt + 1'b1;  // otherwise add 1
        end
    end

    assign led0 = ~state;       // the LED lights at zero
endmodule
