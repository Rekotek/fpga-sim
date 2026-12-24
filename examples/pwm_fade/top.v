// Expected behavior: led[0] fades in and out smoothly; a full cycle takes 2.476 s.
// led[1] is always lit at 1/8 brightness, led[2..5] stay off. An LED is lit when its output is 0.
//
// PWM sets the brightness: the counter pwm counts from 0 to 255 (a period of 256 clock cycles, 105,469 Hz),
// and the LED is on while pwm is below level. The level changes by one every
// 131,072 clock cycles: from 0 to 255 and back to 0, 510 steps in a full cycle.
//
// Check numbers. After n clock cycles the level is tri(floor(n / 131072) mod 510),
// where tri(m) = m for m <= 255 and 510 - m otherwise; the brightness of led[0] is level / 256:
//   cycle  4,259,840 (step  32.5): brightness  32/256 = 0.125
//   cycle 16,842,752 (step 128.5): brightness 128/256 = 0.500
//   cycle 29,425,664 (step 224.5): brightness 224/256 = 0.875
//   cycle 50,135,040 (step 382.5): brightness 128/256 = 0.500 (the level is already falling)
// In 2.5 s of simulated time pin 16 (led[1]) toggles 527,343 times and is at 1
// for 7/8 of the time; pin 15 (led[0]) is at 1 for about half of the time.
module top (
    input  wire       clk,
    output wire [5:0] led
);
    reg [7:0]  pwm   = 0;
    reg [16:0] div   = 0;
    reg [7:0]  level = 0;
    reg        up    = 1'b1;

    always @(posedge clk) begin
        pwm <= pwm + 1'b1;
        div <= div + 1'b1;
        if (div == 17'h1FFFF) begin
            if (up) begin
                if (level == 8'd254) up <= 1'b0;
                level <= level + 1'b1;
            end else begin
                if (level == 8'd1) up <= 1'b1;
                level <= level - 1'b1;
            end
        end
    end

    wire fade = pwm < level;
    wire dim  = pwm < 8'd32;

    assign led = {4'b1111, ~dim, ~fade};
endmodule
