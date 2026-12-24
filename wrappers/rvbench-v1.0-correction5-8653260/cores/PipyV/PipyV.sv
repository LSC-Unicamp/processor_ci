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

logic [31:0] mem_byte_addr;
logic [7:0] mem_byte_in, mem_byte_out;
logic mem_byte_wr;
`ifdef SIMULATION
// The core emits each store as a sequence of byte writes.  Collect one
// instruction's bytes before presenting a transaction to the word-wide
// simulation bus; otherwise each intermediate word appears as a separate
// architectural store in NTV's trace.
logic [31:0] pending_addr, pending_data;
logic [3:0] pending_sel;
logic pending_write, write_commit;
always_ff @(posedge clk_core) begin
    if (rst_core) begin
        pending_addr <= 32'b0;
        pending_data <= 32'b0;
        pending_sel <= 4'b0;
        pending_write <= 1'b0;
        write_commit <= 1'b0;
    end else begin
        write_commit <= 1'b0;
        if (mem_byte_wr) begin
            if (!pending_write) begin
                pending_addr <= {mem_byte_addr[31:2], 2'b00};
                pending_sel <= 4'b0;
`ifndef SYNTHESIS
            end else if (pending_addr != {mem_byte_addr[31:2], 2'b00}) begin
                $fatal(1, "PipyV store crosses a word boundary");
`endif
            end
            pending_data[8*mem_byte_addr[1:0] +: 8] <= mem_byte_out;
            pending_sel[mem_byte_addr[1:0]] <= 1'b1;
            pending_write <= 1'b1;
        end else if (pending_write) begin
            write_commit <= 1'b1;
            pending_write <= 1'b0;
        end
    end
end
assign core_addr = write_commit ? pending_addr : {mem_byte_addr[31:2], 2'b00};
assign core_data_out = pending_data;
assign core_sel = pending_sel;
assign core_we = write_commit;
`else
assign core_addr = {mem_byte_addr[31:2], 2'b00};
assign core_data_out = {24'b0, mem_byte_out} << (8*mem_byte_addr[1:0]);
assign core_sel = 4'b0001 << mem_byte_addr[1:0];
assign core_we = mem_byte_wr;
`endif
// The CPU changes its byte address one cycle before consuming read data.
always_ff @(posedge clk_core) begin
    if (rst_core)
        mem_byte_in <= 8'b0;
    else
        mem_byte_in <= _core_data_in[8*mem_byte_addr[1:0] +: 8];
end




cpu Processor (
    .clk_in      (clk_core),
    .rst_in      (rst_core),
    .rdy_in      (1'b1),
    .mem_din     (mem_byte_in),
    .mem_dout    (mem_byte_out),
    .mem_a       (mem_byte_addr),
    .mem_wr      (mem_byte_wr),
    .dbgreg_dout ()
);

// assign mappings

assign core_stb = 1;
assign core_cyc = 1;

endmodule
