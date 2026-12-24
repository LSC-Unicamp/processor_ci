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
wire imem_req_valid, imem_req_ready, imem_resp_valid;
wire [31:0] imem_req_addr;
wire [3:0] imem_req_cmd, imem_resp_cmd;
wire [63:0] imem_req_wdata, imem_resp_rdata;
wire dmem_req_valid, dmem_req_ready, dmem_resp_valid;
wire [31:0] dmem_req_addr;
wire [3:0] dmem_req_cmd, dmem_resp_cmd;
wire [63:0] dmem_req_wdata, dmem_resp_rdata;
wire mmio_req_valid, mmio_req_ready, mmio_resp_valid;
wire [31:0] mmio_req_addr;
wire [3:0] mmio_req_cmd, mmio_resp_cmd;
wire [63:0] mmio_req_wdata, mmio_resp_rdata;
wire [7:0] mmio_req_wmask;
wire [2:0] mmio_req_size;
wire data_bridge_req_valid = mmio_req_valid || dmem_req_valid;
wire data_bridge_req_ready, data_bridge_resp_valid;
wire [3:0] data_bridge_resp_cmd;
wire [63:0] data_bridge_resp_rdata;
logic data_bridge_mmio;
wire data_bus_cyc, data_bus_stb, data_bus_we;
wire [31:0] data_bus_addr, data_bus_data_out;
wire [3:0] data_bus_sel;
wire accepted_cache_store = Processor._dmemXbar_io_out_req_valid &&
                            Processor._io_dmem_cache_io_in_req_ready &&
                            Processor._dmemXbar_io_out_req_bits_cmd == 4'h1 &&
                            !data_bus_cyc;
wire [31:0] store_addr = Processor._dmemXbar_io_out_req_bits_addr;
wire [63:0] store_data = Processor._dmemXbar_io_out_req_bits_wdata;
wire [7:0] store_mask = Processor._dmemXbar_io_out_req_bits_wmask;
assign data_mem_cyc = data_bus_cyc || accepted_cache_store;
assign data_mem_stb = data_bus_stb || accepted_cache_store;
assign data_mem_we = data_bus_we || accepted_cache_store;
assign data_mem_addr = accepted_cache_store ? store_addr : data_bus_addr;
assign data_mem_data_out = accepted_cache_store ?
                           (store_addr[2] ? store_data[63:32] : store_data[31:0]) :
                           data_bus_data_out;
assign data_mem_sel = accepted_cache_store ?
                      (store_addr[2] ? store_mask[7:4] : store_mask[3:0]) :
                      data_bus_sel;

assign mmio_req_ready = data_bridge_req_ready;
assign dmem_req_ready = data_bridge_req_ready && !mmio_req_valid;
assign mmio_resp_valid = data_bridge_resp_valid && data_bridge_mmio;
assign dmem_resp_valid = data_bridge_resp_valid && !data_bridge_mmio;
assign mmio_resp_cmd = data_bridge_resp_cmd;
assign dmem_resp_cmd = data_bridge_resp_cmd;
assign mmio_resp_rdata = data_bridge_resp_rdata;
assign dmem_resp_rdata = data_bridge_resp_rdata;
always_ff @(posedge clk_core) begin
  if (rst_core) data_bridge_mmio <= 1'b0;
  else if (data_bridge_req_valid && data_bridge_req_ready)
    data_bridge_mmio <= mmio_req_valid;
end

nut_simplebus_bridge #(.RESET_BASE(32'h60000000)) instruction_bridge (
  .clk(clk_core), .reset(rst_core),
  .req_valid(imem_req_valid), .req_ready(imem_req_ready),
  .req_addr(imem_req_addr), .req_cmd(imem_req_cmd), .req_wdata(imem_req_wdata),
  .resp_valid(imem_resp_valid), .resp_cmd(imem_resp_cmd), .resp_rdata(imem_resp_rdata),
  .bus_cyc(core_cyc), .bus_stb(core_stb), .bus_we(core_we),
  .bus_addr(core_addr), .bus_data_out(core_data_out), .bus_sel(core_sel),
  .bus_data_in(_core_data_in), .bus_ack(_core_ack)
);
`ifdef ENABLE_SECOND_MEMORY
nut_simplebus_bridge data_bridge (
  .clk(clk_core), .reset(rst_core),
  .req_valid(data_bridge_req_valid), .req_ready(data_bridge_req_ready),
  .req_addr(mmio_req_valid ? mmio_req_addr : dmem_req_addr),
  .req_cmd(mmio_req_valid ? mmio_req_cmd : dmem_req_cmd),
  .req_wdata(mmio_req_valid ? mmio_req_wdata : dmem_req_wdata),
  .resp_valid(data_bridge_resp_valid), .resp_cmd(data_bridge_resp_cmd),
  .resp_rdata(data_bridge_resp_rdata),
  .bus_cyc(data_bus_cyc), .bus_stb(data_bus_stb), .bus_we(data_bus_we),
  .bus_addr(data_bus_addr), .bus_data_out(data_bus_data_out), .bus_sel(data_bus_sel),
  .bus_data_in(_data_mem_data_in), .bus_ack(_data_mem_ack)
);
`endif

NutCore Processor (
  .clock(clk_core), .reset(rst_core),
  .io_imem_mem_req_ready(imem_req_ready),
  .io_imem_mem_req_valid(imem_req_valid),
  .io_imem_mem_req_bits_addr(imem_req_addr),
  .io_imem_mem_req_bits_cmd(imem_req_cmd),
  .io_imem_mem_req_bits_wdata(imem_req_wdata),
  .io_imem_mem_resp_valid(imem_resp_valid),
  .io_imem_mem_resp_bits_cmd(imem_resp_cmd),
  .io_imem_mem_resp_bits_rdata(imem_resp_rdata),
  .io_dmem_mem_req_ready(dmem_req_ready),
  .io_dmem_mem_req_valid(dmem_req_valid),
  .io_dmem_mem_req_bits_addr(dmem_req_addr),
  .io_dmem_mem_req_bits_cmd(dmem_req_cmd),
  .io_dmem_mem_req_bits_wdata(dmem_req_wdata),
  .io_dmem_mem_resp_valid(dmem_resp_valid),
  .io_dmem_mem_resp_bits_cmd(dmem_resp_cmd),
  .io_dmem_mem_resp_bits_rdata(dmem_resp_rdata),
  .io_dmem_coh_req_ready(), .io_dmem_coh_req_valid(1'b0),
  .io_dmem_coh_req_bits_addr('0), .io_dmem_coh_req_bits_wdata('0),
  .io_dmem_coh_resp_valid(), .io_dmem_coh_resp_bits_cmd(),
  .io_dmem_coh_resp_bits_rdata(),
  .io_mmio_req_ready(mmio_req_ready), .io_mmio_req_valid(mmio_req_valid),
  .io_mmio_req_bits_addr(mmio_req_addr),
  .io_mmio_req_bits_size(mmio_req_size),
  .io_mmio_req_bits_cmd(mmio_req_cmd),
  .io_mmio_req_bits_wmask(mmio_req_wmask),
  .io_mmio_req_bits_wdata(mmio_req_wdata),
  .io_mmio_resp_valid(mmio_resp_valid),
  .io_mmio_resp_bits_cmd(mmio_resp_cmd),
  .io_mmio_resp_bits_rdata(mmio_resp_rdata),
  .io_frontend_req_ready(), .io_frontend_req_valid(1'b0),
  .io_frontend_req_bits_addr('0), .io_frontend_req_bits_size('0),
  .io_frontend_req_bits_cmd('0), .io_frontend_req_bits_wmask('0),
  .io_frontend_req_bits_wdata('0), .io_frontend_resp_ready(1'b1),
  .io_frontend_resp_valid(), .io_frontend_resp_bits_cmd(),
  .io_frontend_resp_bits_rdata(),
  .backend_wbu_io_in_bits_decode_cf_pc__bore(),
  .backend_exu_csr_minstret__bore(),
  .backend_wbu_io_in_valid__bore(),
  .backend_exu_csr_meip__bore(1'b0),
  .backend_exu_csr_mtip__bore(1'b0),
  .backend_wbu_io_wb_rfDest__bore(),
  .backend_wbu_io_wb_rfWen__bore(),
  .backend_exu_csr_msip__bore(1'b0),
  .backend_wbu_io_wb_rfData__bore()
);
endmodule

module nut_simplebus_bridge #(
  parameter logic [31:0] RESET_BASE = 32'b0
) (
  input logic clk, reset,
  input logic req_valid,
  output logic req_ready,
  input logic [31:0] req_addr,
  input logic [3:0] req_cmd,
  input logic [63:0] req_wdata,
  output logic resp_valid,
  output logic [3:0] resp_cmd,
  output logic [63:0] resp_rdata,
  output logic bus_cyc, bus_stb, bus_we,
  output logic [31:0] bus_addr, bus_data_out,
  output logic [3:0] bus_sel,
  input logic [31:0] bus_data_in,
  input logic bus_ack
);
  typedef enum logic [2:0] {Idle, ReadLo, ReadHi, ReplyRead,
                            WriteLo, WriteHi, ReplyWrite} state_t;
  state_t state;
  logic [31:0] start_addr;
  logic [63:0] write_data;
  logic [31:0] read_lo;
  logic [2:0] beat, write_beat;
  logic burst, last_write;
  wire [31:0] burst_addr = burst ?
    ((start_addr & 32'hffffffc0) | ((start_addr + {26'b0, beat, 3'b0}) & 32'h3f)) :
    start_addr;
  assign req_ready = state == Idle;
  assign bus_cyc = state == ReadLo || state == ReadHi || state == WriteLo || state == WriteHi;
  assign bus_stb = bus_cyc;
  assign bus_we = state == WriteLo || state == WriteHi;
  assign bus_addr = burst_addr - RESET_BASE + ((state == ReadHi || state == WriteHi) ? 32'd4 : 0);
  assign bus_data_out = state == WriteHi ? write_data[63:32] : write_data[31:0];
  assign bus_sel = 4'hf;
  assign resp_valid = state == ReplyRead || state == ReplyWrite;
  assign resp_cmd = state == ReplyWrite ? 4'h5 :
                    ((burst && beat != 3'd7) ? 4'h2 : 4'h6);
  always_ff @(posedge clk) begin
    if (reset) begin
      state <= Idle;
      start_addr <= '0;
      write_data <= '0;
      read_lo <= '0;
      resp_rdata <= '0;
      beat <= '0;
      write_beat <= '0;
      burst <= 1'b0;
      last_write <= 1'b0;
    end else begin
      case (state)
        Idle: if (req_valid) begin
          start_addr <= req_addr;
          write_data <= req_wdata;
          burst <= req_cmd == 4'h2 || req_cmd == 4'h3 || req_cmd == 4'h7;
          last_write <= req_cmd == 4'h1 || req_cmd == 4'h7;
          if (req_cmd == 4'h3 || req_cmd == 4'h7) beat <= write_beat;
          else beat <= 0;
          if (req_cmd == 4'h1 || req_cmd == 4'h3 || req_cmd == 4'h7)
            state <= WriteLo;
          else state <= ReadLo;
        end
        ReadLo: if (bus_ack) begin
          read_lo <= bus_data_in;
          state <= ReadHi;
        end
        ReadHi: if (bus_ack) begin
          resp_rdata <= {bus_data_in, read_lo};
          state <= ReplyRead;
        end
        ReplyRead: if (burst && beat != 3'd7) begin
          beat <= beat + 1'b1;
          state <= ReadLo;
        end else state <= Idle;
        WriteLo: if (bus_ack) state <= WriteHi;
        WriteHi: if (bus_ack) begin
          if (last_write) begin
            write_beat <= 0;
            state <= ReplyWrite;
          end else begin
            write_beat <= write_beat + 1'b1;
            state <= Idle;
          end
        end
        ReplyWrite: state <= Idle;
        default: state <= Idle;
      endcase
    end
  end
endmodule
