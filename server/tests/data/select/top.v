// Источник server/tests/data/select/tree.json: verilator --json-only --top-module top top.v (Verilator 5.050).
module counter #(parameter W = 8) (input wire clk, output wire [3:0] q);
    reg [W-1:0] cnt = 0;
    wire [W-1:0] nxt = cnt + 1'b1;
    always @(posedge clk) cnt <= nxt;
    assign q = cnt[3:0];
endmodule
module top (input wire clk, output wire [11:0] led);
    wire [3:0] a, b;
    counter #(.W(8)) u1 (.clk(clk), .q(a));
    counter #(.W(16)) u2 (.clk(clk), .q(b));
    genvar i;
    generate for (i = 0; i < 2; i = i + 1) begin : g
        reg [3:0] r = 0;
        always @(posedge clk) r <= r + i[3:0] + 1'b1;
        counter u (.clk(clk), .q());
    end endgenerate
    assign led = {a, b, g[0].r ^ g[1].r};
endmodule
