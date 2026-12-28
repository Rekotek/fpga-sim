// Lesson 4: three LEDs blink at different rates: 1, 2 and 5 times a second.
// Three independent counters work at the same time: they are three separate circuits.
module top #(
    parameter integer CLK_HZ = 27_000_000   // clk frequency; the testbench sets a lower one
) (
    input  wire       clk,   // 27 MHz, pin 4
    output wire [2:0] led    // LED0..LED2, pins 15..17, lit at 0
);
    // Half a period of blinking at F Hz: CLK_HZ / (2 * F) clocks.
    localparam integer HALF0 = CLK_HZ / 2  - 1;   // 1 Hz: 13 499 999 → 24 bits
    localparam integer HALF1 = CLK_HZ / 4  - 1;   // 2 Hz:  6 749 999 → 23 bits
    localparam integer HALF2 = CLK_HZ / 10 - 1;   // 5 Hz:  2 699 999 → 22 bits

    reg [23:0] cnt0 = 24'd0;
    reg [22:0] cnt1 = 23'd0;
    reg [21:0] cnt2 = 22'd0;
    reg [2:0]  state = 3'b000;   // 1 = the LED must be lit

    // Counter for LED0
    always @(posedge clk) begin
        if (cnt0 == HALF0) begin
            cnt0     <= 24'd0;
            state[0] <= ~state[0];
        end else begin
            cnt0 <= cnt0 + 1'b1;
        end
    end

    // Counter for LED1
    always @(posedge clk) begin
        if (cnt1 == HALF1) begin
            cnt1     <= 23'd0;
            state[1] <= ~state[1];
        end else begin
            cnt1 <= cnt1 + 1'b1;
        end
    end

    // Counter for LED2
    always @(posedge clk) begin
        if (cnt2 == HALF2) begin
            cnt2     <= 22'd0;
            state[2] <= ~state[2];
        end else begin
            cnt2 <= cnt2 + 1'b1;
        end
    end

    assign led = ~state;   // the LEDs light at zero
endmodule
