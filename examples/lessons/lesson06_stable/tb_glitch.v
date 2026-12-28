// Experiment for the "stability counter" variant: 10 short glitches of 300 ns each (~8 clocks,
// shorter than the sampling period) with the button released. There were no presses, so the count must stay 0.
// Run: iverilog -g2005 -o g.vvp tb_glitch.v top.v && vvp -n g.vvp
`timescale 1ns / 100ps

module tb_glitch;
    reg        clk = 1'b0;
    reg  [1:0] btn = 2'b00;
    wire [5:0] led;
    integer    g;

    always #18.5 clk = ~clk;

    top #(.CLK_HZ(1000)) dut (.clk(clk), .btn_s1(btn[0]), .btn_s2(btn[1]), .led(led));

    initial begin
        #100;
        for (g = 0; g < 10; g = g + 1) begin
            btn[0] = 1'b1;  #300;      // a 300 ns glitch
            btn[0] = 1'b0;  #1537;     // a pause; 1837 ns is not a multiple of the period, the glitches fall in different phases
        end
        $display("glitches 10, count %0d", ~led);
        $finish;
    end
endmodule
