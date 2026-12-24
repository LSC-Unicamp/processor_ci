`timescale 1ns / 1ps

`ifndef SIMULATION
`include "processor_ci_defines.vh"
`endif

// Bus type: AXI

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
    .data_mem_sel_i     (data_mem_sel),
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




logic [3:0]  AXI_AWID;
logic [31:0] AXI_AWADDR;
logic        AXI_AWVALID;
logic        AXI_AWREADY;
logic [31:0] AXI_WDATA;
logic [3:0]  AXI_WSTRB;
logic        AXI_WVALID;
logic        AXI_WREADY;
logic [3:0]  AXI_BID;
logic [1:0]  AXI_BRESP;
logic        AXI_BVALID;
logic        AXI_BREADY;
logic [3:0]  AXI_ARID;
logic [31:0] AXI_ARADDR;
logic        AXI_ARVALID;
logic        AXI_ARREADY;
logic [3:0]  AXI_RID;
logic [31:0] AXI_RDATA;
logic [1:0]  AXI_RRESP;
logic        AXI_RVALID;
logic        AXI_RREADY; 

axi4_to_wishbone_simple #(
    .ADDR_WIDTH           (32),
    .DATA_WIDTH           (32),
    .ID_WIDTH             (4)
) u_axi4_to_wishbone_simple (
    .clk                  (clk_core),                      // 1 bit
    .rst_n                (~rst_core),                     // 1 bit
    .AXI_AWID             (AXI_AWID),                      // ? bits
    .AXI_AWADDR           (AXI_AWADDR),                    // ? bits
    .AXI_AWVALID          (AXI_AWVALID),                   // 1 bit
    .AXI_AWREADY          (AXI_AWREADY),                   // 1 bit
    .AXI_WDATA            (AXI_WDATA),                     // ? bits
    .AXI_WSTRB            (AXI_WSTRB),                     // ? bits
    .AXI_WVALID           (AXI_WVALID),                    // 1 bit
    .AXI_WREADY           (AXI_WREADY),                    // 1 bit
    .AXI_BID              (AXI_BID),                       // ? bits
    .AXI_BRESP            (AXI_BRESP),                     // 2 bits
    .AXI_BVALID           (AXI_BVALID),                    // 1 bit
    .AXI_BREADY           (AXI_BREADY),                    // 1 bit
    .AXI_ARID             (AXI_ARID),                      // ? bits
    .AXI_ARADDR           (AXI_ARADDR),                    // ? bits
    .AXI_ARVALID          (AXI_ARVALID),                   // 1 bit
    .AXI_ARREADY          (AXI_ARREADY),                   // 1 bit
    .AXI_RID              (AXI_RID),                       // ? bits
    .AXI_RDATA            (AXI_RDATA),                     // ? bits
    .AXI_RRESP            (AXI_RRESP),                     // 2 bits
    .AXI_RVALID           (AXI_RVALID),                    // 1 bit
    .AXI_RREADY           (AXI_RREADY),                    // 1 bit
    .WB_CYC               (core_cyc),                      // 1 bit
    .WB_STB               (core_stb),                      // 1 bit
    .WB_WE                (core_we),                       // 1 bit
    .WB_ADDR              (core_addr),                     // ? bits
    .WB_WDATA             (core_data_out),                 // ? bits
    .WB_SEL               (core_sel),                      // ? bits
    .WB_RDATA             (core_data_in),                  // ? bits
    .WB_ACK               (core_ack)                       // 1 bit
);


logic [3:0]  DATA_AXI_AWID;
logic [31:0] DATA_AXI_AWADDR;
logic        DATA_AXI_AWVALID;
logic        DATA_AXI_AWREADY;
logic [31:0] DATA_AXI_WDATA;
logic [3:0]  DATA_AXI_WSTRB;
logic        DATA_AXI_WVALID;
logic        DATA_AXI_WREADY;
logic [3:0]  DATA_AXI_BID;
logic [1:0]  DATA_AXI_BRESP;
logic        DATA_AXI_BVALID;
logic        DATA_AXI_BREADY;
logic [3:0]  DATA_AXI_ARID;
logic [31:0] DATA_AXI_ARADDR;
logic        DATA_AXI_ARVALID;
logic        DATA_AXI_ARREADY;
logic [3:0]  DATA_AXI_RID;
logic [31:0] DATA_AXI_RDATA;
logic [1:0]  DATA_AXI_RRESP;
logic        DATA_AXI_RVALID;
logic        DATA_AXI_RREADY; 

typedef enum logic [1:0] {
    NOX_AXI_IDLE,
    NOX_AXI_WB,
    NOX_AXI_RESP
} nox_axi_state_t;

nox_axi_state_t data_axi_state;
logic [31:0]    data_axi_awaddr_q;
logic [31:0]    data_axi_wdata_q;
logic [3:0]     data_axi_wstrb_q;
logic [3:0]     data_axi_awid_q;
logic           data_axi_aw_seen;
logic           data_axi_w_seen;
logic           data_axi_is_write;

assign DATA_AXI_AWREADY = (data_axi_state == NOX_AXI_IDLE) && !data_axi_aw_seen;
assign DATA_AXI_WREADY  = (data_axi_state == NOX_AXI_IDLE) && !data_axi_w_seen;
assign DATA_AXI_ARREADY = (data_axi_state == NOX_AXI_IDLE) && !data_axi_aw_seen && !data_axi_w_seen;
assign DATA_AXI_BVALID  = (data_axi_state == NOX_AXI_RESP) && data_axi_is_write;
assign DATA_AXI_BRESP   = 2'b00;
assign DATA_AXI_BID     = data_axi_awid_q;
assign DATA_AXI_RVALID  = (data_axi_state == NOX_AXI_RESP) && !data_axi_is_write;
assign DATA_AXI_RRESP   = 2'b00;
assign DATA_AXI_RID     = data_axi_awid_q;
assign DATA_AXI_RDATA   = data_mem_data_in;

assign data_mem_cyc      = (data_axi_state == NOX_AXI_WB);
assign data_mem_stb      = (data_axi_state == NOX_AXI_WB);
assign data_mem_we       = data_axi_is_write;
assign data_mem_sel      = data_axi_wstrb_q;
assign data_mem_addr     = data_axi_awaddr_q;
assign data_mem_data_out = data_axi_wdata_q;

always_ff @(posedge clk_core) begin
    if (rst_core) begin
        data_axi_state    <= NOX_AXI_IDLE;
        data_axi_awaddr_q <= 32'b0;
        data_axi_wdata_q  <= 32'b0;
        data_axi_wstrb_q  <= 4'b0;
        data_axi_awid_q   <= 4'b0;
        data_axi_aw_seen  <= 1'b0;
        data_axi_w_seen   <= 1'b0;
        data_axi_is_write <= 1'b0;
    end else begin
        case (data_axi_state)
            NOX_AXI_IDLE: begin
                if (DATA_AXI_ARVALID && DATA_AXI_ARREADY) begin
                    data_axi_awaddr_q <= DATA_AXI_ARADDR;
                    data_axi_awid_q   <= DATA_AXI_ARID;
                    data_axi_wstrb_q  <= 4'b1111;
                    data_axi_is_write <= 1'b0;
                    data_axi_state    <= NOX_AXI_WB;
                end else begin
                    if (DATA_AXI_AWVALID && DATA_AXI_AWREADY) begin
                        data_axi_awaddr_q <= DATA_AXI_AWADDR;
                        data_axi_awid_q   <= DATA_AXI_AWID;
                        data_axi_aw_seen  <= 1'b1;
                    end
                    if (DATA_AXI_WVALID && DATA_AXI_WREADY) begin
                        data_axi_wdata_q <= DATA_AXI_WDATA;
                        data_axi_wstrb_q <= DATA_AXI_WSTRB;
                        data_axi_w_seen  <= 1'b1;
                    end
                    if ((data_axi_aw_seen || (DATA_AXI_AWVALID && DATA_AXI_AWREADY)) &&
                        (data_axi_w_seen || (DATA_AXI_WVALID && DATA_AXI_WREADY))) begin
                        data_axi_is_write <= 1'b1;
                        data_axi_state    <= NOX_AXI_WB;
                    end
                end
            end
            NOX_AXI_WB: begin
                if (data_mem_ack) begin
                    data_axi_state <= NOX_AXI_RESP;
                end
            end
            NOX_AXI_RESP: begin
                if ((data_axi_is_write && DATA_AXI_BREADY) ||
                    (!data_axi_is_write && DATA_AXI_RREADY)) begin
                    data_axi_state   <= NOX_AXI_IDLE;
                    data_axi_aw_seen <= 1'b0;
                    data_axi_w_seen  <= 1'b0;
                end
            end
            default: data_axi_state <= NOX_AXI_IDLE;
        endcase
    end
end

import amba_axi_pkg::*;
import nox_utils_pkg::*;

s_axi_mosi_t instr_axi_mosi_o;
s_axi_miso_t instr_axi_miso_i;
s_axi_mosi_t lsu_axi_mosi_o;
s_axi_miso_t lsu_axi_miso_i;

pc_t start_addr_i_t;
s_irq_t irq_i_t;

assign start_addr_i_t = '0;
assign irq_i_t = '0;


nox Processor (
    .clk              (clk_core),
    .arst             (~rst_core),
    .start_fetch_i    (1'b1),
    .start_addr_i     (start_addr_i_t),
    .irq_i            (irq_i_t),
    .instr_axi_mosi_o (instr_axi_mosi_o),
    .instr_axi_miso_i (instr_axi_miso_i),
    .lsu_axi_mosi_o   (lsu_axi_mosi_o),
    .lsu_axi_miso_i   (lsu_axi_miso_i)
);

// assign mappings

assign AXI_AWID = instr_axi_mosi_o.awid[3:0];
assign AXI_AWADDR = instr_axi_mosi_o.awaddr;
assign AXI_AWVALID = instr_axi_mosi_o.awvalid;
assign AXI_WDATA = instr_axi_mosi_o.wdata;
assign AXI_WSTRB = instr_axi_mosi_o.wstrb;
assign AXI_WVALID = instr_axi_mosi_o.wvalid;
assign AXI_BREADY = instr_axi_mosi_o.bready;
assign AXI_ARID = instr_axi_mosi_o.arid[3:0];
assign AXI_ARADDR = instr_axi_mosi_o.araddr;
assign AXI_ARVALID = instr_axi_mosi_o.arvalid;
assign AXI_RREADY = instr_axi_mosi_o.rready;

assign instr_axi_miso_i.awready = AXI_AWREADY;
assign instr_axi_miso_i.wready = AXI_WREADY;
assign instr_axi_miso_i.bid = {{4{1'b0}}, AXI_BID};
assign instr_axi_miso_i.bresp = axi_resp_t'(AXI_BRESP);
assign instr_axi_miso_i.buser = '0;
assign instr_axi_miso_i.bvalid = AXI_BVALID;
assign instr_axi_miso_i.arready = AXI_ARREADY;
assign instr_axi_miso_i.rid = {{4{1'b0}}, AXI_RID};
assign instr_axi_miso_i.rdata = AXI_RDATA;
assign instr_axi_miso_i.rresp = axi_resp_t'(AXI_RRESP);
assign instr_axi_miso_i.rlast = AXI_RVALID;
assign instr_axi_miso_i.ruser = '0;
assign instr_axi_miso_i.rvalid = AXI_RVALID;

assign DATA_AXI_AWID = lsu_axi_mosi_o.awid[3:0];
assign DATA_AXI_AWADDR = lsu_axi_mosi_o.awaddr;
assign DATA_AXI_AWVALID = lsu_axi_mosi_o.awvalid;
assign DATA_AXI_WDATA = lsu_axi_mosi_o.wdata;
assign DATA_AXI_WSTRB = lsu_axi_mosi_o.wstrb;
assign DATA_AXI_WVALID = lsu_axi_mosi_o.wvalid;
assign DATA_AXI_BREADY = lsu_axi_mosi_o.bready;
assign DATA_AXI_ARID = lsu_axi_mosi_o.arid[3:0];
assign DATA_AXI_ARADDR = lsu_axi_mosi_o.araddr;
assign DATA_AXI_ARVALID = lsu_axi_mosi_o.arvalid;
assign DATA_AXI_RREADY = lsu_axi_mosi_o.rready;

assign lsu_axi_miso_i.awready = DATA_AXI_AWREADY;
assign lsu_axi_miso_i.wready = DATA_AXI_WREADY;
assign lsu_axi_miso_i.bid = {{4{1'b0}}, DATA_AXI_BID};
assign lsu_axi_miso_i.bresp = axi_resp_t'(DATA_AXI_BRESP);
assign lsu_axi_miso_i.buser = '0;
assign lsu_axi_miso_i.bvalid = DATA_AXI_BVALID;
assign lsu_axi_miso_i.arready = DATA_AXI_ARREADY;
assign lsu_axi_miso_i.rid = {{4{1'b0}}, DATA_AXI_RID};
assign lsu_axi_miso_i.rdata = DATA_AXI_RDATA;
assign lsu_axi_miso_i.rresp = axi_resp_t'(DATA_AXI_RRESP);
assign lsu_axi_miso_i.rlast = DATA_AXI_RVALID;
assign lsu_axi_miso_i.ruser = '0;
assign lsu_axi_miso_i.rvalid = DATA_AXI_RVALID;

endmodule
