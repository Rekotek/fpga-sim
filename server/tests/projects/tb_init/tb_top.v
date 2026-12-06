// Four clock cycles: the register toggles on every edge only if next was computed at time 0.
module tb_top;
    reg clk = 0;
    wire led;
    top dut (.clk(clk), .led(led));
    always #5 clk = ~clk;
    initial begin
        repeat (4) @(posedge clk);
        #1 $display("state=%b next=%b", dut.state, dut.next);
        $finish;
    end
endmodule
