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
wire inst_ar_valid;
wire inst_ar_ready;
wire inst_r_valid;
wire inst_r_ready;
wire inst_r_last;
wire inst_aw_valid;
wire inst_aw_ready;
wire inst_w_valid;
wire inst_w_ready;
wire inst_w_last;
wire inst_b_valid;
wire inst_b_ready;
wire [31:0] inst_ar_addr;
wire [31:0] inst_r_data;
wire [31:0] inst_aw_addr;
wire [31:0] inst_w_data;
wire [3:0] inst_ar_id;
wire [3:0] inst_r_id;
wire [3:0] inst_aw_id;
wire [3:0] inst_b_id;
wire [3:0] inst_w_strb;
wire [7:0] inst_ar_len;
wire [7:0] inst_aw_len;
wire [1:0] inst_ar_burst;
wire [1:0] inst_aw_burst;
wire data_ar_valid;
wire data_ar_ready;
wire data_r_valid;
wire data_r_ready;
wire data_r_last;
wire data_aw_valid;
wire data_aw_ready;
wire data_w_valid;
wire data_w_ready;
wire data_w_last;
wire data_b_valid;
wire data_b_ready;
wire [31:0] data_ar_addr;
wire [31:0] data_r_data;
wire [31:0] data_aw_addr;
wire [31:0] data_w_data;
wire [3:0] data_ar_id;
wire [3:0] data_r_id;
wire [3:0] data_aw_id;
wire [3:0] data_b_id;
wire [3:0] data_w_strb;
wire [7:0] data_ar_len;
wire [7:0] data_aw_len;
wire [1:0] data_ar_burst;
wire [1:0] data_aw_burst;
wire uncached_ar_valid;
wire uncached_ar_ready;
wire uncached_r_valid;
wire uncached_r_ready;
wire uncached_r_last;
wire uncached_aw_valid;
wire uncached_aw_ready;
wire uncached_w_valid;
wire uncached_w_ready;
wire uncached_w_last;
wire uncached_b_valid;
wire uncached_b_ready;
wire [31:0] uncached_ar_addr;
wire [31:0] uncached_r_data;
wire [31:0] uncached_aw_addr;
wire [31:0] uncached_w_data;
wire [3:0] uncached_ar_id;
wire [3:0] uncached_r_id;
wire [3:0] uncached_aw_id;
wire [3:0] uncached_b_id;
wire [3:0] uncached_w_strb;
wire [7:0] uncached_ar_len;
wire [7:0] uncached_aw_len;
wire [1:0] uncached_ar_burst;
wire [1:0] uncached_aw_burst;
wire uncached_mem_cyc, uncached_mem_stb, uncached_mem_we, uncached_mem_ack;
wire [31:0] uncached_mem_addr, uncached_mem_wdata;
wire [3:0] uncached_mem_sel;
// The data cache is write-back. Keep the validation memory coherent with
// completed CPU stores, which otherwise remain in the cache indefinitely.
logic mirror_pending;
logic [31:0] mirror_addr, mirror_data;
logic [3:0] mirror_sel;
wire mirror_accept = Processor.coreBus.dcache.io_sram_en &&
                     Processor.coreBus.dcache.io_sram_valid &&
                     (|Processor.coreBus.dcache.io_sram_wen);
always_ff @(posedge clk_core) begin
  if (rst_core) begin
    mirror_pending <= 1'b0;
    mirror_addr <= '0;
    mirror_data <= '0;
    mirror_sel <= '0;
  end else begin
    if (mirror_pending && _data_mem_ack)
      mirror_pending <= 1'b0;
    if (mirror_accept) begin
      mirror_pending <= 1'b1;
      mirror_addr <= Processor.coreBus.dcache.io_sram_addr;
      mirror_data <= Processor.coreBus.dcache.io_sram_wdata;
      mirror_sel <= Processor.coreBus.dcache.io_sram_wen;
    end
  end
end
assign data_mem_cyc = mirror_pending || data_mem_cyc_cache || uncached_mem_cyc;
assign data_mem_stb = data_mem_cyc;
assign data_mem_we = mirror_pending ? 1'b1 :
                     data_mem_cyc_cache ? data_mem_we_cache : uncached_mem_we;
assign data_mem_addr = mirror_pending ? mirror_addr :
                       data_mem_cyc_cache ? data_mem_addr_cache : uncached_mem_addr;
assign data_mem_data_out = mirror_pending ? mirror_data :
                           data_mem_cyc_cache ? data_mem_wdata_cache : uncached_mem_wdata;
assign data_mem_sel = mirror_pending ? mirror_sel :
                      data_mem_cyc_cache ? data_mem_sel_cache : uncached_mem_sel;
assign data_mem_ack_cache = !mirror_pending && data_mem_cyc_cache ? _data_mem_ack : 1'b0;
assign uncached_mem_ack = !mirror_pending && !data_mem_cyc_cache &&
                          uncached_mem_cyc ? _data_mem_ack : 1'b0;
wire data_mem_cyc_cache, data_mem_we_cache, data_mem_ack_cache;
wire [31:0] data_mem_addr_cache, data_mem_wdata_cache;
wire [3:0] data_mem_sel_cache;
fuxi_axi_bridge #(.RESET_BASE(32'h200)) inst_adapter (
  .clk(clk_core), .reset(rst_core),
  .ar_valid(inst_ar_valid),
  .ar_ready(inst_ar_ready),
  .ar_addr(inst_ar_addr),
  .ar_id(inst_ar_id),
  .ar_len(inst_ar_len),
  .ar_burst(inst_ar_burst),
  .r_valid(inst_r_valid),
  .r_ready(inst_r_ready),
  .r_data(inst_r_data),
  .r_id(inst_r_id),
  .r_last(inst_r_last),
  .aw_valid(inst_aw_valid),
  .aw_ready(inst_aw_ready),
  .aw_addr(inst_aw_addr),
  .aw_id(inst_aw_id),
  .aw_len(inst_aw_len),
  .aw_burst(inst_aw_burst),
  .w_valid(inst_w_valid),
  .w_ready(inst_w_ready),
  .w_data(inst_w_data),
  .w_strb(inst_w_strb),
  .w_last(inst_w_last),
  .b_valid(inst_b_valid),
  .b_ready(inst_b_ready),
  .b_id(inst_b_id),
  .mem_cyc(core_cyc),
  .mem_stb(core_stb),
  .mem_we(core_we),
  .mem_addr(core_addr),
  .mem_wdata(core_data_out),
  .mem_sel(core_sel),
  .mem_rdata(_core_data_in),
  .mem_ack(_core_ack)
);

fuxi_axi_bridge #(.RESET_BASE(32'b0)) data_adapter (
  .clk(clk_core), .reset(rst_core),
  .ar_valid(data_ar_valid),
  .ar_ready(data_ar_ready),
  .ar_addr(data_ar_addr),
  .ar_id(data_ar_id),
  .ar_len(data_ar_len),
  .ar_burst(data_ar_burst),
  .r_valid(data_r_valid),
  .r_ready(data_r_ready),
  .r_data(data_r_data),
  .r_id(data_r_id),
  .r_last(data_r_last),
  .aw_valid(data_aw_valid),
  .aw_ready(data_aw_ready),
  .aw_addr(data_aw_addr),
  .aw_id(data_aw_id),
  .aw_len(data_aw_len),
  .aw_burst(data_aw_burst),
  .w_valid(data_w_valid),
  .w_ready(data_w_ready),
  .w_data(data_w_data),
  .w_strb(data_w_strb),
  .w_last(data_w_last),
  .b_valid(data_b_valid),
  .b_ready(data_b_ready),
  .b_id(data_b_id),
  .mem_cyc(data_mem_cyc_cache),
  .mem_stb(data_mem_stb_cache),
  .mem_we(data_mem_we_cache),
  .mem_addr(data_mem_addr_cache),
  .mem_wdata(data_mem_wdata_cache),
  .mem_sel(data_mem_sel_cache),
  .mem_rdata(_data_mem_data_in),
  .mem_ack(data_mem_ack_cache)
);

fuxi_axi_bridge #(.RESET_BASE(32'b0)) uncached_adapter (
  .clk(clk_core), .reset(rst_core),
  .ar_valid(uncached_ar_valid),
  .ar_ready(uncached_ar_ready),
  .ar_addr(uncached_ar_addr),
  .ar_id(uncached_ar_id),
  .ar_len(uncached_ar_len),
  .ar_burst(uncached_ar_burst),
  .r_valid(uncached_r_valid),
  .r_ready(uncached_r_ready),
  .r_data(uncached_r_data),
  .r_id(uncached_r_id),
  .r_last(uncached_r_last),
  .aw_valid(uncached_aw_valid),
  .aw_ready(uncached_aw_ready),
  .aw_addr(uncached_aw_addr),
  .aw_id(uncached_aw_id),
  .aw_len(uncached_aw_len),
  .aw_burst(uncached_aw_burst),
  .w_valid(uncached_w_valid),
  .w_ready(uncached_w_ready),
  .w_data(uncached_w_data),
  .w_strb(uncached_w_strb),
  .w_last(uncached_w_last),
  .b_valid(uncached_b_valid),
  .b_ready(uncached_b_ready),
  .b_id(uncached_b_id),
  .mem_cyc(uncached_mem_cyc),
  .mem_stb(uncached_mem_stb),
  .mem_we(uncached_mem_we),
  .mem_addr(uncached_mem_addr),
  .mem_wdata(uncached_mem_wdata),
  .mem_sel(uncached_mem_sel),
  .mem_rdata(_data_mem_data_in),
  .mem_ack(uncached_mem_ack)
);

wire data_mem_stb_cache;
Fuxi Processor (
  .clock(clk_core), .reset(rst_core),
  .io_irq_timer(1'b0),
  .io_irq_soft(1'b0),
  .io_irq_extern(1'b0),
  .io_debug_regWen(),
  .io_debug_regWaddr(),
  .io_debug_regWdata(),
  .io_debug_pc(),
  .io_inst_readAddr_ready(inst_ar_ready),
  .io_inst_readAddr_valid(inst_ar_valid),
  .io_inst_readAddr_bits_addr(inst_ar_addr),
  .io_inst_readAddr_bits_id(inst_ar_id),
  .io_inst_readAddr_bits_len(inst_ar_len),
  .io_inst_readAddr_bits_burst(inst_ar_burst),
  .io_inst_readAddr_bits_size(),
  .io_inst_readAddr_bits_lock(),
  .io_inst_readAddr_bits_cache(),
  .io_inst_readAddr_bits_prot(),
  .io_inst_readData_ready(inst_r_ready),
  .io_inst_readData_valid(inst_r_valid),
  .io_inst_readData_bits_data(inst_r_data),
  .io_inst_readData_bits_id(inst_r_id),
  .io_inst_readData_bits_last(inst_r_last),
  .io_inst_readData_bits_resp(2'b0),
  .io_inst_writeAddr_ready(inst_aw_ready),
  .io_inst_writeAddr_valid(inst_aw_valid),
  .io_inst_writeAddr_bits_addr(inst_aw_addr),
  .io_inst_writeAddr_bits_id(inst_aw_id),
  .io_inst_writeAddr_bits_len(inst_aw_len),
  .io_inst_writeAddr_bits_burst(inst_aw_burst),
  .io_inst_writeAddr_bits_size(),
  .io_inst_writeAddr_bits_lock(),
  .io_inst_writeAddr_bits_cache(),
  .io_inst_writeAddr_bits_prot(),
  .io_inst_writeData_ready(inst_w_ready),
  .io_inst_writeData_valid(inst_w_valid),
  .io_inst_writeData_bits_data(inst_w_data),
  .io_inst_writeData_bits_id(),
  .io_inst_writeData_bits_last(inst_w_last),
  .io_inst_writeData_bits_strb(inst_w_strb),
  .io_inst_writeResp_ready(inst_b_ready),
  .io_inst_writeResp_valid(inst_b_valid),
  .io_inst_writeResp_bits_id(inst_b_id),
  .io_inst_writeResp_bits_resp(2'b0),
  .io_data_readAddr_ready(data_ar_ready),
  .io_data_readAddr_valid(data_ar_valid),
  .io_data_readAddr_bits_addr(data_ar_addr),
  .io_data_readAddr_bits_id(data_ar_id),
  .io_data_readAddr_bits_len(data_ar_len),
  .io_data_readAddr_bits_burst(data_ar_burst),
  .io_data_readAddr_bits_size(),
  .io_data_readAddr_bits_lock(),
  .io_data_readAddr_bits_cache(),
  .io_data_readAddr_bits_prot(),
  .io_data_readData_ready(data_r_ready),
  .io_data_readData_valid(data_r_valid),
  .io_data_readData_bits_data(data_r_data),
  .io_data_readData_bits_id(data_r_id),
  .io_data_readData_bits_last(data_r_last),
  .io_data_readData_bits_resp(2'b0),
  .io_data_writeAddr_ready(data_aw_ready),
  .io_data_writeAddr_valid(data_aw_valid),
  .io_data_writeAddr_bits_addr(data_aw_addr),
  .io_data_writeAddr_bits_id(data_aw_id),
  .io_data_writeAddr_bits_len(data_aw_len),
  .io_data_writeAddr_bits_burst(data_aw_burst),
  .io_data_writeAddr_bits_size(),
  .io_data_writeAddr_bits_lock(),
  .io_data_writeAddr_bits_cache(),
  .io_data_writeAddr_bits_prot(),
  .io_data_writeData_ready(data_w_ready),
  .io_data_writeData_valid(data_w_valid),
  .io_data_writeData_bits_data(data_w_data),
  .io_data_writeData_bits_id(),
  .io_data_writeData_bits_last(data_w_last),
  .io_data_writeData_bits_strb(data_w_strb),
  .io_data_writeResp_ready(data_b_ready),
  .io_data_writeResp_valid(data_b_valid),
  .io_data_writeResp_bits_id(data_b_id),
  .io_data_writeResp_bits_resp(2'b0),
  .io_uncached_readAddr_ready(uncached_ar_ready),
  .io_uncached_readAddr_valid(uncached_ar_valid),
  .io_uncached_readAddr_bits_addr(uncached_ar_addr),
  .io_uncached_readAddr_bits_id(uncached_ar_id),
  .io_uncached_readAddr_bits_len(uncached_ar_len),
  .io_uncached_readAddr_bits_burst(uncached_ar_burst),
  .io_uncached_readAddr_bits_size(),
  .io_uncached_readAddr_bits_lock(),
  .io_uncached_readAddr_bits_cache(),
  .io_uncached_readAddr_bits_prot(),
  .io_uncached_readData_ready(uncached_r_ready),
  .io_uncached_readData_valid(uncached_r_valid),
  .io_uncached_readData_bits_data(uncached_r_data),
  .io_uncached_readData_bits_id(uncached_r_id),
  .io_uncached_readData_bits_last(uncached_r_last),
  .io_uncached_readData_bits_resp(2'b0),
  .io_uncached_writeAddr_ready(uncached_aw_ready),
  .io_uncached_writeAddr_valid(uncached_aw_valid),
  .io_uncached_writeAddr_bits_addr(uncached_aw_addr),
  .io_uncached_writeAddr_bits_id(uncached_aw_id),
  .io_uncached_writeAddr_bits_len(uncached_aw_len),
  .io_uncached_writeAddr_bits_burst(uncached_aw_burst),
  .io_uncached_writeAddr_bits_size(),
  .io_uncached_writeAddr_bits_lock(),
  .io_uncached_writeAddr_bits_cache(),
  .io_uncached_writeAddr_bits_prot(),
  .io_uncached_writeData_ready(uncached_w_ready),
  .io_uncached_writeData_valid(uncached_w_valid),
  .io_uncached_writeData_bits_data(uncached_w_data),
  .io_uncached_writeData_bits_id(),
  .io_uncached_writeData_bits_last(uncached_w_last),
  .io_uncached_writeData_bits_strb(uncached_w_strb),
  .io_uncached_writeResp_ready(uncached_b_ready),
  .io_uncached_writeResp_valid(uncached_b_valid),
  .io_uncached_writeResp_bits_id(uncached_b_id),
  .io_uncached_writeResp_bits_resp(2'b0)
);
endmodule


module fuxi_axi_bridge #(
  parameter logic [31:0] RESET_BASE = 32'b0
) (
  input logic clk, reset,
  input logic ar_valid, output logic ar_ready,
  input logic [31:0] ar_addr,
  input logic [3:0] ar_id,
  input logic [7:0] ar_len,
  input logic [1:0] ar_burst,
  output logic r_valid, input logic r_ready,
  output logic [31:0] r_data,
  output logic [3:0] r_id,
  output logic r_last,
  input logic aw_valid, output logic aw_ready,
  input logic [31:0] aw_addr,
  input logic [3:0] aw_id,
  input logic [7:0] aw_len,
  input logic [1:0] aw_burst,
  input logic w_valid, output logic w_ready,
  input logic [31:0] w_data,
  input logic [3:0] w_strb,
  input logic w_last,
  output logic b_valid, input logic b_ready,
  output logic [3:0] b_id,
  output logic mem_cyc, mem_stb, mem_we,
  output logic [31:0] mem_addr, mem_wdata,
  output logic [3:0] mem_sel,
  input logic [31:0] mem_rdata,
  input logic mem_ack
);
  typedef enum logic [2:0] {Idle, Read, ReadResp, WaitW, Write, WriteResp} state_t;
  state_t state;
  logic [31:0] base, write_data;
  logic [3:0] write_strb;
  logic [7:0] len, beat;
  logic [1:0] burst;
  logic write_last;
  function automatic logic [31:0] addr_for_beat(
    input logic [31:0] addr,
    input logic [7:0] count,
    input logic [7:0] index,
    input logic [1:0] mode
  );
    logic [31:0] byte_mask;
    begin
      byte_mask = (({24'b0, count} + 32'd1) << 2) - 32'd1;
      case (mode)
        2'b01: addr_for_beat = addr + {22'b0, index, 2'b0};
        2'b10: addr_for_beat = (addr & ~byte_mask) |
                                ((addr + {22'b0,index,2'b0}) & byte_mask);
        default: addr_for_beat = addr;
      endcase
    end
  endfunction
  assign ar_ready = state == Idle && !aw_valid;
  assign aw_ready = state == Idle;
  assign w_ready = state == WaitW;
  assign r_valid = state == ReadResp;
  assign r_last = beat == len;
  assign b_valid = state == WriteResp;
  assign mem_cyc = state == Read || state == Write;
  assign mem_stb = mem_cyc;
  assign mem_we = state == Write;
  assign mem_addr = addr_for_beat(base, len, beat, burst) - RESET_BASE;
  assign mem_wdata = write_data;
  assign mem_sel = write_strb;
  always_ff @(posedge clk) begin
    if (reset) begin
      state <= Idle; base <= '0; len <= '0; beat <= '0;
      burst <= '0; write_data <= '0; write_strb <= '0;
      write_last <= 1'b0; r_data <= '0; r_id <= '0; b_id <= '0;
    end else case (state)
      Idle: if (aw_valid) begin
        base <= aw_addr; len <= aw_len; burst <= aw_burst;
        beat <= '0; b_id <= aw_id; state <= WaitW;
      end else if (ar_valid) begin
        base <= ar_addr; len <= ar_len; burst <= ar_burst;
        beat <= '0; r_id <= ar_id; state <= Read;
      end
      Read: if (mem_ack) begin r_data <= mem_rdata; state <= ReadResp; end
      ReadResp: if (r_ready) begin
        if (r_last) state <= Idle;
        else begin beat <= beat + 1'b1; state <= Read; end
      end
      WaitW: if (w_valid) begin
        write_data <= w_data; write_strb <= w_strb;
        write_last <= w_last; state <= Write;
      end
      Write: if (mem_ack) begin
        if (write_last) state <= WriteResp;
        else begin beat <= beat + 1'b1; state <= WaitW; end
      end
      WriteResp: if (b_ready) state <= Idle;
      default: state <= Idle;
    endcase
  end
endmodule
