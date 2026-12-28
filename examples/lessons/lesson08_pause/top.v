// Lesson 8, task "Breathing with a pause" (answer key): after breathing out, LED0 is off
// for half a second, then it breathes in again. A state machine of three states: IN, OUT, PAUSE.
// LED5 is lit while breathing out, LED4 during the pause.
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

    // State machine: three states need 2 bits now.
    localparam [1:0] S_UP    = 2'd0,   // breathing in: brighter
                     S_DOWN  = 2'd1,   // breathing out: dimmer
                     S_PAUSE = 2'd2;   // pause: off

    // Pause length in ticks: 128 / 256 = 0.5 s. The number 128 takes 8 bits,
    // but 7 are enough for the counter p: it counts 0..127 (we compare with T_PAUSE - 1).
    localparam [7:0] T_PAUSE = 8'd128;

    reg [1:0] state = S_UP;
    reg [1:0] next;             // NOT a register: assigned in always @(*)
    reg [7:0] duty  = 8'd0;     // brightness of LED0: 0..255
    reg [6:0] p     = 7'd0;     // how many ticks have passed in this state

    // Block 1, combinational: when to turn around.
    always @(*) begin
        next = state;                           // by default, in the same direction
        case (state)
            S_UP:    if (duty == 8'd255) next = S_DOWN;   // reached the top
            S_DOWN:  if (duty == 8'd0)   next = S_PAUSE;  // reached the bottom
            S_PAUSE: if (p == T_PAUSE - 1) next = S_UP;   // rested
            default: next = S_UP;
        endcase
    end

    // Block 2, clocked: on the tick, remember the state and make a step of duty.
    always @(posedge clk) begin
        if (tick) begin
            state <= next;
            if (next == S_UP)        duty <= duty + 1'b1;
            else if (next == S_DOWN) duty <= duty - 1'b1;   // during the pause duty stays
            if (next != state) p <= 7'd0;                   // a new state: count again
            else               p <= p + 1'b1;
        end
    end

    // PWM: a counter + a comparator, as in the lesson.
    reg [7:0] cnt = 8'd0;

    always @(posedge clk)
        cnt <= cnt + 1'b1;

    wire pwm = (cnt < duty);

    // LED0 is "breathing", LED5 is breathing out, LED4 is the pause, the others are off.
    assign led = ~{state == S_DOWN, state == S_PAUSE, 3'b000, pwm};
endmodule
