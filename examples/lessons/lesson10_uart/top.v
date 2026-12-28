// Lesson 10, practice 3: the WS2812 color from the Mac keyboard over UART.
// The letters r g b y c m w choose the color, the digits 0..9 the brightness (0 turns it off).
// The echo is as in lesson 9: what you type is visible in picocom.
// Three modules without a single change: uart_rx, uart_tx (lesson 9) and ws2812_tx.
module top #(
    parameter integer CLK_HZ = 27_000_000,  // clk frequency
    parameter integer BAUD   = 115_200      // UART speed
) (
    input  wire       clk,      // 27 MHz, pin 4
    input  wire       uart_rx,  // UART: from the Mac through BL616 to the FPGA, pin 70
    output wire       uart_tx,  // UART: from the FPGA to BL616 and on to the Mac, pin 69
    output wire       ws2812    // WS2812 data line, pin 79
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

    // Which channels are on: {red, green, blue}. After flashing: white.
    reg [2:0] mask  = 3'b111;
    // Brightness 0..9. After flashing: 1 (dim, but you can see the circuit is alive).
    reg [3:0] level = 4'd1;

    always @(posedge clk) begin
        if (rx_valid) begin                     // a command: once per byte
            case (rx_data)
                "r":     mask <= 3'b100;        // red
                "g":     mask <= 3'b010;        // green
                "b":     mask <= 3'b001;        // blue
                "y":     mask <= 3'b110;        // yellow = red + green
                "c":     mask <= 3'b011;        // cyan = green + blue
                "m":     mask <= 3'b101;        // magenta = red + blue
                "w":     mask <= 3'b111;        // white = all three
                default: if (rx_data >= "0" && rx_data <= "9")
                             level <= rx_data[3:0];   // a digit: the lower 4 bits of the code
            endcase
        end
    end

    wire [7:0] bright = level * 8'd28;          // 0, 28, …, 252 (as in the lesson 9 task)

    ws2812_tx #(.CLK_HZ(CLK_HZ)) led0 (
        .clk   (clk),
        .start (1'b1),
        .r     (mask[2] ? bright : 8'd0),
        .g     (mask[1] ? bright : 8'd0),
        .b     (mask[0] ? bright : 8'd0),
        .dout  (ws2812),
        .busy  ()
    );
endmodule
