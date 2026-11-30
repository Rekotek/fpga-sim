// A .v file is Verilog-2005: names that are SystemVerilog keywords are plain identifiers.
module top (
    input  wire       clk,
    input  wire       btn,
    output wire [1:0] led
);
`include "names.vh"
    wire inside;
    assign inside = btn;
    cross c (.clk(clk), .a(inside), .y(led[0]));
    assign led[1] = logic;
endmodule

module cross (
    input  wire clk,
    input  wire a,
    output reg  y
);
    always @(posedge clk) y <= a;
endmodule
