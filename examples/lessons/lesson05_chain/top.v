// Lesson 5: a chain of three flip-flops (the "<= versus =" experiment).
// Button S1 → q1 → q2 → q3, a shift twice a second. q1..q3 are shown on LED0..LED2.
// Hold S1 for half a second: the light runs LED0 → LED1 → LED2.
module top #(
    parameter integer CLK_HZ = 27_000_000   // clk frequency; the testbench sets a lower one
) (
    input  wire       clk,      // 27 MHz, pin 4
    input  wire       btn_s1,   // button S1, pin 88, pressed = 1
    output wire [2:0] led       // LED0..LED2, pins 15..17, lit at 0
);
    // Divider: a tick every 0.5 s. We count 0..LAST, that is CLK_HZ / 2 clocks.
    localparam integer LAST = CLK_HZ / 2 - 1;   // 13 499 999 at 27 MHz → 24 bits

    reg  [23:0] div = 24'd0;
    wire        tick = (div == LAST);           // 1 for exactly one clock in 13.5 million

    always @(posedge clk) begin
        if (tick) div <= 24'd0;
        else      div <= div + 1'b1;
    end

    // The chain: on every tick each flip-flop takes the value of its left neighbor.
    reg q1 = 1'b0, q2 = 1'b0, q3 = 1'b0;

    always @(posedge clk) begin
        if (tick) begin
            q1 <= btn_s1;
            q2 <= q1;
            q3 <= q2;
        end
    end

    assign led = ~{q3, q2, q1};   // led[0] = q1; the LEDs light at zero
endmodule
