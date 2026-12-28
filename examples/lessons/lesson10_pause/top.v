// Lesson 10, task "Color with buttons", variant ★ (answer key): the rainbow of practice 2,
// button S1 stops and starts the change of hue again.
module top #(
    parameter integer CLK_HZ  = 27_000_000, // clk frequency
    parameter integer STEP_HZ = 64,         // hue steps per second; the testbench sets more
    parameter integer DB_HZ   = 100         // button sampling, times a second; the testbench sets more
) (
    input  wire clk,            // 27 MHz, pin 4
    input  wire btn_s1,         // button S1, pin 88: stop / start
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

    // ---------- Button S1: synchronizer, debouncer, edge (lesson 6) ----------
    localparam PRESSED = 1'b1;          // "pressed = 1", checked on the board
    wire s1_in = (btn_s1 == PRESSED);

    reg s1_meta = 1'b0, s1_sync = 1'b0;

    always @(posedge clk) begin
        s1_meta <= s1_in;
        s1_sync <= s1_meta;
    end

    localparam integer DB_LAST = CLK_HZ / DB_HZ - 1;    // 269 999 → 19 bits
    reg  [18:0] db_div = 19'd0;
    wire        db_tick = (db_div == DB_LAST);

    always @(posedge clk) begin
        if (db_tick) db_div <= 19'd0;
        else         db_div <= db_div + 1'b1;
    end

    reg s1_db = 1'b0, s1_prev = 1'b0;

    always @(posedge clk) begin
        if (db_tick) s1_db <= s1_sync;
        s1_prev <= s1_db;
    end

    wire s1_press = s1_db & ~s1_prev;

    // ---------- Hue: a step on the tick if run = 1 ----------
    reg       run = 1'b1;               // 1 = the rainbow runs
    reg [7:0] hue = 8'd0;               // hue: 0 is red, 85 green, 170 blue

    always @(posedge clk) begin
        if (s1_press)    run <= ~run;           // each press is a stop or a start
        if (tick && run) hue <= hue + 1'b1;     // 255 → 0: around the cycle
    end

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
