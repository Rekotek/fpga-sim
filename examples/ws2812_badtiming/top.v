// Expected behavior: a design with a timing mistake. The built-in WS2812 LED (pin 79)
// gets the color 100000 (dim red; 001000 in GRB order), but the high part of a 0 bit lasts 14 clock cycles (519 ns):
// this is between the windows of a 0 (200-500 ns) and a 1 (550-1000 ns). The simulator reports the event
// timingError with the measured duration; the bit is read by the nearest window, and the color is visible.
// The bit period is 34 clock cycles, the pause between frames is 300 µs.
// Check number: two frames pass in 0.9 ms, each with 23 zero bits: 46 errors.
module top (
    input  wire clk,
    output wire din
);
    localparam integer T0H    = 14;  // the mistake: it must be at most 13 cycles (481 ns)
    localparam integer T1H    = 20;
    localparam integer TBIT   = 34;
    localparam integer TRESET = 8100;
    localparam [23:0]  COLOR  = 24'h00_10_00;  // GRB order: red is 0x10

    reg        sending = 0;
    reg [12:0] tcnt    = 0;
    reg [4:0]  bit_idx = 0;
    reg        out     = 0;

    wire cur_bit = COLOR[5'd23 - bit_idx];

    always @(posedge clk) begin
        if (!sending) begin
            out <= 1'b0;
            if (tcnt == TRESET - 1) begin
                sending <= 1'b1;
                tcnt    <= 0;
                bit_idx <= 0;
            end else begin
                tcnt <= tcnt + 1'b1;
            end
        end else begin
            out <= tcnt < (cur_bit ? T1H : T0H);
            if (tcnt == TBIT - 1) begin
                tcnt <= 0;
                if (bit_idx == 23) sending <= 1'b0;
                else bit_idx <= bit_idx + 1'b1;
            end else begin
                tcnt <= tcnt + 1'b1;
            end
        end
    end

    assign din = out;
endmodule
