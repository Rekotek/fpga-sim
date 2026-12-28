// Lesson 8, practice 4: "breathing", LED0 smoothly brightens and dims.
// A state machine of two states: IN (duty grows) and OUT (duty falls).
// duty changes by 1 on a tick 256 times a second: breathing in ≈ 1 s, out ≈ 1 s.
// LED5 is lit while breathing out: you can see which state the machine is in.
module top #(
    parameter integer CLK_HZ = 27_000_000   // clk frequency; the testbench sets a lower one
) (
    input  wire       clk,      // 27 MHz, pin 4
    output wire [5:0] led       // LED0..LED5, pins 15..20, lit at 0
);
    // Divider: a tick 256 times a second.
    localparam integer LAST = CLK_HZ / 256 - 1;      // 105 467 → 17 bits
    reg  [16:0] div = 17'd0;
    wire        tick = (div == LAST);

    always @(posedge clk) begin
        if (tick) div <= 17'd0;
        else      div <= div + 1'b1;
    end

    // State machine: two states.
    localparam S_UP   = 1'b0,   // breathing in: brighter
               S_DOWN = 1'b1;   // breathing out: dimmer

    reg       state = S_UP;
    reg       next;             // NOT a register: assigned in always @(*)
    reg [7:0] duty  = 8'd0;     // brightness of LED0: 0..255

    // Block 1, combinational: when to turn around.
    always @(*) begin
        next = state;                           // by default, in the same direction
        case (state)
            S_UP:    if (duty == 8'd255) next = S_DOWN;   // reached the top
            S_DOWN:  if (duty == 8'd0)   next = S_UP;     // reached the bottom
            default: next = S_UP;
        endcase
    end

    // Block 2, clocked: on the tick, remember the state and make a step of duty.
    always @(posedge clk) begin
        if (tick) begin
            state <= next;
            if (next == S_UP) duty <= duty + 1'b1;
            else              duty <= duty - 1'b1;
        end
    end

    // PWM: a counter + a comparator, as in practices 1-3.
    reg [7:0] cnt = 8'd0;

    always @(posedge clk)
        cnt <= cnt + 1'b1;

    wire pwm = (cnt < duty);

    // LED0 is "breathing", LED5 is lit while breathing out, the others are off.
    assign led = ~{state == S_DOWN, 4'b0000, pwm};
endmodule
