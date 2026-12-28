// Lesson 7 testbench: a traffic light. Every "second" we check the state against the table
// and look at the lamps twice: at the start of the second and in its middle (blinking!).
// Then we press S2 in the middle of green and check that the light started from red.
`timescale 1ns / 100ps

module tb_top;
    reg        clk = 1'b0;
    reg        btn = 1'b0;            // button S2 is in the testbench's hands
    wire [5:0] led;

    always #18.5 clk = ~clk;          // period 37 ns, like 27 MHz

    // CLK_HZ = 20: a "second" = 20 clocks, "half a second" = 10 clocks.
    top #(.CLK_HZ(20)) dut (.clk(clk), .btn_s2(btn), .led(led));

    wire [2:0] on = ~led[2:0];        // {green, yellow, red}, 1 = lit

    // Table of expectations: the state in each of the first 12 seconds.
    // 0 red, 1 red+yellow, 2 green, 3 green blinks, 4 yellow.
    reg [2:0] want [0:11];
    reg [2:0] first;                  // the lamps at the start of the second
    integer   t, errors = 0;

    // Check the state, look at the lamps at the start and in the middle of the second.
    task check (input integer sec, input [2:0] w);
        begin
            first = on;
            repeat (10) @(negedge clk);           // after "half a second"
            $display("    %2d      %0d    %b %b %b    %b %b %b         %0d",
                     sec, dut.state, first[0], first[1], first[2],
                     on[0], on[1], on[2], w);
            if (dut.state !== w) errors = errors + 1;
            // Blinking: in state 3 green is lit at the start and goes out in the middle,
            // in the other states the lamps do not change within a second.
            if (w == 3 && !(first == 3'b100 && on == 3'b000)) errors = errors + 1;
            if (w != 3 && first !== on)                       errors = errors + 1;
        end
    endtask

    // Timeout: if the state machine hangs and wait never ends, the test still finishes.
    initial begin
        #50_000;
        $display("TEST FAILED: time is up");
        $finish;
    end

    initial begin
        want[0] = 0; want[1] = 0; want[2]  = 0; want[3]  = 1;
        want[4] = 2; want[5] = 2; want[6]  = 2; want[7]  = 3;
        want[8] = 3; want[9] = 4; want[10] = 0; want[11] = 0;

        $dumpfile("tb_top.vcd");
        $dumpvars(0, tb_top);
        $display("        second   state  start    middle    expected");
        $display("                          R Y G    R Y G");

        @(negedge clk);
        $write("step     ");  check(0, want[0]);
        for (t = 1; t <= 11; t = t + 1) begin
            @(posedge dut.sec_tick);          // the tick came...
            @(posedge clk);                   // ...on this edge the state machine made a step
            @(negedge clk);                   // we look between the edges
            $write("step     ");  check(t, want[t]);
        end

        // Reset in the middle of a phase: wait for green, hold S2 for 600 ns (less than a "second" = 740 ns).
        wait (dut.state == 2);
        #300  btn = 1'b1;
        #600  btn = 1'b0;
        $write("S2 press ");  check(0, 0);
        // After the reset, red is lit for exactly 3 seconds again.
        for (t = 1; t <= 4; t = t + 1) begin
            @(posedge dut.sec_tick);
            @(posedge clk);
            @(negedge clk);
            $write("after S2 ");  check(t, want[t]);
        end

        if (errors == 0) $display("TEST PASSED");
        else             $display("TEST FAILED: %0d errors", errors);
        $finish;
    end
endmodule
