// Lesson 9, practice 1: on a press of S1 the board sends the letter "H" to the Mac.
// The button is the chain from lesson 6 (synchronizer, debouncer, edge),
// the transmitter is a separate module uart_tx (the file uart_tx.v).
// LED0..LED5 show how many letters have been sent (a binary counter).
module top #(
    parameter integer CLK_HZ = 27_000_000,  // clk frequency; the testbench sets a lower one
    parameter integer BAUD   = 115_200      // UART speed; the testbench sets a lower one
) (
    input  wire       clk,      // 27 MHz, pin 4
    input  wire       btn_s1,   // button S1, pin 88: send the letter
    output wire       uart_tx,  // UART: from the FPGA to BL616 and on to the Mac, pin 69
    output wire [5:0] led       // LED0..LED5, pins 15..20, lit at 0
);
    // ---------- Button S1: as in lessons 6-8 ----------
    // Button polarity: "pressed = 1", checked on the board.
    localparam PRESSED = 1'b1;
    wire s1_in = (btn_s1 == PRESSED);

    reg s1_meta = 1'b0, s1_sync = 1'b0;     // synchronizer

    always @(posedge clk) begin
        s1_meta <= s1_in;
        s1_sync <= s1_meta;
    end

    localparam integer DB_LAST = CLK_HZ / 100 - 1;   // a tick every 10 ms: 269 999 → 19 bits
    reg  [18:0] db_div = 19'd0;
    wire        db_tick = (db_div == DB_LAST);

    always @(posedge clk) begin
        if (db_tick) db_div <= 19'd0;
        else         db_div <= db_div + 1'b1;
    end

    reg s1_db = 1'b0, s1_prev = 1'b0;       // debouncer and edge

    always @(posedge clk) begin
        if (db_tick) s1_db <= s1_sync;
        s1_prev <= s1_db;
    end

    wire s1_press = s1_db & ~s1_prev;       // one clock per press

    // ---------- UART transmitter: an instance of the module ----------
    wire busy;

    uart_tx #(.CLK_HZ(CLK_HZ), .BAUD(BAUD)) tx0 (
        .clk   (clk),
        .start (s1_press & ~busy),          // do not disturb a frame that is still going
        .data  ("H"),                       // 8'h48 is the code of the letter H
        .tx    (uart_tx),
        .busy  (busy)
    );

    // ---------- Counter of sent letters on the LEDs ----------
    reg [5:0] sent = 6'd0;

    always @(posedge clk)
        if (s1_press & ~busy) sent <= sent + 1'b1;

    assign led = ~sent;
endmodule
