// Lesson 7 testbench: a crossroads. Two checks:
// 1) a table: the state in each "second" of a full cycle;
// 2) the safety rule on EVERY clock: at least one road sees red.
`timescale 1ns / 100ps

module tb_top;
    localparam integer N = 18;        // seconds in the table (a full cycle of 16 s + 2)

    reg        clk = 1'b0;
    reg        btn = 1'b0;
    wire [5:0] led;

    always #18.5 clk = ~clk;

    // CLK_HZ = 20: a "second" = 20 clocks.
    top #(.CLK_HZ(20)) dut (.clk(clk), .btn_s2(btn), .led(led));

    wire [2:0] a = ~led[2:0];         // road A: {green, yellow, red}
    wire [2:0] b = ~led[5:3];         // road B

    reg [3:0] want [0:N-1];
    integer   t, errors = 0, danger = 0, clocks = 0;

    // Safety rule: checked on every clock while the test runs.
    always @(negedge clk) begin
        clocks = clocks + 1;
        if (!a[0] && !b[0]) begin                    // nobody has red
            danger = danger + 1;
            if (danger == 1)
                $display("DANGER: %0d ns, A = %b, B = %b", $time, a, b);
        end
    end

    initial begin
        // A full cycle: 8 all red, 9 A red+yellow, 0 A goes, 1 A blinks,
        // 2 A yellow, 3 all red, 4 B red+yellow, 5 B goes, 6 B blinks, 7 B yellow.
        want[0]  = 8; want[1]  = 9; want[2]  = 0; want[3]  = 0; want[4]  = 0;
        want[5]  = 1; want[6]  = 1; want[7]  = 2; want[8]  = 3; want[9]  = 4;
        want[10] = 5; want[11] = 5; want[12] = 5; want[13] = 6; want[14] = 6;
        want[15] = 7; want[16] = 8; want[17] = 9;

        $dumpfile("tb_top.vcd");
        $dumpvars(0, tb_top);
        $display("second   state  A: R Y G   B: R Y G   expected");

        @(negedge clk);
        for (t = 0; t < N; t = t + 1) begin
            if (t > 0) begin
                @(posedge dut.sec_tick);
                @(posedge clk);
                @(negedge clk);
            end
            $display("  %2d      %2d       %b %b %b      %b %b %b      %0d",
                     t, dut.state, a[0], a[1], a[2], b[0], b[1], b[2], want[t]);
            if (dut.state !== want[t]) errors = errors + 1;
        end

        $display("clocks checked: %0d, dangerous: %0d", clocks, danger);
        if (errors == 0 && danger == 0) $display("TEST PASSED");
        else $display("TEST FAILED: %0d errors, %0d dangerous clocks", errors, danger);
        $finish;
    end
endmodule
