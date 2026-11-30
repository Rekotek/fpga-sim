// A .sv testbench stays SystemVerilog: logic, int, always_ff, '0.
module tb_sv;
    logic clk = '0;
    logic [1:0] led;
    int count = 0;
    top dut (.clk(clk), .led(led));
    always #5 clk = ~clk;
    always_ff @(posedge clk) count <= count + 1;
    initial begin
        #42;
        $display("sv count=%0d", count);
        $finish;
    end
endmodule
