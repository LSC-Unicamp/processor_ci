`timescale 1ns / 1ps

`ifndef SIMULATION
`include "processor_ci_defines.vh"
`endif

`define ENABLE_SECOND_MEMORY 1
`define  REBOOT_ADDR  32'h0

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

    output logic [3:0]  core_sel,
    output logic [31:0] core_addr,     // Endereço
    output logic [31:0] core_data_out, // Dados de entrada (para escrita)
    input  logic [31:0] core_data_in,  // Dados de saída (para leitura)

    input  logic        core_ack,      // Confirmação da transação
    output logic        probe_prediction_valid,
    output logic [31:0] probe_prediction_pc,
    output logic        probe_prediction_taken,
    output logic [31:0] probe_prediction_target,
    output logic        probe_resolution_valid,
    output logic [31:0] probe_resolution_pc,
    output logic        probe_resolution_taken,
    output logic [31:0] probe_resolution_target,
    output logic        probe_redirect_valid,
    output logic [31:0] probe_redirect_pc,
    output logic [31:0] probe_redirect_source_pc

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

// Core space

core_top Processor (
    .clk_i              (clk_core),              // Clock
    .n_rst_i            (~rst_core),            // Active-low reset

    // ROM interface
    .rom_ce_o           (core_cyc),           // ROM chip enable
    .rom_addr_o         (core_addr),         // ROM address
    .rom_data_i         (core_data_in),         // ROM instruction data

    // RAM interface
    .ram_ce_o           (data_mem_cyc),        // RAM chip enable
    .ram_sel_o          (data_mem_sel),          // RAM byte select
    .ram_addr_o         (data_mem_addr),         // RAM address
    .ram_we_o           (data_mem_we),           // RAM write enable
    .ram_data_o         (data_mem_data_out),         // Data to RAM
    .ram_data_rvalid    (data_mem_ack),    // RAM read data valid
    .ram_data_i         (data_mem_data_in),         // Data from RAM

    // Interrupts
    .irq_software_i     (0),     // Software interrupt
    .irq_timer_i        (0),        // Timer interrupt
    .irq_external_i     (0)      // External interrupt
);

assign data_mem_stb = data_mem_cyc;
assign core_stb = core_cyc;
assign core_we = 0;
assign core_sel = 4'hF;
assign core_data_out = 0;
// The lookup is made for every frontend PC; the detector retains events only
// for declaratively identified control sites.
assign probe_prediction_valid = core_cyc;
assign probe_prediction_pc = Processor.if_pc_o;
assign probe_prediction_taken = Processor.bp_next_branch_o;
assign probe_prediction_target = Processor.bp_next_branch_o ?
                                 Processor.bp_next_pc_o : Processor.if_pc_o + 32'd4;
// branch_request also covers JAL/JALR.  The standardized resolution channel
// is conditional-branch-only so occurrence matching cannot consume a nearby
// jump as the decision for the tested branch PC.
assign probe_resolution_valid = Processor.ex_branch_request_o &&
                                !Processor.ctrl_stall_o[3] &&
                                (Processor.ex_inst_o[6:0] == 7'b1100011);
assign probe_resolution_pc = Processor.ex_pc_o;
assign probe_resolution_taken = Processor.ex_branch_taken_o;
assign probe_resolution_target = Processor.ex_branch_taken_o ?
                                 Processor.ex_branch_target_o : Processor.ex_pc_o + 32'd4;
assign probe_redirect_valid = Processor.ex_branch_redirect_o;
assign probe_redirect_pc = Processor.ex_branch_redirect_pc_o;
assign probe_redirect_source_pc = Processor.ex_pc_o;

endmodule
