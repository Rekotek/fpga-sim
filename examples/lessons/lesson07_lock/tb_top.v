// Lesson 7 testbench: a code lock. The table says which button to press and which
// state the machine must end up in. The buttons bounce, as in lesson 6.
`timescale 1ns / 100ps

module tb_top;
    localparam integer BOUNCE = 3;    // how many times the contact bounces
    localparam integer N      = 12;   // rows in the table

    reg        clk = 1'b0;
    reg  [1:0] btn = 2'b00;           // btn[0] = S1, btn[1] = S2
    wire [5:0] led;

    always #18.5 clk = ~clk;          // period 37 ns, like 27 MHz

    // CLK_HZ = 1000: one clock = "1 ms", the debouncer samples every 10 clocks.
    top #(.CLK_HZ(1000)) dut (.clk(clk), .btn_s1(btn[0]), .btn_s2(btn[1]), .led(led));

    wire [5:0] on = ~led;             // 1 = lit

    // Table of expectations: the button (1 = S1, 2 = S2) and the state after the press.
    integer key  [1:N];
    integer want [1:N];
    integer n, errors = 0;

    // Move button i to position v (1 = pressed) with bounce and wait.
    task move (input integer i, input v);
        integer k;
        begin
            for (k = 0; k < BOUNCE; k = k + 1) begin
                btn[i] = v;   #60;
                btn[i] = ~v;  #40;
            end
            btn[i] = v;  #1500;
        end
    endtask

    // Press and release a button: 1 = S1, 2 = S2.
    task press (input integer b);
        begin
            move(b - 1, 1'b1);
            move(b - 1, 1'b0);
        end
    endtask

    initial begin
        // Code S1 S2 S2 S1. First correct, then close, then mistakes.
        key[1]  = 1; want[1]  = 1;   // S1          → S_1
        key[2]  = 2; want[2]  = 2;   // S1 S2       → S_12
        key[3]  = 2; want[3]  = 3;   // S1 S2 S2    → S_122
        key[4]  = 1; want[4]  = 4;   // the code is correct → S_OPEN
        key[5]  = 2; want[5]  = 0;   // open, any press → S_0
        key[6]  = 2; want[6]  = 0;   // S2 first is wrong, we stay in S_0
        key[7]  = 1; want[7]  = 1;   // S1          → S_1
        key[8]  = 1; want[8]  = 0;   // S1 S1 is wrong → S_0
        key[9]  = 1; want[9]  = 1;   // again: S1  → S_1
        key[10] = 2; want[10] = 2;   // S1 S2       → S_12
        key[11] = 1; want[11] = 0;   // S1 S2 S1 is wrong → S_0
        key[12] = 2; want[12] = 0;   // S2 is wrong, we stay in S_0

        $dumpfile("tb_top.vcd");
        $dumpvars(0, tb_top);
        $display("step button  state  LED5..0  expected");

        #100;
        for (n = 1; n <= N; n = n + 1) begin
            press(key[n]);
            $display("%2d     S%0d      %0d    %b     %0d",
                     n, key[n], dut.state, on, want[n]);
            if (dut.state !== want[n]) errors = errors + 1;
        end

        if (errors == 0) $display("TEST PASSED");
        else             $display("TEST FAILED: %0d errors", errors);
        $finish;
    end
endmodule
