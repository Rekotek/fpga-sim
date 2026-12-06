// A register with an initial value in its declaration and an always @(*) block that reads it, as in lesson 8
// (decision 207). In Verilog-2005 the initial value is an event at time 0, so the block computes next at once.
module top (
    input  wire clk,
    output wire led
);
    reg state = 1'b0;
    reg next;
    always @(*) next = ~state;
    always @(posedge clk) state <= next;
    assign led = state;
endmodule
