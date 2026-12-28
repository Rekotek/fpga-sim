// Lesson 4 testbench: we feed a clock to blink and watch when LED0 toggles.
`timescale 1ns / 100ps                // #1 = 1 ns, precision 0.1 ns

module tb_top;
    reg  clk = 1'b0;                  // the testbench makes the clock itself
    wire led0;                        // output of the circuit: we only watch it

    always #18.5 clk = ~clk;          // invert every 18.5 ns: period 37 ns (27 MHz)

    // The circuit under test. CLK_HZ = 20 instead of 27 million: HALF = 20 / 2 - 1 = 9,
    // and the LED toggles every 10 clocks, not every 13.5 million.
    top #(.CLK_HZ(20)) dut (.clk(clk), .led0(led0));

    integer ticks = 0;                // clock number (how many edges there were)
    integer flips = 0;                // how many times LED0 toggled

    always @(posedge clk) ticks = ticks + 1;

    always @(led0) if ($realtime > 0) begin   // time 0 (the initial value) is not counted
        flips = flips + 1;
        if (led0) $display("%t  clock %2d  LED0 off", $realtime, ticks);
        else      $display("%t  clock %2d  LED0 lit", $realtime, ticks);
    end

    initial begin
        $timeformat(-9, 1, " ns", 9);   // print the time in nanoseconds
        $dumpfile("tb_top.vcd");        // waveform file
        $dumpvars(0, tb_top);           // record all signals of the testbench and the circuit
        #(37 * 45);                     // wait 45 clocks
        if (flips == 4) $display("TEST PASSED");
        else            $display("TEST FAILED: %0d toggles, expected 4", flips);
        $finish;                        // stop the simulation
    end
endmodule
