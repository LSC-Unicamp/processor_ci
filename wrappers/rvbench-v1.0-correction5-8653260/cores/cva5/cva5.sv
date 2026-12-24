`timescale 1ns / 1ps

`ifndef SIMULATION
`include "processor_ci_defines.vh"
`endif

`define ENABLE_SECOND_MEMORY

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

    input  logic        core_ack,      // Confirmação da transação

    output logic [1023:0] processor_ci_gpr_regs_regfile_view,
    output logic          processor_ci_regfile_write_enable,
    output logic [4:0]    processor_ci_regfile_write_addr,
    output logic [31:0]   processor_ci_regfile_write_data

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
    .core_sel_i        (core_sel),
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

local_memory_interface instruction_bram();
local_memory_interface data_bram();
axi_interface m_axi();
avalon_interface m_avalon();
wishbone_interface dwishbone();
wishbone_interface iwishbone();
mem_interface mem();
cva5_types::interrupt_t s_interrupt;
cva5_types::interrupt_t m_interrupt;

assign s_interrupt = '{default: 0};
assign m_interrupt = '{default: 0};




function automatic cva5_config::cpu_config_t processor_ci_local_config();
    cva5_config::cpu_config_t config_value;
    config_value = cva5_config::EXAMPLE_CONFIG;
    config_value.MODES = cva5_config::M;
    config_value.INCLUDE_UNIT.FPU = 1'b0;
    config_value.INCLUDE_ICACHE = 1'b0;
    config_value.INCLUDE_DCACHE = 1'b0;
    config_value.INCLUDE_ILOCAL_MEM = 1'b1;
    config_value.INCLUDE_DLOCAL_MEM = 1'b1;
    config_value.CSRS.RESET_VEC = 32'h00000000;
    config_value.ILOCAL_MEM_ADDR.L = 32'h00000000;
    config_value.ILOCAL_MEM_ADDR.H = 32'h0fffffff;
    config_value.DLOCAL_MEM_ADDR.L = 32'h00000000;
    config_value.DLOCAL_MEM_ADDR.H = 32'h0fffffff;
    return config_value;
endfunction

localparam cva5_config::cpu_config_t PROCESSOR_CI_CONFIG = processor_ci_local_config();

cva5 #(.CONFIG(PROCESSOR_CI_CONFIG)) Processor (
    .clk              (clk_core),
    .rst              (rst_core),
    .instruction_bram (instruction_bram),
    .data_bram        (data_bram),
    .m_axi            (m_axi),
    .m_avalon         (m_avalon),
    .dwishbone        (dwishbone),
    .iwishbone        (iwishbone),
    .mem              (mem),
    .mtime            (64'b0),
    .s_interrupt      (s_interrupt),
    .m_interrupt      (m_interrupt)
);

// CVA5's physical RAM aliases trigger a Verilator VPI memory-corruption bug
// when exported as one wide combinational signal.  Track the architectural
// destination associated with each instruction ID and mirror real integer
// writeback events into a small wrapper-owned simulation view instead.
logic [31:0] processor_ci_gpr_shadow [0:31];
logic [4:0] processor_ci_rd_by_id [0:31];
generate for (genvar processor_ci_reg = 0; processor_ci_reg < 32; processor_ci_reg++) begin : processor_ci_regfile_view_gen
    assign processor_ci_gpr_regs_regfile_view[processor_ci_reg*32 +: 32] =
        processor_ci_gpr_shadow[processor_ci_reg];
end endgenerate

always_ff @(posedge clk_core) begin : processor_ci_shadow_update
    if (rst_core) begin
        processor_ci_regfile_write_enable <= 1'b0;
        processor_ci_regfile_write_addr <= 5'b0;
        processor_ci_regfile_write_data <= 32'b0;
        for (int processor_ci_reg = 0; processor_ci_reg < 32; processor_ci_reg++) begin
            processor_ci_gpr_shadow[processor_ci_reg] <= 32'b0;
            processor_ci_rd_by_id[processor_ci_reg] <= 5'b0;
        end
    end else begin
        processor_ci_regfile_write_enable <= 1'b0;
        if (Processor.decode_advance)
            processor_ci_rd_by_id[Processor.decode.id] <= Processor.decode_rd_addr;
        for (int processor_ci_wb = 0; processor_ci_wb < 3; processor_ci_wb++) begin
            if (Processor.wb_packet[processor_ci_wb].valid
                && |processor_ci_rd_by_id[Processor.wb_packet[processor_ci_wb].id]) begin
                processor_ci_gpr_shadow[processor_ci_rd_by_id[Processor.wb_packet[processor_ci_wb].id]]
                    <= Processor.wb_packet[processor_ci_wb].data;
                processor_ci_regfile_write_enable <= 1'b1;
                processor_ci_regfile_write_addr
                    <= processor_ci_rd_by_id[Processor.wb_packet[processor_ci_wb].id];
                processor_ci_regfile_write_data <= Processor.wb_packet[processor_ci_wb].data;
            end
        end
        processor_ci_gpr_shadow[0] <= 32'b0;
    end
end

// assign mappings

assign instruction_bram.data_out = _core_data_in;
assign core_addr = {instruction_bram.addr, 2'b00};
assign core_data_out = instruction_bram.data_in;
assign core_sel = instruction_bram.be;
assign core_cyc = instruction_bram.en;
assign core_stb = core_cyc;
assign core_we = |instruction_bram.be;

assign data_bram.data_out = _data_mem_data_in;
assign data_mem_addr = {data_bram.addr, 2'b00};
assign data_mem_data_out = data_bram.data_in;
assign data_mem_sel = data_bram.be;
assign data_mem_cyc = data_bram.en;
assign data_mem_stb = data_mem_cyc;
assign data_mem_we = |data_bram.be;

endmodule
