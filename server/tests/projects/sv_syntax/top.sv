// A .sv file stays SystemVerilog.
module top (
    input  logic       clk,
    input  logic       btn,
    output logic [1:0] led
);
    logic [1:0] cnt = '0;
    always_ff @(posedge clk) if (btn) cnt <= cnt + 1'b1;
    assign led = cnt;
endmodule
