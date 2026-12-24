// Testbench of the blink3 example. Expected output: "PASS: 8 checks", exit code 0.
//
// The counters of the design count to millions of clock cycles, so the testbench sets each counter
// two cycles before its limit and checks that at the limit the counter wraps to zero and its LED
// toggles. LEDs led[3..5] are always off (their outputs are 1).
`timescale 1ns / 1ps
module tb_top;
    localparam integer CLK_HZ = 27_000_000;

    reg        clk = 0;
    wire [5:0] led;
    integer    checks = 0;
    integer    errors = 0;

    top dut (.clk(clk), .led(led));

    always #18.519 clk = ~clk;  // 27 MHz

    task check(input ok, input [255:0] name);
        begin
            checks = checks + 1;
            if (!ok) begin
                errors = errors + 1;
                $display("FAIL: %0s at %0t", name, $time);
            end
        end
    endtask

    initial begin
        $dumpfile("dump.vcd");
        $dumpvars(0, tb_top);

        // After power-on all LEDs are off (the outputs are 1).
        @(negedge clk);
        check(led === 6'b111_111, "led after power-on");

        // Set each counter two cycles before its limit.
        dut.cnt_a = CLK_HZ / 2 - 2;
        dut.cnt_b = CLK_HZ / 4 - 2;
        dut.cnt_c = CLK_HZ / 8 - 2;
        @(negedge clk);
        check(led === 6'b111_111, "led one cycle before the limit");
        @(negedge clk);
        check(led === 6'b111_000, "all three leds toggle at the limit");
        check(dut.cnt_a == 0, "cnt_a wraps to zero");
        check(dut.cnt_b == 0, "cnt_b wraps to zero");
        check(dut.cnt_c == 0, "cnt_c wraps to zero");

        // The next limit of the fastest counter: led[2] goes off, the other two stay lit.
        dut.cnt_c = CLK_HZ / 8 - 1;
        @(negedge clk);
        check(led === 6'b111_100, "only led[2] toggles on its own period");
        repeat (4) @(negedge clk);
        check(dut.cnt_a == 5, "cnt_a counts every cycle");

        if (errors == 0) $display("PASS: %0d checks", checks);
        else $display("FAIL: %0d of %0d checks", errors, checks);
        $finish;
    end
endmodule
