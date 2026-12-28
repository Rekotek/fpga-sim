// Lesson 6 testbench, step 3: three presses of S1, reset with S2, S1 while S2 is held, S1 again.
// Both buttons bounce. The task move "moves" a button with bounce.
`timescale 1ns / 100ps

module tb_top;
    localparam integer BOUNCE = 3;    // how many times the contact bounces

    reg        clk = 1'b0;
    reg  [1:0] btn = 2'b00;           // btn[0] = S1, btn[1] = S2
    wire [5:0] led;

    always #18.5 clk = ~clk;          // period 37 ns, like 27 MHz

    // CLK_HZ = 1000: one clock = "1 ms", the debouncer samples every 10 clocks.
    top #(.CLK_HZ(1000)) dut (.clk(clk), .btn_s1(btn[0]), .btn_s2(btn[1]), .led(led));

    wire [5:0] count = ~led;          // what the LEDs show
    integer    n, errors = 0;

    // Move button i to position v (1 = pressed) with bounce and wait.
    task move (input integer i, input v);
        integer k;
        begin
            for (k = 0; k < BOUNCE; k = k + 1) begin
                btn[i] = v;   #60;    // the contact went to the new position...
                btn[i] = ~v;  #40;    // ...and bounced back
            end
            btn[i] = v;  #1500;       // finally it settled; wait "40 ms"
        end
    endtask

    // Check that the LEDs show want.
    task check (input [5:0] want);
        begin
            $display("   %2d      %2d", count, want);
            if (count !== want) errors = errors + 1;
        end
    endtask

    initial begin
        $dumpfile("tb_top.vcd");
        $dumpvars(0, tb_top);
        $display("action                   count  expected");

        #100;
        for (n = 1; n <= 3; n = n + 1) begin
            move(0, 1'b1);  move(0, 1'b0);
            $write("S1 pressed and released");  check(n);
        end
        move(1, 1'b1);                        $write("S2 pressed and held    ");  check(0);
        move(0, 1'b1);  move(0, 1'b0);        $write("S1 while S2 is held    ");  check(0);
        move(1, 1'b0);                        $write("S2 released            ");  check(0);
        move(0, 1'b1);  move(0, 1'b0);        $write("S1 pressed and released");  check(1);

        if (errors == 0) $display("TEST PASSED");
        else             $display("TEST FAILED: %0d errors", errors);
        $finish;
    end
endmodule
