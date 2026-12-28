// Lesson 8 testbench: six brightness levels. We count how many clocks
// out of 1024 (four PWM periods) each LED is lit and compare with 4 × duty.
`timescale 1ns / 100ps

module tb_top;
    reg        clk = 1'b0;
    wire [5:0] led;

    always #18.5 clk = ~clk;          // period 37 ns, like 27 MHz

    top dut (.clk(clk), .led(led));   // there is no divider, so no parameter is needed

    wire [5:0] on = ~led;             // 1 = lit
    integer    ones [0:5];            // how many clocks each LED was lit
    reg  [7:0] want [0:5];            // the set duty
    integer    i, t, errors = 0;

    initial begin
        $dumpfile("tb_top.vcd");
        $dumpvars(0, tb_top);
        want[0] = 255;  want[1] = 128;  want[2] = 64;
        want[3] = 32;   want[4] = 16;   want[5] = 8;
        for (i = 0; i < 6; i = i + 1) ones[i] = 0;

        // 1024 clocks: on each falling edge of clk we look at all six LEDs.
        for (t = 0; t < 1024; t = t + 1) begin
            @(negedge clk);
            for (i = 0; i < 6; i = i + 1)
                if (on[i]) ones[i] = ones[i] + 1;
        end

        $display("LED  duty  lit of 1024  expected  share");
        for (i = 0; i < 6; i = i + 1) begin
            $display(" %0d    %3d      %4d         %4d   %5.1f %%",
                     i, want[i], ones[i], 4 * want[i], 100.0 * ones[i] / 1024);
            if (ones[i] != 4 * want[i]) errors = errors + 1;
        end

        if (errors == 0) $display("TEST PASSED");
        else             $display("TEST FAILED: %0d errors", errors);
        $finish;
    end
endmodule
