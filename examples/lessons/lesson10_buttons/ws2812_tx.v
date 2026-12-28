// Lesson 10: a WS2812 transmitter, one frame of 24 bits (G, R, B; highest bit first).
// A bit is coded by the length of the high level: "0" is a short pulse,
// "1" a long one. After 24 bits the line stays at 0 for at least 300 µs (reset):
// the LED latches the received color. On a start pulse it takes r, g, b.
// While a frame and the pause are going, busy = 1 and new start pulses are not accepted.
module ws2812_tx #(
    parameter integer CLK_HZ = 27_000_000   // clk frequency, a multiple of 1 MHz
) (
    input  wire       clk,
    input  wire       start,    // 1 for a clock (or all the time): "send the color"
    input  wire [7:0] r,        // red 0..255
    input  wire [7:0] g,        // green 0..255
    input  wire [7:0] b,        // blue 0..255
    output reg        dout = 1'b0,  // WS2812 data line: 0 when idle
    output wire       busy      // 1 while a frame and the pause are going
);
    // Durations in clocks: nanoseconds × (clocks per microsecond) / 1000.
    localparam integer MHZ      = CLK_HZ / 1_000_000;     // 27 clocks in 1 µs
    localparam integer T0H      = MHZ * 350 / 1000;       // "0": 9 clocks = 333 ns
    localparam integer T1H      = MHZ * 800 / 1000;       // "1": 21 clocks = 778 ns
    localparam integer BIT_LAST = MHZ * 1300 / 1000 - 1;  // a bit: 35 clocks = 1.3 µs
    localparam integer RES_LAST = MHZ * 300 - 1;          // pause: 8100 clocks = 300 µs

    localparam [1:0] S_IDLE  = 2'd0,    // wait for start
                     S_BIT   = 2'd1,    // 24 bits, highest first
                     S_RESET = 2'd2;    // the line at 0: the LED latches the color

    reg [1:0]  state = S_IDLE;
    reg [1:0]  next;            // NOT a register: assigned in always @(*)
    reg        line;            // NOT a register: what must be on the line now
    reg [12:0] div = 13'd0;     // timer: 0..BIT_LAST in a bit, 0..RES_LAST in the pause
    reg [4:0]  n   = 5'd0;      // bit number: 0..23
    reg [23:0] sr  = 24'd0;     // shift register: sr[23] is the bit on the line

    wire bit_end = (state == S_BIT)   && (div == BIT_LAST);   // the last clock of a bit
    wire res_end = (state == S_RESET) && (div == RES_LAST);   // the last clock of the pause

    // Block 1, combinational: where to go and what to put on the line.
    always @(*) begin
        next = state;
        line = 1'b0;                            // by default: 0
        case (state)
            S_IDLE:  if (start) next = S_BIT;
            S_BIT:   begin
                         // High level at the start of a bit: short for 0, long for 1.
                         line = (div < (sr[23] ? T1H : T0H));
                         if (bit_end && n == 5'd23) next = S_RESET;
                     end
            S_RESET: if (res_end) next = S_IDLE;
            default: next = S_IDLE;
        endcase
    end

    // Block 2, clocked.
    always @(posedge clk) begin
        state <= next;
        dout  <= line;                          // the output comes from a flip-flop: no glitches

        if (next != state || bit_end) div <= 13'd0;
        else                          div <= div + 1'b1;

        if (state == S_IDLE) begin
            n <= 5'd0;
            if (start) sr <= {g, r, b};         // WS2812 order: G, R, B
        end else if (bit_end) begin
            n  <= n + 1'b1;
            sr <= {sr[22:0], 1'b0};             // shift left: the next bit goes to sr[23]
        end
    end

    assign busy = (state != S_IDLE);
endmodule
