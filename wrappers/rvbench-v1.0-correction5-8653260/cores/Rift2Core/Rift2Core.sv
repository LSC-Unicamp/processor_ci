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
wire periph_a_valid;
wire periph_a_ready;
wire [2:0] periph_a_opcode;
wire [31:0] periph_a_addr;
wire [7:0] periph_a_mask;
wire [63:0] periph_a_data;
wire periph_d_valid;
wire periph_d_ready;
wire [2:0] periph_d_opcode;
logic [31:0] periph_addr;
logic [7:0] periph_mask;
logic [63:0] periph_data;
logic periph_write;
typedef enum logic [2:0] {PIdle, PReadLow, PReadHigh,
                          PWriteLow, PWriteHigh, PRespond} periph_state_t;
periph_state_t periph_state;
logic [31:0] periph_low;
logic [63:0] periph_read_data;
assign periph_a_ready = periph_state == PIdle;
assign periph_d_valid = periph_state == PRespond;
assign periph_d_opcode = periph_write ? 3'd0 : 3'd1;
assign data_mem_cyc = periph_state inside {PReadLow, PReadHigh,
                                           PWriteLow, PWriteHigh};
assign data_mem_stb = data_mem_cyc;
assign data_mem_we = periph_state == PWriteLow || periph_state == PWriteHigh;
assign data_mem_addr = periph_addr +
                       ((periph_state == PReadHigh ||
                         periph_state == PWriteHigh) ? 32'd4 : 32'd0);
assign data_mem_data_out = periph_state == PWriteHigh ?
                           periph_data[63:32] : periph_data[31:0];
assign data_mem_sel = periph_state == PWriteHigh ?
                      periph_mask[7:4] : periph_mask[3:0];
always_ff @(posedge clk_core) begin
  if (rst_core) begin
    periph_state <= PIdle;
    periph_addr <= '0;
    periph_mask <= '0;
    periph_data <= '0;
    periph_low <= '0;
    periph_read_data <= '0;
    periph_write <= 1'b0;
  end else case (periph_state)
    PIdle: if (periph_a_valid) begin
      periph_addr <= periph_a_addr;
      periph_mask <= periph_a_mask;
      periph_data <= periph_a_data;
      periph_write <= periph_a_opcode != 3'd4;
      if (periph_a_opcode == 3'd4) periph_state <= PReadLow;
      else periph_state <= |periph_a_mask[3:0] ? PWriteLow : PWriteHigh;
    end
    PReadLow: if (_data_mem_ack) begin
      periph_low <= _data_mem_data_in;
      periph_state <= PReadHigh;
    end
    PReadHigh: if (_data_mem_ack) begin
      periph_read_data <= {_data_mem_data_in, periph_low};
      periph_state <= PRespond;
    end
    PWriteLow: if (_data_mem_ack)
      periph_state <= |periph_mask[7:4] ? PWriteHigh : PRespond;
    PWriteHigh: if (_data_mem_ack) periph_state <= PRespond;
    PRespond: if (periph_d_ready) periph_state <= PIdle;
  endcase
end

wire icache_a_valid;
wire [31:0] icache_a_addr;
wire icache_a_ready;
wire icache_d_valid;
wire [63:0] icache_d_data;
wire [2:0] icache_d_size;
logic [31:0] icache_addr;
logic [31:0] icache_low;
logic [63:0] icache_word;
logic icache_beat;
typedef enum logic [1:0] {IFIdle, IFReadLow, IFReadHigh, IFRespond} if_state_t;
if_state_t if_state;
assign icache_a_ready = if_state == IFIdle;
assign icache_d_valid = if_state == IFRespond;
assign icache_d_data = icache_word;
assign icache_d_size = 3'd4; // 16-byte instruction line, two 64-bit beats
assign core_cyc = if_state == IFReadLow || if_state == IFReadHigh;
assign core_stb = core_cyc;
assign core_we = 1'b0;
assign core_sel = 4'hf;
assign core_addr = icache_addr - 32'h80000000 +
                   {28'b0, icache_beat, 3'b0} +
                   (if_state == IFReadHigh ? 32'd4 : 32'd0);
assign core_data_out = 32'b0;
always_ff @(posedge clk_core) begin
  if (rst_core) begin
    if_state <= IFIdle;
    icache_addr <= '0;
    icache_low <= '0;
    icache_word <= '0;
    icache_beat <= 1'b0;
  end else case (if_state)
    IFIdle: if (icache_a_valid) begin
      icache_addr <= icache_a_addr;
      icache_beat <= 1'b0;
      if_state <= IFReadLow;
    end
    IFReadLow: if (_core_ack) begin
      icache_low <= _core_data_in;
      if_state <= IFReadHigh;
    end
    IFReadHigh: if (_core_ack) begin
      icache_word <= {_core_data_in, icache_low};
      if_state <= IFRespond;
    end
    IFRespond: if (icache_beat) if_state <= IFIdle;
               else begin
                 icache_beat <= 1'b1;
                 if_state <= IFReadLow;
               end
  endcase
end
Rift2Core Processor (
    .clock                                 (clk_core),
    .reset                                 (rst_core),
    .auto_mmu_client_out_a_ready           (0),
    .auto_mmu_client_out_a_valid           (),
    .auto_mmu_client_out_a_bits_source     (),
    .auto_mmu_client_out_a_bits_address    (),
    .auto_mmu_client_out_d_ready           (),
    .auto_mmu_client_out_d_valid           (1'b0),
    .auto_mmu_client_out_d_bits_opcode     (0),
    .auto_mmu_client_out_d_bits_size       (0),
    .auto_mmu_client_out_d_bits_source     (0),
    .auto_mmu_client_out_d_bits_data       (0),
    .auto_periph_client_out_a_ready        (periph_a_ready),
    .auto_periph_client_out_a_valid        (periph_a_valid),
    .auto_periph_client_out_a_bits_opcode  (periph_a_opcode),
    .auto_periph_client_out_a_bits_address (periph_a_addr),
    .auto_periph_client_out_a_bits_mask    (periph_a_mask),
    .auto_periph_client_out_a_bits_data    (periph_a_data),
    .auto_periph_client_out_d_ready        (periph_d_ready),
    .auto_periph_client_out_d_valid        (periph_d_valid),
    .auto_periph_client_out_d_bits_opcode  (periph_d_opcode),
    .auto_periph_client_out_d_bits_data    (periph_read_data),
    .auto_system_client_out_a_ready        (0),
    .auto_system_client_out_a_valid        (),
    .auto_system_client_out_a_bits_opcode  (),
    .auto_system_client_out_a_bits_address (),
    .auto_system_client_out_a_bits_mask    (),
    .auto_system_client_out_a_bits_data    (),
    .auto_system_client_out_d_ready        (),
    .auto_system_client_out_d_valid        (1'b0),
    .auto_system_client_out_d_bits_opcode  (0),
    .auto_system_client_out_d_bits_data    (0),
    .auto_dcache_client_out_a_ready        (0),
    .auto_dcache_client_out_a_valid        (),
    .auto_dcache_client_out_a_bits_address (),
    .auto_dcache_client_out_b_ready        (),
    .auto_dcache_client_out_b_valid        (1'b0),
    .auto_dcache_client_out_b_bits_address (0),
    .auto_dcache_client_out_c_ready        (0),
    .auto_dcache_client_out_c_valid        (),
    .auto_dcache_client_out_c_bits_opcode  (),
    .auto_dcache_client_out_c_bits_param   (),
    .auto_dcache_client_out_c_bits_size    (),
    .auto_dcache_client_out_c_bits_address (),
    .auto_dcache_client_out_c_bits_data    (),
    .auto_dcache_client_out_d_ready        (),
    .auto_dcache_client_out_d_valid        (1'b0),
    .auto_dcache_client_out_d_bits_opcode  (0),
    .auto_dcache_client_out_d_bits_size    (0),
    .auto_dcache_client_out_d_bits_source  (0),
    .auto_dcache_client_out_d_bits_sink    (0),
    .auto_dcache_client_out_d_bits_data    (0),
    .auto_dcache_client_out_e_ready        (0),
    .auto_dcache_client_out_e_valid        (),
    .auto_dcache_client_out_e_bits_sink    (),
    .auto_icache_client_out_a_ready        (icache_a_ready),
    .auto_icache_client_out_a_valid        (icache_a_valid),
    .auto_icache_client_out_a_bits_address (icache_a_addr),
    .auto_icache_client_out_d_valid        (icache_d_valid),
    .auto_icache_client_out_d_bits_opcode  (3'd1),
    .auto_icache_client_out_d_bits_size    (icache_d_size),
    .auto_icache_client_out_d_bits_data    (icache_d_data),
    .io_dm_hartIsInReset                   (),
    .io_dm_hartResetReq                    (rst_core),
    .io_dm_hartHaltReq                     (0),
    .io_rtc_clock                          (clk_core),
    .io_aclint_msi                         (0),
    .io_aclint_mti                         (0),
    .io_aclint_ssi                         (0),
    .io_plic_mei                           (0)
);

// assign mappings

endmodule
