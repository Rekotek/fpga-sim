// Lesson 10, practice 1: one constant color on the WS2812 LED of the board.
// The transmitter ws2812_tx (the file ws2812_tx.v) sends the color again and again:
// a frame of 24 bits (≈ 31 µs) + a pause of 300 µs, about 3000 times a second.
module top #(
    parameter integer CLK_HZ = 27_000_000   // clk frequency
) (
    input  wire clk,            // 27 MHz, pin 4
    output wire ws2812          // WS2812 data line, pin 79
);
    // Color: orange, not at full brightness (255 may dazzle: ⚠️ check).
    localparam [7:0] RED   = 8'h40;
    localparam [7:0] GREEN = 8'h10;
    localparam [7:0] BLUE  = 8'h00;

    ws2812_tx #(.CLK_HZ(CLK_HZ)) led0 (
        .clk   (clk),
        .start (1'b1),          // always "send": a new frame right after the pause
        .r     (RED),
        .g     (GREEN),
        .b     (BLUE),
        .dout  (ws2812),
        .busy  ()               // not needed: start is always 1 anyway
    );
endmodule
