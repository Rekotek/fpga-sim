// In SystemVerilog, inside is a keyword: it is not a name.
module top (
    input  wire       clk,
    input  wire       btn,
    output wire [1:0] led
);
    wire inside;
    assign inside = btn;
    assign led = {inside, clk};
endmodule
