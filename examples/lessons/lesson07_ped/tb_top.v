// Lesson 7 testbench: a crossroads with a pedestrian crossing.
// Scenario: a cycle without a request; S1 while A is green; a cycle without a request; S1 late,
// already during the B_GO phase (the request moves to the next cycle).
// Three safety rules on every clock: the roads have at least one red,
// the pedestrian green is lit only when road A shows red alone (not red + yellow),
// the pedestrian lamps never match.
`timescale 1ns / 100ps

module tb_top;
    localparam integer BOUNCE = 3;
    localparam [3:0] S_A_GO = 4'd0, S_B_GO = 4'd5, S_B_BLINK = 4'd6;

    reg        clk = 1'b0;
    reg  [1:0] btn = 2'b00;           // btn[0] = S1, btn[1] = S2
    wire [5:0] led;
    wire       ped_r, ped_g;

    always #18.5 clk = ~clk;

    // CLK_HZ = 1000: a "second" = 1000 clocks, debouncing every 10 clocks.
    top #(.CLK_HZ(1000)) dut (.clk(clk), .btn_s1(btn[0]), .btn_s2(btn[1]),
                              .led(led), .ped_r(ped_r), .ped_g(ped_g));

    wire [2:0] a = ~led[2:0];         // road A: {green, yellow, red}
    wire [2:0] b = ~led[5:3];         // road B
    integer    errors = 0, danger = 0;

    // Safety rules: on every clock.
    always @(negedge clk) begin
        if (!a[0] && !b[0])       danger = danger + 1;   // both roads without red
        if (ped_g && a != 3'b001) danger = danger + 1;   // pedestrians walk, but A shows more than red
        if (ped_g == ped_r)       danger = danger + 1;   // both pedestrian lamps or neither
    end

    // A button with bounce (lesson 6).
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

    // Wait for state s, wait 500 clocks inside it and check the pedestrian green.
    task at (input [3:0] s, input want_g);
        begin
            wait (dut.state == s);
            repeat (500) @(negedge clk);
            $display("   %0d     %b      %b       %b", dut.state, ped_r, ped_g, want_g);
            if (ped_g !== want_g) errors = errors + 1;
        end
    endtask

    initial begin
        $dumpfile("tb_top.vcd");
        $dumpvars(0, tb_top);
        $display("state  ped_r  ped_g  expected ped_g");

        at(S_B_GO, 1'b0);                         // cycle 1: no request, pedestrians get red
        wait (dut.state == S_A_GO);
        move(0, 1'b1);  move(0, 1'b0);            // S1 while A is green
        $display("S1 pressed, request ped_req = %b", dut.ped_req);
        at(S_B_GO,    1'b1);                      // cycle 2: pedestrians get green
        at(S_B_BLINK, 1'b0);                      // B blinks, pedestrians already get red
        at(S_B_GO,    1'b0);                      // cycle 3: no request
        move(0, 1'b1);  move(0, 1'b0);            // S1 late: B_GO is already on
        $display("S1 pressed during B_GO, ped_req = %b", dut.ped_req);
        at(S_B_BLINK, 1'b0);                      // no green in this phase
        at(S_B_GO,    1'b1);                      // cycle 4: the request is served

        $display("dangerous clocks: %0d", danger);
        if (errors == 0 && danger == 0) $display("TEST PASSED");
        else $display("TEST FAILED: %0d errors, %0d dangerous clocks", errors, danger);
        $finish;
    end
endmodule
