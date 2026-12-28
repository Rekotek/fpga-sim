// Lesson 9, task "Brightness from the Mac" (answer key): digits 0..9 from the keyboard set
// the brightness of LED0 (PWM from lesson 8), LED1..LED4 show the level. The echo is as in practice 4.
module top #(
    parameter integer CLK_HZ = 27_000_000,  // clk frequency; the testbench sets a lower one
    parameter integer BAUD   = 115_200      // UART speed; the testbench sets a lower one
) (
    input  wire       clk,      // 27 MHz, pin 4
    input  wire       uart_rx,  // UART: from the Mac through BL616 to the FPGA, pin 70
    output wire       uart_tx,  // UART: from the FPGA to BL616 and on to the Mac, pin 69
    output wire [5:0] led       // LED0..LED5, pins 15..20, lit at 0
);
    wire [7:0] rx_data;
    wire       rx_valid;

    uart_rx #(.CLK_HZ(CLK_HZ), .BAUD(BAUD)) rx0 (
        .clk   (clk),
        .rx    (uart_rx),
        .data  (rx_data),
        .valid (rx_valid)
    );

    uart_tx #(.CLK_HZ(CLK_HZ), .BAUD(BAUD)) tx0 (
        .clk   (clk),
        .start (rx_valid),          // echo
        .data  (rx_data),
        .tx    (uart_tx),
        .busy  ()
    );

    // Brightness level 0..9. The codes of the digits "0".."9" are 0x30..0x39:
    // the lower 4 bits of the code are the digit itself.
    reg [3:0] level = 4'd0;

    always @(posedge clk)
        if (rx_valid && rx_data >= "0" && rx_data <= "9")
            level <= rx_data[3:0];

    wire [7:0] duty = level * 8'd28;        // 0, 28, …, 252 (9 × 28 = 252)

    // PWM from lesson 8: a counter + a comparator.
    reg [7:0] cnt = 8'd0;

    always @(posedge clk)
        cnt <= cnt + 1'b1;

    wire pwm = (cnt < duty);

    assign led = ~{1'b0, level, pwm};
endmodule
