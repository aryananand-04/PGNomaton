// san_fsm_tb.v: generated self-checking testbench. Run with Icarus Verilog:
//   iverilog -o san_fsm_tb hardware/san_fsm_tb.v hardware/san_fsm.v && vvp san_fsm_tb
`timescale 1ns/1ps
module san_fsm_tb;
    reg clk = 0, rst = 1, start = 0, valid = 0;
    reg [7:0] ch = 0;
    wire [4:0] state;
    wire [2:0] token;
    wire dead;
    integer failures = 0;
    san_fsm dut (.clk(clk), .rst(rst), .start(start), .valid(valid), .ch(ch),
                 .state(state), .token(token), .dead(dead));
    always #5 clk = ~clk;

    task feed(input [7:0] b, input first);
        begin
            ch = b; start = first; valid = 1;
            @(posedge clk); #1;
            start = 0; valid = 0;
        end
    endtask

    task expect_token(input [2:0] want, input [8*16-1:0] text);
        begin
            if (token !== want) begin
                failures = failures + 1;
                $display("FAIL %0s: token=%0d want=%0d", text, token, want);
            end
        end
    endtask

    initial begin
        @(posedge clk); #1; rst = 0;
        // 'e4' -> PAWN_MOVE
        feed(8'h65, 1);
        feed(8'h34, 0);
        expect_token(3'd3, "e4");
        // 'exd5' -> PAWN_MOVE
        feed(8'h65, 1);
        feed(8'h78, 0);
        feed(8'h64, 0);
        feed(8'h35, 0);
        expect_token(3'd3, "exd5");
        // 'Nf3' -> PIECE_MOVE
        feed(8'h4e, 1);
        feed(8'h66, 0);
        feed(8'h33, 0);
        expect_token(3'd2, "Nf3");
        // 'Nbd7' -> PIECE_MOVE
        feed(8'h4e, 1);
        feed(8'h62, 0);
        feed(8'h64, 0);
        feed(8'h37, 0);
        expect_token(3'd2, "Nbd7");
        // 'R1e2' -> PIECE_MOVE
        feed(8'h52, 1);
        feed(8'h31, 0);
        feed(8'h65, 0);
        feed(8'h32, 0);
        expect_token(3'd2, "R1e2");
        // 'Qh4xe1' -> PIECE_MOVE
        feed(8'h51, 1);
        feed(8'h68, 0);
        feed(8'h34, 0);
        feed(8'h78, 0);
        feed(8'h65, 0);
        feed(8'h31, 0);
        expect_token(3'd2, "Qh4xe1");
        // 'Kxe8' -> PIECE_MOVE
        feed(8'h4b, 1);
        feed(8'h78, 0);
        feed(8'h65, 0);
        feed(8'h38, 0);
        expect_token(3'd2, "Kxe8");
        // 'O-O' -> CASTLE
        feed(8'h4f, 1);
        feed(8'h2d, 0);
        feed(8'h4f, 0);
        expect_token(3'd1, "O-O");
        // 'O-O-O' -> CASTLE
        feed(8'h4f, 1);
        feed(8'h2d, 0);
        feed(8'h4f, 0);
        feed(8'h2d, 0);
        feed(8'h4f, 0);
        expect_token(3'd1, "O-O-O");
        // '0-0' -> CASTLE
        feed(8'h30, 1);
        feed(8'h2d, 0);
        feed(8'h30, 0);
        expect_token(3'd1, "0-0");
        // '0-0-0' -> CASTLE
        feed(8'h30, 1);
        feed(8'h2d, 0);
        feed(8'h30, 0);
        feed(8'h2d, 0);
        feed(8'h30, 0);
        expect_token(3'd1, "0-0-0");
        // '=Q' -> PROMOTION
        feed(8'h3d, 1);
        feed(8'h51, 0);
        expect_token(3'd4, "=Q");
        // 'Q' -> PROMOTION
        feed(8'h51, 1);
        expect_token(3'd4, "Q");
        // '+' -> CHECK
        feed(8'h2b, 1);
        expect_token(3'd5, "+");
        // '#' -> MATE
        feed(8'h23, 1);
        expect_token(3'd6, "#");
        // 'e9' -> no token
        feed(8'h65, 1);
        feed(8'h39, 0);
        expect_token(3'd0, "e9");
        // 'i4' -> no token
        feed(8'h69, 1);
        feed(8'h34, 0);
        expect_token(3'd0, "i4");
        // 'Nf' -> no token
        feed(8'h4e, 1);
        feed(8'h66, 0);
        expect_token(3'd0, "Nf");
        // 'Pe4' -> no token
        feed(8'h50, 1);
        feed(8'h65, 0);
        feed(8'h34, 0);
        expect_token(3'd0, "Pe4");
        // 'O-' -> no token
        feed(8'h4f, 1);
        feed(8'h2d, 0);
        expect_token(3'd0, "O-");
        // 'O-O-' -> no token
        feed(8'h4f, 1);
        feed(8'h2d, 0);
        feed(8'h4f, 0);
        feed(8'h2d, 0);
        expect_token(3'd0, "O-O-");
        // 'xe4' -> no token
        feed(8'h78, 1);
        feed(8'h65, 0);
        feed(8'h34, 0);
        expect_token(3'd0, "xe4");
        // 'N3' -> no token
        feed(8'h4e, 1);
        feed(8'h33, 0);
        expect_token(3'd0, "N3");
        // 'ee4' -> no token
        feed(8'h65, 1);
        feed(8'h65, 0);
        feed(8'h34, 0);
        expect_token(3'd0, "ee4");
        // 'Qh4xe1x' -> no token
        feed(8'h51, 1);
        feed(8'h68, 0);
        feed(8'h34, 0);
        feed(8'h78, 0);
        feed(8'h65, 0);
        feed(8'h31, 0);
        feed(8'h78, 0);
        expect_token(3'd0, "Qh4xe1x");
        if (failures == 0) $display("PASS: %0d inputs", 25);
        else $display("FAILED: %0d", failures);
        $finish;
    end
endmodule
