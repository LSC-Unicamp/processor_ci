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
logic processor_clk;
logic processor_reset;
logic [5:0] boot_word;
logic boot_loading;
`ifdef SIMULATION
assign clk_core = sys_clk;
assign rst_core = ~rst_n;
assign processor_clk = clk_core;

`else
assign processor_clk = clk_core;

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

// This core has an embedded byte-addressed memory. Prime its first 32 words
// from the RV-Bench memory before releasing the processor from reset.
always_ff @(posedge clk_core) begin
    if (rst_core) begin
        boot_word <= 6'd0;
        boot_loading <= 1'b1;
    end else if (boot_loading) begin
        if (boot_word == 6'd31)
            boot_loading <= 1'b0;
        else
            boot_word <= boot_word + 1'b1;
    end
end

assign processor_reset = rst_core | boot_loading;




RISCV_TOP Processor (
    .clk      (processor_clk),
    .rst      (processor_reset),
    .en_inter (0),
    .intReq   (0),
    .nmi      (0),
`ifdef SIMULATION
    .sim_prog_clk  (clk_core),
    .sim_prog_we   (boot_loading),
    .sim_prog_addr ({boot_word, 2'b00}),
    .sim_prog_data (_core_data_in),
`endif
    .out      ()
);

`ifdef SIMULATION
wire [1023:0] sim_register_file_gpr_regs;
wire          sim_regfile_write_enable;
wire [4:0]    sim_regfile_write_addr;
wire [31:0]   sim_regfile_write_data;
genvar sim_reg_index;

generate
    for (sim_reg_index = 0; sim_reg_index < 32; sim_reg_index = sim_reg_index + 1) begin : gen_sim_regfile_flat
        assign sim_register_file_gpr_regs[(sim_reg_index * 32) +: 32] = Processor.CPU.rf.xs[sim_reg_index];
    end
endgenerate

// Keep the architectural write port next to the flattened storage mirror so
// simulators expose all three interface signals in the same visible scope.
assign sim_regfile_write_enable = Processor.CPU.MEM_WB_Ctrl[1];
assign sim_regfile_write_addr = Processor.CPU.MEM_WB_Rd;
assign sim_regfile_write_data = Processor.CPU.RegW;
`endif

// assign mappings

assign core_data_out = boot_loading ? 32'b0 : Processor.CPU.EX_MEM_RegR2;
assign core_addr = boot_loading ? {boot_word, 2'b00} : Processor.CPU.EX_MEM_ALU_out;
assign core_stb = boot_loading | Processor.CPU.EX_MEM_Ctrl[0];
assign core_cyc = core_stb;
assign core_we = ~boot_loading & Processor.CPU.EX_MEM_Ctrl[0];
assign core_sel = 4'b1111;

endmodule
