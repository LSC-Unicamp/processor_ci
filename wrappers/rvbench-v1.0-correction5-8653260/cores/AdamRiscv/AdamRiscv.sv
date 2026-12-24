`timescale 1ns / 1ps

// AdamRiscv owns separate internal instruction and data memories. Expose the
// observed data-memory request as the standardized second memory interface so
// forwarding probes do not mistake it for instruction traffic.
`define ENABLE_SECOND_MEMORY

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
    input  logic        imem_prog_we,
    input  logic [31:0] imem_prog_addr,
    input  logic [31:0] imem_prog_data,
    input  logic        dmem_prog_we,
    input  logic [31:0] dmem_prog_addr,
    input  logic [31:0] dmem_prog_data,
    output logic [31:0] imem_fetch_addr,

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





adam_riscv Processor (
    .sys_clk  (clk_core),
    .sys_rstn (~rst_core)
);

// assign mappings
wire        adam_mem_en;
wire        adam_mem_we;
wire [31:0] adam_mem_addr;
wire [31:0] adam_mem_wdata;
wire [3:0]  adam_mem_wstrb;

assign adam_mem_en    = Processor.u_stage_mem.en_mem;
assign adam_mem_we    = Processor.u_stage_mem.me_mem_write;
assign adam_mem_addr  = Processor.u_stage_mem.addr_mem;
assign adam_mem_wdata = Processor.u_stage_mem.w_data_mem;
assign adam_mem_wstrb = Processor.u_stage_mem.w_en_mem;

wire [31:0] adam_bus_addr;
assign adam_bus_addr = adam_mem_addr & 32'h7fffffff;

assign core_cyc      = adam_mem_en;
assign core_stb      = adam_mem_en;
assign core_we       = adam_mem_we;
assign core_addr     = adam_bus_addr;
assign core_data_out = adam_mem_wdata;
assign core_sel      = adam_mem_we ? adam_mem_wstrb : 4'b1111;
assign imem_fetch_addr = Processor.u_stage_if.if_pc;

assign data_mem_cyc      = adam_mem_en;
assign data_mem_stb      = adam_mem_en;
assign data_mem_we       = adam_mem_we;
assign data_mem_addr     = adam_bus_addr;
assign data_mem_data_out = adam_mem_wdata;
assign data_mem_sel      = adam_mem_we ? adam_mem_wstrb : 4'b1111;

`ifdef SIMULATION
string memory_hex_file;

always_ff @(posedge clk_core) begin
    if (imem_prog_we)
        Processor.u_stage_if.u_inst_memory.u_ram_data.mem[imem_prog_addr[13:2]] <= imem_prog_data;
    if (dmem_prog_we)
        Processor.u_stage_mem.u_data_memory.u_ram_data.mem[dmem_prog_addr[13:2]] <= dmem_prog_data;
end

initial begin
    if (!$value$plusargs("MEMORY_HEX=%s", memory_hex_file)) begin
        $fatal(1, "MEMORY_HEX plusarg is required for verification memory");
    end

    // Load the default verification program into AdamRiscv internal memories.
    $readmemh(memory_hex_file, Processor.u_stage_if.u_inst_memory.u_ram_data.mem);
    $readmemh(memory_hex_file, Processor.u_stage_mem.u_data_memory.u_ram_data.mem);
end
`endif

endmodule
