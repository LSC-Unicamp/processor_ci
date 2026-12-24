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
    input  logic        imem_prog_we,
    input  logic [31:0] imem_prog_addr,
    input  logic [31:0] imem_prog_data,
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
logic [5:0] cpu_led;
`ifdef ENABLE_SECOND_MEMORY
logic [31:0] _data_mem_data_in;
logic        _data_mem_ack;
`endif

`ifdef SIMULATION
localparam int SIM_ROM_WORDS = 256;
logic [31:0] sim_rom [0:SIM_ROM_WORDS-1];
logic [7:0] rom_addr_8;

initial begin
    string rvbench_memory_hex_file;
    if (!$value$plusargs("MEMORY_HEX=%s", rvbench_memory_hex_file))
        $fatal(1, "MEMORY_HEX plusarg is required for verification memory");
    $readmemh(rvbench_memory_hex_file, sim_rom);
end

always_ff @(posedge clk_core) begin
    if (imem_prog_we)
        sim_rom[imem_prog_addr[9:2]] <= imem_prog_data;
end

wire [7:0] next_rom_addr = rom_addr_8 + 8'd4;
wire [31:0] sim_data1 = sim_rom[rom_addr_8[7:2]];
wire [31:0] sim_data2 = sim_rom[next_rom_addr[7:2]];

assign _core_data_in = rom_addr_8[1:0] == 2'b00 ? sim_data1 :
                      rom_addr_8[1:0] == 2'b01 ? {sim_data1[23:0], sim_data2[31:24]} :
                      rom_addr_8[1:0] == 2'b10 ? {sim_data1[15:0], sim_data2[31:16]} :
                                               {sim_data1[7:0],  sim_data2[31:8]};
assign _core_ack = core_cyc & core_stb;
`else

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
`endif

// Core space





cpu Processor (
    .clock        (clk_core),
    .physical_clk (clk_core),
    .reset        (rst_core),
    .led          (cpu_led),
    .enable       (1),
    .btn1         (0),
    .btn2         (0),
    .rom_data     (_core_data_in),
    .rom_address  (rom_addr_8),
    .port_pwm1    ()
);

// assign mappings

// Drive top-level bus signals from internal CPU memory writes when they occur,
// otherwise expose instruction fetch address on the bus for visibility.
assign core_stb = 1;
assign core_cyc = 1;
assign core_we = Processor.Memory.mem_write_enable ? 1'b1 : 1'b0;
assign core_addr = Processor.Memory.mem_write_enable ? Processor.Memory.mem_addr : {24'b0, rom_addr_8};
assign core_data_out = Processor.Memory.mem_write_enable ? Processor.Memory.mem_write_data : 32'b0;
assign data_mem_data_out = Processor.Memory.mem_write_data;
assign data_mem_addr = Processor.Memory.mem_addr;
assign data_mem_stb = Processor.Memory.mem_write_enable;
assign data_mem_cyc = Processor.Memory.mem_write_enable;
assign data_mem_we = Processor.Memory.mem_write_enable;
assign core_sel = 4'b1111;
assign data_mem_sel = 4'b1111;
assign imem_fetch_addr = {24'b0, rom_addr_8};

// (core_addr already driven above)

endmodule
