// Testbench of the "Breathing with a pause" task. After each tick we check duty
// and the state against the model: in 0 → 255, out 255 → 0, a pause of 128 ticks, in again.
`timescale 1ns / 100ps

module tb_top;
    reg        clk = 1'b0;
    wire [5:0] led;

    always #18.5 clk = ~clk;          // period 37 ns, like 27 MHz

    // CLK_HZ = 2560: LAST = 2560 / 256 - 1 = 9, a tick every 10 clocks.
    top #(.CLK_HZ(2560)) dut (.clk(clk), .led(led));

    integer   k, want_duty = 0, want_p = 0, errors = 0;
    reg [1:0] want_state = 2'd0;      // model: 0 = in, 1 = out, 2 = pause

    initial begin
        $dumpfile("tb_top.vcd");
        $dumpvars(0, tb_top);
        $display("  tick duty  expected state  expected");
        for (k = 1; k <= 1300; k = k + 1) begin
            // Model of the state machine.
            if      (want_state == 0 && want_duty == 255)  begin want_state = 1; want_p = 0; end
            else if (want_state == 1 && want_duty == 0)    begin want_state = 2; want_p = 0; end
            else if (want_state == 2 && want_p == 127)     begin want_state = 0; want_p = 0; end
            else want_p = want_p + 1;
            if (want_state == 0) want_duty = want_duty + 1;
            if (want_state == 1) want_duty = want_duty - 1;

            @(negedge dut.tick);  @(negedge clk);       // the tick has passed
            if (dut.duty !== want_duty || dut.state !== want_state) errors = errors + 1;
            if (k == 1 || k == 255 || k == 256 || (k >= 510 && k <= 511)
                || (k >= 638 && k <= 640) || k == 1300)
                $display(" %4d   %3d     %3d      %0d       %0d",
                         k, dut.duty, want_duty, dut.state, want_state);
        end
        if (errors == 0) $display("TEST PASSED");
        else             $display("TEST FAILED: %0d errors", errors);
        $finish;
    end
endmodule
