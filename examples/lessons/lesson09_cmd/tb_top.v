// Lesson 9 testbench, practice 4: commands. The "Mac" types 1 3 6 x 3 0 5,
// after each character we check the LEDs and the echo.
`timescale 1ns / 100ps

module tb_top;
    localparam integer BIT_NS = 370;  // CLK_HZ = 1000, BAUD = 100: a bit = 10 clocks

    reg        clk = 1'b0;
    reg        rx  = 1'b1;
    wire       tx;
    wire [5:0] led;

    always #18.5 clk = ~clk;

    top #(.CLK_HZ(1000), .BAUD(100)) dut (.clk(clk), .uart_rx(rx),
                                         .uart_tx(tx), .led(led));

    task send_byte (input [7:0] c);
        integer j;
        begin
            rx = 1'b0;  #(BIT_NS);
            for (j = 0; j < 8; j = j + 1) begin
                rx = c[j];  #(BIT_NS);
            end
            rx = 1'b1;  #(BIT_NS);
        end
    endtask

    // Echo receiver: the last received byte.
    reg [7:0] b, last = 8'h00;
    integer   k, errors = 0;

    always begin
        @(negedge tx);
        #(BIT_NS / 2);
        for (k = 0; k < 8; k = k + 1) begin
            #(BIT_NS);
            b[k] = tx;
        end
        #(BIT_NS);
        last = b;
    end

    // Type character c, wait for the echo and check the LEDs (want: 1 = lit).
    task key (input [7:0] c, input [5:0] want);
        begin
            send_byte(c);
            #4000;                            // echo: 10 more bits = 3700 ns
            $display("   %c      %c     %b   %b", c, last, ~led, want);
            if (last !== c || ~led !== want) errors = errors + 1;
        end
    endtask

    initial begin
        $dumpfile("tb_top.vcd");
        $dumpvars(0, tb_top);
        #1013;
        $display("key      echo  LED5..0  expected");
        key("1", 6'b000001);
        key("3", 6'b000101);
        key("6", 6'b100101);
        key("x", 6'b100101);    // not a command: nothing changes
        key("3", 6'b100001);    // a second press turns it off
        key("0", 6'b000000);
        key("5", 6'b010000);
        if (errors == 0) $display("TEST PASSED");
        else             $display("TEST FAILED: %0d errors", errors);
        $finish;
    end
endmodule
