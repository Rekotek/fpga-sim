// Lesson 9 testbench, practice 3: echo. The testbench plays the Mac: it sends
// bytes to uart_rx (the task send_byte) and receives the answer from uart_tx.
`timescale 1ns / 100ps

module tb_top;
    localparam integer BIT_NS = 370;  // CLK_HZ = 1000, BAUD = 100: a bit = 10 clocks

    reg        clk = 1'b0;
    reg        rx  = 1'b1;            // the line from the "Mac": 1 when idle
    wire       tx;
    wire [5:0] led;

    always #18.5 clk = ~clk;

    top #(.CLK_HZ(1000), .BAUD(100)) dut (.clk(clk), .uart_rx(rx),
                                         .uart_tx(tx), .led(led));

    // ---------- The "Mac" sends: one 8N1 frame on the line rx ----------
    task send_byte (input [7:0] c);
        integer j;
        begin
            rx = 1'b0;  #(BIT_NS);            // start bit
            for (j = 0; j < 8; j = j + 1) begin
                rx = c[j];  #(BIT_NS);        // data, lowest bit first
            end
            rx = 1'b1;  #(BIT_NS);            // stop bit
        end
    endtask

    // ---------- The "Mac" receives: everything that came on tx ----------
    reg [7:0] b, shown;
    reg [7:0] echo [0:15];
    integer   k, got = 0, errors = 0;

    always begin
        @(negedge tx);
        #(BIT_NS / 2);
        for (k = 0; k < 8; k = k + 1) begin
            #(BIT_NS);
            b[k] = tx;
        end
        #(BIT_NS);
        if (tx !== 1'b1) errors = errors + 1;
        echo[got] = b;
        got = got + 1;
    end

    reg [8*5-1:0] msg = "FPGA!";
    integer n;

    initial begin
        $dumpfile("tb_top.vcd");
        $dumpvars(0, tb_top);
        #1013;                                // not a multiple of the clock: a foreign generator
        for (n = 0; n < 5; n = n + 1) begin
            send_byte(msg[8*(4 - n) +: 8]);
            #(2 * BIT_NS);                    // a pause, as between key presses
        end
        #5000;
        $display("sent       received");
        for (n = 0; n < 5; n = n + 1) begin
            if (n >= got)                                shown = "-";  // did not arrive
            else if (echo[n] >= 8'h20 && echo[n] < 8'h7F) shown = echo[n];
            else                                         shown = ".";  // not printable
            $display("    %c         %c", msg[8*(4 - n) +: 8], shown);
            if (echo[n] !== msg[8*(4 - n) +: 8]) errors = errors + 1;
        end
        $display("bytes received in total: %0d", got);
        $display("LED now: %b ('!' = 0x21 = 00100001)", ~led);
        if (got != 5 || ~led != 6'b100001) errors = errors + 1;
        if (errors == 0) $display("TEST PASSED");
        else             $display("TEST FAILED: %0d errors", errors);
        $finish;
    end
endmodule
