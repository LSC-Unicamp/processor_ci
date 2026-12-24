`timescale 1ns / 1ps

`ifndef SIMULATION
`include "processor_ci_defines.vh"
`endif

// Bus type: Custom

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

    output logic [3:0]  core_sel,      // Seletores de byte
    output logic [31:0] core_addr,     // Endereço
    output logic [31:0] core_data_out, // Dados de entrada (para escrita)
    input  logic [31:0] core_data_in,  // Dados de saída (para leitura)

    input  logic        core_ack,      // Confirmação da transação

    // Simulation-only architectural state view.  Ibex's selected register-file
    // implementation may be flattened away by Verilator, so retain an explicit
    // mirror driven from the core's committed writeback interface.
    output logic [1023:0] processor_ci_gpr_regs_regfile_view,
    output logic          processor_ci_regfile_write_enable,
    output logic [4:0]    processor_ci_regfile_write_addr,
    output logic [31:0]   processor_ci_regfile_write_data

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
    .core_sel_i        (core_sel),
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





// SecureIbex checks SECDED on both external response buses. Encode the
// memory model's 32-bit words before presenting them to the processor.
logic [38:0] instr_response_ecc;
logic [38:0] data_response_ecc;
prim_secded_inv_39_32_enc instr_response_encoder (
    .data_i (_core_data_in),
    .data_o (instr_response_ecc)
);
prim_secded_inv_39_32_enc data_response_encoder (
    .data_i (_data_mem_data_in),
    .data_o (data_response_ecc)
);

ibex_top #(
    .PMPEnable(1),
    .PMPGranularity(8),
    .PMPNumRegions(16),
    .MHPMCounterNum(10),
    .MHPMCounterWidth(64),
    .RV32M(ibex_pkg::RV32MSingleCycle),
    .RV32B(ibex_pkg::RV32BFull),
    .BranchTargetALU(1),
    .WritebackStage(1),
    .ICache(1),
    .ICacheECC(1),
    .BranchPredictor(1),
    .DbgTriggerEn(1),
    .DbgHwBreakNum(8),
    .SecureIbex(1),
    .ICacheScramble(1),
    .ICacheScrNumPrinceRoundsHalf(5)
) Processor (
    .clk_i                  (clk_core),
    .rst_ni                 (~rst_core),
    .test_en_i              (0),
    .hart_id_i              (0),
    .boot_addr_i            (0),
    .instr_req_o            (core_cyc),
    // The memory accepts the request now and returns the sampled word on
    // the next clock. ICache relies on grant and response being distinct.
    .instr_gnt_i            (core_ack),
    .instr_rvalid_i         (_core_ack),
    .instr_addr_o           (core_addr),
    .instr_rdata_i          (_core_data_in),
    .instr_rdata_intg_i     (instr_response_ecc[38:32]),
    .instr_err_i            (0),
    .data_req_o             (data_mem_cyc),
    .data_gnt_i             (data_mem_ack),
    .data_rvalid_i          (_data_mem_ack),
    .data_we_o              (data_mem_we),
    .data_be_o              (data_mem_sel),
    .data_addr_o            (data_mem_addr),
    .data_wdata_o           (data_mem_data_out),
    .data_wdata_intg_o      (),
    .data_rdata_i           (_data_mem_data_in),
    .data_rdata_intg_i      (data_response_ecc[38:32]),
    .data_err_i             (0),
    .irq_software_i         (0),
    .irq_timer_i            (0),
    .irq_external_i         (0),
    .irq_fast_i             (0),
    .irq_nm_i               (0),
    .scramble_key_valid_i   (1'b1),
    .scramble_key_i         (0),
    .scramble_nonce_i       (0),
    .scramble_req_o         (),
    .debug_req_i            (0),
    .crash_dump_o           (),
    .double_fault_seen_o    (),
    .fetch_enable_i         (ibex_pkg::IbexMuBiOn),
    .alert_minor_o          (),
    .alert_major_internal_o (),
    .alert_major_bus_o      (),
    .core_sleep_o           (),
    .scan_rst_ni            (~rst_core)
);

`ifdef SIMULATION
logic [31:0][31:0] processor_ci_shadow_gprs;

always_ff @(posedge clk_core) begin
    if (rst_core) begin
        processor_ci_shadow_gprs <= '0;
    end else begin
        if (Processor.rf_we_wb && (Processor.rf_waddr_wb != 5'd0)) begin
            processor_ci_shadow_gprs[Processor.rf_waddr_wb]
                <= Processor.rf_wdata_wb_ecc[31:0];
        end
        processor_ci_shadow_gprs[0] <= 32'b0;
    end
end

assign processor_ci_gpr_regs_regfile_view = processor_ci_shadow_gprs;
assign processor_ci_regfile_write_enable = Processor.rf_we_wb;
assign processor_ci_regfile_write_addr = Processor.rf_waddr_wb;
assign processor_ci_regfile_write_data = Processor.rf_wdata_wb_ecc[31:0];
`endif

// assign mappings

assign core_data_out = 0;
assign core_we = 0;
assign data_mem_stb = data_mem_cyc;
assign core_stb = core_cyc;
assign core_sel = 4'b1111;

endmodule
