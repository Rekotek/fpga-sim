// Lesson 9 testbench, practice 1: we press S1 three times, the testbench itself works
// as a UART receiver ("like the Mac"): it catches the start bit, reads 8 bits in their middles.
`timescale 1ns / 100ps

module tb_top;
    localparam integer BOUNCE = 3;    // how many times the contact bounces
    // CLK_HZ = 1000, BAUD = 100: 10 clocks per bit, a bit = 10 × 37 = 370 ns.
    localparam integer BIT_NS = 370;

    reg        clk = 1'b0;
    reg        btn = 1'b0;            // S1
    wire       tx;
    wire [5:0] led;

    always #18.5 clk = ~clk;          // period 37 ns, like 27 MHz

    top #(.CLK_HZ(1000), .BAUD(100)) dut (.clk(clk), .btn_s1(btn),
                                         .uart_tx(tx), .led(led));

    // ---------- Receiver in the testbench ----------
    reg [7:0] b, shown;
    integer   k, got = 0, errors = 0;

    always begin
        @(negedge tx);                // the line fell: the start bit began
        #(BIT_NS / 2);                // the middle of the start bit
        if (tx !== 1'b0) errors = errors + 1;
        for (k = 0; k < 8; k = k + 1) begin
            #(BIT_NS);                // the middle of the next bit
            b[k] = tx;                // the lowest bit comes first
        end
        #(BIT_NS);                    // the middle of the stop bit
        got = got + 1;
        shown = (b >= 8'h20 && b < 8'h7F) ? b : ".";   // non-printable ones as a dot
        $display("%t  byte %0d: %b = 0x%h = '%c', stop bit %b",
                 $realtime, got, b, b, shown, tx);
        if (b !== "H" || tx !== 1'b1) errors = errors + 1;
    end

    // Move the button to position v (1 = pressed) with bounce and wait.
    task move (input v);
        integer j;
        begin
            for (j = 0; j < BOUNCE; j = j + 1) begin
                btn = v;   #60;
                btn = ~v;  #40;
            end
            btn = v;  #1500;
        end
    endtask

    initial begin
        $dumpfile("tb_top.vcd");
        $dumpvars(0, tb_top);
        $timeformat(-9, 0, " ns", 8);
        #100;
        if (tx !== 1'b1) errors = errors + 1;     // an idle line = 1
        repeat (3) begin
            move(1'b1);  move(1'b0);              // press and release S1
            #3000;                                // a frame = 10 bits = 3700 ns
        end
        $display("sent (LED) %0d, received %0d", ~led, got);
        if (got != 3 || ~led != 6'd3) errors = errors + 1;
        if (errors == 0) $display("TEST PASSED");
        else             $display("TEST FAILED: %0d errors", errors);
        $finish;
    end
endmodule
