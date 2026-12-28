// Lesson 7, practice 3: the crossroads + a pedestrian crossing over road A.
// The pedestrian light is two external LEDs: red (pin 73) and green (pin 74).
// S1 is the call button: the request is remembered, and in the next "B goes" phase
// the pedestrians get green (road A stands at red at that time).
// Road A: LED0 red, LED1 yellow, LED2 green.
// Road B: LED3 red, LED4 yellow, LED5 green.
// Cycle: A goes → A blinks → A yellow → all red → B red+yellow → B goes →
//        B blinks → B yellow → all red → A red+yellow → A goes …
// S2 is a synchronous reset: "all red", then A; the request is reset too.
module top #(
    parameter integer CLK_HZ = 27_000_000   // clk frequency; the testbench sets a lower one
) (
    input  wire       clk,      // 27 MHz, pin 4
    input  wire       btn_s1,   // button S1, pin 88: pedestrian call
    input  wire       btn_s2,   // button S2, pin 87: reset
    output wire [5:0] led,      // LED0..LED5, pins 15..20, lit at 0
    output wire       ped_r,    // pedestrian red, pin 73, lit at 1
    output wire       ped_g     // pedestrian green, pin 74, lit at 1
);
    // Button polarity: "pressed = 1", checked on the board.
    localparam PRESSED = 1'b1;
    wire s1_in = (btn_s1 == PRESSED);
    wire s2_in = (btn_s2 == PRESSED);

    // Synchronizers (lesson 6).
    reg s1_meta = 1'b0, s1_sync = 1'b0;
    reg s2_meta = 1'b0, s2_sync = 1'b0;

    always @(posedge clk) begin
        s1_meta <= s1_in;
        s1_sync <= s1_meta;
        s2_meta <= s2_in;
        s2_sync <= s2_meta;
    end

    // S1: debouncing by sampling every 10 ms and an edge detector (lesson 6).
    localparam integer DB_LAST = CLK_HZ / 100 - 1;   // 269 999 → 19 bits
    reg  [18:0] db_div = 19'd0;
    wire        db_tick = (db_div == DB_LAST);

    always @(posedge clk) begin
        if (db_tick) db_div <= 19'd0;
        else         db_div <= db_div + 1'b1;
    end

    reg  s1_db = 1'b0, s1_prev = 1'b0;
    wire s1_press = s1_db & ~s1_prev;

    always @(posedge clk) begin
        if (db_tick) s1_db <= s1_sync;
        s1_prev <= s1_db;
    end

    // Divider: a tick every second, half = 1 in the first half of the second.
    localparam integer SEC_LAST = CLK_HZ - 1;        // 26 999 999 → 25 bits
    localparam integer HALF     = CLK_HZ / 2;        // 0.5 s
    reg  [24:0] div = 25'd0;
    wire        sec_tick = (div == SEC_LAST);
    wire        half     = (div < HALF);

    always @(posedge clk) begin
        if (sec_tick || s2_sync) div <= 25'd0;
        else                     div <= div + 1'b1;
    end

    // Ten states: 4 bits.
    localparam [3:0] S_A_GO    = 4'd0,   // A green,            B red
                     S_A_BLINK = 4'd1,   // A green blinks,     B red
                     S_A_YEL   = 4'd2,   // A yellow,           B red
                     S_RED_1   = 4'd3,   // all red (B next)
                     S_B_RY    = 4'd4,   // A red,              B red + yellow
                     S_B_GO    = 4'd5,   // A red,              B green
                     S_B_BLINK = 4'd6,   // A red,              B green blinks
                     S_B_YEL   = 4'd7,   // A red,              B yellow
                     S_RED_2   = 4'd8,   // all red (A next)
                     S_A_RY    = 4'd9;   // A red + yellow,     B red

    // Phase durations in seconds (the longest is 3 s, 2 bits of sec are enough).
    localparam [1:0] T_GO    = 2'd3,     // green
                     T_BLINK = 2'd2,     // green blinks
                     T_YEL   = 2'd1,     // yellow
                     T_RED   = 2'd1,     // all red
                     T_RY    = 2'd1;     // red + yellow

    reg  [3:0] state = S_RED_2;  // start with "all red"
    reg  [3:0] next;
    reg  [1:0] sec = 2'd0;
    reg  [1:0] dur;
    reg  [2:0] a, b;             // lamps of roads A and B: {green, yellow, red}

    // Outputs of the state machine: the lamps of both roads and the phase duration.
    always @(*) begin
        case (state)
            S_A_GO:    begin a = 3'b100;        b = 3'b001;        dur = T_GO;    end
            S_A_BLINK: begin a = {half, 2'b00}; b = 3'b001;        dur = T_BLINK; end
            S_A_YEL:   begin a = 3'b010;        b = 3'b001;        dur = T_YEL;   end
            S_RED_1:   begin a = 3'b001;        b = 3'b001;        dur = T_RED;   end
            S_B_RY:    begin a = 3'b001;        b = 3'b011;        dur = T_RY;    end
            S_B_GO:    begin a = 3'b001;        b = 3'b100;        dur = T_GO;    end
            S_B_BLINK: begin a = 3'b001;        b = {half, 2'b00}; dur = T_BLINK; end
            S_B_YEL:   begin a = 3'b001;        b = 3'b010;        dur = T_YEL;   end
            S_RED_2:   begin a = 3'b001;        b = 3'b001;        dur = T_RED;   end
            S_A_RY:    begin a = 3'b011;        b = 3'b001;        dur = T_RY;    end
            default:   begin a = 3'b001;        b = 3'b001;        dur = T_RED;   end
        endcase
    end

    wire phase_end = sec_tick && (sec == dur - 1'b1);

    // Transition logic: ten arrows around the cycle.
    always @(*) begin
        next = state;
        case (state)
            S_A_GO:    if (phase_end) next = S_A_BLINK;
            S_A_BLINK: if (phase_end) next = S_A_YEL;
            S_A_YEL:   if (phase_end) next = S_RED_1;
            S_RED_1:   if (phase_end) next = S_B_RY;
            S_B_RY:    if (phase_end) next = S_B_GO;
            S_B_GO:    if (phase_end) next = S_B_BLINK;
            S_B_BLINK: if (phase_end) next = S_B_YEL;
            S_B_YEL:   if (phase_end) next = S_RED_2;
            S_RED_2:   if (phase_end) next = S_A_RY;
            S_A_RY:    if (phase_end) next = S_A_GO;
            default:   next = S_RED_2;       // 10..15 are foreign: "all red"
        endcase
    end

    always @(posedge clk) begin
        if (s2_sync) begin
            state <= S_RED_2;
            sec   <= 2'd0;
        end else begin
            state <= next;
            if (next != state) sec <= 2'd0;
            else if (sec_tick) sec <= sec + 1'b1;
        end
    end

    assign led = ~{b, a};   // LED5..LED3 are road B, LED2..LED0 are road A

    // Pedestrians. ped_req is the request: "someone pressed S1 and is waiting".
    // ped_go means "pedestrians walk in this B_GO phase": decided when B_GO is entered
    // and unchanged until the next entry.
    reg ped_req = 1'b0, ped_go = 1'b0;
    wire enter_b_go = (next == S_B_GO) && (state != S_B_GO);   // we are about to enter B_GO

    always @(posedge clk) begin
        if (s2_sync) begin
            ped_req <= 1'b0;
            ped_go  <= 1'b0;
        end else begin
            if (enter_b_go) begin
                ped_go  <= ped_req;          // there was a request: pedestrians walk in this phase
                ped_req <= s1_press;         // the request is served (a new one goes to the next cycle)
            end else if (s1_press) begin
                ped_req <= 1'b1;             // remember the press
            end
        end
    end

    assign ped_g = (state == S_B_GO) && ped_go;  // green only while road A stands
    assign ped_r = ~ped_g;
endmodule
