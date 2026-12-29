`timescale 1ns / 1ps

`ifndef SIMULATION
`include "processor_ci_defines.vh"
`endif

// Bus type: Wishbone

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
logic        code_request;
logic [31:0] code_addr_request;
logic        code_pending;
logic [31:0] code_addr_held;
logic        code_response;
`ifdef ENABLE_SECOND_MEMORY
logic [31:0] _data_mem_data_in;
logic        _data_mem_ack;
logic        data_request;
logic        data_write_request;
logic [3:0]  data_sel_request;
logic [31:0] data_addr_request, data_wdata_request;
logic        data_pending;
logic        data_write_held;
logic [3:0]  data_sel_held;
logic [31:0] data_addr_held, data_wdata_held;
logic        data_response;
`endif

assign core_cyc = code_pending || code_request;
assign core_stb = core_cyc;
assign core_addr = code_pending ? code_addr_held : code_addr_request;
assign code_response = core_cyc && core_stb && core_ack;
`ifdef ENABLE_SECOND_MEMORY
assign data_mem_cyc = data_pending || data_request;
assign data_mem_stb = data_mem_cyc;
assign data_mem_we = data_mem_cyc && (data_pending ? data_write_held : data_write_request);
assign data_mem_sel = data_pending ? data_sel_held : data_sel_request;
assign data_mem_addr = data_pending ? data_addr_held : data_addr_request;
assign data_mem_data_out = data_pending ? data_wdata_held : data_wdata_request;
assign data_response = data_mem_cyc && data_mem_stb && data_mem_ack;
`endif

// Capture a one-cycle core launch and preserve its bus fields until the
// corresponding external response. A second request can launch after ACK.
always_ff @(posedge clk_core or posedge rst_core) begin
    if (rst_core) begin
        code_pending <= 1'b0;
        code_addr_held <= '0;
`ifdef ENABLE_SECOND_MEMORY
        data_pending <= 1'b0;
        data_write_held <= 1'b0;
        data_sel_held <= '0;
        data_addr_held <= '0;
        data_wdata_held <= '0;
`endif
    end else begin
        if (code_pending) begin
            if (code_response) code_pending <= 1'b0;
        end else if (code_request && !code_response) begin
            code_pending <= 1'b1;
            code_addr_held <= code_addr_request;
        end
`ifdef ENABLE_SECOND_MEMORY
        if (data_pending) begin
            if (data_response) data_pending <= 1'b0;
        end else if (data_request && !data_response) begin
            data_pending <= 1'b1;
            data_write_held <= data_write_request;
            data_sel_held <= data_sel_request;
            data_addr_held <= data_addr_request;
            data_wdata_held <= data_wdata_request;
        end
`endif
    end
end

// Register the accepted response before presenting it to the core. The core's
// next request depends combinationally on valid, so a direct ACK path would
// create a request/ACK loop with the external memory sink.
always_ff @(posedge clk_core or posedge rst_core) begin
    if (rst_core) begin
        _core_ack <= 1'b0;
        _core_data_in <= 32'b0;
    end else begin
        _core_ack <= code_response;
        if (code_response) _core_data_in <= core_data_in;
    end
end

`ifdef ENABLE_SECOND_MEMORY
always_ff @(posedge clk_core or posedge rst_core) begin
    if (rst_core) begin
        _data_mem_ack <= 1'b0;
        _data_mem_data_in <= 32'b0;
    end else begin
        _data_mem_ack <= data_response;
        if (data_response) _data_mem_data_in <= data_mem_data_in;
    end
end
`endif

// Core space
aukv Processor(
    .i_clk          (clk_core),
    .i_rstn         (~rst_core),       // Reset ativo baixo
    .i_irq          (1'b0),              // IRQ fixo como inativo
    .o_ack          (),                  // Sem interligação de ACK

    // Sinais de memória de dados
    .o_data_mem_en      (data_request),
    .o_data_mem_we      (data_write_request),
    .o_data_mem_addr    (data_addr_request),
    .o_data_mem_data    (data_wdata_request),
    .o_data_mem_strobe  (data_sel_request),
    .i_data_mem_valid   (_data_mem_ack),
    .i_data_mem_data    (_data_mem_data_in),

    // Sinais de memória de instruções
    .o_code_mem_en      (code_request),
    .o_code_mem_addr    (code_addr_request),
    .i_code_mem_data    (_core_data_in),
    .i_code_mem_valid   (_core_ack)
);

// assign mappings

assign core_data_out = 0;
assign core_we = 0;
assign core_sel = 4'b1111;

endmodule
