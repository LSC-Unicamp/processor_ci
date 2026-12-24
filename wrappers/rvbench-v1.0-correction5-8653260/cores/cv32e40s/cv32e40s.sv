`timescale 1ns / 1ps

`ifndef SIMULATION
`include "processor_ci_defines.vh"
`endif

// Bus type: Wishbone

`define ENABLE_SECOND_MEMORY
`define ENABLE_BYTE_SELECT
`ifndef CV32E40S_ACT_MEMORY_BYTES
`define CV32E40S_ACT_MEMORY_BYTES 8192
`endif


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

    input  logic        core_ack       // Confirmação da transação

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
    .PULSE_CONTROL_BITS (24),
    .BUS_WIDTH          (`BUS_WIDTH),
    .WORD_SIZE_BY       (`WORD_SIZE_BY),
    .ID                 (`ID),
    .RESET_CLK_CYCLES   (`RESET_CLK_CYCLES),
    .MEMORY_FILE        (`MEMORY_FILE),
    .MEMORY_SIZE        (`CV32E40S_ACT_MEMORY_BYTES),
    .SHARED_MEMORY      (1)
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
    .core_sel_i         (core_sel),
    .core_addr_i        (core_addr),
    .core_data_i        (core_data_out),
    .core_data_o        (core_data_in),
    .core_ack_o         (core_ack)

    `ifdef ENABLE_SECOND_MEMORY
    ,
    .data_mem_cyc_i     (data_mem_cyc),
    .data_mem_stb_i     (data_mem_stb),
    .data_mem_we_i      (data_mem_we),
    .data_mem_sel_i     (data_mem_sel),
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
logic [31:0] instr_rdata_q;
logic        instr_rvalid_q;
logic [31:0] data_rdata_q;
logic        data_rvalid_q;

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

always_ff @(posedge clk_core) begin
    if (rst_core) begin
        instr_rvalid_q <= 1'b0;
        instr_rdata_q <= 32'b0;
        data_rvalid_q <= 1'b0;
        data_rdata_q <= 32'b0;
    end else begin
        instr_rvalid_q <= core_cyc && _core_ack;
        if (core_cyc && _core_ack) begin
            instr_rdata_q <= _core_data_in;
        end

        // OBI completes stores as well as loads with a response.
        data_rvalid_q <= data_mem_cyc && _data_mem_ack;
        if (data_mem_cyc && !data_mem_we && _data_mem_ack) begin
            data_rdata_q <= _data_mem_data_in;
        end
    end
end

// Core space





cv32e40s_core #(
    .LIB (0)
) Processor (
    .clk_i               (clk_core),
    .rst_ni              (~rst_core),
    .scan_cg_en_i        (0),
    .boot_addr_i         (0),
    .dm_exception_addr_i (0),
    .dm_halt_addr_i      (0),
    .mhartid_i           (0),
    .mimpid_patch_i      (0),
    .mtvec_addr_i        (0),
    .instr_req_o         (core_cyc),
    .instr_gnt_i         (_core_ack),
    .instr_rvalid_i      (instr_rvalid_q),
    .instr_addr_o        (core_addr),
    .instr_memtype_o     (),
    .instr_prot_o        (),
    .instr_dbg_o         (),
    .instr_rdata_i       (instr_rdata_q),
    .instr_err_i         (0),
    .instr_reqpar_o      (),
    .instr_gntpar_i      (0),
    .instr_rvalidpar_i   (0),
    .instr_achk_o        (),
    .instr_rchk_i        (0),
    .data_req_o          (data_mem_cyc),
    .data_gnt_i          (_data_mem_ack),
    .data_rvalid_i       (data_rvalid_q),
    .data_addr_o         (data_mem_addr),
    .data_be_o           (data_mem_sel),
    .data_we_o           (data_mem_we),
    .data_wdata_o        (data_mem_data_out),
    .data_memtype_o      (),
    .data_prot_o         (),
    .data_dbg_o          (),
    .data_rdata_i        (data_rdata_q),
    .data_err_i          (0),
    .data_reqpar_o       (),
    .data_gntpar_i       (0),
    .data_rvalidpar_i    (0),
    .data_achk_o         (),
    .data_rchk_i         (0),
    .mcycle_o            (),
    .irq_i               (0),
    .wu_wfe_i            (0),
    .clic_irq_i          (0),
    .clic_irq_id_i       (0),
    .clic_irq_level_i    (0),
    .clic_irq_priv_i     (0),
    .clic_irq_shv_i      (0),
    .fencei_flush_req_o  (),
    // No external instruction cache needs flushing in this wrapper.
    .fencei_flush_ack_i  (1'b1),
    .alert_minor_o       (),
    .alert_major_o       (),
    .debug_req_i         (0),
    .debug_havereset_o   (),
    .debug_running_o     (),
    .debug_halted_o      (),
    .debug_pc_valid_o    (),
    .debug_pc_o          (),
    .fetch_enable_i      (1),
    .core_sleep_o        ()
);

// assign mappings

assign core_data_out = 0;
assign core_we = 0;
assign core_sel = 4'b1111;
assign core_stb = core_cyc;

`ifdef ENABLE_SECOND_MEMORY
assign data_mem_stb = data_mem_cyc;
`endif

endmodule
