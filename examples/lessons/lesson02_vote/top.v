// Lesson 2, task 3: majority vote of three.
// LED0 is lit when at least two of the three votes are "yes".
module top (
    input  wire btn_s1,   // button S1, pin 88, pressed = 1
    input  wire btn_s2,   // button S2, pin 87, pressed = 1
    input  wire vote3,    // third vote: a wire on pin 73 (left header, contact 1)
    output wire led0      // LED0, pin 15, lit at 0
);
    wire a, b, c, yes;
    assign a = btn_s1;
    assign b = btn_s2;
    assign c = vote3;

    assign yes  = (a & b) | (a & c) | (b & c);   // at least two "yes"
    assign led0 = ~yes;                          // the LED lights at zero
endmodule
