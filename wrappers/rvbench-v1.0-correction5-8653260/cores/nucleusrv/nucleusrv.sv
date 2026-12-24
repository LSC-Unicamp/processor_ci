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

logic [31:0] imem_word_addr;
logic [31:0] dmem_word_addr;
logic imem_rsp_valid, dmem_rsp_valid;
logic [31:0] imem_rsp_data, dmem_rsp_data;
assign core_addr = imem_word_addr << 2;
assign data_mem_addr = dmem_word_addr << 2;
always_ff @(posedge clk_core) begin
    if (rst_core) begin
        imem_rsp_valid <= 1'b0;
        dmem_rsp_valid <= 1'b0;
        imem_rsp_data <= 32'b0;
        dmem_rsp_data <= 32'b0;
    end else begin
        imem_rsp_valid <= _core_ack;
        dmem_rsp_valid <= _data_mem_ack;
        if (_core_ack) imem_rsp_data <= _core_data_in;
        if (_data_mem_ack) dmem_rsp_data <= _data_mem_data_in;
    end
end




Core Processor (
    .clock                          (clk_core),
    .reset                          (rst_core),
    .io_pin                         (),
    .io_stall                       (0),
    .io_dmemReq_ready               (1'b1),
    .io_dmemReq_valid               (data_mem_cyc),
    .io_dmemReq_bits_addrRequest    (dmem_word_addr),
    .io_dmemReq_bits_dataRequest    (data_mem_data_out),
    .io_dmemReq_bits_activeByteLane (data_mem_sel),
    .io_dmemReq_bits_isWrite        (data_mem_we),
    .io_dmemRsp_ready               (),
    .io_dmemRsp_valid               (dmem_rsp_valid),
    .io_dmemRsp_bits_dataResponse   (dmem_rsp_data),
    .io_imemReq_ready               (1'b1),
    .io_imemReq_valid               (core_cyc),
    .io_imemReq_bits_addrRequest    (imem_word_addr),
    .io_imemReq_bits_dataRequest    (core_data_out),
    .io_imemReq_bits_activeByteLane (core_sel),
    .io_imemReq_bits_isWrite        (core_we),
    .io_imemRsp_ready               (),
    .io_imemRsp_valid               (imem_rsp_valid),
    .io_imemRsp_bits_dataResponse   (imem_rsp_data),
    .io_rvfi_bool                   (),
    .io_rvfi_uint2                  (),
    .io_rvfi_uint4                  (),
    .io_rvfi_uint5_0                (),
    .io_rvfi_uint5_1                (),
    .io_rvfi_uint5_2                (),
    .io_rvfi_uint32_0               (),
    .io_rvfi_uint32_1               (),
    .io_rvfi_uint32_2               (),
    .io_rvfi_uint32_3               (),
    .io_rvfi_uint32_4               (),
    .io_rvfi_uint32_5               (),
    .io_rvfi_uint32_6               (),
    .io_rvfi_uint32_7               (),
    .io_rvfi_uint32_8               ()
);

// assign mappings

assign data_mem_stb = data_mem_cyc;
assign core_stb = core_cyc;

endmodule
