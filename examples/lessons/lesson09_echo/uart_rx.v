// Lesson 9: a UART receiver, 8N1 frame.
// Waits for the start bit, reads each bit in its middle, checks the stop bit.
// The received byte is on data, and valid = 1 for exactly one clock ("the byte is ready").
module uart_rx #(
    parameter integer CLK_HZ = 27_000_000,  // clk frequency
    parameter integer BAUD   = 115_200      // line speed, baud
) (
    input  wire       clk,
    input  wire       rx,       // UART line: a foreign signal, 1 when idle
    output reg  [7:0] data  = 8'd0,  // the last received byte
    output reg        valid = 1'b0   // 1 for one clock when a byte is received
);
    localparam integer BIT_LAST  = CLK_HZ / BAUD - 1;       // 233: a whole bit
    localparam integer HALF_LAST = CLK_HZ / BAUD / 2 - 1;   // 116: half a bit

    // Synchronizer from lesson 6: the line comes from another chip with its own clock.
    // The initial value is 1, like an idle line.
    reg rx_meta = 1'b1, rx_sync = 1'b1;

    always @(posedge clk) begin
        rx_meta <= rx;
        rx_sync <= rx_meta;
    end

    localparam [1:0] S_IDLE  = 2'd0,    // wait for the line to fall to 0
                     S_START = 2'd1,    // half a bit: reach the middle of the start bit
                     S_DATA  = 2'd2,    // 8 bits: read each one in its middle
                     S_STOP  = 2'd3;    // the middle of the stop bit: must be 1

    reg [1:0] state = S_IDLE;
    reg [1:0] next;             // NOT a register: assigned in always @(*)
    reg [7:0] div = 8'd0;       // timer: 0..BIT_LAST
    reg [2:0] n   = 3'd0;       // number of the data bit: 0..7
    reg [7:0] sr  = 8'd0;       // shift register: bits enter from the left

    wire half_end = (div == HALF_LAST);
    wire bit_end  = (div == BIT_LAST);

    // Block 1, combinational: where to go.
    always @(*) begin
        next = state;
        case (state)
            S_IDLE:  if (!rx_sync) next = S_START;               // the line fell
            S_START: if (half_end) begin
                         if (!rx_sync) next = S_DATA;           // still 0 in the middle
                         else          next = S_IDLE;           // it was a glitch
                     end
            S_DATA:  if (bit_end && n == 3'd7) next = S_STOP;
            S_STOP:  if (bit_end) next = S_IDLE;
            default: next = S_IDLE;
        endcase
    end

    // Block 2, clocked.
    always @(posedge clk) begin
        state <= next;
        valid <= 1'b0;                          // by default there is no pulse

        if (next != state || bit_end) div <= 8'd0;
        else                          div <= div + 1'b1;

        if (state == S_IDLE)
            n <= 3'd0;

        if (state == S_DATA && bit_end) begin   // the middle of a data bit
            sr <= {rx_sync, sr[7:1]};           // the new bit enters on the left, the lowest moves out on the right
            n  <= n + 1'b1;
        end

        if (state == S_STOP && bit_end && rx_sync) begin   // stop bit = 1: the frame is whole
            data  <= sr;
            valid <= 1'b1;
        end
    end
endmodule
