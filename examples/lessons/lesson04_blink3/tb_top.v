// blink3 testbench: in 100 clocks of a "toy" frequency of 20 Hz
// LED0 must toggle 10 times, LED1 20 times, LED2 50 times.
`timescale 1ns / 100ps

module tb_top;
    localparam integer SIM_HZ = 20;   // HALF0 = 9, HALF1 = 4, HALF2 = 1

    reg        clk = 1'b0;
    wire [2:0] led;

    always #18.5 clk = ~clk;          // period 37 ns, like 27 MHz

    top #(.CLK_HZ(SIM_HZ)) dut (.clk(clk), .led(led));

    integer flips0 = 0, flips1 = 0, flips2 = 0;
    always @(led[0]) if ($realtime > 0) flips0 = flips0 + 1;
    always @(led[1]) if ($realtime > 0) flips1 = flips1 + 1;
    always @(led[2]) if ($realtime > 0) flips2 = flips2 + 1;

    initial begin
        $dumpfile("tb_top.vcd");
        $dumpvars(0, tb_top);
        #(37 * 100 + 1);              // 100 clocks and a little more
        $display("Toggles in 100 clocks: LED0 %0d, LED1 %0d, LED2 %0d",
                 flips0, flips1, flips2);
        if (flips0 == 10 && flips1 == 20 && flips2 == 50) $display("TEST PASSED");
        else $display("TEST FAILED: expected 10, 20 and 50");
        $finish;
    end
endmodule
