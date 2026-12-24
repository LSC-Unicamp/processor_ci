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
import BasicTypes::*;
import CacheSystemTypes::*;
import MemoryTypes::*;
import MemoryMapTypes::*;
import DebugTypes::*;

logic core_reset, rst_start;
ResetController #(.CYCLE_OF_RESET_SEQUENCE(512)) rv_reset (
    .clk(clk_core), .rstTrigger(rst_core), .locked(1'b1),
    .rst(core_reset), .rstStart(rst_start)
);

PhyAddrPath access_addr;
MemoryEntryDataPath access_write_data;
logic access_read, access_write;
MemAccessSerial next_read_serial, read_serial;
MemWriteSerial next_write_serial;
MemAccessResponse write_response;
MemoryEntryDataPath read_data;
logic read_data_ready;
logic [19:0] saved_address;
logic saved_data_port;
logic [31:0] saved_low, saved_high;
MemAccessSerial saved_read_serial;
MemWriteSerial saved_write_serial;
logic [2:0] memory_state;
localparam IDLE=3'd0, READ_HIGH=3'd1, READ_RESP=3'd2,
           WRITE_HIGH=3'd3, WRITE_RESP=3'd4;
wire [19:0] current_address = memory_state == IDLE ? access_addr.addr :
                              saved_address + ((memory_state == READ_HIGH || memory_state == WRITE_HIGH) ? 20'd4 : 20'd0);
wire select_data = memory_state == IDLE ? access_addr.addr < 20'h01000 : saved_data_port;
wire memory_read = memory_state == IDLE && access_read || memory_state == READ_HIGH;
wire memory_write = memory_state == IDLE && access_write || memory_state == WRITE_HIGH;
wire memory_enable = memory_read || memory_write;
wire [31:0] current_write_data = memory_state == WRITE_HIGH ? saved_high : access_write_data[31:0];
wire [31:0] current_read_data = select_data ? _data_mem_data_in : _core_data_in;
assign core_cyc = memory_enable && !select_data;
assign core_stb = core_cyc;
assign core_we = memory_write && !select_data;
assign core_sel = 4'b1111;
assign core_addr = current_address - 20'h01000;
assign core_data_out = current_write_data;
assign data_mem_cyc = memory_enable && select_data;
assign data_mem_stb = data_mem_cyc;
assign data_mem_we = memory_write && select_data;
assign data_mem_sel = 4'b1111;
assign data_mem_addr = {12'b0,current_address};
assign data_mem_data_out = current_write_data;
assign read_data_ready = memory_state == READ_RESP;
assign read_serial = saved_read_serial;
assign read_data = {saved_high,saved_low};
assign write_response.valid = memory_state == WRITE_RESP;
assign write_response.serial = saved_write_serial;

always_ff @(posedge clk_core) begin
    if (rst_core) begin
        memory_state <= IDLE;
        saved_address <= 0;
        saved_data_port <= 0;
        saved_low <= 0;
        saved_high <= 0;
        saved_read_serial <= '0;
        saved_write_serial <= '0;
        next_read_serial <= '0;
        next_write_serial <= '0;
    end else begin
        case (memory_state)
            IDLE: if (access_read) begin
                saved_address <= access_addr.addr;
                saved_data_port <= select_data;
                saved_low <= current_read_data;
                saved_read_serial <= next_read_serial;
                next_read_serial <= next_read_serial + 1'b1;
                memory_state <= READ_HIGH;
            end else if (access_write) begin
                saved_address <= access_addr.addr;
                saved_data_port <= select_data;
                saved_high <= access_write_data[63:32];
                saved_write_serial <= next_write_serial;
                next_write_serial <= next_write_serial + 1'b1;
                memory_state <= WRITE_HIGH;
            end
            READ_HIGH: begin
                saved_high <= current_read_data;
                memory_state <= READ_RESP;
            end
            READ_RESP: memory_state <= IDLE;
            WRITE_HIGH: memory_state <= WRITE_RESP;
            WRITE_RESP: memory_state <= IDLE;
            default: memory_state <= IDLE;
        endcase
    end
end

Core Processor (
    .clk(clk_core), .rst(core_reset), .rstStart(rst_start),
    .nextMemReadSerial(next_read_serial),
    .nextMemWriteSerial(next_write_serial),
    .memReadData(read_data), .memReadDataReady(read_data_ready),
    .memReadSerial(read_serial), .memAccessResponse(write_response),
    .memAccessReadBusy(memory_state != IDLE),
    .memAccessWriteBusy(memory_state != IDLE),
    .reqExternalInterrupt(1'b0), .externalInterruptCode('0),
    .debugRegister(), .lastCommittedPC(),
    .memAccessAddr(access_addr),
    .memAccessWriteData(access_write_data),
    .memAccessRE(access_read), .memAccessWE(access_write),
    .serialWE(), .serialWriteData()
);
endmodule
