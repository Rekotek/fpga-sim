// Lesson 3 testbench: tries all 16 combinations of four inputs
// and checks LED0 against the rule "exactly two inputs of four".
module tb_top;
    reg  [3:0] in = 4'b0000;   // {S1, S2, input 73, input 74}
    wire       led0;

    top dut (.btn_s1(in[3]), .btn_s2(in[2]), .in3(in[1]), .in4(in[0]), .led0(led0));

    integer i;
    integer errors = 0;
    reg     expected;          // 1 = the LED must be lit

    initial begin
        $display("S1 S2 73 74 | lit");
        for (i = 0; i < 16; i = i + 1) begin
            in = i[3:0];
            #10;
            expected = ((in[3] + in[2] + in[1] + in[0]) == 2);
            $display(" %b  %b  %b  %b |   %b", in[3], in[2], in[1], in[0], ~led0);
            if (~led0 !== expected) begin
                $display("  ERROR: expected %b", expected);
                errors = errors + 1;
            end
        end
        if (errors == 0) $display("TEST PASSED");
        else             $display("TEST FAILED: %0d errors", errors);
        $finish;
    end
endmodule
