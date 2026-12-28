// Lesson 5: a running light on six LEDs.
// A shift register of 6 flip-flops closed in a ring: one "1" runs around.
// A step 8 times a second: the divider gives a tick, the register shifts only on the tick.
module top #(
    parameter integer CLK_HZ = 27_000_000   // clk frequency; the testbench sets a lower one
) (
    input  wire       clk,   // 27 MHz, pin 4
    output wire [5:0] led    // LED0..LED5, pins 15..20, lit at 0
);
    // Divider: a tick every 1/8 s. We count 0..LAST, that is CLK_HZ / 8 clocks.
    localparam integer LAST = CLK_HZ / 8 - 1;   // 3 374 999 at 27 MHz
                                                // 3 374 999 < 2^22 = 4 194 304 → 22 bits
    reg  [21:0] div = 22'd0;
    wire        tick = (div == LAST);           // 1 for exactly one clock in 3 375 000

    always @(posedge clk) begin
        if (tick) div <= 22'd0;
        else      div <= div + 1'b1;
    end

    // A register of 6 flip-flops. At start only LED0 is lit.
    reg [5:0] sr = 6'b000001;

    always @(posedge clk) begin
        if (tick)
            sr <= {sr[4:0], sr[5]};   // all bits one position to the left, sr[5] into sr[0]
    end

    assign led = ~sr;   // the LEDs light at zero
endmodule
