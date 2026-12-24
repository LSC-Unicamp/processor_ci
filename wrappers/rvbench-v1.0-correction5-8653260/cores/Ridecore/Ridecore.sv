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

// The core consumes a 128-bit instruction line and has no fetch-ready input.
// Hold its clock while loading a line from the 32-bit validation memory.
logic [31:0] instruction_word [0:3];
logic [31:0] line_base;
logic [2:0] fill_index;
logic [1:0] fetch_state;
logic processor_clk;
logic [31:0] fetch_pc;
logic [31:0] store_addr;
logic [31:0] store_data;
logic store_we;
logic [127:0] instruction_line;

localparam logic [1:0] FETCH_EMPTY = 2'd0;
localparam logic [1:0] FETCH_FILL = 2'd1;
localparam logic [1:0] FETCH_READY = 2'd2;

always_ff @(negedge clk_core) begin
    if (rst_core) begin
        fetch_state <= FETCH_EMPTY;
        line_base <= 32'b0;
    end else begin
        case (fetch_state)
            FETCH_EMPTY: begin
                line_base <= {fetch_pc[31:4], 4'b0};
                fetch_state <= FETCH_FILL;
            end
            FETCH_FILL: if (fill_index == 3'd4)
                fetch_state <= FETCH_READY;
            FETCH_READY: if (fetch_pc[31:4] != line_base[31:4]) begin
                line_base <= {fetch_pc[31:4], 4'b0};
                fetch_state <= FETCH_FILL;
            end
            default: fetch_state <= FETCH_EMPTY;
        endcase
    end
end

always_ff @(posedge clk_core) begin
    if (rst_core || fetch_state != FETCH_FILL) begin
        fill_index <= 3'd0;
    end else if (fill_index < 3'd4) begin
        instruction_word[fill_index[1:0]] <= _core_data_in;
        fill_index <= fill_index + 3'd1;
    end
end

assign processor_clk = clk_core && (rst_core || fetch_state == FETCH_READY);
assign core_cyc = fetch_state == FETCH_FILL && fill_index < 3'd4;
assign core_stb = core_cyc;
assign core_we = 1'b0;
assign core_sel = 4'hf;
assign core_addr = line_base + {27'b0, fill_index, 2'b0};
assign core_data_out = 32'b0;
assign instruction_line = {instruction_word[3], instruction_word[2],
                           instruction_word[1], instruction_word[0]};

pipeline Processor (
    .clk       (processor_clk),
    .reset     (rst_core),
    .pc        (fetch_pc),
    .idata     (instruction_line),
    .dmem_wdata(store_data),
    .dmem_we   (store_we),
    .dmem_addr (store_addr),
    .dmem_data (_data_mem_data_in)
);

assign data_mem_cyc = 1'b1;
assign data_mem_stb = 1'b1;
assign data_mem_we = store_we;
assign data_mem_sel = 4'hf;
assign data_mem_addr = store_addr;
assign data_mem_data_out = store_data;

endmodule
