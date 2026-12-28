// Lesson 10 testbench, practice 2: a rainbow. The same WS2812 receiver as in
// practice 1; the expected color comes from a model, the same color wheel formula
// applied to the hue that the transmitter took at the start of the frame.
`timescale 1ns / 100ps

module tb_top;
    reg  clk = 1'b0;
    wire ws;

    always #18.5 clk = ~clk;              // 27 MHz

    // A hue step every 1000 clocks (37 µs): ≈ 9 steps per frame.
    top #(.STEP_HZ(27_000)) dut (.clk(clk), .ws2812(ws));

    // Model: the color wheel and division by 4, in the format G, R, B.
    function [23:0] wheel (input [7:0] hue);
        reg [7:0] h, r, g, b;
        begin
            r = 0;  g = 0;  b = 0;
            if (hue < 85)       begin h = hue;       r = 255 - 3*h;  g = 3*h;  end
            else if (hue < 170) begin h = hue - 85;  g = 255 - 3*h;  b = 3*h;  end
            else                begin h = hue - 170; b = 255 - 3*h;  r = 3*h;  end
            wheel = {g >> 2, r >> 2, b >> 2};
        end
    endfunction

    // Which hue the transmitter took into the frame: we look at the moment of loading.
    reg [7:0] hue_loaded = 8'd0;
    always @(posedge clk)
        if (dut.led0.state == 2'd0 && dut.led0.start) hue_loaded <= dut.hue;

    // ---------- WS2812 receiver (as in practice 1, without the tolerance check) ----------
    reg  [23:0] grb, want;
    reg  [7:0]  hue_frame;
    integer     nb = 0, frames = 0, errors = 0;
    realtime    t_rise;

    always begin
        @(posedge ws);
        t_rise = $realtime;
        if (nb == 0) hue_frame = hue_loaded;      // the first bit of a frame
        @(negedge ws);
        grb = {grb[22:0], ($realtime - t_rise > 600.0)};
        nb  = nb + 1;
        if (nb == 24) begin
            nb = 0;
            frames = frames + 1;
            want = wheel(hue_frame);
            if (frames % 3 == 1)
                $display("%3d    %3d     %h %h %h    %h %h %h", frames, hue_frame,
                         grb[23:16], grb[15:8], grb[7:0], want[23:16], want[15:8], want[7:0]);
            if (grb !== want) errors = errors + 1;
        end
    end

    initial begin
        $dumpfile("tb_top.vcd");
        $dumpvars(0, tb_top);
        $display("frame hue      G  R  B    expected");
        wait (frames == 30);
        $display("frames %0d, last hue %0d", frames, hue_frame);
        if (errors == 0) $display("TEST PASSED");
        else             $display("TEST FAILED: %0d errors", errors);
        $finish;
    end
endmodule
