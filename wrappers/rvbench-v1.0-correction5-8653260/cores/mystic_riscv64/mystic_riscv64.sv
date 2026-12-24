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

logic [31:0] mystic_instr;
logic        mystic_instr_ready;
logic [31:0] mystic_pc;
logic        mystic_pc_read;
logic        mystic_data_read;
logic        mystic_data_write;
logic [63:0] mystic_data_out;
logic [63:0] mystic_data_in;
logic [7:0]  mystic_data_sel;
logic [31:0] mystic_data_addr;
logic [4:0]  mystic_byte_len;
logic        mystic_bus_is_data;
logic        mystic_bus_active;

always_ff @(posedge clk_core) begin
    if (rst_core) begin
        mystic_instr <= 32'b0;
        mystic_instr_ready <= 1'b0;
    end else begin
        mystic_instr_ready <= 1'b0;
        if (_core_ack && !mystic_bus_is_data) begin
            mystic_instr <= _core_data_in;
            mystic_instr_ready <= 1'b1;
        end
    end
end

mystic_riscv Processor (
    .clk_i                   (clk_core),
    .rstn_i                  (~rst_core),
    .core_disable_n          (1'b1),
    .instr_i                 (mystic_instr),
    .is_compressed_i         (1'b0),
    .instr_ready_i           (mystic_instr_ready),
    .byte_len_o              (mystic_byte_len),
    .data_cache_l1_read_o    (mystic_data_read),
    .data_cache_l1_write_o   (mystic_data_write),
    .data_cache_l1_din_o     (mystic_data_out),
    .data_cache_l1_wr_strb_o (mystic_data_sel),
    .data_cache_l1_addr_o    (mystic_data_addr),
    .data_cache_l1_dout_i    (mystic_data_in),
    .data_cache_l1_ready_i   (_core_ack),
    .PC_o                    (mystic_pc),
    .PC_read_o               (mystic_pc_read)
);

// assign mappings

assign mystic_bus_is_data = mystic_data_read || mystic_data_write;
assign mystic_bus_active = mystic_bus_is_data || mystic_pc_read;
assign mystic_data_in = {32'b0, _core_data_in};

assign core_stb = mystic_bus_active;
assign core_cyc = core_stb;
assign core_we = mystic_data_write;
// The core's L1 cache is 64-bit wide: wr_strb bit i covers byte offset i of the
// 64-bit word (addr[2:0]).  The 32-bit bus word at addr covers bytes
// addr[1:0] of that word, which are strb[3:0] when addr[2]==0 and strb[7:4]
// when addr[2]==1 (the store value is replicated across all 8 lanes, so
// mystic_data_out[31:0] carries the right data for both halves).
assign core_sel = mystic_data_write
                ? (mystic_data_addr[2] ? mystic_data_sel[7:4] : mystic_data_sel[3:0])
                : 4'b1111;
assign core_addr = mystic_bus_is_data ? mystic_data_addr : mystic_pc;
assign core_data_out = mystic_data_out[31:0];

endmodule
