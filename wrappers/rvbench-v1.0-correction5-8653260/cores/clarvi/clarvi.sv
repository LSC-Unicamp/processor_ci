`timescale 1ns / 1ps

`ifndef SIMULATION
`include "processor_ci_defines.vh"
`endif

// Bus type: Avalon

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

logic [13:0] instr_address;
logic        instr_read_enable;
logic        instr_wait;

logic [13:0] main_address;
logic [3:0]  main_byte_enable;
logic        main_read_enable;
logic        main_read_data_valid;
logic        main_write_enable;
logic [31:0] main_write_data;
logic        main_wait;

clarvi #(
    .DATA_ADDR_WIDTH (14)
) Processor (
    .clock                (clk_core),
    .reset                (rst_core),
    .main_address         (main_address),
    .main_byte_enable     (main_byte_enable),
    .main_read_enable     (main_read_enable),
    .main_read_data       (_data_mem_data_in),
    .main_read_data_valid (main_read_data_valid),
    .main_write_enable    (main_write_enable),
    .main_write_data      (main_write_data),
    .main_wait            (main_wait),
    .instr_address        (instr_address),
    .instr_read_enable    (instr_read_enable),
    .instr_read_data      (_core_data_in),
    .instr_wait           (instr_wait),
    .inr_irq              (0),
    .debug_register28     (),
    .debug_scratch        (),
    .debug_pc             ()
);

// assign mappings

logic [31:0] instr_byte_addr;
assign instr_byte_addr = {16'b0, instr_address, 2'b00};
assign core_addr = (instr_byte_addr >= 32'h10) ? (instr_byte_addr - 32'h10) : 32'h0;
assign core_data_out = 0;
assign core_stb = instr_read_enable && !rst_core;
assign core_cyc = instr_read_enable && !rst_core;
assign core_we = 0;
assign core_sel = 4'b1111;
assign instr_wait = instr_read_enable ? ~_core_ack : 1'b0;

assign data_mem_addr = {main_address, 2'b00};
assign data_mem_sel = main_byte_enable;
assign data_mem_data_out = main_write_data;
assign data_mem_we = main_write_enable && !rst_core;
assign data_mem_stb = (main_read_enable || main_write_enable) && !rst_core;
assign data_mem_cyc = data_mem_stb;
assign main_wait = (main_read_enable || main_write_enable) ? ~_data_mem_ack : 1'b0;
assign main_read_data_valid = _data_mem_ack;

`ifdef CLARVI_DEBUG
always_ff @(posedge clk_core) begin
    if (!rst_core && (main_write_enable || instr_read_enable)) begin
        $display("CLARVIDBG pc=%h instr_addr=%h instr=%h main_we=%0b main_addr=%h main_wdata=%h r11=%h de_inv=%0b ex_inv=%0b ma_inv=%0b",
                 Processor.debug_pc,
                 {instr_address, 2'b00},
                 _core_data_in,
                 main_write_enable,
                 {main_address, 2'b00},
                 main_write_data,
                 Processor.registers[11],
                 Processor.de_ex_invalid,
                 Processor.ex_ma_invalid,
                 Processor.ma_wb_invalid);
    end
end
`endif

endmodule
