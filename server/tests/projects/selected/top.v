// Проект для тестов сервера: режим «выбранные сигналы» (решение 203). Два экземпляра счётчика с разными
// параметрами и блок generate.
module counter #(parameter W = 8) (
    input  wire       clk,
    output wire [3:0] q
);
    reg [W-1:0] cnt = 0;
    wire [W-1:0] nxt = cnt + 1'b1;
    always @(posedge clk) cnt <= nxt;
    assign q = cnt[3:0];
endmodule

module top (
    input  wire       clk,
    output wire [1:0] led
);
    wire [3:0] a, b;
    counter #(.W(8)) u1 (.clk(clk), .q(a));
    counter #(.W(16)) u2 (.clk(clk), .q(b));
    genvar i;
    generate for (i = 0; i < 2; i = i + 1) begin : g
        reg [3:0] r = 0;
        always @(posedge clk) r <= r + a;
    end endgenerate
    assign led = a[1:0] ^ b[1:0] ^ g[0].r[1:0] ^ g[1].r[1:0];
endmodule
