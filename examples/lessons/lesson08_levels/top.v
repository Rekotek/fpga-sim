// Lesson 8, practice 1: six LEDs with different constant brightness.
// PWM = a free-running counter + a comparison: pwm = (cnt < duty).
// Each next LED gets half the "lit" share of the previous one.
module top (
    input  wire       clk,      // 27 MHz, pin 4
    output wire [5:0] led       // LED0..LED5, pins 15..20, lit at 0
);
    // PWM counter: 8 bits, counts 0, 1, …, 255, 0, 1, … without stopping.
    // PWM period = 256 clocks: 27 000 000 / 256 ≈ 105 kHz.
    reg [7:0] cnt = 8'd0;

    always @(posedge clk)
        cnt <= cnt + 1'b1;          // after 255 it goes to 0 by itself

    // Duty cycle of each LED: how many clocks out of 256 it is lit.
    localparam [7:0] D0 = 8'd255,   // 255/256 ≈ 100 %
                     D1 = 8'd128,   // 50 %
                     D2 = 8'd64,    // 25 %
                     D3 = 8'd32,    // 12,5 %
                     D4 = 8'd16,    // 6,25 %
                     D5 = 8'd8;     // 3,125 %

    // Comparators: 1 ("lit") while the counter is below the threshold.
    wire [5:0] pwm = { cnt < D5, cnt < D4, cnt < D3,
                       cnt < D2, cnt < D1, cnt < D0 };

    assign led = ~pwm;              // the LEDs light at zero
endmodule
