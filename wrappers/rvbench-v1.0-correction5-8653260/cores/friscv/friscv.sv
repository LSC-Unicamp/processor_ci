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

assign AXI_AWID    = 4'b0;
assign AXI_AWADDR  = 32'b0;
assign AXI_AWVALID = 1'b0;
assign AXI_WDATA   = 32'b0;
assign AXI_WSTRB   = 4'b0;
assign AXI_WVALID  = 1'b0;
assign AXI_BREADY  = 1'b1;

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
logic [32*32-1:0] dbg_regs;

axi4_to_wishbone_simple #(
    .ADDR_WIDTH           (32),
    .DATA_WIDTH           (32),
    .ID_WIDTH             (4)
) u_data_axi4_to_wishbone_simple (
    .clk                  (clk_core),                      // 1 bit
    .rst_n                (~rst_core),                     // 1 bit
    .AXI_AWID             (DATA_AXI_AWID),                 // ? bits
    .AXI_AWADDR           (DATA_AXI_AWADDR),               // ? bits
    .AXI_AWVALID          (DATA_AXI_AWVALID),              // 1 bit
    .AXI_AWREADY          (DATA_AXI_AWREADY),              // 1 bit
    .AXI_WDATA            (DATA_AXI_WDATA),                // ? bits
    .AXI_WSTRB            (DATA_AXI_WSTRB),                // ? bits
    .AXI_WVALID           (DATA_AXI_WVALID),               // 1 bit
    .AXI_WREADY           (DATA_AXI_WREADY),               // 1 bit
    .AXI_BID              (DATA_AXI_BID),                  // ? bits
    .AXI_BRESP            (DATA_AXI_BRESP),                // 2 bits
    .AXI_BVALID           (DATA_AXI_BVALID),               // 1 bit
    .AXI_BREADY           (DATA_AXI_BREADY),               // 1 bit
    .AXI_ARID             (DATA_AXI_ARID),                 // ? bits
    .AXI_ARADDR           (DATA_AXI_ARADDR),               // ? bits
    .AXI_ARVALID          (DATA_AXI_ARVALID),              // 1 bit
    .AXI_ARREADY          (DATA_AXI_ARREADY),              // 1 bit
    .AXI_RID              (DATA_AXI_RID),                  // ? bits
    .AXI_RDATA            (DATA_AXI_RDATA),                // ? bits
    .AXI_RRESP            (DATA_AXI_RRESP),                // 2 bits
    .AXI_RVALID           (DATA_AXI_RVALID),               // 1 bit
    .AXI_RREADY           (DATA_AXI_RREADY),               // 1 bit
    .WB_CYC               (data_mem_cyc),                  // 1 bit
    .WB_STB               (data_mem_stb),                  // 1 bit
    .WB_WE                (data_mem_we),                   // 1 bit
    .WB_ADDR              (data_mem_addr),                 // ? bits
    .WB_WDATA             (data_mem_data_out),             // ? bits
    .WB_SEL               (data_mem_sel),                  // ? bits
    .WB_RDATA             (data_mem_data_in),              // ? bits
    .WB_ACK               (data_mem_ack)                   // 1 bit
);


friscv_rv32i_core #(
    .ILEN       (32),
    .CACHE_EN   (0),
    .AXI_IMEM_W (32),
    .AXI_DMEM_W (32),
    .AXI_ID_W   (4)
) Processor (
    .aclk         (clk_core),
    .aresetn      (~rst_core),
    .srst         (rst_core),
    .ext_irq      (0),
    .sw_irq       (0),
    .timer_irq    (0),
    .status       (),
    .dbg_regs     (dbg_regs),
    .imem_arvalid (AXI_ARVALID),
    .imem_arready (AXI_ARREADY),
    .imem_araddr  (AXI_ARADDR),
    .imem_arprot  (),
    .imem_arid    (AXI_ARID),
    .imem_rvalid  (AXI_RVALID),
    .imem_rready  (AXI_RREADY),
    .imem_rid     (AXI_RID),
    .imem_rresp   (AXI_RRESP),
    .imem_rdata   (AXI_RDATA),
    .dmem_awvalid (DATA_AXI_AWVALID),
    .dmem_awready (DATA_AXI_AWREADY),
    .dmem_awaddr  (DATA_AXI_AWADDR),
    .dmem_awprot  (),
    .dmem_awid    (DATA_AXI_AWID),
    .dmem_wvalid  (DATA_AXI_WVALID),
    .dmem_wready  (DATA_AXI_WREADY),
    .dmem_wdata   (DATA_AXI_WDATA),
    .dmem_wstrb   (DATA_AXI_WSTRB),
    .dmem_bvalid  (DATA_AXI_BVALID),
    .dmem_bready  (DATA_AXI_BREADY),
    .dmem_bid     (DATA_AXI_BID),
    .dmem_bresp   (DATA_AXI_BRESP),
    .dmem_arvalid (DATA_AXI_ARVALID),
    .dmem_arready (DATA_AXI_ARREADY),
    .dmem_araddr  (DATA_AXI_ARADDR),
    .dmem_arprot  (),
    .dmem_arid    (DATA_AXI_ARID),
    .dmem_rvalid  (DATA_AXI_RVALID),
    .dmem_rready  (DATA_AXI_RREADY),
    .dmem_rid     (DATA_AXI_RID),
    .dmem_rresp   (DATA_AXI_RRESP),
    .dmem_rdata   (DATA_AXI_RDATA)
);

`ifdef WRAPPER_FRISCV_TRACE
always_ff @(posedge clk_core) begin
    if (!rst_core) begin
        if (AXI_ARVALID || AXI_RVALID || core_cyc || core_ack) begin
            $display("[friscv-if] pc=%08x ar=%0b/%0b %08x r=%0b/%0b %08x wb=%0b/%0b we=%0b addr=%08x ack=%0b rdata=%08x",
                     dbg_regs[31:0],
                     AXI_ARVALID, AXI_ARREADY, AXI_ARADDR,
                     AXI_RVALID, AXI_RREADY, AXI_RDATA,
                     core_cyc, core_stb, core_we, core_addr, core_ack, core_data_in);
        end
        if (DATA_AXI_AWVALID || DATA_AXI_WVALID || DATA_AXI_BVALID ||
            DATA_AXI_ARVALID || DATA_AXI_RVALID || data_mem_cyc || data_mem_ack) begin
            $display("[friscv-d] pc=%08x aw=%0b/%0b %08x w=%0b/%0b %08x strb=%x b=%0b/%0b ar=%0b/%0b %08x r=%0b/%0b %08x wb=%0b/%0b we=%0b addr=%08x wdata=%08x ack=%0b rdata=%08x",
                     dbg_regs[31:0],
                     DATA_AXI_AWVALID, DATA_AXI_AWREADY, DATA_AXI_AWADDR,
                     DATA_AXI_WVALID, DATA_AXI_WREADY, DATA_AXI_WDATA, DATA_AXI_WSTRB,
                     DATA_AXI_BVALID, DATA_AXI_BREADY,
                     DATA_AXI_ARVALID, DATA_AXI_ARREADY, DATA_AXI_ARADDR,
                     DATA_AXI_RVALID, DATA_AXI_RREADY, DATA_AXI_RDATA,
                     data_mem_cyc, data_mem_stb, data_mem_we, data_mem_addr,
                     data_mem_data_out, data_mem_ack, data_mem_data_in);
        end
    end
end
`endif

// assign mappings



endmodule
