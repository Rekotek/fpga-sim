// Expected behavior: button S1 bounces for 5 ms after each press and release
// (the setting bounceMs of part s1 in fpgasim.json).
// led[2:0] is a press counter with debouncing: exactly +1 per press.
// led[5:3] is a counter without debouncing: it counts every rising edge of the button and grows by
// at least 3 per press and release. An LED is lit when its output is 0.
// Check numbers: three presses (at 0.1, 0.5 and 0.9 s), each released after 0.2 s: pin 15
// toggles 3 times, pin 16 once, pin 18 at least 9 times.
module top (
    input  wire       clk,
    input  wire       btn,
    output wire [5:0] led
);
    // The button counts as settled when it holds its level for 10 ms, longer than the bounce.
    localparam [18:0] STABLE_TICKS = 19'd270_000;

    // Synchronizer: the button is not related to the clock.
    reg [1:0] sync = 2'b00;
    always @(posedge clk) sync <= {sync[0], btn};
    wire pressed = sync[1];

    // Without debouncing: +1 on every rising edge, including the edges of the bounce.
    reg       pressed_d = 1'b0;
    reg [2:0] cnt_raw   = 3'd0;
    always @(posedge clk) begin
        pressed_d <= pressed;
        if (pressed && !pressed_d) cnt_raw <= cnt_raw + 3'd1;
    end

    // With debouncing: a new level is accepted after it has held for STABLE_TICKS clock cycles.
    reg        stable    = 1'b0;
    reg [18:0] hold      = 19'd0;
    reg [2:0]  cnt_clean = 3'd0;
    always @(posedge clk) begin
        if (pressed == stable) begin
            hold <= 19'd0;
        end else if (hold == STABLE_TICKS - 19'd1) begin
            hold   <= 19'd0;
            stable <= pressed;
            if (pressed) cnt_clean <= cnt_clean + 3'd1;
        end else begin
            hold <= hold + 19'd1;
        end
    end

    assign led = ~{cnt_raw, cnt_clean};
endmodule
