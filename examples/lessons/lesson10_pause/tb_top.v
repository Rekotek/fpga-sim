// Testbench of variant ★: the rainbow runs, S1 stops it (the hue does not change
// for several frames), S1 once more and the rainbow runs on.
`timescale 1ns / 100ps

module tb_top;
    reg  clk = 1'b0;
    reg  s1  = 1'b0;
    wire ws;

    always #18.5 clk = ~clk;

    top #(.STEP_HZ(27_000), .DB_HZ(1_000_000)) dut (.clk(clk), .btn_s1(s1), .ws2812(ws));

    integer errors = 0;
    reg [7:0] h0;

    task press;
        begin
            s1 = 1'b1;  #5000;
            s1 = 1'b0;  #5000;
        end
    endtask

    initial begin
        #1_000_000;                       // 1 ms: the rainbow runs
        h0 = dut.hue;
        $display("running: hue %0d", h0);
        if (h0 == 8'd0) errors = errors + 1;
        press;  h0 = dut.hue;
        #2_000_000;                       // stand still for 2 ms
        $display("stopped: hue %0d -> %0d after 2 ms", h0, dut.hue);
        if (dut.hue !== h0) errors = errors + 1;
        press;
        #1_000_000;
        $display("started: hue %0d -> %0d after 1 ms", h0, dut.hue);
        if (dut.hue == h0) errors = errors + 1;
        if (errors == 0) $display("TEST PASSED");
        else             $display("TEST FAILED: %0d errors", errors);
        $finish;
    end
endmodule
