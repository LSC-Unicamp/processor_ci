`timescale 1ns / 1ps

`ifndef SIMULATION
`include "processor_ci_defines.vh"
`endif

// Bus type: TileLink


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





logic tl_a_valid, tl_a_ready, tl_d_valid, tl_d_ready;
logic [2:0] tl_a_bits_opcode, tl_a_bits_param;
logic [3:0] tl_a_bits_size, tl_a_bits_mask;
logic tl_a_bits_source, tl_a_bits_corrupt;
logic [31:0] tl_a_bits_address, tl_a_bits_data;
logic [2:0] tl_d_opcode;
logic [3:0] tl_d_size;
logic tl_d_source;
logic [31:0] tl_d_data;
RocketTile Processor (
    .clock(clk_core),
    .reset(rst_core),
    .auto_intsink_in_sync_0('0),
    .auto_int_in_xing_in_1_sync_0('0),
    .auto_int_in_xing_in_0_sync_0('0),
    .auto_int_in_xing_in_0_sync_1('0),
    .auto_tl_slave_xing_in_a_ready(),
    .auto_tl_slave_xing_in_a_valid('0),
    .auto_tl_slave_xing_in_a_bits_opcode('0),
    .auto_tl_slave_xing_in_a_bits_param('0),
    .auto_tl_slave_xing_in_a_bits_size('0),
    .auto_tl_slave_xing_in_a_bits_source('0),
    .auto_tl_slave_xing_in_a_bits_address('0),
    .auto_tl_slave_xing_in_a_bits_mask('0),
    .auto_tl_slave_xing_in_a_bits_data('0),
    .auto_tl_slave_xing_in_a_bits_corrupt('0),
    .auto_tl_slave_xing_in_d_ready('0),
    .auto_tl_slave_xing_in_d_valid(),
    .auto_tl_slave_xing_in_d_bits_opcode(),
    .auto_tl_slave_xing_in_d_bits_param(),
    .auto_tl_slave_xing_in_d_bits_size(),
    .auto_tl_slave_xing_in_d_bits_source(),
    .auto_tl_slave_xing_in_d_bits_sink(),
    .auto_tl_slave_xing_in_d_bits_denied(),
    .auto_tl_slave_xing_in_d_bits_data(),
    .auto_tl_slave_xing_in_d_bits_corrupt(),
    .auto_tl_master_xing_out_a_ready(tl_a_ready),
    .auto_tl_master_xing_out_a_valid(tl_a_valid),
    .auto_tl_master_xing_out_a_bits_opcode(tl_a_bits_opcode),
    .auto_tl_master_xing_out_a_bits_param(tl_a_bits_param),
    .auto_tl_master_xing_out_a_bits_size(tl_a_bits_size),
    .auto_tl_master_xing_out_a_bits_source(tl_a_bits_source),
    .auto_tl_master_xing_out_a_bits_address(tl_a_bits_address),
    .auto_tl_master_xing_out_a_bits_mask(tl_a_bits_mask),
    .auto_tl_master_xing_out_a_bits_data(tl_a_bits_data),
    .auto_tl_master_xing_out_a_bits_corrupt(tl_a_bits_corrupt),
    .auto_tl_master_xing_out_d_ready(tl_d_ready),
    .auto_tl_master_xing_out_d_valid(tl_d_valid),
    .auto_tl_master_xing_out_d_bits_opcode(tl_d_opcode),
    .auto_tl_master_xing_out_d_bits_param(2'b0),
    .auto_tl_master_xing_out_d_bits_size(tl_d_size),
    .auto_tl_master_xing_out_d_bits_source(tl_d_source),
    .auto_tl_master_xing_out_d_bits_sink(1'b0),
    .auto_tl_master_xing_out_d_bits_denied(1'b0),
    .auto_tl_master_xing_out_d_bits_data(tl_d_data),
    .auto_tl_master_xing_out_d_bits_corrupt(1'b0)
);

typedef enum logic [2:0] {Idle, ReadMem, SendData, WriteMem, WaitWrite, SendAck} state_t;
state_t state;
logic [31:0] request_addr, request_data, response_data;
logic [3:0] request_mask, request_size;
logic [5:0] beats, beat;
logic request_source;
logic [2:0] response_opcode;
assign tl_a_ready = state == Idle || state == WaitWrite;
assign tl_d_valid = state == SendData || state == SendAck;
assign tl_d_opcode = response_opcode;
assign tl_d_size = request_size;
assign tl_d_source = request_source;
assign tl_d_data = response_data;
wire [31:0] physical_addr = request_addr + {24'b0, beat, 2'b0};
assign core_cyc = state == ReadMem || state == WriteMem;
assign core_stb = core_cyc;
assign core_we = state == WriteMem;
assign core_addr = physical_addr >= 32'h8000_0000 ? physical_addr - 32'h8000_0000 :
                   physical_addr >= 32'h10000 ? physical_addr - 32'h10000 : physical_addr;
assign core_data_out = request_data;
assign core_sel = state == WriteMem ? request_mask : 4'hf;
always_ff @(posedge clk_core) begin
  if (rst_core) begin
    state <= Idle;
    request_addr <= '0;
    request_data <= '0;
    response_data <= '0;
    request_mask <= '0;
    request_size <= '0;
    request_source <= '0;
    beats <= '0;
    beat <= '0;
    response_opcode <= '0;
  end else case (state)
    Idle: if (tl_a_valid) begin
      request_addr <= tl_a_bits_address;
      request_data <= tl_a_bits_data;
      request_mask <= tl_a_bits_mask;
      request_size <= tl_a_bits_size;
      request_source <= tl_a_bits_source;
      beats <= tl_a_bits_size > 4'd2 ? 6'(1 << (tl_a_bits_size - 4'd2)) : 6'd1;
      beat <= '0;
      if (tl_a_bits_opcode == 3'd0 || tl_a_bits_opcode == 3'd1) begin
        response_opcode <= 3'd0;
        state <= WriteMem;
      end else begin
        response_opcode <= 3'd1;
        state <= ReadMem;
      end
    end
    ReadMem: if (_core_ack) begin
      response_data <= _core_data_in;
      state <= SendData;
    end
    SendData: if (tl_d_ready) begin
      if (beat + 1'b1 < beats) begin beat <= beat + 1'b1; state <= ReadMem; end
      else state <= Idle;
    end
    WriteMem: if (_core_ack) begin
      if (beat + 1'b1 < beats) begin beat <= beat + 1'b1; state <= WaitWrite; end
      else state <= SendAck;
    end
    WaitWrite: if (tl_a_valid) begin
      request_data <= tl_a_bits_data;
      request_mask <= tl_a_bits_mask;
      state <= WriteMem;
    end
    SendAck: if (tl_d_ready) state <= Idle;
    default: state <= Idle;
  endcase
end


// assign mappings



endmodule
