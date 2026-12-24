`timescale 1ns / 1ps

`ifndef SIMULATION
`include "processor_ci_defines.vh"
`endif

// Bus type: Custom

`define ENABLE_SECOND_MEMORY
`define PIPELINED_WISHBONE

module processorci_top (
    input logic sys_clk,
    input logic rst_n,

    `ifndef SIMULATION
    input  logic rx,
    output logic tx,
    input  logic sck,
    input  logic cs,
    input  logic mosi,
    output logic miso,
    input  logic rw,
    output logic intr

    `else
    output logic        core_cyc,
    output logic        core_stb,
    output logic        core_we,
    output logic [3:0]  core_sel,
    output logic [31:0] core_addr,
    output logic [31:0] core_data_out,
    input  logic [31:0] core_data_in,
    input  logic [31:0] core_data_in_hi,
    input  logic        core_ack,
    output logic        probe_fetch_valid,
    output logic [31:0] probe_fetch_pc,
    output logic        probe_fetch_valid_hi,
    output logic [31:0] probe_fetch_pc_hi,
    output logic        probe_prediction_valid,
    output logic [31:0] probe_prediction_pc,
    output logic        probe_prediction_taken,
    output logic        probe_prediction_valid_hi,
    output logic [31:0] probe_prediction_pc_hi,
    output logic        probe_prediction_taken_hi,
    output logic        probe_resolution_valid,
    output logic [31:0] probe_resolution_pc,
    output logic        probe_resolution_taken,
    output logic [31:0] probe_resolution_target

    `ifdef ENABLE_SECOND_MEMORY
,
    output logic        data_mem_cyc,
    output logic        data_mem_stb,
    output logic        data_mem_we,
    output logic [3:0]  data_mem_sel,
    output logic [31:0] data_mem_addr,
    output logic [31:0] data_mem_data_out,
    input  logic [31:0] data_mem_data_in,
    input  logic        data_mem_ack
    `endif

    `endif
);

logic clk_core, rst_core;
`ifdef SIMULATION
assign clk_core = sys_clk;
assign rst_core = ~rst_n;

`else
logic        core_cyc;
logic        core_stb;
logic        core_we;
logic [3:0]  core_sel;
logic [31:0] core_addr;
logic [31:0] core_data_out;
logic [31:0] core_data_in;
logic        core_ack;

`ifdef ENABLE_SECOND_MEMORY
logic        data_mem_cyc;
logic        data_mem_stb;
logic        data_mem_we;
logic [3:0]  data_mem_sel;
logic [31:0] data_mem_addr;
logic [31:0] data_mem_data_out;
logic [31:0] data_mem_data_in;
logic        data_mem_ack;
`endif
`endif

`ifndef SIMULATION
Controller #(
    .CLK_FREQ           (`CLOCK_FREQ),
    .BIT_RATE           (`BIT_RATE),
    .PAYLOAD_BITS       (`PAYLOAD_BITS),
    .BUFFER_SIZE        (`BUFFER_SIZE),
    .PULSE_CONTROL_BITS (`PULSE_CONTROL_BITS),
    .BUS_WIDTH          (`BUS_WIDTH),
    .WORD_SIZE_BY       (`WORD_SIZE_BY),
    .ID                 (`ID),
    .RESET_CLK_CYCLES   (`RESET_CLK_CYCLES),
    .MEMORY_FILE        (`MEMORY_FILE),
    .MEMORY_SIZE        (`MEMORY_SIZE)
) u_Controller (
    .clk                (sys_clk),
    .rst_n              (rst_n),
    .sck_i              (sck),
    .cs_i               (cs),
    .mosi_i             (mosi),
    .miso_o             (miso),
    .rw_i               (rw),
    .intr_o             (intr),
    .rx                 (rx),
    .tx                 (tx),
    .clk_core_o         (clk_core),
    .rst_core_o         (rst_core),
    .core_cyc_i         (core_cyc),
    .core_stb_i         (core_stb),
    .core_we_i          (core_we),
    .core_addr_i        (core_addr),
    .core_data_i        (core_data_out),
    .core_data_o        (core_data_in),
    .core_ack_o         (core_ack)

    `ifdef ENABLE_SECOND_MEMORY
    ,
    .data_mem_cyc_i     (data_mem_cyc),
    .data_mem_stb_i     (data_mem_stb),
    .data_mem_we_i      (data_mem_we),
    .data_mem_addr_i    (data_mem_addr),
    .data_mem_data_i    (data_mem_data_out),
    .data_mem_data_o    (data_mem_data_in),
    .data_mem_ack_o     (data_mem_ack)
    `endif
);
`endif

logic [31:0] _core_data_in;
logic        _core_ack;
`ifdef ENABLE_SECOND_MEMORY
logic [31:0] _data_mem_data_in;
logic        _data_mem_ack;
`endif

`ifdef PIPELINED_WISHBONE
`ifndef SIMULATION
always_ff @(posedge clk_core) begin
    if (rst_core) begin
        _core_ack <= 1'b0;
        _core_data_in <= 32'b0;
    end else begin
        _core_ack <= core_ack;
        _core_data_in <= core_data_in;
    end
end
`else
assign _core_data_in = core_data_in;
`endif
`else
assign _core_ack = core_ack;
assign _core_data_in = core_data_in;
`endif

`ifdef ENABLE_SECOND_MEMORY
`ifdef PIPELINED_WISHBONE
always_ff @(posedge clk_core) begin
    if (rst_core) begin
        _data_mem_ack <= 1'b0;
        _data_mem_data_in <= 32'b0;
    end else begin
        _data_mem_ack <= data_mem_ack;
        _data_mem_data_in <= data_mem_data_in;
    end
end
`else
assign _data_mem_ack = data_mem_ack;
assign _data_mem_data_in = data_mem_data_in;
`endif
`endif

// Core space
logic        mem_i_rd;
logic [63:0] mem_i_inst;
logic        mem_d_rd;
logic [3:0]  mem_d_wr;

`ifdef SIMULATION
logic sim_core_ack;
logic [63:0] sim_mem_i_inst;

// The detector supplies instructions dynamically on core_data_in.  The core
// fetches a 64-bit line even with dual issue disabled, so the simulation-only
// high word accompanies the standard low instruction word.
// This preset consumes the response as soon as valid is asserted. Keep the
// response data with its delayed valid bit while the next address is requested.
assign mem_i_inst = sim_mem_i_inst;
always_ff @(posedge clk_core) begin
    if (rst_core) begin
        sim_core_ack <= 1'b0;
        sim_mem_i_inst <= '0;
    end else begin
        sim_core_ack <= core_ack & mem_i_rd;
        if (core_ack & mem_i_rd)
            sim_mem_i_inst <= {core_data_in_hi, core_data_in};
    end
end
assign _core_ack = sim_core_ack;
`else
assign mem_i_inst = {2{_core_data_in}};
assign _core_ack = core_ack;
`endif

riscv_core #(
        .SUPPORT_BRANCH_PREDICTION(0),
    .SUPPORT_DUAL_ISSUE(0),
    .SUPPORT_MULDIV(0),
    .SUPPORT_LOAD_BYPASS(0),
    .SUPPORT_MUL_BYPASS(0),
    .NUM_BTB_ENTRIES(2),
    .NUM_BHT_ENTRIES(4),
    .RAS_ENABLE(0),
    .BHT_ENABLE(0),
    .NUM_RAS_ENTRIES(2)
) Processor (
    .clk_i              (clk_core),
    .rst_i              (rst_core),
    .mem_d_data_rd_i    (_data_mem_data_in),
    .mem_d_accept_i     (1'b1),
    .mem_d_ack_i        (_data_mem_ack),
    .mem_d_error_i      (1'b0),
    .mem_d_resp_tag_i   (11'b0),
    .mem_i_accept_i     (1'b1),
    .mem_i_valid_i      (_core_ack),
    .mem_i_error_i      (1'b0),
    .mem_i_inst_i       (mem_i_inst),
    .intr_i             (1'b0),
    .reset_vector_i     (32'h00000000),
    .cpu_id_i           (32'b0),
    .mem_d_addr_o       (data_mem_addr),
    .mem_d_data_wr_o    (data_mem_data_out),
    .mem_d_rd_o         (mem_d_rd),
    .mem_d_wr_o         (mem_d_wr),
    .mem_d_cacheable_o  (),
    .mem_d_req_tag_o    (),
    .mem_d_invalidate_o (),
    .mem_d_writeback_o  (),
    .mem_d_flush_o      (),
    .mem_i_rd_o         (mem_i_rd),
    .mem_i_flush_o      (),
    .mem_i_invalidate_o (),
    .mem_i_pc_o         (core_addr)
);

assign core_stb = mem_i_rd;
assign core_we = 1'b0;
assign core_cyc = core_stb;
assign core_data_out = 32'b0;
assign core_sel = 4'b1111;

// Standardized detector observation: this is the 64-bit fetch transaction
// accepted by the core, not a level request or reconstructed PC.
assign probe_fetch_valid = Processor.fetch0_valid_w & Processor.fetch0_accept_w;
assign probe_fetch_pc = Processor.fetch0_pc_w;
assign probe_fetch_valid_hi = Processor.fetch1_valid_w & Processor.fetch1_accept_w;
assign probe_fetch_pc_hi = Processor.fetch1_pc_w;
// The NPC performs one lookup for the accepted 64-bit frontend line and
// reports the predicted-taken state for each 32-bit slot independently.
assign probe_prediction_valid = Processor.u_frontend.fetch_pc_accept_w;
assign probe_prediction_pc = Processor.u_frontend.fetch_pc_f_w;
assign probe_prediction_taken = Processor.u_frontend.next_taken_f_w[0];
assign probe_prediction_valid_hi = Processor.u_frontend.fetch_pc_accept_w;
assign probe_prediction_pc_hi = Processor.u_frontend.fetch_pc_f_w + 32'd4;
assign probe_prediction_taken_hi = Processor.u_frontend.next_taken_f_w[1];
// Collapse a held execute request to one resolution transaction. A changed
// source PC still creates a new event if adjacent branches resolve without a
// low cycle between them.
logic        probe_resolution_level_q;
logic [31:0] probe_resolution_source_q;
wire         probe_resolution_level = Processor.branch_exec0_request_w |
                                              Processor.branch_exec1_request_w;
wire [31:0]  probe_resolution_source = Processor.branch_exec1_request_w ?
                                              Processor.branch_exec1_source_w :
                                              Processor.branch_exec0_source_w;
always_ff @(posedge clk_core) begin
    if (rst_core) begin
        probe_resolution_level_q <= 1'b0;
        probe_resolution_source_q <= 32'b0;
        probe_resolution_valid <= 1'b0;
        probe_resolution_pc <= 32'b0;
        probe_resolution_taken <= 1'b0;
        probe_resolution_target <= 32'b0;
    end else begin
        probe_resolution_valid <= probe_resolution_level &&
                                  (!probe_resolution_level_q ||
                                   probe_resolution_source != probe_resolution_source_q);
        if (probe_resolution_level &&
            (!probe_resolution_level_q ||
             probe_resolution_source != probe_resolution_source_q)) begin
            probe_resolution_pc <= probe_resolution_source;
            probe_resolution_taken <= Processor.branch_exec1_request_w ?
                                      Processor.branch_exec1_is_taken_w :
                                      Processor.branch_exec0_is_taken_w;
            probe_resolution_target <= Processor.branch_exec1_request_w ?
                                       Processor.branch_exec1_pc_w :
                                       Processor.branch_exec0_pc_w;
        end
        probe_resolution_level_q <= probe_resolution_level;
        probe_resolution_source_q <= probe_resolution_source;
    end
end

assign data_mem_we = |mem_d_wr;
assign data_mem_stb = mem_d_rd | (|mem_d_wr);
assign data_mem_cyc = data_mem_stb;
assign data_mem_sel = (|mem_d_wr) ? mem_d_wr : 4'b1111;

endmodule
