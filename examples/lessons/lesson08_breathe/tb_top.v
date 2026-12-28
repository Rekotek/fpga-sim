// Lesson 8 testbench: "breathing". After each tick we check duty and the state
// against the "triangle" model: 0 → 255 → 0 → 255 … Two full breaths in and out.
`timescale 1ns / 100ps

module tb_top;
    reg        clk = 1'b0;
    wire [5:0] led;

    always #18.5 clk = ~clk;          // period 37 ns, like 27 MHz

    // CLK_HZ = 2560: LAST = 2560 / 256 - 1 = 9, a tick every 10 clocks.
    top #(.CLK_HZ(2560)) dut (.clk(clk), .led(led));

    integer   k, want_duty = 0, errors = 0;
    reg       want_down = 1'b0;      // model: 1 = breathing out

    initial begin
        $dumpfile("tb_top.vcd");
        $dumpvars(0, tb_top);
        $display("  tick duty  expected out    expected");
        for (k = 1; k <= 1020; k = k + 1) begin
            // Model: turn around at 255 and at 0, otherwise a step in the same direction.
            if (!want_down && want_duty == 255) want_down = 1'b1;
            else if (want_down && want_duty == 0) want_down = 1'b0;
            want_duty = want_down ? want_duty - 1 : want_duty + 1;

            @(negedge dut.tick);  @(negedge clk);       // the tick has passed
            if (dut.duty !== want_duty || dut.state !== want_down) errors = errors + 1;
            // We print only the start, the tops and the bottoms of the triangle.
            if (k <= 2 || (k >= 254 && k <= 257) || (k >= 509 && k <= 511) || k == 1020)
                $display(" %4d   %3d     %3d      %b       %b",
                         k, dut.duty, want_duty, dut.state, want_down);
        end
        if (errors == 0) $display("TEST PASSED");
        else             $display("TEST FAILED: %0d errors", errors);
        $finish;
    end
endmodule
