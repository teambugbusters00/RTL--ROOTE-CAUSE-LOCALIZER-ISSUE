`timescale 1ns/1ps
// Small didactic pipeline. Fault controls intentionally inject functional errors.
module offset_decode #(parameter FAULT = 0)(
    input wire [7:0] sample,
    output wire [7:0] value
);
    assign value = sample + ((FAULT && sample == 8'd5) ? 8'd4 : 8'd3);
endmodule

module times_two #(parameter FAULT = 0)(
    input wire [7:0] value,
    output wire [7:0] scaled
);
    assign scaled = (value << 1) + ((FAULT && value == 8'd10) ? 8'd1 : 8'd0);
endmodule

module running_accumulator #(parameter FAULT = 0)(
    input wire clk, rst_n, valid,
    input wire [7:0] scaled,
    output reg [7:0] total
);
    always @(posedge clk) begin
        if (!rst_n) total <= 0;
        else if (valid) total <= total + scaled + ((FAULT && scaled == 8'd14) ? 8'd1 : 8'd0);
    end
endmodule

module pipeline #(parameter DECODE=0, SCALE=0, ACCUM=0)(
    input wire clk, rst_n, valid,
    input wire [7:0] sample,
    output wire [7:0] total
);
    wire [7:0] decoded, scaled;
    offset_decode #(.FAULT(DECODE)) decode(sample, decoded);
    times_two #(.FAULT(SCALE)) scale(decoded, scaled);
    running_accumulator #(.FAULT(ACCUM)) accum(clk, rst_n, valid, scaled, total);
endmodule
