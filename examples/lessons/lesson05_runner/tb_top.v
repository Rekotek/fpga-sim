// Lesson 5 testbench: a running light. We check every step of two full rounds.
`timescale 1ns / 100ps

module tb_top;
    reg        clk = 1'b0;
    wire [5:0] led;

    always #18.5 clk = ~clk;          // period 37 ns, like 27 MHz

    // CLK_HZ = 24: LAST = 24 / 8 - 1 = 2, a tick every 3 clocks.
    top #(.CLK_HZ(24)) dut (.clk(clk), .led(led));

    wire [5:0] on = ~led;             // 1 = the LED is lit
    reg  [5:0] expected = 6'b000001;  // where the light must be
    integer    step, errors = 0;

    initial begin
        $dumpfile("tb_top.vcd");
        $dumpvars(0, tb_top);
        $display("step LED5..LED0  expected");
        #1 $display(" 0     %b     %b", on, expected);   // #1: let the initial values appear

        for (step = 1; step <= 12; step = step + 1) begin
            repeat (3) @(posedge clk);                // one step = 3 clocks
            @(negedge clk);                           // half a clock later everything has settled
            expected = {expected[4:0], expected[5]};  // the next expected position
            $display("%2d     %b     %b", step, on, expected);
            if (on !== expected) errors = errors + 1;
        end

        if (errors == 0) $display("TEST PASSED");
        else             $display("TEST FAILED: %0d errors", errors);
        $finish;
    end
endmodule
