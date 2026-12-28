// Testbench of the "Turn around" task: the light runs toward LED5, S1 turns it around, S2 resets.
`timescale 1ns / 100ps

module tb_top;
    localparam integer BOUNCE = 3;

    reg        clk = 1'b0;
    reg  [1:0] btn = 2'b00;           // btn[0] = S1, btn[1] = S2
    wire [5:0] led;

    always #18.5 clk = ~clk;

    // CLK_HZ = 2400: debouncing every 24 clocks, a step of the light every 300 clocks.
    top #(.CLK_HZ(2400)) dut (.clk(clk), .btn_s1(btn[0]), .btn_s2(btn[1]), .led(led));

    wire [5:0] on = ~led;
    integer    errors = 0;

    task move (input integer i, input v);
        integer k;
        begin
            for (k = 0; k < BOUNCE; k = k + 1) begin
                btn[i] = v;   #60;
                btn[i] = ~v;  #40;
            end
            btn[i] = v;
        end
    endtask

    // Wait for n steps of the light (the tick inside dut) and check the position.
    task steps (input integer n, input [5:0] want);
        begin
            repeat (n) begin
                @(posedge dut.tick);          // the tick came...
                @(posedge clk);               // ...on this edge the ring made a step
            end
            @(negedge clk);
            $display("%b   %b", on, want);
            if (on !== want) errors = errors + 1;
        end
    endtask

    initial begin
        $dumpfile("tb_top.vcd");
        $dumpvars(0, tb_top);
        $display("LED5..0  expected");
        steps(2, 6'b000100);                       // two steps toward LED5
        move(0, 1'b1); #3000; move(0, 1'b0); #3000; // S1: turn around (between steps)
        steps(2, 6'b000001);                       // back toward LED0
        steps(1, 6'b100000);                       // and over the edge around the ring
        move(1, 1'b1); #3000;                      // S2 pressed: reset
        $display("%b   %b  (S2 held)", on, 6'b000001);
        if (on !== 6'b000001) errors = errors + 1;
        steps(1, 6'b000001);                       // while S2 is pressed, the light stands still
        move(1, 1'b0); #3000;
        steps(2, 6'b000100);                       // after the reset, toward LED5 again

        if (errors == 0) $display("TEST PASSED");
        else             $display("TEST FAILED: %0d errors", errors);
        $finish;
    end
endmodule
