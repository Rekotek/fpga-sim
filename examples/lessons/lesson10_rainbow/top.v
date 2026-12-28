// Lesson 10, practice 2: a rainbow. The hue (0..255) grows on a timer,
// the "color wheel" formula turns it into R, G, B: red → green →
// blue → red again. A full cycle is 256 steps, 64 steps a second: 4 s.
module top #(
    parameter integer CLK_HZ  = 27_000_000, // clk frequency
    parameter integer STEP_HZ = 64          // hue steps per second; the testbench sets more
) (
    input  wire clk,            // 27 MHz, pin 4
    output wire ws2812          // WS2812 data line, pin 79
);
    // ---------- Step timer: a tick 64 times a second ----------
    localparam integer STEP_LAST = CLK_HZ / STEP_HZ - 1;    // 421 874 → 19 bits
    reg  [18:0] div = 19'd0;
    wire        tick = (div == STEP_LAST);

    always @(posedge clk) begin
        if (tick) div <= 19'd0;
        else      div <= div + 1'b1;
    end

    reg [7:0] hue = 8'd0;               // hue: 0 is red, 85 green, 170 blue

    always @(posedge clk)
        if (tick) hue <= hue + 1'b1;    // 255 → 0: around the cycle

    // ---------- Color wheel: three segments of 85 steps ----------
    reg [7:0] h;                        // NOT a register: the step inside a segment 0..85
    reg [7:0] r_full, g_full, b_full;   // NOT registers: the color at full brightness

    always @(*) begin
        h = 8'd0;  r_full = 8'd0;  g_full = 8'd0;  b_full = 8'd0;
        if (hue < 8'd85) begin                  // red → green
            h      = hue;
            r_full = 8'd255 - h * 8'd3;
            g_full = h * 8'd3;
        end else if (hue < 8'd170) begin        // green → blue
            h      = hue - 8'd85;
            g_full = 8'd255 - h * 8'd3;
            b_full = h * 8'd3;
        end else begin                          // blue → red
            h      = hue - 8'd170;
            b_full = 8'd255 - h * 8'd3;
            r_full = h * 8'd3;
        end
    end

    // Brightness: divide by 4 with a shift (no more than 63 of 255). ⚠️ Check on the board.
    ws2812_tx #(.CLK_HZ(CLK_HZ)) led0 (
        .clk   (clk),
        .start (1'b1),
        .r     (r_full >> 2),
        .g     (g_full >> 2),
        .b     (b_full >> 2),
        .dout  (ws2812),
        .busy  ()
    );
endmodule
