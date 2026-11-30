// A syntax error after a SystemVerilog keyword used as a name.
module tb_bad;
    reg before = 0;
    initial begin
        before = 1
        $finish;
    end
endmodule
