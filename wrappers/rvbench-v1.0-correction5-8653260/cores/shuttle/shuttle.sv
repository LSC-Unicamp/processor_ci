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
// RocketTile's coherent TileLink port is 64 bits; the harness memory is 32 bits.
wire tl_a_valid, tl_a_ready, tl_c_valid, tl_c_ready, tl_d_valid, tl_d_ready;
wire [2:0] tl_a_opcode, tl_a_param, tl_c_opcode, tl_c_param, tl_d_opcode;
wire [3:0] tl_a_size, tl_c_size, tl_d_size;
wire [3:0] tl_a_source, tl_c_source, tl_d_source;
wire [1:0] tl_d_param;
wire [31:0] tl_a_addr, tl_c_addr;
wire [7:0] tl_a_mask;
wire [63:0] tl_a_data, tl_c_data, tl_d_data;
logic [31:0] request_addr, low_word;
logic [63:0] write_word, response_data;
logic [7:0] write_mask;
logic [3:0] request_size, beats, beat;
logic [3:0] request_source;
logic [2:0] response_opcode;
logic [1:0] response_param;
logic is_release;
typedef enum logic [3:0] {
  Idle, ReadLow, ReadHigh, SendData, WriteLow, WriteHigh,
  AcceptA, AcceptC, SendAck
} state_t;
state_t state;
assign tl_a_ready = state == Idle && !tl_c_valid || state == AcceptA;
assign tl_c_ready = state == Idle || state == AcceptC;
assign tl_d_valid = state == SendData || state == SendAck;
assign tl_d_opcode = response_opcode;
assign tl_d_param = response_param;
assign tl_d_size = request_size;
assign tl_d_source = request_source;
assign tl_d_data = response_data;
wire read_cycle = state == ReadLow || state == ReadHigh;
wire write_cycle = state == WriteLow || state == WriteHigh;
wire [31:0] physical_addr = request_addr + {25'b0, beat, 3'b0} +
                           ((state == ReadHigh || state == WriteHigh) ? 32'd4 : 32'd0);
assign core_cyc = read_cycle || write_cycle;
assign core_stb = core_cyc;
assign core_we = write_cycle;
assign core_addr = physical_addr >= 32'h8000_0000 ? physical_addr - 32'h8000_0000 :
                   physical_addr >= 32'h10040 ? physical_addr - 32'h10040 :
                   physical_addr;
assign core_data_out = state == WriteHigh ? write_word[63:32] : write_word[31:0];
assign core_sel = state == WriteHigh ? write_mask[7:4] : write_mask[3:0];
always_ff @(posedge clk_core) begin
  if (rst_core) begin
    state <= Idle;
    request_addr <= '0;
    request_size <= '0;
    request_source <= '0;
    beats <= '0;
    beat <= '0;
    low_word <= '0;
    write_word <= '0;
    write_mask <= '0;
    response_data <= '0;
    response_opcode <= 3'd1;
    response_param <= '0;
    is_release <= 1'b0;
  end else case (state)
    Idle: if (tl_c_valid) begin
      request_addr <= tl_c_addr;
      request_size <= tl_c_size;
      request_source <= tl_c_source;
      beats <= tl_c_size > 4'd3 ? 4'(1 << (tl_c_size - 4'd3)) : 4'd1;
      beat <= '0;
      response_opcode <= 3'd6; // ReleaseAck
      response_param <= '0;
      is_release <= 1'b1;
      if (tl_c_opcode == 3'd7) begin
        write_word <= tl_c_data;
        write_mask <= 8'hff;
        state <= WriteLow;
      end else state <= SendAck;
    end else if (tl_a_valid) begin
      request_addr <= tl_a_addr;
      request_size <= tl_a_size;
      request_source <= tl_a_source;
      beats <= tl_a_size > 4'd3 ? 4'(1 << (tl_a_size - 4'd3)) : 4'd1;
      beat <= '0;
      is_release <= 1'b0;
      if (tl_a_opcode == 3'd0 || tl_a_opcode == 3'd1) begin
        write_word <= tl_a_data;
        write_mask <= tl_a_mask;
        response_opcode <= 3'd0; // AccessAck
        response_param <= '0;
        state <= WriteLow;
      end else begin
        response_opcode <= tl_a_opcode == 3'd6 ? 3'd5 : 3'd1; // GrantData / AccessAckData
        response_param <= tl_a_opcode == 3'd6 ? 2'd2 : 2'd0; // toT ownership
        state <= ReadLow;
      end
    end
    ReadLow: if (_core_ack) begin
      low_word <= _core_data_in;
      state <= ReadHigh;
    end
    ReadHigh: if (_core_ack) begin
      response_data <= {_core_data_in, low_word};
      state <= SendData;
    end
    SendData: if (tl_d_ready) begin
      if (beat + 1'b1 < beats) begin
        beat <= beat + 1'b1;
        state <= ReadLow;
      end else state <= Idle;
    end
    WriteLow: if (_core_ack) state <= WriteHigh;
    WriteHigh: if (_core_ack) begin
      if (beat + 1'b1 < beats) begin
        beat <= beat + 1'b1;
        state <= is_release ? AcceptC : AcceptA;
      end else state <= SendAck;
    end
    AcceptA: if (tl_a_valid) begin
      write_word <= tl_a_data;
      write_mask <= tl_a_mask;
      state <= WriteLow;
    end
    AcceptC: if (tl_c_valid) begin
      write_word <= tl_c_data;
      write_mask <= 8'hff;
      state <= WriteLow;
    end
    SendAck: if (tl_d_ready) state <= Idle;
    default: state <= Idle;
  endcase
end

ShuttleTile Processor (
    .clock                                   (clk_core),
    .reset                                   (rst_core),
    .auto_buffer_out_a_ready                 (tl_a_ready),
    .auto_buffer_out_a_valid                 (tl_a_valid),
    .auto_buffer_out_a_bits_opcode           (tl_a_opcode),
    .auto_buffer_out_a_bits_param            (tl_a_param),
    .auto_buffer_out_a_bits_size             (tl_a_size),
    .auto_buffer_out_a_bits_source           (tl_a_source),
    .auto_buffer_out_a_bits_address          (tl_a_addr),
    .auto_buffer_out_a_bits_mask             (tl_a_mask),
    .auto_buffer_out_a_bits_data             (tl_a_data),
    .auto_buffer_out_a_bits_corrupt          (),
    .auto_buffer_out_b_ready                 (),
    .auto_buffer_out_b_valid                 (1'b0),
    .auto_buffer_out_b_bits_opcode           (0),
    .auto_buffer_out_b_bits_param            (0),
    .auto_buffer_out_b_bits_size             (0),
    .auto_buffer_out_b_bits_source           (0),
    .auto_buffer_out_b_bits_address          (0),
    .auto_buffer_out_b_bits_mask             (0),
    .auto_buffer_out_b_bits_data             (0),
    .auto_buffer_out_b_bits_corrupt          (0),
    .auto_buffer_out_c_ready                 (tl_c_ready),
    .auto_buffer_out_c_valid                 (tl_c_valid),
    .auto_buffer_out_c_bits_opcode           (tl_c_opcode),
    .auto_buffer_out_c_bits_param            (tl_c_param),
    .auto_buffer_out_c_bits_size             (tl_c_size),
    .auto_buffer_out_c_bits_source           (tl_c_source),
    .auto_buffer_out_c_bits_address          (tl_c_addr),
    .auto_buffer_out_c_bits_data             (tl_c_data),
    .auto_buffer_out_c_bits_corrupt          (),
    .auto_buffer_out_d_ready                 (tl_d_ready),
    .auto_buffer_out_d_valid                 (tl_d_valid),
    .auto_buffer_out_d_bits_opcode           (tl_d_opcode),
    .auto_buffer_out_d_bits_param            (tl_d_param),
    .auto_buffer_out_d_bits_size             (tl_d_size),
    .auto_buffer_out_d_bits_source           (tl_d_source),
    .auto_buffer_out_d_bits_sink             (0),
    .auto_buffer_out_d_bits_denied           (0),
    .auto_buffer_out_d_bits_data             (tl_d_data),
    .auto_buffer_out_d_bits_corrupt          (0),
    .auto_buffer_out_e_ready                 (1'b1),
    .auto_buffer_out_e_valid                 (),
    .auto_buffer_out_e_bits_sink             (),
    .auto_int_local_in_3_0                   (0),
    .auto_int_local_in_2_0                   (0),
    .auto_int_local_in_1_0                   (0),
    .auto_int_local_in_1_1                   (0),
    .auto_int_local_in_0_0                   (0),
    .auto_trace_source_out_insns_0_valid     (),
    .auto_trace_source_out_insns_0_iaddr     (),
    .auto_trace_source_out_insns_0_insn      (),
    .auto_trace_source_out_insns_0_priv      (),
    .auto_trace_source_out_insns_0_exception (),
    .auto_trace_source_out_insns_0_interrupt (),
    .auto_trace_source_out_insns_0_cause     (),
    .auto_trace_source_out_insns_0_tval      (),
    .auto_trace_source_out_insns_1_valid     (),
    .auto_trace_source_out_insns_1_iaddr     (),
    .auto_trace_source_out_insns_1_insn      (),
    .auto_trace_source_out_insns_1_priv      (),
    .auto_trace_source_out_insns_1_exception (),
    .auto_trace_source_out_insns_1_interrupt (),
    .auto_trace_source_out_insns_1_cause     (),
    .auto_trace_source_out_insns_1_tval      (),
    .auto_trace_source_out_time              (),
    .auto_hartid_in                          (0)
);

endmodule
