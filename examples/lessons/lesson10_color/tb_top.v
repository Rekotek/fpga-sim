// Lesson 10 testbench, practice 1: a "WS2812 receiver" in the testbench.
// The clock is real (27 MHz): the LED has its own timing, and we compare
// real nanoseconds with the datasheet. We measure each high pulse:
// longer than 600 ns is "1", shorter is "0". 24 bits are a frame, we print G R B.
`timescale 1ns / 100ps

module tb_top;
    // Tolerances from the WS2812B V5 datasheet (the strictest found), ns.
    localparam real T0H_MIN = 220.0,  T0H_MAX = 380.0;
    localparam real T1H_MIN = 580.0,  T1H_MAX = 1000.0;
    localparam real BIT_MIN = 1250.0;     // TH + TL (from WS2812B-2020 V6)
    localparam real RES_MIN = 280_000.0;  // reset pause: > 280 µs
    localparam real ONE_NS  = 600.0;      // threshold: longer is "1"

    reg  clk = 1'b0;
    wire ws;

    always #18.5 clk = ~clk;              // 27 MHz (period 37 ns)

    top dut (.clk(clk), .ws2812(ws));

    // ---------- WS2812 receiver ----------
    reg  [23:0] grb;
    integer     nb = 0, frames = 0, errors = 0;
    realtime    t_rise, t_prev = 0.0, t_fall = 0.0, th, gap;
    realtime    th0 = 0.0, th1 = 0.0, tbit = 0.0, pause = 0.0;

    always begin
        @(posedge ws);
        t_rise = $realtime;
        gap = t_rise - t_fall;                    // how long the line was at 0
        if (nb == 0 && frames > 0) begin          // the start of the next frame
            pause = gap;
            if (pause < RES_MIN) errors = errors + 1;
        end else if (nb != 0) begin               // inside a frame
            tbit = t_rise - t_prev;
            if (tbit < BIT_MIN) errors = errors + 1;
            if (gap > 50_000.0) errors = errors + 1;   // the frame broke off
        end
        t_prev = t_rise;

        @(negedge ws);
        t_fall = $realtime;
        th = t_fall - t_rise;                     // length of the high level
        if (th > ONE_NS) begin
            grb = {grb[22:0], 1'b1};
            th1 = th;
            if (th < T1H_MIN || th > T1H_MAX) errors = errors + 1;
        end else begin
            grb = {grb[22:0], 1'b0};
            th0 = th;
            if (th < T0H_MIN || th > T0H_MAX) errors = errors + 1;
        end
        nb = nb + 1;

        if (nb == 24) begin                       // the frame is assembled
            nb = 0;
            frames = frames + 1;
            if (frames == 1)
                $display("frame %0d: G=%h R=%h B=%h  '0' %0.0f ns, '1' %0.0f ns, bit %0.0f ns",
                         frames, grb[23:16], grb[15:8], grb[7:0], th0, th1, tbit);
            else
                $display("frame %0d: G=%h R=%h B=%h  pause before the frame %0.1f us",
                         frames, grb[23:16], grb[15:8], grb[7:0], pause / 1000.0);
            if (grb !== 24'h10_40_00) errors = errors + 1;
        end
    end

    initial begin
        $dumpfile("tb_top.vcd");
        $dumpvars(0, tb_top);
        #10;
        if (ws !== 1'b0) errors = errors + 1;     // an idle line = 0
        wait (frames == 3);
        if (errors == 0) $display("TEST PASSED");
        else             $display("TEST FAILED: %0d errors", errors);
        $finish;
    end

    initial begin                                 // a safeguard: no frames
        #2_000_000;
        $display("frames in 2 ms: %0d", frames);
        $display("TEST FAILED");
        $finish;
    end
endmodule
