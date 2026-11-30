// A .v testbench with SystemVerilog keywords as names.
module tb_top;
    reg clk = 0;
    wire [1:0] led;
    integer after = 0;
    top dut (.clk(clk), .led(led));
    always #5 clk = ~clk;
    initial begin
        repeat (4) begin
            @(posedge clk);
            #1 if (led[0] == ~led[1]) after = after + 1;
        end
        $display("after=%0d", after);
        $finish;
    end
endmodule
