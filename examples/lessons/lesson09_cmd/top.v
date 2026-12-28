// Lesson 9, practice 4: commands from the Mac. Keys 1..6 toggle LED0..LED5,
// key 0 turns them all off. The board sends each received character back (echo)
// so that the terminal shows what was typed.
module top #(
    parameter integer CLK_HZ = 27_000_000,  // clk frequency; the testbench sets a lower one
    parameter integer BAUD   = 115_200      // UART speed; the testbench sets a lower one
) (
    input  wire       clk,      // 27 MHz, pin 4
    input  wire       uart_rx,  // UART: from the Mac through BL616 to the FPGA, pin 70
    output wire       uart_tx,  // UART: from the FPGA to BL616 and on to the Mac, pin 69
    output wire [5:0] led       // LED0..LED5, pins 15..20, lit at 0
);
    wire [7:0] rx_data;
    wire       rx_valid;

    uart_rx #(.CLK_HZ(CLK_HZ), .BAUD(BAUD)) rx0 (
        .clk   (clk),
        .rx    (uart_rx),
        .data  (rx_data),
        .valid (rx_valid)
    );

    uart_tx #(.CLK_HZ(CLK_HZ), .BAUD(BAUD)) tx0 (
        .clk   (clk),
        .start (rx_valid),          // echo
        .data  (rx_data),
        .tx    (uart_tx),
        .busy  ()
    );

    // Which LEDs are on: 1 = lit.
    reg [5:0] on = 6'b000000;

    always @(posedge clk) begin
        if (rx_valid) begin             // a byte came: one clock to decide
            case (rx_data)
                "0":     on    <= 6'b000000;    // turn all off
                "1":     on[0] <= ~on[0];       // toggle LED0
                "2":     on[1] <= ~on[1];
                "3":     on[2] <= ~on[2];
                "4":     on[3] <= ~on[3];
                "5":     on[4] <= ~on[4];
                "6":     on[5] <= ~on[5];
                default: on    <= on;           // other characters: no change
            endcase
        end
    end

    assign led = ~on;
endmodule
