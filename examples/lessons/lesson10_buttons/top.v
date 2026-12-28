// Lesson 10, task "Color with buttons" (answer key): S1 is the next color in the cycle
// (R Y G C B M W), S2 is the brightness 1 → 2 → 3 → 4 → 1 (40, 80, 120, 160).
// After flashing: red, brightness 1.
module top #(
    parameter integer CLK_HZ = 27_000_000,  // clk frequency
    parameter integer DB_HZ  = 100          // button sampling, times a second; the testbench sets more
) (
    input  wire clk,            // 27 MHz, pin 4
    input  wire btn_s1,         // button S1, pin 88: next color
    input  wire btn_s2,         // button S2, pin 87: brightness
    output wire ws2812          // WS2812 data line, pin 79
);
    // ---------- Buttons: as in lessons 7-8 ----------
    // Button polarity: "pressed = 1" (checked on the board, PULL_MODE=DOWN in top.cst).
    localparam PRESSED = 1'b1;
    wire s1_in = (btn_s1 == PRESSED);
    wire s2_in = (btn_s2 == PRESSED);

    reg s1_meta = 1'b0, s1_sync = 1'b0;
    reg s2_meta = 1'b0, s2_sync = 1'b0;

    always @(posedge clk) begin
        s1_meta <= s1_in;
        s1_sync <= s1_meta;
        s2_meta <= s2_in;
        s2_sync <= s2_meta;
    end

    localparam integer DB_LAST = CLK_HZ / DB_HZ - 1;    // 269 999 → 19 bits
    reg  [18:0] db_div = 19'd0;
    wire        db_tick = (db_div == DB_LAST);

    always @(posedge clk) begin
        if (db_tick) db_div <= 19'd0;
        else         db_div <= db_div + 1'b1;
    end

    reg s1_db = 1'b0, s2_db = 1'b0, s1_prev = 1'b0, s2_prev = 1'b0;

    always @(posedge clk) begin
        if (db_tick) begin
            s1_db <= s1_sync;
            s2_db <= s2_sync;
        end
        s1_prev <= s1_db;
        s2_prev <= s2_db;
    end

    wire s1_press = s1_db & ~s1_prev;
    wire s2_press = s2_db & ~s2_prev;

    // ---------- Color and brightness ----------
    reg [2:0] c     = 3'd0;     // color number 0..6
    reg [1:0] level = 2'd0;     // brightness 0..3 (1..4 for the user)

    always @(posedge clk) begin
        if (s1_press) c <= (c == 3'd6) ? 3'd0 : c + 1'b1;    // around the cycle
        if (s2_press) level <= level + 1'b1;                 // 3 → 0 by itself: 2 bits
    end

    wire [7:0] bright = (level + 1'b1) * 8'd40;              // 40, 80, 120, 160

    reg [2:0] mask;             // NOT a register: {red, green, blue}

    always @(*) begin
        case (c)
            3'd0:    mask = 3'b100;     // red
            3'd1:    mask = 3'b110;     // yellow
            3'd2:    mask = 3'b010;     // green
            3'd3:    mask = 3'b011;     // cyan
            3'd4:    mask = 3'b001;     // blue
            3'd5:    mask = 3'b101;     // magenta
            3'd6:    mask = 3'b111;     // white
            default: mask = 3'b000;
        endcase
    end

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
