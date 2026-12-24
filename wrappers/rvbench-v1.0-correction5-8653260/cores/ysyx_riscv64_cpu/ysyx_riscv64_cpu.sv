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

,
    output logic [2047:0] processor_ci_gpr_regs_regfile_view,
    output logic          processor_ci_regfile_write_enable,
    output logic [4:0]    processor_ci_regfile_write_addr,
    output logic [63:0]   processor_ci_regfile_write_data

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

uni_if iCacheIf_M();
uni_if dCacheIf_M();




core_top Processor (
    .i_clk         (clk_core),
    .i_rst_n       (~rst_core),
    .iCacheIf_M    (iCacheIf_M),
    .dCacheIf_M    (dCacheIf_M),
    .o_invalidIChe (),
    .o_cleanDChe   ()
);

// assign mappings

assign iCacheIf_M.ready = _core_ack;
assign iCacheIf_M.rdata = {32'b0, _core_data_in};
assign core_data_out = iCacheIf_M.wdata[31:0];
assign core_stb = iCacheIf_M.valid;
assign core_cyc = iCacheIf_M.valid;
assign core_we = iCacheIf_M.reqtyp;
assign core_addr = iCacheIf_M.addr;
assign core_sel = 4'b1111;

assign dCacheIf_M.ready = _data_mem_ack;
assign dCacheIf_M.rdata = {32'b0, _data_mem_data_in};
assign data_mem_data_out = dCacheIf_M.wdata[31:0];
assign data_mem_stb = dCacheIf_M.valid;
assign data_mem_cyc = dCacheIf_M.valid;
assign data_mem_we = dCacheIf_M.reqtyp;
assign data_mem_addr = dCacheIf_M.addr;
assign data_mem_sel = (dCacheIf_M.size == 2'b00) ? (4'b0001 << dCacheIf_M.addr[1:0]) :
                      (dCacheIf_M.size == 2'b01) ? (dCacheIf_M.addr[1] ? 4'b1100 : 4'b0011) :
                      4'b1111;

// Publish a stable VPI view. Verilator can crash while indexing the original
// unpacked array through this core's nested interface/generate hierarchy.
assign processor_ci_regfile_write_enable = Processor.wbu_rdwen;
assign processor_ci_regfile_write_addr = Processor.wbu_rdid;
assign processor_ci_regfile_write_data = Processor.wbu_rd;
`define PROCESSOR_CI_GPR_CLEAR(N) processor_ci_gpr_regs_regfile_view[N*64 +: 64] <= 64'b0;
`define PROCESSOR_CI_GPR_WRITE(N) 5'd``N: processor_ci_gpr_regs_regfile_view[N*64 +: 64] <= Processor.wbu_rd;
always_ff @(posedge clk_core) begin
    if (rst_core) begin
        `PROCESSOR_CI_GPR_CLEAR(0)
        `PROCESSOR_CI_GPR_CLEAR(1)
        `PROCESSOR_CI_GPR_CLEAR(2)
        `PROCESSOR_CI_GPR_CLEAR(3)
        `PROCESSOR_CI_GPR_CLEAR(4)
        `PROCESSOR_CI_GPR_CLEAR(5)
        `PROCESSOR_CI_GPR_CLEAR(6)
        `PROCESSOR_CI_GPR_CLEAR(7)
        `PROCESSOR_CI_GPR_CLEAR(8)
        `PROCESSOR_CI_GPR_CLEAR(9)
        `PROCESSOR_CI_GPR_CLEAR(10)
        `PROCESSOR_CI_GPR_CLEAR(11)
        `PROCESSOR_CI_GPR_CLEAR(12)
        `PROCESSOR_CI_GPR_CLEAR(13)
        `PROCESSOR_CI_GPR_CLEAR(14)
        `PROCESSOR_CI_GPR_CLEAR(15)
        `PROCESSOR_CI_GPR_CLEAR(16)
        `PROCESSOR_CI_GPR_CLEAR(17)
        `PROCESSOR_CI_GPR_CLEAR(18)
        `PROCESSOR_CI_GPR_CLEAR(19)
        `PROCESSOR_CI_GPR_CLEAR(20)
        `PROCESSOR_CI_GPR_CLEAR(21)
        `PROCESSOR_CI_GPR_CLEAR(22)
        `PROCESSOR_CI_GPR_CLEAR(23)
        `PROCESSOR_CI_GPR_CLEAR(24)
        `PROCESSOR_CI_GPR_CLEAR(25)
        `PROCESSOR_CI_GPR_CLEAR(26)
        `PROCESSOR_CI_GPR_CLEAR(27)
        `PROCESSOR_CI_GPR_CLEAR(28)
        `PROCESSOR_CI_GPR_CLEAR(29)
        `PROCESSOR_CI_GPR_CLEAR(30)
        `PROCESSOR_CI_GPR_CLEAR(31)
    end else if (Processor.wbu_rdwen && (Processor.wbu_rdid != 5'd0)) begin
        case (Processor.wbu_rdid)
            `PROCESSOR_CI_GPR_WRITE(1)
            `PROCESSOR_CI_GPR_WRITE(2)
            `PROCESSOR_CI_GPR_WRITE(3)
            `PROCESSOR_CI_GPR_WRITE(4)
            `PROCESSOR_CI_GPR_WRITE(5)
            `PROCESSOR_CI_GPR_WRITE(6)
            `PROCESSOR_CI_GPR_WRITE(7)
            `PROCESSOR_CI_GPR_WRITE(8)
            `PROCESSOR_CI_GPR_WRITE(9)
            `PROCESSOR_CI_GPR_WRITE(10)
            `PROCESSOR_CI_GPR_WRITE(11)
            `PROCESSOR_CI_GPR_WRITE(12)
            `PROCESSOR_CI_GPR_WRITE(13)
            `PROCESSOR_CI_GPR_WRITE(14)
            `PROCESSOR_CI_GPR_WRITE(15)
            `PROCESSOR_CI_GPR_WRITE(16)
            `PROCESSOR_CI_GPR_WRITE(17)
            `PROCESSOR_CI_GPR_WRITE(18)
            `PROCESSOR_CI_GPR_WRITE(19)
            `PROCESSOR_CI_GPR_WRITE(20)
            `PROCESSOR_CI_GPR_WRITE(21)
            `PROCESSOR_CI_GPR_WRITE(22)
            `PROCESSOR_CI_GPR_WRITE(23)
            `PROCESSOR_CI_GPR_WRITE(24)
            `PROCESSOR_CI_GPR_WRITE(25)
            `PROCESSOR_CI_GPR_WRITE(26)
            `PROCESSOR_CI_GPR_WRITE(27)
            `PROCESSOR_CI_GPR_WRITE(28)
            `PROCESSOR_CI_GPR_WRITE(29)
            `PROCESSOR_CI_GPR_WRITE(30)
            `PROCESSOR_CI_GPR_WRITE(31)
            default: ;
        endcase
    end
end

endmodule
