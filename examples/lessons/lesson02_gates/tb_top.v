// Lesson 2 testbench: tries all four combinations of the buttons
// and checks the LEDs against the truth table.
module tb_top;
    reg        s1 = 1'b0;
    reg        s2 = 1'b0;
    wire [5:0] led;

    top dut (.btn_s1(s1), .btn_s2(s2), .led(led));

    integer i;
    integer errors = 0;
    reg [5:0] expected;   // 1 = the LED must be lit

    initial begin
        $display(" S1 S2 | NOT AND OR XOR NAND NOR  (1 = lit)");
        for (i = 0; i < 4; i = i + 1) begin
            {s1, s2} = i[1:0];
            #10;
            expected = { ~(s1 | s2), ~(s1 & s2), s1 ^ s2, s1 | s2, s1 & s2, ~s1 };
            $display("  %b  %b |  %b   %b   %b   %b   %b    %b",
                     s1, s2, ~led[0], ~led[1], ~led[2], ~led[3], ~led[4], ~led[5]);
            if (~led !== expected) begin
                $display("  ERROR: led=%b, expected %b", led, ~expected);
                errors = errors + 1;
            end
        end
        if (errors == 0) $display("TEST PASSED");
        else             $display("TEST FAILED: %0d errors", errors);
        $finish;
    end
endmodule
