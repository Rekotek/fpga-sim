// Lesson 8 testbench: brightness with buttons. We press S1 and S2 (with bounce, the task move
// from lesson 6), after each series of presses we check the level and count
// how many clocks out of 256 (one PWM period) LED0 is lit.
`timescale 1ns / 100ps

module tb_top;
    localparam integer BOUNCE = 3;    // how many times the contact bounces

    reg        clk = 1'b0;
    reg  [1:0] btn = 2'b00;           // btn[0] = S1, btn[1] = S2
    wire [5:0] led;

    always #18.5 clk = ~clk;          // period 37 ns, like 27 MHz

    // CLK_HZ = 1000: one clock = "1 ms", the debouncer samples every 10 clocks.
    top #(.CLK_HZ(1000)) dut (.clk(clk), .btn_s1(btn[0]), .btn_s2(btn[1]), .led(led));

    wire [3:0] level = ~led[4:1];     // the level number on LED1..LED4
    integer    n, errors = 0;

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

    // Press and release button i (0 = S1, 1 = S2) n times in a row.
    task press (input integer i, input integer times);
        integer k;
        begin
            for (k = 0; k < times; k = k + 1) begin
                move(i, 1'b1);  move(i, 1'b0);
            end
        end
    endtask

    // Check the level and count how many clocks out of 256 LED0 is lit.
    task check (input [3:0] want);
        integer t, ones;
        begin
            ones = 0;
            for (t = 0; t < 256; t = t + 1) begin
                @(negedge clk);
                if (led[0] == 1'b0) ones = ones + 1;    // lit at 0
            end
            $display("%7d %7d %12d %7d", level, want, ones, want * 17);
            if (level !== want || ones != want * 17) errors = errors + 1;
        end
    endtask

    initial begin
        $dumpfile("tb_top.vcd");
        $dumpvars(0, tb_top);
        $display("action         level expected lit of 256 expected");
        #100;
        $write("after flashing ");  check(8);
        press(0, 3);   $write("S1 × 3         ");  check(11);
        press(0, 6);   $write("S1 × 6         ");  check(15);   // stopped at 15
        press(1, 16);  $write("S2 × 16        ");  check(0);    // stopped at 0
        press(1, 2);   $write("S2 × 2         ");  check(0);
        press(0, 1);   $write("S1 × 1         ");  check(1);

        if (errors == 0) $display("TEST PASSED");
        else             $display("TEST FAILED: %0d errors", errors);
        $finish;
    end
endmodule
