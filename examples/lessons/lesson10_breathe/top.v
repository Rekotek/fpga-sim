// Lesson 10, practice 4: color "breathing". The brightness v smoothly rises and falls
// (the IN/OUT state machine from lesson 8), gamma 2, a square, makes it look smoother
// (★ from lesson 8). On each new breath in, the color changes: R → Y → G → C → B → M.
module top #(
    parameter integer CLK_HZ  = 27_000_000, // clk frequency
    parameter integer STEP_HZ = 256         // brightness steps per second; the testbench sets more
) (
    input  wire clk,            // 27 MHz, pin 4
    output wire ws2812          // WS2812 data line, pin 79
);
    // ---------- Timer: a tick 256 times a second (lesson 8) ----------
    localparam integer LAST = CLK_HZ / STEP_HZ - 1;  // 105 467 → 17 bits
    reg  [16:0] div = 17'd0;
    wire        tick = (div == LAST);

    always @(posedge clk) begin
        if (tick) div <= 17'd0;
        else      div <= div + 1'b1;
    end

    // ---------- IN/OUT state machine (lesson 8) + the color number ----------
    localparam S_UP   = 1'b0,   // breathing in: brighter
               S_DOWN = 1'b1;   // breathing out: dimmer

    reg       state = S_UP;
    reg       next;             // NOT a register: assigned in always @(*)
    reg [7:0] v = 8'd0;         // brightness before the gamma: 0..255
    reg [2:0] c = 3'd0;         // color number: 0..5

    always @(*) begin
        next = state;
        case (state)
            S_UP:    if (v == 8'd255) next = S_DOWN;
            S_DOWN:  if (v == 8'd0)   next = S_UP;
            default: next = S_UP;
        endcase
    end

    always @(posedge clk) begin
        if (tick) begin
            state <= next;
            if (next == S_UP) v <= v + 1'b1;
            else              v <= v - 1'b1;
            if (state == S_DOWN && next == S_UP)          // the bottom: a new breath in begins
                c <= (c == 3'd5) ? 3'd0 : c + 1'b1;       // 6 colors in a cycle
        end
    end

    // ---------- Gamma 2 and brightness no more than 127 ----------
    wire [15:0] sq = v * v;     // 0..65 025
    wire [7:0]  vg = sq[15:9];  // divide by 512: 0..127

    // Color by its number: which channels are on {red, green, blue}.
    reg [2:0] mask;             // NOT a register: a table

    always @(*) begin
        case (c)
            3'd0:    mask = 3'b100;     // red
            3'd1:    mask = 3'b110;     // yellow
            3'd2:    mask = 3'b010;     // green
            3'd3:    mask = 3'b011;     // cyan
            3'd4:    mask = 3'b001;     // blue
            3'd5:    mask = 3'b101;     // magenta
            default: mask = 3'b000;
        endcase
    end

    ws2812_tx #(.CLK_HZ(CLK_HZ)) led0 (
        .clk   (clk),
        .start (1'b1),
        .r     (mask[2] ? vg : 8'd0),
        .g     (mask[1] ? vg : 8'd0),
        .b     (mask[0] ? vg : 8'd0),
        .dout  (ws2812),
        .busy  ()
    );
endmodule
