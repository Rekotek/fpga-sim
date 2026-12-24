// Testbench of the shift_chain example. Expected output: "PASS: 6 checks", exit code 0.
//
// Both chains get a 1 at the input and a shift enable on every clock cycle. The correct chain
// (chain_good, "<=") moves the 1 by one bit per cycle: 001, 011, 111. The chain
// with the mistake (chain_bad, "=") fills up in one cycle: 111. The waveform shows this
// on the signals good and bad.
`timescale 1ns / 1ps
module tb_top;
    reg        clk = 0;
    reg        en = 0;
    reg        d = 0;
    wire [2:0] good;
    wire [2:0] bad;
    integer    checks = 0;
    integer    errors = 0;

    chain_good u_good (.clk(clk), .en(en), .d(d), .q(good));
    chain_bad  u_bad  (.clk(clk), .en(en), .d(d), .q(bad));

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

        // Without the shift enable the chains do not move.
        d = 1;
        @(negedge clk);
        check(good === 3'b000 && bad === 3'b000, "chains hold without enable");

        en = 1;
        @(negedge clk);
        check(good === 3'b001, "good chain: one stage after the first cycle");
        check(bad === 3'b111, "bad chain: all stages after the first cycle");
        @(negedge clk);
        check(good === 3'b011, "good chain: two stages after the second cycle");
        @(negedge clk);
        check(good === 3'b111, "good chain: three stages after the third cycle");

        // A 0 at the input also passes through the chain with the mistake in one cycle.
        d = 0;
        @(negedge clk);
        check(good === 3'b110 && bad === 3'b000, "zero enters both chains");

        if (errors == 0) $display("PASS: %0d checks", checks);
        else $display("FAIL: %0d of %0d checks", errors, checks);
        $finish;
    end
endmodule
