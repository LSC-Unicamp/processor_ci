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

// Map harness 1-bit ack signals to SCR1 2-bit response enums
logic [1:0] _imem2core_resp;
logic [1:0] _dmem2core_resp;
logic [31:0] _imem_addr;

// Log first-seen requests for traceability.
logic core_stb_q, data_mem_stb_q;

always_ff @(posedge clk_core) begin
    if (rst_core) begin
        core_stb_q <= 1'b0;
        data_mem_stb_q <= 1'b0;
    end else begin
        core_stb_q <= core_stb;
        data_mem_stb_q <= data_mem_stb;
        if (core_stb && !core_stb_q) begin
            $display("[SCR1 WRAPPER] IMEM REQ @ %0t addr=0x%08x data=0x%08x", $time, core_addr, core_data_out);
        end
        if (data_mem_stb && !data_mem_stb_q) begin
            $display("[SCR1 WRAPPER] DMEM REQ @ %0t addr=0x%08x data=0x%08x", $time, data_mem_addr, data_mem_data_out);
        end
    end
end

// SCR1 expects level handshake: req_ack confirms request acceptance, and resp
// indicates transaction completion. Map both from harness memory ack.
assign _imem2core_resp = _core_ack ? 2'b01 : 2'b00; // 2'b01 = RDY_OK, 2'b00 = NOTRDY
assign _dmem2core_resp = _data_mem_ack ? 2'b01 : 2'b00;





scr1_core_top Processor (
    .pwrup_rst_n           (~rst_core),
    .rst_n                 (~rst_core),
    .cpu_rst_n             (~rst_core),
    .test_mode             (0),
    .test_rst_n            (~rst_core),
    .clk                   (clk_core),
    .core_rst_n_o          (),
    .core_rdc_qlfy_o       (),
    .sys_rst_n_o           (),
    .sys_rdc_qlfy_o        (),
    .core_fuse_mhartid_i   (0),
    .tapc_fuse_idcode_i    (0),
    .core_irq_lines_i      (0),
    .core_irq_soft_i       (0),
    .core_irq_mtimer_i     (0),
    .core_mtimer_val_i     (0),
    .tapc_trst_n           (~rst_core),
    .tapc_tck              (0),
    .tapc_tms              (0),
    .tapc_tdi              (0),
    .tapc_tdo              (),
    .tapc_tdo_en           (),
    .imem2core_req_ack_i   (_core_ack),
        .core2imem_req_o       (core_stb),
        .core2imem_cmd_o       (),
        .core2imem_addr_o      (_imem_addr),
        .imem2core_rdata_i     (_core_data_in),
        .imem2core_resp_i      (_imem2core_resp),
    .dmem2core_req_ack_i   (_data_mem_ack),
    .core2dmem_req_o       (data_mem_stb),
    .core2dmem_cmd_o       (data_mem_we),
    .core2dmem_width_o     (),
    .core2dmem_addr_o      (data_mem_addr),
    .core2dmem_wdata_o     (data_mem_data_out),
        .dmem2core_rdata_i     (_data_mem_data_in),
        .dmem2core_resp_i      (_dmem2core_resp)
);

// assign mappings

assign core_data_out = 0;
assign core_we = 0;
assign core_addr = _imem_addr - 32'h0000_0200;
assign data_mem_cyc = data_mem_stb;
assign core_cyc = core_stb;
assign core_sel = 4'b1111;
assign data_mem_sel = 4'b1111;

endmodule
