// Lesson 6 testbench: three presses of S1, the counter must show 1, 2, 3.
// BOUNCE is how many times the contact "bounces" on press and on release.
`timescale 1ns / 100ps

module tb_top;
    localparam integer BOUNCE = 3;    // session 1: 0 (a clean button); session 2: 3

    reg        clk = 1'b0;
    reg        btn = 1'b0;            // the "button" is in the testbench's hands
    wire [5:0] led;

    always #18.5 clk = ~clk;          // period 37 ns, like 27 MHz

    // CLK_HZ = 1000: in the model one clock = "1 ms". The debouncer (session 2)
    // samples the button every 10 clocks.
    top #(.CLK_HZ(1000)) dut (.clk(clk), .btn_s1(btn), .led(led));

    wire [5:0] count = ~led;          // what the LEDs show (1 = lit)
    integer    n, k, errors = 0;

    initial begin
        $dumpfile("tb_top.vcd");
        $dumpvars(0, tb_top);
        $display("press    count expected");

        #100;                                   // the button is released, everything has settled
        for (n = 1; n <= 3; n = n + 1) begin
            // Press: the contact closes and opens several times.
            for (k = 0; k < BOUNCE; k = k + 1) begin
                btn = 1'b1;  #60;               // closed for 60 ns
                btn = 1'b0;  #40;               // and opened again
            end
            btn = 1'b1;  #1500;                 // hold the button ("40 ms")
            // Release: the same bounce.
            for (k = 0; k < BOUNCE; k = k + 1) begin
                btn = 1'b0;  #60;               // opened
                btn = 1'b1;  #40;               // and closed again
            end
            btn = 1'b0;  #1500;                 // released, and we wait
            $display("   %0d      %2d      %2d", n, count, n);
            if (count !== n) errors = errors + 1;
        end

        if (errors == 0) $display("TEST PASSED");
        else             $display("TEST FAILED: %0d errors", errors);
        $finish;
    end
endmodule
