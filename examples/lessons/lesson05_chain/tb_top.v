// Lesson 5 testbench: we hold S1 for one tick and watch the one travel along the chain.
`timescale 1ns / 100ps

module tb_top;
    reg        clk = 1'b0;
    reg        btn = 1'b0;            // the "button" is in the testbench's hands
    wire [2:0] led;

    always #18.5 clk = ~clk;          // period 37 ns, like 27 MHz

    // CLK_HZ = 4: LAST = 4 / 2 - 1 = 1, a tick every 2 clocks.
    top #(.CLK_HZ(4)) dut (.clk(clk), .btn_s1(btn), .led(led));

    wire [2:0] q = ~led;              // q[0] = q1, q[1] = q2, q[2] = q3 (1 = lit)
    reg  [2:0] expected [1:5];        // the expected chain after ticks 1..5
    integer    n, errors = 0;

    initial begin
        expected[1] = 3'b001;         // q1 took the button
        expected[2] = 3'b010;         // the one moved to q2
        expected[3] = 3'b100;         // ...then to q3
        expected[4] = 3'b000;         // ...and left the chain
        expected[5] = 3'b000;

        $dumpfile("tb_top.vcd");
        $dumpvars(0, tb_top);
        $display("tick q1 q2 q3   expected");

        btn = 1'b1;                           // button pressed
        for (n = 1; n <= 5; n = n + 1) begin
            repeat (2) @(posedge clk);        // one tick = 2 clocks
            @(negedge clk);                   // half a clock later everything has settled
            btn = 1'b0;                       // released after the first tick
            $display(" %0d    %b  %b  %b    %b  %b  %b", n, q[0], q[1], q[2],
                     expected[n][0], expected[n][1], expected[n][2]);
            if (q !== expected[n]) errors = errors + 1;
        end

        if (errors == 0) $display("TEST PASSED");
        else             $display("TEST FAILED: %0d errors", errors);
        $finish;
    end
endmodule
