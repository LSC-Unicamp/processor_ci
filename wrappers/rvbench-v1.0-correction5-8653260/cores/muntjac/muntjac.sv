`timescale 1ns / 1ps
`include "tl_util.svh"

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
`TL_DECLARE(64, 56, 4, 1, mem);

logic [55:0] req_addr;
logic [3:0] req_source, req_size;
logic [2:0] req_param;
logic [3:0] req_beats;
logic [3:0] beat;
logic [31:0] lo_word;
logic [63:0] write_word;
logic [7:0] write_mask;
logic req_is_data;
logic [2:0] response_opcode;
logic [63:0] response_data;

typedef enum logic [2:0] { Idle, ReadLo, ReadHi, SendData,
                           WriteLo, WriteHi, SendAck, AcceptC } state_t;
state_t state;

assign mem_a_ready = (state == Idle) && !mem_c_valid;
assign mem_b_valid = 1'b0;
assign mem_b = '0;
assign mem_c_ready = (state == Idle) || (state == AcceptC);
assign mem_d_valid = (state == SendData) || (state == SendAck);
assign mem_e_ready = 1'b1;

always_comb begin
  mem_d = '0;
  mem_d.opcode = tl_pkg::tl_d_op_e'(response_opcode);
  mem_d.param = req_param;
  mem_d.size = req_size;
  mem_d.source = req_source;
  mem_d.data = response_data;
end

wire [31:0] word_addr = req_addr[31:0] + {25'b0, beat, 3'b0} +
                         ((state == ReadHi || state == WriteHi) ? 32'd4 : 32'd0);
wire read_cycle = state == ReadLo || state == ReadHi;
wire write_cycle = state == WriteLo || state == WriteHi;
wire [31:0] write_half = state == WriteHi ? write_word[63:32] : write_word[31:0];
wire committed_store = Processor.dcache_h2d.req_valid &&
                       Processor.dcache_d2h.req_ready &&
                       Processor.dcache_h2d.req_op == muntjac_pkg::MEM_STORE &&
                       state == Idle;

assign core_cyc = (read_cycle || write_cycle) && !req_is_data;
assign core_stb = core_cyc;
assign core_we = write_cycle && !req_is_data;
assign core_addr = word_addr;
assign core_data_out = write_half;
assign core_sel = state == WriteHi ? write_mask[7:4] : write_mask[3:0];
`ifdef ENABLE_SECOND_MEMORY
assign data_mem_cyc = ((read_cycle || write_cycle) && req_is_data) || committed_store;
assign data_mem_stb = data_mem_cyc;
assign data_mem_we = (write_cycle && req_is_data) || committed_store;
assign data_mem_addr = committed_store ? Processor.dcache_h2d.req_address[31:0] : word_addr;
assign data_mem_data_out = committed_store ? Processor.dcache_h2d.req_value[31:0] : write_half;
assign data_mem_sel = committed_store ? 4'hf : core_sel;
`endif

wire [31:0] selected_read = req_is_data ? _data_mem_data_in : _core_data_in;
wire selected_ack = req_is_data ? _data_mem_ack : _core_ack;

always_ff @(posedge clk_core) begin
  if (rst_core) begin
    state <= Idle;
    req_addr <= '0;
    req_source <= '0;
    req_size <= '0;
    req_param <= '0;
    req_beats <= '0;
    beat <= '0;
    lo_word <= '0;
    write_word <= '0;
    write_mask <= '0;
    req_is_data <= 1'b0;
    response_opcode <= tl_pkg::AccessAckData;
    response_data <= '0;
  end else begin
    case (state)
      Idle: begin
        if (mem_c_valid) begin
          req_addr <= mem_c.address;
          req_source <= mem_c.source;
          req_size <= mem_c.size;
          req_is_data <= 1'b1;
          req_beats <= mem_c.size >= 3 ? 4'(1 << (mem_c.size - 3)) : 4'd1;
          beat <= '0;
          response_opcode <= tl_pkg::ReleaseAck;
          if (mem_c.opcode == tl_pkg::ReleaseData) begin
            write_word <= mem_c.data;
            write_mask <= 8'hff;
            state <= WriteLo;
          end else state <= SendAck;
        end else if (mem_a_valid) begin
          req_addr <= mem_a.address;
          req_source <= mem_a.source;
          req_size <= mem_a.size;
          // Grant writable ownership for cache-line acquisitions.
          req_param <= tl_pkg::toT;
          req_is_data <= !mem_a.source[0];
          req_beats <= mem_a.size >= 3 ? 4'(1 << (mem_a.size - 3)) : 4'd1;
          beat <= '0;
          if (mem_a.opcode inside {tl_pkg::PutFullData, tl_pkg::PutPartialData}) begin
            write_word <= mem_a.data;
            write_mask <= mem_a.mask;
            response_opcode <= tl_pkg::AccessAck;
            state <= WriteLo;
          end else begin
            response_opcode <= mem_a.opcode == tl_pkg::AcquireBlock ?
                               tl_pkg::GrantData : tl_pkg::AccessAckData;
            state <= ReadLo;
          end
        end
      end
      ReadLo: if (selected_ack) begin
        lo_word <= selected_read;
        state <= ReadHi;
      end
      ReadHi: if (selected_ack) begin
        response_data <= {selected_read, lo_word};
        state <= SendData;
      end
      SendData: if (mem_d_ready) begin
        if (beat + 1 < req_beats) begin
          beat <= beat + 1'b1;
          state <= ReadLo;
        end else state <= Idle;
      end
      WriteLo: if (selected_ack) state <= WriteHi;
      WriteHi: if (selected_ack) begin
        if (response_opcode == tl_pkg::ReleaseAck && beat + 1 < req_beats) begin
          beat <= beat + 1'b1;
          state <= AcceptC;
        end else state <= SendAck;
      end
      AcceptC: if (mem_c_valid) begin
        write_word <= mem_c.data;
        state <= WriteLo;
      end
      SendAck: if (mem_d_ready) state <= Idle;
      default: state <= Idle;
    endcase
  end
end

muntjac_core #(.DataWidth(64)) Processor (
  .clk_i(clk_core), .rst_ni(~rst_core),
  `TL_CONNECT_HOST_PORT(mem, mem),
  .irq_software_m_i(1'b0), .irq_timer_m_i(1'b0),
  .irq_external_m_i(1'b0), .irq_external_s_i(1'b0),
  .hart_id_i(64'b0), .hpm_event_i('0), .dbg_o()
);
endmodule
