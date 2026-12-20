`timescale 1ns/1ps
module trace_tb #(parameter MODE = 0);
    reg clk=0, rst_n=0, valid=0;
    reg [7:0] sample=0, prev_total;
    wire [7:0] total;
    // 1..3: single fault; 4: independent decode+scale faults.
    pipeline #(.DECODE(MODE==1 || MODE==4), .SCALE(MODE==2 || MODE==4),
               .ACCUM(MODE==3)) dut(.*);
    always #5 clk=~clk;

    task automatic sample_cycle(input integer cycle, input [7:0] value, input accepted);
        begin
            @(negedge clk);
            sample=value;
            valid=accepted;
            #1;
            // Record the inputs entering the rising edge, including old state.
            prev_total=total;
            @(posedge clk);
            #1;
            $display("TRACE %0d %0d %0d %0d %0d %0d %0d %0d",
                      cycle, sample, valid, rst_n, dut.decoded, dut.scaled, prev_total, total);
        end
    endtask

    initial begin
        repeat (2) @(posedge clk);
        @(negedge clk);
        rst_n=1;
        sample_cycle(0, 8'd1, 1);
        sample_cycle(1, 8'd5, 1);
        sample_cycle(2, 8'd2, 0);
        sample_cycle(3, 8'd7, 1);
        sample_cycle(4, 8'd4, 1);
        sample_cycle(5, 8'd0, 1);
        sample_cycle(6, 8'd3, 0);
        sample_cycle(7, 8'd8, 1);
        $finish;
    end
endmodule
