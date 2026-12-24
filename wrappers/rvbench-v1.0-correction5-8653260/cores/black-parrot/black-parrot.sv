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

    output logic [2047:0] processor_ci_gpr_regs_regfile_view,
    output logic          processor_ci_regfile_write_enable,
    output logic [4:0]    processor_ci_regfile_write_addr,
    output logic [63:0]   processor_ci_regfile_write_data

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

localparam integer BP_DMA_PORTS = 2;
localparam integer BP_DMA_ADDR_WIDTH = 33;
localparam integer BP_DMA_DATA_WIDTH = 128;
localparam integer BP_DMA_BURST_LEN = 4;
localparam integer BP_DMA_MASK_WIDTH = 4;
localparam integer BP_DMA_PKT_WIDTH = 1 + BP_DMA_ADDR_WIDTH + BP_DMA_MASK_WIDTH;

logic [1:0][0:0][BP_DMA_PKT_WIDTH-1:0] bp_dma_pkt;
logic [1:0][0:0] bp_dma_pkt_v;
logic [1:0][0:0] bp_dma_pkt_ready;
logic [1:0][0:0][BP_DMA_DATA_WIDTH-1:0] bp_dma_read_data;
logic [1:0][0:0] bp_dma_read_data_v;
logic [1:0][0:0] bp_dma_read_data_ready;
logic [1:0][0:0][BP_DMA_DATA_WIDTH-1:0] bp_dma_write_data;
logic [1:0][0:0] bp_dma_write_data_v;
logic [1:0][0:0] bp_dma_write_data_ready;

logic [BP_DMA_PORTS-1:0][BP_DMA_PKT_WIDTH-1:0] adapter_dma_pkt;
logic [BP_DMA_PORTS-1:0] adapter_dma_pkt_v;
logic [BP_DMA_PORTS-1:0] adapter_dma_pkt_ready;
logic [BP_DMA_PORTS-1:0][BP_DMA_DATA_WIDTH-1:0] adapter_dma_read_data;
logic [BP_DMA_PORTS-1:0] adapter_dma_read_data_v;
logic [BP_DMA_PORTS-1:0] adapter_dma_read_data_ready;
logic [BP_DMA_PORTS-1:0][BP_DMA_DATA_WIDTH-1:0] adapter_dma_write_data;
logic [BP_DMA_PORTS-1:0] adapter_dma_write_data_v;
logic [BP_DMA_PORTS-1:0] adapter_dma_write_data_ready;

for (genvar dma_port = 0; dma_port < BP_DMA_PORTS; dma_port++) begin : g_dma_ports
    assign adapter_dma_pkt[dma_port] = bp_dma_pkt[dma_port][0];
    assign adapter_dma_pkt_v[dma_port] = bp_dma_pkt_v[dma_port][0];
    assign bp_dma_pkt_ready[dma_port][0] = adapter_dma_pkt_ready[dma_port];
    assign bp_dma_read_data[dma_port][0] = adapter_dma_read_data[dma_port];
    assign bp_dma_read_data_v[dma_port][0] = adapter_dma_read_data_v[dma_port];
    assign adapter_dma_read_data_ready[dma_port] = bp_dma_read_data_ready[dma_port][0];
    assign adapter_dma_write_data[dma_port] = bp_dma_write_data[dma_port][0];
    assign adapter_dma_write_data_v[dma_port] = bp_dma_write_data_v[dma_port][0];
    assign bp_dma_write_data_ready[dma_port][0] = adapter_dma_write_data_ready[dma_port];
end
bp_unicore Processor (
    .clk_i                (clk_core),
    .rt_clk_i             (clk_core),
    .reset_i              (rst_core),
    .my_did_i             (0),
    .host_did_i           (0),
    .my_cord_i            (0),
    .mem_fwd_header_o     (),
    .mem_fwd_data_o       (),
    .mem_fwd_v_o          (),
    .mem_fwd_ready_and_i  (1'b1),
    .mem_fwd_header_i     (0),
    .mem_fwd_data_i       (0),
    .mem_fwd_v_i          (0),
    .mem_fwd_ready_and_o  (),
    .mem_rev_header_o     (),
    .mem_rev_data_o       (),
    .mem_rev_v_o          (),
    .mem_rev_ready_and_i  (0),
    .dma_pkt_o            (bp_dma_pkt),
    .dma_pkt_v_o          (bp_dma_pkt_v),
    .dma_pkt_ready_and_i  (bp_dma_pkt_ready),
    .dma_data_i           (bp_dma_read_data),
    .dma_data_v_i         (bp_dma_read_data_v),
    .dma_data_ready_and_o (bp_dma_read_data_ready),
    .dma_data_o           (bp_dma_write_data),
    .dma_data_v_o         (bp_dma_write_data_v),
    .dma_data_ready_and_i (bp_dma_write_data_ready)
);

blackparrot_dma_to_wishbone #(
    .NUM_DMA_PORTS  (BP_DMA_PORTS),
    .DMA_ADDR_WIDTH (BP_DMA_ADDR_WIDTH),
    .DMA_DATA_WIDTH (BP_DMA_DATA_WIDTH),
    .DMA_BURST_LEN  (BP_DMA_BURST_LEN),
    .DMA_MASK_WIDTH (BP_DMA_MASK_WIDTH),
    .WB_ADDR_WIDTH  (32),
    .WB_DATA_WIDTH  (32)
) u_blackparrot_dma_to_wishbone (
    .clk_i                (clk_core),
    .reset_i              (rst_core),
    .dma_pkt_i            (adapter_dma_pkt),
    .dma_pkt_v_i          (adapter_dma_pkt_v),
    .dma_pkt_ready_and_o  (adapter_dma_pkt_ready),
    .dma_data_o           (adapter_dma_read_data),
    .dma_data_v_o         (adapter_dma_read_data_v),
    .dma_data_ready_and_i (adapter_dma_read_data_ready),
    .dma_data_i           (adapter_dma_write_data),
    .dma_data_v_i         (adapter_dma_write_data_v),
    .dma_data_ready_and_o (adapter_dma_write_data_ready),
    .wb_cyc_o             (core_cyc),
    .wb_stb_o             (core_stb),
    .wb_we_o              (core_we),
    .wb_sel_o             (core_sel),
    .wb_addr_o            (core_addr),
    .wb_data_o            (core_data_out),
    .wb_data_i            (_core_data_in),
    .wb_ack_i             (_core_ack)
);

// assign mappings

logic [63:0] processor_ci_gpr_shadow [0:31];

for (genvar processor_ci_reg = 0; processor_ci_reg < 32; processor_ci_reg++) begin : g_processor_ci_gpr_view
    assign processor_ci_gpr_regs_regfile_view[processor_ci_reg*64 +: 64]
        = processor_ci_gpr_shadow[processor_ci_reg];
end

assign processor_ci_regfile_write_enable =
    Processor.unicore_lite.core_minimal.be.scheduler.iwb_pkt_cast_i.ird_w_v;
assign processor_ci_regfile_write_addr =
    Processor.unicore_lite.core_minimal.be.scheduler.iwb_pkt_cast_i.rd_addr;
assign processor_ci_regfile_write_data =
    Processor.unicore_lite.core_minimal.be.scheduler.iwb_pkt_cast_i.rd_data;

integer processor_ci_reg_index;
always_ff @(posedge clk_core) begin
    if (rst_core) begin
        for (processor_ci_reg_index = 0; processor_ci_reg_index < 32; processor_ci_reg_index++)
            processor_ci_gpr_shadow[processor_ci_reg_index] <= 64'b0;
    end else begin
        if (processor_ci_regfile_write_enable && (processor_ci_regfile_write_addr != 5'b0))
            processor_ci_gpr_shadow[processor_ci_regfile_write_addr]
                <= processor_ci_regfile_write_data;
        processor_ci_gpr_shadow[0] <= 64'b0;
    end
end

// BlackParrot's write-back caches can retain the signature store.  The second
// RV-Bench memory interface observes architectural stores, while the first
// interface above remains the core's functional backing memory.
assign data_mem_cyc = Processor.unicore_lite.core_minimal.be.calculator.pipe_mem.dtlb_r_store;
assign data_mem_stb = data_mem_cyc;
assign data_mem_we = 1'b1;
assign data_mem_addr = Processor.unicore_lite.core_minimal.be.calculator.pipe_mem.eaddr[31:0];
assign data_mem_data_out = Processor.unicore_lite.core_minimal.be.calculator.pipe_mem.dcache_st_data[31:0];

always_comb begin
    case (Processor.unicore_lite.core_minimal.be.calculator.pipe_mem.dtlb_r_size)
        2'b00: data_mem_sel = 4'b0001 << data_mem_addr[1:0];
        2'b01: data_mem_sel = 4'b0011 << data_mem_addr[1:0];
        default: data_mem_sel = 4'b1111;
    endcase
end

endmodule
