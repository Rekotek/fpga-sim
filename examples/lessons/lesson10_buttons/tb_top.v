// Testbench of the "Color with buttons" task: we press S1 and S2 with bounce,
// after each press we catch a WS2812 frame and check the color.
`timescale 1ns / 100ps

module tb_top;
    localparam integer BOUNCE = 3;

    reg  clk = 1'b0;
    reg  s1 = 1'b0, s2 = 1'b0;
    wire ws;

    always #18.5 clk = ~clk;              // 27 MHz

    // Sampling the buttons 1 000 000 times a second: a tick every 27 clocks (1 µs).
    top #(.DB_HZ(1_000_000)) dut (.clk(clk), .btn_s1(s1), .btn_s2(s2), .ws2812(ws));

    // ---------- WS2812 receiver ----------
    reg  [23:0] grb, last = 24'h0;
    integer     nb = 0, frames = 0, errors = 0;
    realtime    t_rise;

    always begin
        @(posedge ws);
        t_rise = $realtime;
        @(negedge ws);
        grb = {grb[22:0], ($realtime - t_rise > 600.0)};
        nb  = nb + 1;
        if (nb == 24) begin
            nb = 0;
            frames = frames + 1;
            last = grb;
        end
    end

    // Button i (1 = S1, 2 = S2) to position v, with bounce (lesson 6).
    task move (input integer i, input v);
        integer j;
        begin
            for (j = 0; j < BOUNCE; j = j + 1) begin
                if (i == 1) s1 = v; else s2 = v;   #60;
                if (i == 1) s1 = ~v; else s2 = ~v; #40;
            end
            if (i == 1) s1 = v; else s2 = v;
            #5000;                        // 5 µs: more than a few sampling ticks
        end
    endtask

    // Press and release button i, wait for two frames, check the color.
    task press (input integer i, input [23:0] want);
        integer f0;
        begin
            move(i, 1'b1);  move(i, 1'b0);
            f0 = frames;
            wait (frames == f0 + 2);
            $display("  S%0d    %h %h %h    %h %h %h", i,
                     last[23:16], last[15:8], last[7:0],
                     want[23:16], want[15:8], want[7:0]);
            if (last !== want) errors = errors + 1;
        end
    endtask

    initial begin
        $dumpfile("tb_top.vcd");
        $dumpvars(0, tb_top);
        wait (frames == 1);
        $display("button  G  R  B    expected");
        $display("  -     %h %h %h    00 28 00", last[23:16], last[15:8], last[7:0]);
        if (last !== 24'h00_28_00) errors = errors + 1;
        press(1, 24'h28_28_00);           // yellow, 40
        press(2, 24'h50_50_00);           // yellow, 80
        press(1, 24'h50_00_00);           // green
        press(2, 24'h78_00_00);           // 120
        press(2, 24'ha0_00_00);           // 160
        press(2, 24'h28_00_00);           // around the cycle: 40 again
        press(1, 24'h28_00_28);           // cyan
        press(1, 24'h00_00_28);           // blue
        press(1, 24'h00_28_28);           // magenta
        press(1, 24'h28_28_28);           // white
        press(1, 24'h00_28_00);           // around the cycle: red
        if (errors == 0) $display("TEST PASSED");
        else             $display("TEST FAILED: %0d errors", errors);
        $finish;
    end
endmodule
