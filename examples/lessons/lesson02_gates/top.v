// Lesson 2: six logic gates on two buttons.
// A purely combinational circuit: no clock, no memory.
module top (
    input  wire       btn_s1,   // button S1, pin 88, pressed = 1
    input  wire       btn_s2,   // button S2, pin 87, pressed = 1
    output wire [5:0] led       // LED0..LED5, pins 15..20, lit at 0
);
    // Short names for the inputs: these are just wires.
    wire a, b;
    assign a = btn_s1;
    assign b = btn_s2;

    // f holds the "logical" results: 1 means "the LED must be lit".
    wire [5:0] f;
    assign f[0] = ~a;          // LED0: NOT S1
    assign f[1] = a & b;       // LED1: AND
    assign f[2] = a | b;       // LED2: OR
    assign f[3] = a ^ b;       // LED3: XOR
    assign f[4] = ~(a & b);    // LED4: NAND
    assign f[5] = ~(a | b);    // LED5: NOR

    // The LEDs light at zero, so we invert all six bits at once.
    assign led = ~f;
endmodule
