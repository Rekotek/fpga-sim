// Lesson 9: a UART transmitter, 8N1 frame (start bit, 8 data bits lowest first, stop bit).
// On a start pulse (one clock) it stores the byte data and shifts it out to the line tx.
// While a frame is going, busy = 1 and new start pulses are not accepted.
module uart_tx #(
    parameter integer CLK_HZ = 27_000_000,  // clk frequency
    parameter integer BAUD   = 115_200      // line speed, baud
) (
    input  wire       clk,
    input  wire       start,    // 1 for one clock: "send data"
    input  wire [7:0] data,     // the byte to send
    output reg        tx = 1'b1, // UART line: 1 when idle
    output wire       busy      // 1 while a frame is going
);
    // The length of one bit in clocks: 27 000 000 / 115 200 = 234 (the remainder is dropped).
    localparam integer BIT_LAST = CLK_HZ / BAUD - 1;   // 233 → 8 bits

    // States of the machine.
    localparam [1:0] S_IDLE  = 2'd0,    // the line is idle, wait for start
                     S_START = 2'd1,    // start bit: 0
                     S_DATA  = 2'd2,    // 8 data bits, lowest first
                     S_STOP  = 2'd3;    // stop bit: 1

    reg [1:0] state = S_IDLE;
    reg [1:0] next;             // NOT a register: assigned in always @(*)
    reg       line;             // NOT a register: what must be on the line now
    reg [7:0] div = 8'd0;       // bit timer: 0..BIT_LAST
    reg [2:0] n   = 3'd0;       // number of the data bit: 0..7
    reg [7:0] sr  = 8'd0;       // shift register: the lowest bit goes out next

    wire bit_end = (div == BIT_LAST);   // the last clock of the current bit

    // Block 1, combinational: where to go and what to put on the line.
    always @(*) begin
        next = state;
        line = 1'b1;                            // by default: idle
        case (state)
            S_IDLE:  if (start) next = S_START;
            S_START: begin
                         line = 1'b0;
                         if (bit_end) next = S_DATA;
                     end
            S_DATA:  begin
                         line = sr[0];
                         if (bit_end && n == 3'd7) next = S_STOP;
                     end
            S_STOP:  if (bit_end) next = S_IDLE;
            default: next = S_IDLE;
        endcase
    end

    // Block 2, clocked.
    always @(posedge clk) begin
        state <= next;
        tx    <= line;                          // the output comes from a flip-flop: no glitches

        // Bit timer: starts over at the beginning of each bit.
        if (next != state || bit_end) div <= 8'd0;
        else                          div <= div + 1'b1;

        if (state == S_IDLE) begin
            n <= 3'd0;
            if (start) sr <= data;              // store the byte
        end else if (state == S_DATA && bit_end) begin
            n  <= n + 1'b1;
            sr <= {1'b0, sr[7:1]};              // shift right: the next bit goes to sr[0]
        end
    end

    assign busy = (state != S_IDLE);
endmodule
