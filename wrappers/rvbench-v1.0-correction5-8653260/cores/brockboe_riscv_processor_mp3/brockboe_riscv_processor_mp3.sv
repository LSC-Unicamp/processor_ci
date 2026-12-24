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

logic [63:0] pmem_write_data;
logic [63:0] pmem_read_data;
logic [31:0] pmem_address;
logic        pmem_read;
logic        pmem_write;
logic        pmem_response;

logic [1:0]  bridge_state;
logic [31:0] bridge_address;
logic [63:0] bridge_write_data;
logic [31:0] bridge_read_low;
logic [31:0] bridge_read_high;
logic        bridge_write;

localparam BRIDGE_IDLE = 2'd0;
localparam BRIDGE_LOW  = 2'd1;
localparam BRIDGE_HIGH = 2'd2;
localparam BRIDGE_RESP = 2'd3;

assign core_cyc = (bridge_state == BRIDGE_LOW) || (bridge_state == BRIDGE_HIGH);
assign core_stb = core_cyc;
assign core_we = bridge_write;
assign core_addr = bridge_address + ((bridge_state == BRIDGE_HIGH) ? 32'd4 : 32'd0);
assign core_data_out = (bridge_state == BRIDGE_HIGH)
                     ? bridge_write_data[63:32]
                     : bridge_write_data[31:0];
assign core_sel = 4'b1111;
assign pmem_read_data = {bridge_read_high, bridge_read_low};
assign pmem_response = (bridge_state == BRIDGE_RESP);

always_ff @(posedge clk_core) begin
    if (rst_core) begin
        bridge_state <= BRIDGE_IDLE;
        bridge_address <= 32'b0;
        bridge_write_data <= 64'b0;
        bridge_read_low <= 32'b0;
        bridge_read_high <= 32'b0;
        bridge_write <= 1'b0;
    end else begin
        case (bridge_state)
            BRIDGE_IDLE: begin
                if (pmem_read || pmem_write) begin
                    bridge_address <= pmem_address;
                    bridge_write_data <= pmem_write_data;
                    bridge_write <= pmem_write;
                    bridge_state <= BRIDGE_LOW;
                end
            end
            BRIDGE_LOW: begin
                if (_core_ack) begin
                    if (!bridge_write)
                        bridge_read_low <= _core_data_in;
                    bridge_state <= BRIDGE_HIGH;
                end
            end
            BRIDGE_HIGH: begin
                if (_core_ack) begin
                    if (!bridge_write)
                        bridge_read_high <= _core_data_in;
                    bridge_state <= BRIDGE_RESP;
                end
            end
            BRIDGE_RESP: bridge_state <= BRIDGE_IDLE;
            default: bridge_state <= BRIDGE_IDLE;
        endcase
    end
end

mp3 Processor (
    .clk       (clk_core),
    .rst       (rst_core),
    .burst_o   (pmem_write_data),
    .burst_i   (pmem_read_data),
    .address_o (pmem_address),
    .read_o    (pmem_read),
    .write_o   (pmem_write),
    .resp_i    (pmem_response)
);

// assign mappings

// Observe committed CPU-side data-cache writes separately from cache-line
// refills. A write-back cache may retain the signature indefinitely, so the
// physical-memory port alone is not an architectural store interface.
`ifdef ENABLE_SECOND_MEMORY
assign data_mem_cyc = Processor.dcache_write;
assign data_mem_stb = Processor.dcache_write;
assign data_mem_we = Processor.dcache_write;
assign data_mem_sel = Processor.dcache_mbe;
assign data_mem_addr = Processor.dcache_address;
assign data_mem_data_out = Processor.dcache_wdata;
`endif

endmodule
