`timescale 1ns / 1ps

`ifndef SIMULATION
`include "processor_ci_defines.vh"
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





wire [31:0] imem_addr, dmem_addr, dmem_wdata;
wire [1:0] dmem_size;
wire imem_valid, dmem_valid, dmem_write;
wire [31:0] dmem_read_shifted;

rvcore Processor (
    .clock                 (clk_core),
    .reset                 (rst_core),
    .io_imem_req_addr      (imem_addr),
    .io_imem_req_valid     (imem_valid),
    .io_imem_resp_data     (_core_data_in),
    .io_imem_resp_valid    (_core_ack),
    .io_dmem_req_addr      (dmem_addr),
    .io_dmem_req_data      (dmem_wdata),
    .io_dmem_req_mfunc     (dmem_write),
    .io_dmem_req_mtype     (dmem_size),
    .io_dmem_req_valid     (dmem_valid),
    .io_dmem_resp_data     (dmem_read_shifted),
    .io_dmem_resp_valid    (_data_mem_ack),
    .io_rfdbg_req_addr     (32'b0),
    .io_rfdbg_req_data     (32'b0),
    .io_rfdbg_req_mfunc    (1'b0),
    .io_rfdbg_req_valid    (1'b0),
    .io_rfdbg_resp_data    (),
    .io_rfdbg_resp_valid   (),
    .io_ddpath_addr       (5'b0),
    .io_ddpath_wdata      (32'b0),
    .io_ddpath_valid      (1'b0),
    .io_ddpath_rdata      (),
    .io_dbg_sel_unit      (1'b1)
);

assign core_cyc = imem_valid;
assign core_stb = imem_valid;
assign core_we = 1'b0;
assign core_sel = 4'b1111;
assign core_addr = imem_addr;
assign core_data_out = 32'b0;

`ifdef ENABLE_SECOND_MEMORY
assign data_mem_cyc = dmem_valid;
assign data_mem_stb = dmem_valid;
assign data_mem_we = dmem_write;
assign data_mem_addr = dmem_addr;
assign data_mem_sel = dmem_size == 2'd1 ? (4'b0001 << dmem_addr[1:0]) :
                      dmem_size == 2'd2 ? (4'b0011 << {dmem_addr[1], 1'b0}) : 4'b1111;
assign data_mem_data_out = dmem_wdata << (8 * dmem_addr[1:0]);
assign dmem_read_shifted = _data_mem_data_in >> (8 * dmem_addr[1:0]);
`endif

endmodule
