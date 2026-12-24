// Expected behavior: while button S1 is pressed, a 1 enters two chains of three flip-flops.
// The chains shift once every 8,388,608 clock cycles (0.311 s). In the correct chain (led[0..2])
// the LEDs light up one by one, 0.311 s apart. In the chain with the mistake (led[3..5])
// all three light up at once. An LED is lit when its output is 0.
//
// The mistake is the blocking "=" in the clocked always block of chain_bad: the lines run
// in order, and the new value of q[0] reaches q[2] in the same clock cycle. Instead of three flip-flops
// in a row there are three copies of one. The compiler reports this: BLKSEQ.
//
// Check numbers. The shifts are at cycles 1, 8,388,609, 16,777,217, ... (0 s, 0.311 s, 0.621 s).
// The button is pressed at 0.1 s. At 0.8 s: pins 15 and 16 are at 0 (one toggle each),
// pin 17 is at 1 (no toggles), pins 18, 19, 20 are at 0 (one toggle each).
module chain_good (
    input  wire       clk,
    input  wire       en,
    input  wire       d,
    output reg  [2:0] q = 3'b000
);
    always @(posedge clk) begin
        if (en) begin
            q[0] <= d;
            q[1] <= q[0];
            q[2] <= q[1];
        end
    end
endmodule

module chain_bad (
    input  wire       clk,
    input  wire       en,
    input  wire       d,
    output reg  [2:0] q = 3'b000
);
    always @(posedge clk) begin
        if (en) begin
            q[0] = d;
            q[1] = q[0];
            q[2] = q[1];
        end
    end
endmodule

module top (
    input  wire       clk,
    input  wire       btn1,
    output wire [5:0] led
);
    reg [22:0] div = 0;
    always @(posedge clk) div <= div + 1'b1;
    wire en = (div == 23'd0);

    wire [2:0] good;
    wire [2:0] bad;

    chain_good u_good (.clk(clk), .en(en), .d(btn1), .q(good));
    chain_bad  u_bad  (.clk(clk), .en(en), .d(btn1), .q(bad));

    assign led = {~bad, ~good};
endmodule
