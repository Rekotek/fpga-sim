// An example for the Tang Nano 9K board.
// Expected behavior: a counter adds 1 every 0.25 s and drives the six LEDs:
// led[0] toggles 4 times a second, led[5] once every 8 s.
// Check numbers: S1 is pressed from 1.1 to 1.6 s, S2 from 2.1 to 2.2 s; in 2.6 s pin 10
// toggles 7 times, pin 11 4 times, pin 13 2 times.
// While S1 is pressed, the count stops. Pressing S2 clears the counter. An LED is lit when its output is 0.
// The board buttons connect the pin to ground: pressed = 0. The board has pull-up resistors to 1.8 V
// on the buttons, so PULL_MODE=UP in top.cst is optional.
// The buttons and LEDs of the 9K are in the 1.8 V bank, so they have IO_TYPE=LVCMOS18 in top.cst.
module top (
    input  wire       clk,      // 27 MHz, pin 52
    input  wire       btn_s1,   // button S1, pin 3
    input  wire       btn_s2,   // button S2, pin 4
    output wire [5:0] led       // LEDs, pins 10, 11, 13, 14, 15, 16
);
    localparam integer CLK_HZ = 27_000_000;
    localparam integer TICK   = CLK_HZ / 4;      // count period: 0.25 s

    reg [22:0] div = 0;
    reg [5:0]  cnt = 0;
    reg [1:0]  s1  = 2'b11, s2 = 2'b11;          // button synchronizers

    always @(posedge clk) begin
        s1 <= {s1[0], btn_s1};
        s2 <= {s2[0], btn_s2};
        if (!s2[1]) begin
            div <= 0;
            cnt <= 0;
        end else if (s1[1]) begin
            if (div == TICK - 1) begin
                div <= 0;
                cnt <= cnt + 1'b1;
            end else begin
                div <= div + 1'b1;
            end
        end
    end

    assign led = ~cnt;
endmodule
