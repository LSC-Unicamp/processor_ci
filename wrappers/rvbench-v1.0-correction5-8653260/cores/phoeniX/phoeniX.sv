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

    input  logic        core_ack,      // Confirmação da transação

    output logic [1023:0] processor_ci_gpr_regs_regfile_view,
    output logic        processor_ci_regfile_write_enable,
    output logic [4:0]  processor_ci_regfile_write_addr,
    output logic [31:0] processor_ci_regfile_write_data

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
    .data_mem_sel_i     (data_mem_sel),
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

logic phoenix_instr_enable;
logic [31:0] phoenix_instr_data;
logic [3:0] processor_ci_reset_drain;

always_ff @(posedge clk_core or posedge rst_core) begin
    if (rst_core)
        processor_ci_reset_drain <= 4'd0;
    else if (processor_ci_reset_drain != 4'd7)
        processor_ci_reset_drain <= processor_ci_reset_drain + 1'b1;
end



phoeniX #(
    .RESET_ADDRESS (32'h00000000)
) Processor (
    .CLK                                     (clk_core),
    .reset                                   (rst_core),
    .instruction_memory_interface_enable     (phoenix_instr_enable),
    .instruction_memory_interface_state      (core_stb),
    .instruction_memory_interface_address    (core_addr),
    .instruction_memory_interface_frame_mask (core_sel),
    .instruction_memory_interface_data       (phoenix_instr_data),
    .data_memory_interface_enable            (data_mem_cyc),
    .data_memory_interface_state             (data_mem_stb),
    .data_memory_interface_address           (data_mem_addr),
    .data_memory_interface_frame_mask        (data_mem_sel),
    .data_memory_interface_data              (phoenix_data_bus)
);

// assign mappings

assign core_data_out = 0;
assign core_we = 0;
assign core_cyc = phoenix_instr_enable && (processor_ci_reset_drain == 4'd7);
assign core_stb = core_cyc;
assign phoenix_instr_data = (processor_ci_reset_drain == 4'd7)
    ? _core_data_in : 32'h00000013;

wire [31:0] phoenix_data_bus;
assign data_mem_stb = data_mem_cyc;
assign data_mem_we = Processor.data_memory_interface_state;
assign phoenix_data_bus = data_mem_we ? 32'bz : _data_mem_data_in;
assign data_mem_data_out = phoenix_data_bus;

assign processor_ci_regfile_write_enable = Processor.write_enable;
assign processor_ci_regfile_write_addr = Processor.write_index;
assign processor_ci_regfile_write_data = Processor.write_data;

logic [31:0][31:0] processor_ci_shadow_gprs;
always_ff @(negedge clk_core or posedge rst_core) begin
    if (rst_core) begin
        processor_ci_shadow_gprs <= '0;
    end else begin
        if (Processor.write_enable && (Processor.write_index != 5'd0)) begin
            processor_ci_shadow_gprs[Processor.write_index] <= Processor.write_data;
        end
        processor_ci_shadow_gprs[0] <= 32'b0;
    end
end
assign processor_ci_gpr_regs_regfile_view = processor_ci_shadow_gprs;

endmodule
