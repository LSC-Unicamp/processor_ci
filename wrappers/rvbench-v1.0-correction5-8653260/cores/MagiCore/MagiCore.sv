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
wire i_ar_valid, i_ar_ready, i_r_valid, i_r_ready, i_r_last;
wire [31:0] i_ar_addr, i_r_data;
wire [7:0] i_ar_len;
wire [1:0] i_ar_burst;
wire d_aw_valid, d_aw_ready, d_w_valid, d_w_ready;
wire [31:0] d_aw_addr, d_w_data;
wire [7:0] d_aw_id;
wire [2:0] d_aw_size;
wire [3:0] d_w_strb;
wire d_w_last, d_b_valid, d_b_ready;
wire [7:0] d_b_id;
wire d_ar_valid, d_ar_ready, d_r_valid, d_r_ready;
wire [31:0] d_ar_addr, d_r_data;
wire [7:0] d_ar_id, d_r_id;

magicore_instruction_memory i_adapter (
  .clk(clk_core), .reset(rst_core),
  .ar_valid(i_ar_valid), .ar_ready(i_ar_ready), .ar_addr(i_ar_addr),
  .ar_len(i_ar_len), .ar_burst(i_ar_burst),
  .r_valid(i_r_valid), .r_ready(i_r_ready), .r_data(i_r_data), .last(i_r_last),
  .mem_cyc(core_cyc), .mem_stb(core_stb), .mem_we(core_we),
  .mem_addr(core_addr), .mem_wdata(core_data_out), .mem_sel(core_sel),
  .mem_rdata(_core_data_in), .mem_ack(_core_ack)
);
`ifdef ENABLE_SECOND_MEMORY
magicore_data_memory d_adapter (
  .clk(clk_core), .reset(rst_core),
  .aw_valid(d_aw_valid), .aw_ready(d_aw_ready), .aw_addr(d_aw_addr), .aw_id(d_aw_id),
  .w_valid(d_w_valid), .w_ready(d_w_ready), .w_data(d_w_data), .w_strb(d_w_strb),
  .b_valid(d_b_valid), .b_ready(d_b_ready), .b_id(d_b_id),
  .ar_valid(d_ar_valid), .ar_ready(d_ar_ready), .ar_addr(d_ar_addr), .ar_id(d_ar_id),
  .r_valid(d_r_valid), .r_ready(d_r_ready), .r_data(d_r_data), .r_id(d_r_id),
  .mem_cyc(data_mem_cyc), .mem_stb(data_mem_stb), .mem_we(data_mem_we),
  .mem_addr(data_mem_addr), .mem_wdata(data_mem_data_out), .mem_sel(data_mem_sel),
  .mem_rdata(_data_mem_data_in), .mem_ack(_data_mem_ack)
);
`endif

CorpusMagiCore Processor (
  .clk(clk_core), .reset(rst_core),
  .io_iBus_ar_valid(i_ar_valid), .io_iBus_ar_ready(i_ar_ready),
  .io_iBus_ar_payload_addr(i_ar_addr), .io_iBus_ar_payload_len(i_ar_len),
  .io_iBus_ar_payload_burst(i_ar_burst),
  .io_iBus_ar_payload_cache(), .io_iBus_ar_payload_prot(),
  .io_iBus_r_valid(i_r_valid), .io_iBus_r_ready(i_r_ready),
  .io_iBus_r_payload_data(i_r_data), .io_iBus_r_payload_resp(2'b0),
  .io_iBus_r_payload_last(i_r_last),
  .io_dBus_aw_valid(d_aw_valid), .io_dBus_aw_ready(d_aw_ready),
  .io_dBus_aw_payload_addr(d_aw_addr), .io_dBus_aw_payload_id(d_aw_id),
  .io_dBus_aw_payload_size(d_aw_size),
  .io_dBus_aw_payload_cache(), .io_dBus_aw_payload_prot(),
  .io_dBus_w_valid(d_w_valid), .io_dBus_w_ready(d_w_ready),
  .io_dBus_w_payload_data(d_w_data), .io_dBus_w_payload_strb(d_w_strb),
  .io_dBus_w_payload_last(d_w_last),
  .io_dBus_b_valid(d_b_valid), .io_dBus_b_ready(d_b_ready),
  .io_dBus_b_payload_id(d_b_id), .io_dBus_b_payload_resp(2'b0),
  .io_dBus_ar_valid(d_ar_valid), .io_dBus_ar_ready(d_ar_ready),
  .io_dBus_ar_payload_addr(d_ar_addr), .io_dBus_ar_payload_id(d_ar_id),
  .io_dBus_ar_payload_size(), .io_dBus_ar_payload_cache(),
  .io_dBus_ar_payload_prot(),
  .io_dBus_r_valid(d_r_valid), .io_dBus_r_ready(d_r_ready),
  .io_dBus_r_payload_data(d_r_data), .io_dBus_r_payload_id(d_r_id),
  .io_dBus_r_payload_resp(2'b0), .io_dBus_r_payload_last(1'b1),
  .io_interrupt_external(1'b0), .io_interrupt_timer(1'b0),
  .io_interrupt_software(1'b0)
);
endmodule

module magicore_instruction_memory (
  input logic clk, reset,
  input logic ar_valid, output logic ar_ready,
  input logic [31:0] ar_addr, input logic [7:0] ar_len,
  input logic [1:0] ar_burst,
  output logic r_valid, input logic r_ready,
  output logic [31:0] r_data, output logic last,
  output logic mem_cyc, mem_stb, mem_we,
  output logic [31:0] mem_addr, mem_wdata,
  output logic [3:0] mem_sel,
  input logic [31:0] mem_rdata, input logic mem_ack
);
  typedef enum logic [1:0] {Idle, Read, Respond} state_t;
  state_t state;
  logic [31:0] base;
  logic [7:0] len, beat;
  logic [1:0] burst;
  assign ar_ready = state == Idle;
  assign r_valid = state == Respond;
  assign last = beat == len;
  assign mem_cyc = state == Read;
  assign mem_stb = mem_cyc;
  assign mem_we = 1'b0;
  assign mem_addr = base + ((burst == 2'b01) ? {22'b0,beat,2'b0} : 32'b0);
  assign mem_wdata = '0;
  assign mem_sel = 4'hf;
  always_ff @(posedge clk) begin
    if (reset) begin
      state <= Idle; base <= '0; len <= '0; beat <= '0;
      burst <= '0; r_data <= '0;
    end else case (state)
      Idle: if (ar_valid) begin
        base <= ar_addr; len <= ar_len; beat <= 0; burst <= ar_burst;
        state <= Read;
      end
      Read: if (mem_ack) begin r_data <= mem_rdata; state <= Respond; end
      Respond: if (r_ready) begin
        if (last) state <= Idle;
        else begin beat <= beat + 1'b1; state <= Read; end
      end
      default: state <= Idle;
    endcase
  end
endmodule

module magicore_data_memory (
  input logic clk, reset,
  input logic aw_valid, output logic aw_ready,
  input logic [31:0] aw_addr, input logic [7:0] aw_id,
  input logic w_valid, output logic w_ready,
  input logic [31:0] w_data, input logic [3:0] w_strb,
  output logic b_valid, input logic b_ready, output logic [7:0] b_id,
  input logic ar_valid, output logic ar_ready,
  input logic [31:0] ar_addr, input logic [7:0] ar_id,
  output logic r_valid, input logic r_ready,
  output logic [31:0] r_data, output logic [7:0] r_id,
  output logic mem_cyc, mem_stb, mem_we,
  output logic [31:0] mem_addr, mem_wdata,
  output logic [3:0] mem_sel,
  input logic [31:0] mem_rdata, input logic mem_ack
);
  typedef enum logic [2:0] {Idle, Read, ReadResp, WaitW, Write, WriteResp} state_t;
  state_t state;
  logic [31:0] addr, data;
  logic [3:0] strb;
  assign aw_ready = state == Idle;
  assign ar_ready = state == Idle && !aw_valid;
  assign w_ready = state == WaitW;
  assign b_valid = state == WriteResp;
  assign r_valid = state == ReadResp;
  assign mem_cyc = state == Read || state == Write;
  assign mem_stb = mem_cyc;
  assign mem_we = state == Write;
  assign mem_addr = addr;
  assign mem_wdata = data;
  assign mem_sel = strb;
  always_ff @(posedge clk) begin
    if (reset) begin
      state <= Idle; addr <= '0; data <= '0; strb <= '0;
      b_id <= '0; r_id <= '0; r_data <= '0;
    end else case (state)
      Idle: if (aw_valid) begin
        addr <= aw_addr; b_id <= aw_id; state <= WaitW;
      end else if (ar_valid) begin
        addr <= ar_addr; r_id <= ar_id; state <= Read;
      end
      Read: if (mem_ack) begin r_data <= mem_rdata; state <= ReadResp; end
      ReadResp: if (r_ready) state <= Idle;
      WaitW: if (w_valid) begin data <= w_data; strb <= w_strb; state <= Write; end
      Write: if (mem_ack) state <= WriteResp;
      WriteResp: if (b_ready) state <= Idle;
      default: state <= Idle;
    endcase
  end
endmodule
