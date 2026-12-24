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

// The core speaks typed instruction and data cache request/response channels.
drac_pkg::req_cpu_icache_t instruction_request;
drac_pkg::resp_icache_cpu_t instruction_response;
drac_pkg::req_cpu_dcache_t data_request;
drac_pkg::resp_dcache_cpu_t data_response;
logic [31:0] instruction_data_q, data_read_q;
logic instruction_valid_q, data_valid_q;
logic [6:0] data_tag_q;

always_ff @(posedge clk_core) begin
    if (rst_core) begin
        instruction_valid_q <= 1'b0;
        data_valid_q <= 1'b0;
        instruction_data_q <= 32'b0;
        data_read_q <= 32'b0;
        data_tag_q <= 7'b0;
    end else begin
        instruction_valid_q <= instruction_request.valid;
        data_valid_q <= data_request.valid;
        if (instruction_request.valid)
            instruction_data_q <= _core_data_in;
        if (data_request.valid) begin
            data_read_q <= _data_mem_data_in;
            data_tag_q <= data_request.rd;
        end
    end
end

always_comb begin
    instruction_response = '0;
    instruction_response.valid = instruction_valid_q;
    instruction_response.data = instruction_data_q;
    data_response = '0;
    data_response.ready = 1'b1;
    data_response.valid = data_valid_q;
    data_response.data = {(drac_pkg::DCACHE_BUS_WIDTH/32){data_read_q}};
    data_response.rd = data_tag_q;
    data_response.ordered = 1'b1;
end

top_drac Processor (
    .clk_i              (clk_core),
    .rstn_i             (~rst_core),
    .soft_rstn_i        (~rst_core),
    .reset_addr_i       ('0),
    .core_id_i          (64'b0),
    .debug_contr_i      ('0),
    .debug_reg_i        ('0),
    .req_icache_ready_i (1'b1),
    .req_cpu_icache_o   (instruction_request),
    .resp_icache_cpu_i  (instruction_response),
    .resp_dcache_cpu_i  (data_response),
    .req_cpu_dcache_o   (data_request),
    .icache_itlb_comm_i ('0),
    .dmem_ptw_comm_i    ('0),
    .pmu_interface_i    ('0),
    .time_irq_i         (1'b0),
    .irq_i              (2'b0),
    .soft_irq_i         (1'b0),
    .time_i             (64'b0)
);

assign core_cyc = instruction_request.valid;
assign core_stb = core_cyc;
assign core_we = 1'b0;
assign core_addr = instruction_request.vaddr[31:0];
assign core_sel = 4'hf;
assign core_data_out = 32'b0;

assign data_mem_cyc = data_request.valid;
assign data_mem_stb = data_mem_cyc;
assign data_mem_we = data_request.is_store;
assign data_mem_addr = data_request.data_rs1[31:0];
assign data_mem_sel = data_request.mem_size == 4'd0 ?
    (4'b0001 << data_mem_addr[1:0]) : data_request.mem_size == 4'd1 ?
    (4'b0011 << {data_mem_addr[1], 1'b0}) : 4'hf;
assign data_mem_data_out = data_request.data_rs2[31:0];

endmodule
