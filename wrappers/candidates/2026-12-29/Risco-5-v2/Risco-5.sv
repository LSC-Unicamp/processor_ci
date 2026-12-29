`timescale 1ns / 1ps

`ifndef SIMULATION
`include "processor_ci_defines.vh"
`endif

// Bus type: Avalon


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
logic        core_read_request;
logic        raw_we;
logic [31:0] raw_addr;
logic [31:0] raw_data_out;
logic        request_pending;
logic        request_served;
logic [31:0] read_data_hold;
logic [31:0] served_addr;
logic        served_we;
logic [31:0] request_addr;
logic [31:0] request_data_out;
logic        request_we;
logic [3:0]  request_sel;
wire         raw_request = core_read_request | raw_we;
wire         new_request_identity = (raw_addr != served_addr) || (raw_we != served_we);
wire [31:0] core_read_data = request_served ? read_data_hold : core_data_in;

// Core changes its address while waiting for memory_response. Capture one
// request and hold every external Wishbone field until that request's ACK.
// Retire it once, preserving read data for VALIDATE_FETCH. A store can enter
// the next FETCH without dropping raw_request; a new identity then rearms.
always_ff @(posedge clk_core or posedge rst_core) begin
    if (rst_core) begin
        request_pending <= 1'b0;
        request_served <= 1'b0;
        read_data_hold <= 32'b0;
        served_addr <= 32'b0;
        served_we <= 1'b0;
        request_addr <= 32'b0;
        request_data_out <= 32'b0;
        request_we <= 1'b0;
        request_sel <= 4'b0;
    end else if (request_pending) begin
        if (core_ack) begin
            request_pending <= 1'b0;
            request_served <= 1'b1;
            read_data_hold <= core_data_in;
            served_addr <= request_addr;
            served_we <= request_we;
        end
    end else if (!raw_request) begin
        request_served <= 1'b0;
    end else if (!request_served || new_request_identity) begin
        request_pending <= 1'b1;
        request_served <= 1'b0;
        request_addr <= raw_addr;
        request_data_out <= raw_data_out;
        request_we <= raw_we;
        request_sel <= 4'b1111;
    end
end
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
        _core_ack <= core_ack && request_pending;
        _core_data_in <= core_read_data;
    end
end
`else
assign _core_ack = core_ack && request_pending;
assign _core_data_in = core_read_data;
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





Core #(
    .BOOT_ADDRESS (32'h00000000)
) Processor (
    .clk                           (clk_core),
    .halt                          (0),
    .reset                         (rst_core),
    .memory_response               (_core_ack),
    .memory_read                   (core_read_request),
    .memory_write                  (raw_we),
    .option                        (),
    .read_data                     (_core_data_in),
    .address                       (raw_addr),
    .write_data                    (raw_data_out),
    .interruption_request_external (0),
    .interruption_request_timer    (0),
    .interruption_request_software (0),
    .interruption_request_fast     (0)
);

// assign mappings

assign core_stb = request_pending;
assign core_cyc = core_stb;
assign core_we = request_we;
assign core_addr = request_addr;
assign core_data_out = request_data_out;
assign core_sel = request_sel;

endmodule
