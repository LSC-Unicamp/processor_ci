`timescale 1ns / 1ps

`ifndef SIMULATION
`include "processor_ci_defines.vh"
`endif

// Bus type: AXI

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
    output logic [31:0] imem_fetch_addr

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
logic        wb_cyc;
logic        wb_stb;
logic        wb_we;
logic [3:0]  wb_sel;
logic [31:0] wb_addr;
logic [31:0] wb_data_out;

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
    .WB_CYC               (wb_cyc),                        // 1 bit
    .WB_STB               (wb_stb),                        // 1 bit
    .WB_WE                (wb_we),                         // 1 bit
    .WB_ADDR              (wb_addr),                       // ? bits
    .WB_WDATA             (wb_data_out),                   // ? bits
    .WB_SEL               (wb_sel),                        // ? bits
    .WB_RDATA             (core_data_in),                  // ? bits
    .WB_ACK               (core_ack)                       // 1 bit
);


core Processor (
    .clk                (clk_core),
    .rst_n              (~rst_core),
    .halt_req_i         (0),
    .hx_valid           (),
    .soft_rst           (),
    .core_ex_trap_valid (0),
    .core_ex_trap_ready (),
    .core_axi_awaddr    (AXI_AWADDR),
    .core_axi_awprot    (),
    .core_axi_awvalid   (AXI_AWVALID),
    .core_axi_awready   (AXI_AWREADY),
    .core_axi_wdata     (AXI_WDATA),
    .core_axi_wstrb     (AXI_WSTRB),
    .core_axi_wvalid    (AXI_WVALID),
    .core_axi_wready    (AXI_WREADY),
    .core_axi_bresp     (AXI_BRESP),
    .core_axi_bvalid    (AXI_BVALID),
    .core_axi_bready    (AXI_BREADY),
    .core_axi_araddr    (AXI_ARADDR),
    .core_axi_arprot    (),
    .core_axi_arvalid   (AXI_ARVALID),
    .core_axi_arready   (AXI_ARREADY),
    .core_axi_rdata     (AXI_RDATA),
    .core_axi_rresp     (AXI_RRESP),
    .core_axi_rvalid    (AXI_RVALID),
    .core_axi_rready    (AXI_RREADY),
    .iram_axi_awaddr    (0),
    .iram_axi_awprot    (0),
    .iram_axi_awvalid   (0),
    .iram_axi_awready   (),
    .iram_axi_wdata     (0),
    .iram_axi_wstrb     (0),
    .iram_axi_wvalid    (0),
    .iram_axi_wready    (),
    .iram_axi_bresp     (),
    .iram_axi_bvalid    (),
    .iram_axi_bready    (0),
    .iram_axi_araddr    (0),
    .iram_axi_arprot    (0),
    .iram_axi_arvalid   (0),
    .iram_axi_arready   (),
    .iram_axi_rdata     (),
    .iram_axi_rresp     (),
    .iram_axi_rvalid    (),
    .iram_axi_rready    (0)
);

// assign mappings
`ifdef SIMULATION
always_ff @(posedge clk_core) begin
    if (imem_prog_we) begin
        Processor.inst_iram.inst_appram.BRAM[imem_prog_addr[12:2]] <= imem_prog_data;
    end
end

assign imem_fetch_addr = Processor.pc;
assign core_cyc = AXI_AWVALID & AXI_WVALID;
assign core_stb = AXI_AWVALID & AXI_WVALID;
assign core_we = AXI_AWVALID & AXI_WVALID;
assign core_addr = AXI_AWADDR;
assign core_data_out = AXI_WDATA;
assign core_sel = AXI_WSTRB;
`else
assign core_cyc = wb_cyc;
assign core_stb = wb_stb;
assign core_we = wb_we;
assign core_addr = wb_addr;
assign core_data_out = wb_data_out;
assign core_sel = wb_sel;
`endif

`ifdef ENABLE_SECOND_MEMORY
assign data_mem_cyc = 0;
assign data_mem_stb = 0;
assign data_mem_we = 0;
assign data_mem_sel = 4'b0000;
assign data_mem_addr = 32'b0;
assign data_mem_data_out = 32'b0;
`endif

endmodule
