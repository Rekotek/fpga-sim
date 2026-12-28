// Lesson 9, practice 2: on a press of S1 the board sends the line "Hello" and a line break to the Mac.
// The line is kept in a small table (ROM), a case in always @(*), like the gamma table in lesson 8.
// LED0..LED5 show how many lines have been sent.
module top #(
    parameter integer CLK_HZ = 27_000_000,  // clk frequency; the testbench sets a lower one
    parameter integer BAUD   = 115_200      // UART speed; the testbench sets a lower one
) (
    input  wire       clk,      // 27 MHz, pin 4
    input  wire       btn_s1,   // button S1, pin 88: send the line
    output wire       uart_tx,  // UART: from the FPGA to BL616 and on to the Mac, pin 69
    output wire [5:0] led       // LED0..LED5, pins 15..20, lit at 0
);
    // ---------- Button S1: as in practice 1 ----------
    localparam PRESSED = 1'b1;              // pressed = 1, checked on the board
    wire s1_in = (btn_s1 == PRESSED);

    reg s1_meta = 1'b0, s1_sync = 1'b0;

    always @(posedge clk) begin
        s1_meta <= s1_in;
        s1_sync <= s1_meta;
    end

    localparam integer DB_LAST = CLK_HZ / 100 - 1;   // a tick every 10 ms
    reg  [18:0] db_div = 19'd0;
    wire        db_tick = (db_div == DB_LAST);

    always @(posedge clk) begin
        if (db_tick) db_div <= 19'd0;
        else         db_div <= db_div + 1'b1;
    end

    reg s1_db = 1'b0, s1_prev = 1'b0;

    always @(posedge clk) begin
        if (db_tick) s1_db <= s1_sync;
        s1_prev <= s1_db;
    end

    wire s1_press = s1_db & ~s1_prev;

    // ---------- The line: a table of 7 bytes ----------
    localparam [2:0] LAST_CHAR = 3'd6;      // number of the last character

    reg [2:0] i = 3'd0;                     // number of the character in the line
    reg [7:0] char;                         // NOT a register: a table

    always @(*) begin
        case (i)
            3'd0:    char = "H";
            3'd1:    char = "e";
            3'd2:    char = "l";
            3'd3:    char = "l";
            3'd4:    char = "o";
            3'd5:    char = 8'h0D;          // \r is a carriage return
            3'd6:    char = 8'h0A;          // \n is a new line
            default: char = 8'h00;
        endcase
    end

    // ---------- Sending: character by character, as soon as the transmitter is free ----------
    reg  sending = 1'b0;                    // 1 until the whole line is sent
    wire busy;
    wire send = sending & ~busy;            // one clock: the transmitter is free, we give it a byte

    always @(posedge clk) begin
        if (!sending) begin
            if (s1_press) begin
                sending <= 1'b1;
                i       <= 3'd0;
            end
        end else if (send) begin
            if (i == LAST_CHAR) sending <= 1'b0;   // the last character is handed over
            else                i <= i + 1'b1;
        end
    end

    uart_tx #(.CLK_HZ(CLK_HZ), .BAUD(BAUD)) tx0 (
        .clk   (clk),
        .start (send),
        .data  (char),
        .tx    (uart_tx),
        .busy  (busy)
    );

    // ---------- Line counter on the LEDs ----------
    reg [5:0] lines = 6'd0;

    always @(posedge clk)
        if (send && i == LAST_CHAR) lines <= lines + 1'b1;

    assign led = ~lines;
endmodule
