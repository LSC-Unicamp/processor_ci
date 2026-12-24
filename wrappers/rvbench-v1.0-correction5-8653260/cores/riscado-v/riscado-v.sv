`timescale 1ns / 1ps

`ifndef SIMULATION
`include "processor_ci_defines.vh"
`endif

// Bus type: Custom

module processorci_top (
    input logic sys_clk,
    input logic rst_n,

    `ifndef SIMULATION
    input  logic rx,
    output logic tx,

    input  logic sck,
    input  logic cs,
    input  logic mosi,
    output logic miso,

    input  logic rw,
    output logic intr

    `else
    output logic        core_cyc,
    output logic        core_stb,
    output logic        core_we,

    output logic [3:0]  core_sel,
    output logic [31:0] core_addr,
    output logic [31:0] core_data_out,
    input  logic [31:0] core_data_in,

    input  logic        core_ack,

    input  logic        imem_prog_we,
    input  logic [31:0] imem_prog_addr,
    input  logic [31:0] imem_prog_data,
    output logic [31:0] imem_fetch_addr

    `endif
);
logic clk_core, rst_core;
`ifdef SIMULATION
assign clk_core = sys_clk;
assign rst_core = ~rst_n;

`else
logic        core_cyc;
logic        core_stb;
logic        core_we;
logic [3:0]  core_sel;
logic [31:0] core_addr;
logic [31:0] core_data_out;
logic [31:0] core_data_in;
logic        core_ack;

`endif

logic [31:0] _core_data_in;
logic        _core_ack;

`ifdef SIMULATION
localparam int SIM_ROM_WORDS = 256;
logic [31:0] sim_rom [0:SIM_ROM_WORDS-1];

initial begin
    string rvbench_memory_hex_file;
    if (!$value$plusargs("MEMORY_HEX=%s", rvbench_memory_hex_file))
        $fatal(1, "MEMORY_HEX plusarg is required for verification memory");
    $readmemh(rvbench_memory_hex_file, sim_rom);
end

always_ff @(posedge clk_core) begin
    if (imem_prog_we) begin
        sim_rom[imem_prog_addr[9:2]] <= imem_prog_data;
    end
end

assign imem_fetch_addr = core_addr;

assign _core_data_in = sim_rom[core_addr[31:2]];
assign _core_ack = core_cyc & core_stb;
`else
assign _core_ack = core_ack;
assign _core_data_in = core_data_in;
`endif

// Core space

RISCV Processor (
    .clk          (clk_core),
    .reset        (rst_core),
    .dataIn       (_core_data_in),
    .dataOut      (core_data_out),
    .address      (core_addr),
    .writeEnable  (core_we)
);

// assign mappings

assign core_cyc = 1'b1;
assign core_stb = 1'b1;
assign core_sel = 4'b1111;

endmodule
