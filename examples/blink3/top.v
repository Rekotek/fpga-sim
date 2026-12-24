// Expected behavior: led[0] blinks at 1 Hz, led[1] at 2 Hz,
// led[2] at 4 Hz; led[3..5] stay off. An LED is lit when its output is 0.
module top (
    input  wire       clk,
    output wire [5:0] led
);
    localparam integer CLK_HZ = 27_000_000;

    reg [24:0] cnt_a = 0, cnt_b = 0, cnt_c = 0;
    reg [2:0]  q = 0;

    always @(posedge clk) begin
        if (cnt_a == CLK_HZ / 2 - 1) begin cnt_a <= 0; q[0] <= ~q[0]; end
        else cnt_a <= cnt_a + 1'b1;
        if (cnt_b == CLK_HZ / 4 - 1) begin cnt_b <= 0; q[1] <= ~q[1]; end
        else cnt_b <= cnt_b + 1'b1;
        if (cnt_c == CLK_HZ / 8 - 1) begin cnt_c <= 0; q[2] <= ~q[2]; end
        else cnt_c <= cnt_c + 1'b1;
    end

    assign led = {3'b111, ~q};
endmodule
