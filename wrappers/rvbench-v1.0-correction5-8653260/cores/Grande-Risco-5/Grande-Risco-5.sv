`timescale 1ns / 1ps

`ifndef SIMULATION
`include "processor_ci_defines.vh"
`endif

`define ENABLE_SECOND_MEMORY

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
    output logic [31:0] probe_prediction_target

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
`define CLOCK_FREQ 100000000 // 100 MHz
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

Core #(
    .BOOT_ADDRESS           (32'h00000000),
    .BRANCH_PREDICTION_SIZE (128),
    .CLK_FREQ               (`CLOCK_FREQ)
) Processor (
    .clk               (clk_core),
    .rst_n             (~rst_core),
    .halt              (1'b0), // Halt signal, not used in this design

    // Instruction BUS
    .instr_flush_o     (),
    .instr_req_o       (core_cyc),
    .instr_rsp_i       (core_ack),
    .instr_data_i      (core_data_in),
    .instr_addr_o      (core_addr),

    // Data BUS
    .data_mem_rsp_i    (data_mem_ack),
    .data_mem_rd_o     (),
    .data_mem_wr_o     (data_mem_stb),
    .data_read_i       (data_mem_data_in),
    .data_addr_o       (data_mem_addr),
    .data_write_o      (data_mem_data_out),

    .external_interruption_i    (1'b0),

    // JTAG interface
    .jtag_we_en_i      (1'b0),  // JTAG write enable
    .jtag_addr_i       (5'b0),  // JTAG address
    .jtag_data_i       (32'b0), // JTAG data input
    .jtag_data_o       (),      // JTAG data output

    .jtag_halt_flag_i  (1'b0),  // JTAG halt flag
    .jtag_reset_flag_i (1'b0)   // JTAG reset flag
);

assign core_stb = 1'b1;
assign core_sel = 4'b1111;
assign data_mem_cyc = data_mem_stb;
assign data_mem_we = data_mem_stb;
assign data_mem_sel = 4'b1111;
// The probe_* signals are only declared as ports in the SIMULATION build
// (they are trace-verification hooks for the NTV flow). The hardware build
// exposes only the board pins, so the probe block must be compiled out
// there -- otherwise `probe_prediction_*` is undeclared and Vivado rejects
// the whole wrapper at elaboration (Synth 8-36).
`ifdef SIMULATION
// Capture the combinational IF decision at the clock boundary.  Sampling the
// same wires after the edge pairs the response instruction with the next PC.
always_ff @(posedge clk_core) begin
    if (rst_core) begin
        probe_prediction_valid  <= 1'b0;
        probe_prediction_pc     <= 32'b0;
        probe_prediction_taken  <= 1'b0;
        probe_prediction_target <= 32'b0;
    end else begin
        probe_prediction_valid <= core_ack;
        if (core_ack) begin
            probe_prediction_pc <= core_addr;
            probe_prediction_taken <= Processor.IFID_Stage.prediction_taken;
            probe_prediction_target <= Processor.IFID_Stage.prediction_taken ?
                                       Processor.IFID_Stage.prediction_address : core_addr + 32'd4;
        end
    end
end
`endif

endmodule
