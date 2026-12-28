// Lesson 9, practice 3: echo. The board sends each byte that came from the Mac
// straight back. LED0..LED5 show the lower 6 bits of the last byte.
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
        .start (rx_valid),          // a byte was received: send it at once
        .data  (rx_data),
        .tx    (uart_tx),
        .busy  ()                   // the output is not needed: we leave it empty
    );

    assign led = ~rx_data[5:0];
endmodule
