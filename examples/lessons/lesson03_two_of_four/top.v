// Lesson 3, task: "exactly two of four".
// LED0 is lit when exactly two of the four inputs are pressed (switched on).
// A truth table with 4 inputs = one LUT4.
module top (
    input  wire btn_s1,   // button S1, pin 88, pressed = 1
    input  wire btn_s2,   // button S2, pin 87, pressed = 1
    input  wire in3,      // a wire on pin 73 (left header, contact 1)
    input  wire in4,      // a wire on pin 74 (left header, contact 2)
    output wire led0      // LED0, pin 15, lit at 0
);
    wire a, b, c, d, two;
    assign a = btn_s1;
    assign b = btn_s2;
    assign c = in3;
    assign d = in4;

    // Six ways to choose a pair out of four; the other two inputs must be 0.
    assign two = (a & b & ~c & ~d) | (a & ~b & c & ~d) | (a & ~b & ~c & d)
               | (~a & b & c & ~d) | (~a & b & ~c & d) | (~a & ~b & c & d);

    assign led0 = ~two;   // the LED lights at zero
endmodule
