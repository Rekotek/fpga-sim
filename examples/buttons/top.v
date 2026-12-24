// Expected behavior: led[0] is lit while button S1 is pressed, led[1] while S2 is pressed,
// led[2] while both are pressed. led[3..5] stay off. An LED is lit when its output is 0.
// The design has no clock: the outputs are recomputed when the inputs change.
// The board buttons connect the pin to 3.3 V, so the inputs need a pull-down (PULL_MODE=DOWN).
module top (
    input  wire       btn1,
    input  wire       btn2,
    output wire [5:0] led
);
    assign led[0] = ~btn1;
    assign led[1] = ~btn2;
    assign led[2] = ~(btn1 & btn2);
    assign led[5:3] = 3'b111;
endmodule
