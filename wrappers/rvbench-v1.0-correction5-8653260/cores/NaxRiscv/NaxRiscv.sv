`timescale 1ns / 1ps

`ifndef SIMULATION
`include "processor_ci_defines.vh"
`endif

// Bus type: AXI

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

// Core space
logic fetch_cmd_valid, fetch_cmd_ready, fetch_rsp_valid, fetch_rsp_ready;
logic [31:0] fetch_cmd_addr;
logic [63:0] fetch_rsp_data;
logic [31:0] fetch_addr_reg, fetch_low_word;
logic [63:0] fetch_line_reg;
logic [1:0] fetch_state;
logic [2:0] fetch_beat;
localparam FETCH_IDLE = 2'd0, FETCH_HIGH = 2'd1, FETCH_RESP = 2'd2;
localparam FETCH_LOW = 2'd3;

assign fetch_cmd_ready = fetch_state == FETCH_IDLE;
assign fetch_rsp_valid = fetch_state == FETCH_RESP;
assign fetch_rsp_data = fetch_line_reg;
assign core_cyc = 1'b1;
assign core_stb = 1'b1;
assign core_we = 1'b0;
assign core_sel = 4'b1111;
assign core_data_out = 32'b0;
assign core_addr = (fetch_state == FETCH_IDLE ? fetch_cmd_addr :
                    fetch_addr_reg + {26'b0, fetch_beat, 3'b0} +
                    (fetch_state == FETCH_HIGH ? 32'd4 : 32'd0))
                   - 32'h8000_0000;

always_ff @(posedge clk_core) begin
    if (rst_core) begin
        fetch_state <= FETCH_IDLE;
        fetch_beat <= 0;
        fetch_addr_reg <= 0;
        fetch_low_word <= 0;
        fetch_line_reg <= 0;
    end else begin
        case (fetch_state)
            FETCH_IDLE: if (fetch_cmd_valid) begin
                fetch_addr_reg <= fetch_cmd_addr;
                fetch_low_word <= _core_data_in;
                fetch_beat <= 0;
                fetch_state <= FETCH_HIGH;
            end
            FETCH_LOW: begin
                fetch_low_word <= _core_data_in;
                fetch_state <= FETCH_HIGH;
            end
            FETCH_HIGH: begin
                fetch_line_reg <= {_core_data_in, fetch_low_word};
                fetch_state <= FETCH_RESP;
            end
            FETCH_RESP: if (fetch_rsp_ready) begin
                if (fetch_beat == 3'd7) fetch_state <= FETCH_IDLE;
                else begin
                    fetch_beat <= fetch_beat + 3'd1;
                    fetch_state <= FETCH_LOW;
                end
            end
            default: fetch_state <= FETCH_IDLE;
        endcase
    end
end

logic periph_cmd_valid, periph_cmd_ready, periph_cmd_write;
logic [31:0] periph_cmd_addr, periph_cmd_data, periph_rsp_data;
logic [3:0] periph_cmd_mask;
logic periph_rsp_valid;
assign periph_cmd_ready = 1'b1;
assign data_mem_cyc = periph_cmd_valid;
assign data_mem_stb = periph_cmd_valid;
assign data_mem_we = periph_cmd_valid && periph_cmd_write;
assign data_mem_sel = periph_cmd_mask;
assign data_mem_addr = periph_cmd_addr;
assign data_mem_data_out = periph_cmd_data;
always_ff @(posedge clk_core) begin
    if (rst_core) begin
        periph_rsp_valid <= 1'b0;
        periph_rsp_data <= 32'b0;
    end else begin
        periph_rsp_valid <= periph_cmd_valid && periph_cmd_ready;
        if (periph_cmd_valid && !periph_cmd_write)
            periph_rsp_data <= _data_mem_data_in;
    end
end

NaxRiscv Processor (
    .FetchCachePlugin_mem_cmd_valid(fetch_cmd_valid),
    .FetchCachePlugin_mem_cmd_ready(fetch_cmd_ready),
    .FetchCachePlugin_mem_cmd_payload_address(fetch_cmd_addr),
    .FetchCachePlugin_mem_cmd_payload_io(),
    .FetchCachePlugin_mem_rsp_valid(fetch_rsp_valid),
    .FetchCachePlugin_mem_rsp_ready(fetch_rsp_ready),
    .FetchCachePlugin_mem_rsp_payload_data(fetch_rsp_data),
    .FetchCachePlugin_mem_rsp_payload_error(1'b0),
    .PrivilegedPlugin_io_int_machine_timer(1'b0),
    .PrivilegedPlugin_io_int_machine_software(1'b0),
    .PrivilegedPlugin_io_int_machine_external(1'b0),
    .PrivilegedPlugin_io_int_supervisor_external(1'b0),
    .PrivilegedPlugin_io_rdtime(64'b0),
    .LsuPlugin_peripheralBus_cmd_valid(periph_cmd_valid),
    .LsuPlugin_peripheralBus_cmd_ready(periph_cmd_ready),
    .LsuPlugin_peripheralBus_cmd_payload_write(periph_cmd_write),
    .LsuPlugin_peripheralBus_cmd_payload_address(periph_cmd_addr),
    .LsuPlugin_peripheralBus_cmd_payload_data(periph_cmd_data),
    .LsuPlugin_peripheralBus_cmd_payload_mask(periph_cmd_mask),
    .LsuPlugin_peripheralBus_cmd_payload_size(),
    .LsuPlugin_peripheralBus_rsp_valid(periph_rsp_valid),
    .LsuPlugin_peripheralBus_rsp_payload_error(1'b0),
    .LsuPlugin_peripheralBus_rsp_payload_data(periph_rsp_data),
    .DataCachePlugin_mem_read_cmd_valid(),
    .DataCachePlugin_mem_read_cmd_ready(1'b0),
    .DataCachePlugin_mem_read_cmd_payload_id(),
    .DataCachePlugin_mem_read_cmd_payload_address(),
    .DataCachePlugin_mem_read_rsp_valid(1'b0),
    .DataCachePlugin_mem_read_rsp_ready(),
    .DataCachePlugin_mem_read_rsp_payload_id(1'b0),
    .DataCachePlugin_mem_read_rsp_payload_data(64'b0),
    .DataCachePlugin_mem_read_rsp_payload_error(1'b0),
    .DataCachePlugin_mem_write_cmd_valid(),
    .DataCachePlugin_mem_write_cmd_ready(1'b0),
    .DataCachePlugin_mem_write_cmd_payload_last(),
    .DataCachePlugin_mem_write_cmd_payload_fragment_address(),
    .DataCachePlugin_mem_write_cmd_payload_fragment_data(),
    .DataCachePlugin_mem_write_cmd_payload_fragment_id(),
    .DataCachePlugin_mem_write_rsp_valid(1'b0),
    .DataCachePlugin_mem_write_rsp_payload_error(1'b0),
    .DataCachePlugin_mem_write_rsp_payload_id(1'b0),
    .clk(clk_core),
    .reset(rst_core)
);
endmodule
