// Expected behavior: a strip of eight WS2812 LEDs on pin 76 shows eight colors:
// red, orange, yellow, green, cyan, blue, violet, magenta. Every 0.1 s the colors
// shift by one LED: LED i shows the color with the number (i + phase) mod 8.
// Durations at the 27 MHz clock: a 0 bit is high for 10 cycles (370 ns), a 1 bit for 20 cycles (741 ns),
// the bit period is 34 cycles (1259 ns), the pause between frames is 300 µs. The byte order is GRB.
// Check number: at 0.25 s the phase is 2, LED 0 is yellow (ffff00),
// then 00ff00, 00ffff, 0000ff, 8000ff, ff00ff, ff0000, ff8000.
module top (
    input  wire clk,
    output wire din
);
    localparam integer T0H    = 10;
    localparam integer T1H    = 20;
    localparam integer TBIT   = 34;
    localparam integer TRESET = 8100;
    localparam integer PHASE  = 2_700_000;

    reg [21:0] phase_cnt = 0;
    reg [2:0]  phase     = 0;

    always @(posedge clk) begin
        if (phase_cnt == PHASE - 1) begin
            phase_cnt <= 0;
            phase     <= phase + 1'b1;
        end else begin
            phase_cnt <= phase_cnt + 1'b1;
        end
    end

    // The color by its number, in the order of transmission: green, red, blue.
    function [23:0] grb(input [2:0] n);
        case (n)
            3'd0: grb = 24'h00_ff_00;  // red
            3'd1: grb = 24'h80_ff_00;  // orange
            3'd2: grb = 24'hff_ff_00;  // yellow
            3'd3: grb = 24'hff_00_00;  // green
            3'd4: grb = 24'hff_00_ff;  // cyan
            3'd5: grb = 24'h00_00_ff;  // blue
            3'd6: grb = 24'h00_80_ff;  // violet
            default: grb = 24'h00_ff_ff;  // magenta
        endcase
    endfunction

    reg        sending     = 0;
    reg [12:0] tcnt        = 0;
    reg [2:0]  led_idx     = 0;
    reg [4:0]  bit_idx     = 0;
    reg [2:0]  frame_phase = 0;  // the phase does not change within a frame
    reg        out         = 0;

    wire [23:0] color   = grb(led_idx + frame_phase);
    wire        cur_bit = color[5'd23 - bit_idx];

    always @(posedge clk) begin
        if (!sending) begin
            out <= 1'b0;
            if (tcnt == TRESET - 1) begin
                sending     <= 1'b1;
                tcnt        <= 0;
                led_idx     <= 0;
                bit_idx     <= 0;
                frame_phase <= phase;
            end else begin
                tcnt <= tcnt + 1'b1;
            end
        end else begin
            out <= tcnt < (cur_bit ? T1H : T0H);
            if (tcnt == TBIT - 1) begin
                tcnt <= 0;
                if (bit_idx == 23) begin
                    bit_idx <= 0;
                    if (led_idx == 7) sending <= 1'b0;
                    else led_idx <= led_idx + 1'b1;
                end else begin
                    bit_idx <= bit_idx + 1'b1;
                end
            end else begin
                tcnt <= tcnt + 1'b1;
            end
        end
    end

    assign din = out;
endmodule
