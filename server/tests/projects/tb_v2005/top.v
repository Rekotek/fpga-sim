// A .v design: SystemVerilog keywords are names here (inside, before, cross).
module top (
    input  wire       clk,
    output wire [1:0] led
);
`include "names.vh"
    reg before = 1'b0;
    always @(posedge clk) before <= ~before;
    assign inside = before;
    cross c (.a(inside), .y(led[0]));
    assign led[1] = inside;
endmodule

module cross (
    input  wire a,
    output wire y
);
    assign y = ~a;
endmodule
