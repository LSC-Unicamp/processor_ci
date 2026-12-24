`timescale 1ns / 1ps

`ifndef SIMULATION
`include "processor_ci_defines.vh"
`else
`include "alu.v"
`include "yarvi_dec_reg_usage.v"
`include "yarvi_ld_align.v"
`include "yarvi_st_align.v"
`endif

// Bus type: Custom


module processorci_top (
    input logic sys_clk, // Clock de sistema
    input logic rst_n,   // Reset do sistema

    `ifndef SIMULATION
    // UART pins
    input  logic rx,
    output logic tx,

    // SPI pins
    input  logic sck,
    input  logic cs,
    input  logic mosi,
    output logic miso,

    //SPI control pins
    input  logic rw,
    output logic intr

    `else
    output logic        core_cyc,      // Indica uma transação ativa
    output logic        core_stb,      // Indica uma solicitação ativa
    output logic        core_we,       // 1 = Write, 0 = Read

    output logic [3:0]  core_sel,      // Seletores de byte
    output logic [31:0] core_addr,     // Endereço
    output logic [31:0] core_data_out, // Dados de entrada (para escrita)
    input  logic [31:0] core_data_in,  // Dados de saída (para leitura)

    input  logic        core_ack,      // Confirmação da transação

    input  logic        imem_prog_we,
    input  logic [31:0] imem_prog_addr,
    input  logic [31:0] imem_prog_data,
    output logic [31:0] imem_fetch_addr,
    output logic        probe_fetch_valid,
    output logic [31:0] probe_fetch_pc,
    output logic        probe_redirect_valid,
    output logic [31:0] probe_redirect_pc,
    output logic        probe_prediction_valid,
    output logic [31:0] probe_prediction_pc,
    output logic [31:0] probe_prediction_target,
    output logic        probe_resolution_valid,
    output logic [31:0] probe_resolution_pc,
    output logic        probe_resolution_taken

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

// Fios do barramento entre Controller e Processor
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
    
    // SPI signals
    .sck_i              (sck),
    .cs_i               (cs),
    .mosi_i             (mosi),
    .miso_o             (miso),
    
    // SPI callback signals
    .rw_i               (rw),
    .intr_o             (intr),
    
    // UART signals
    .rx                 (rx),
    .tx                 (tx),
    
    // Clock, reset, and bus signals
    .clk_core_o         (clk_core),
    .rst_core_o         (rst_core),
    
    // Barramento padrão (Wishbone)
    .core_cyc_i         (core_cyc),
    .core_stb_i         (core_stb),
    .core_we_i          (core_we),
    .core_addr_i        (core_addr),
    .core_data_i        (core_data_out),
    .core_data_o        (core_data_in),
    .core_sel_i         (core_sel),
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





yarvi Processor (
    .clock        (clk_core),
    .reset        (rst_core),
    .retire_valid (),
    .retire_priv  (),
    .retire_pc    (),
    .retire_insn  (),
    .retire_rd    (),
    .retire_wb_val(),
    .debug        ()
);

`ifdef SIMULATION
logic [31:0] sim_program [0:255];
integer sim_program_index;

initial begin
    string rvbench_memory_hex_file;
    if (!$value$plusargs("MEMORY_HEX=%s", rvbench_memory_hex_file))
        $fatal(1, "MEMORY_HEX plusarg is required for verification memory");
    $readmemh(rvbench_memory_hex_file, sim_program);
    for (sim_program_index = 0; sim_program_index < 256; sim_program_index = sim_program_index + 1) begin
        Processor.code0[sim_program_index] = sim_program[sim_program_index][7:0];
        Processor.code1[sim_program_index] = sim_program[sim_program_index][15:8];
        Processor.code2[sim_program_index] = sim_program[sim_program_index][23:16];
        Processor.code3[sim_program_index] = sim_program[sim_program_index][31:24];
        Processor.data0[sim_program_index] = sim_program[sim_program_index][7:0];
        Processor.data1[sim_program_index] = sim_program[sim_program_index][15:8];
        Processor.data2[sim_program_index] = sim_program[sim_program_index][23:16];
        Processor.data3[sim_program_index] = sim_program[sim_program_index][31:24];
    end
end

always_ff @(posedge clk_core) begin
    if (imem_prog_we) begin
        Processor.code0[imem_prog_addr[9:2]] <= imem_prog_data[7:0];
        Processor.code1[imem_prog_addr[9:2]] <= imem_prog_data[15:8];
        Processor.code2[imem_prog_addr[9:2]] <= imem_prog_data[23:16];
        Processor.code3[imem_prog_addr[9:2]] <= imem_prog_data[31:24];
    end
end

assign imem_fetch_addr = Processor.s0_pc;
assign probe_fetch_valid = Processor.s1_valid;
assign probe_fetch_pc = Processor.s1_pc;
assign probe_redirect_valid = Processor.restart;
assign probe_redirect_pc = Processor.restart_pc;
assign probe_prediction_valid = Processor.s0_btb_hit & ~Processor.s3_stall & ~Processor.restart;
assign probe_prediction_pc = Processor.s0_pc;
assign probe_prediction_target = Processor.s0_npc;
assign probe_resolution_valid = Processor.s5_valid &&
                                (Processor.s5_insn[6:0] == 7'b1100011);
assign probe_resolution_pc = Processor.s5_pc;
assign probe_resolution_taken = Processor.s5_branch_taken;
`endif

// assign mappings

assign core_we = Processor.s6_valid &&
                 !Processor.s6_flush &&
                 !Processor.s6_trap &&
                 !Processor.s6_intr &&
                 Processor.s6_insn[6:0] == 7'b0100011 &&
                 !Processor.s6_misaligned;
assign core_stb = core_we;
assign core_cyc = core_we;
assign core_addr = Processor.s6_addr;
assign core_data_out = Processor.s6_st_data;
assign core_sel = 4'b1111;

endmodule
