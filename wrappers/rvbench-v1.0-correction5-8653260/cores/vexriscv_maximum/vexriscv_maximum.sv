`timescale 1ns / 1ps

`ifndef SIMULATION
`include "processor_ci_defines.vh"
`endif

// Bus type: Wishbone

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

logic [31:0] iBus_cmd_address;
logic [2:0]  iBus_cmd_size;
logic        iBus_cmd_valid;
logic        iBus_cmd_ready;
logic        iBus_rsp_valid;
logic [31:0] iBus_rsp_data;
logic        iBus_busy;
logic [31:0] iBus_base_address;
logic [3:0]  iBus_word_index;
logic [3:0]  iBus_word_count;

logic        dBus_cmd_valid;
logic        dBus_cmd_ready;
logic        dBus_cmd_wr;
logic [31:0] dBus_cmd_address;
logic [31:0] dBus_cmd_data;
logic [3:0]  dBus_cmd_mask;
logic [2:0]  dBus_cmd_size;
logic        dBus_cmd_last;
logic        dBus_rsp_valid;
logic [31:0] dBus_rsp_data;
logic        dBus_rsp_last;
logic        dBus_read_busy;
logic [31:0] dBus_read_base;
logic [3:0]  dBus_read_index;
logic [3:0]  dBus_read_count;

assign iBus_cmd_ready = ~iBus_busy;
assign core_cyc = iBus_busy;
assign core_stb = iBus_busy;
assign core_addr = iBus_base_address + {iBus_word_index, 2'b00};

// Writes are already emitted one word per command. Reads may request a whole
// cache line, so accept the command and translate it into sequential 32-bit
// Processor-CI memory reads.
assign dBus_cmd_ready = dBus_cmd_wr ? _data_mem_ack : ~dBus_read_busy;
assign data_mem_cyc = dBus_cmd_wr ? dBus_cmd_valid : dBus_read_busy;
assign data_mem_stb = data_mem_cyc;
assign data_mem_we = dBus_cmd_wr && dBus_cmd_valid;
assign data_mem_addr = dBus_cmd_wr
                     ? dBus_cmd_address
                     : dBus_read_base + {dBus_read_index, 2'b00};
assign data_mem_data_out = dBus_cmd_data;
assign data_mem_sel = dBus_cmd_mask;

always_ff @(posedge clk_core) begin
    if (rst_core) begin
        iBus_busy <= 1'b0;
        iBus_base_address <= 32'b0;
        iBus_word_index <= 4'b0;
        iBus_word_count <= 4'b0;
        iBus_rsp_valid <= 1'b0;
        iBus_rsp_data <= 32'b0;
        dBus_read_busy <= 1'b0;
        dBus_read_base <= 32'b0;
        dBus_read_index <= 4'b0;
        dBus_read_count <= 4'b0;
        dBus_rsp_valid <= 1'b0;
        dBus_rsp_data <= 32'b0;
        dBus_rsp_last <= 1'b0;
    end else begin
        iBus_rsp_valid <= iBus_busy && _core_ack;
        if (!iBus_busy && iBus_cmd_valid) begin
            iBus_busy <= 1'b1;
            iBus_base_address <= iBus_cmd_address - 32'h80000000;
            iBus_word_index <= 4'b0;
            iBus_word_count <= (iBus_cmd_size <= 3'd2)
                             ? 4'd1
                             : (4'b0001 << (iBus_cmd_size - 3'd2));
        end
        if (iBus_busy && _core_ack) begin
            iBus_rsp_data <= _core_data_in;
            if (iBus_word_index + 4'd1 == iBus_word_count)
                iBus_busy <= 1'b0;
            else
                iBus_word_index <= iBus_word_index + 4'd1;
        end

        dBus_rsp_valid <= dBus_read_busy && _data_mem_ack;
        dBus_rsp_last <= 1'b0;
        if (!dBus_read_busy && dBus_cmd_valid && !dBus_cmd_wr) begin
            dBus_read_busy <= 1'b1;
            dBus_read_base <= dBus_cmd_address;
            dBus_read_index <= 4'b0;
            dBus_read_count <= (dBus_cmd_size <= 3'd2)
                              ? 4'd1
                              : (4'b0001 << (dBus_cmd_size - 3'd2));
        end
        if (dBus_read_busy && _data_mem_ack) begin
            dBus_rsp_data <= _data_mem_data_in;
            dBus_rsp_last <= (dBus_read_index + 4'd1 == dBus_read_count);
            if (dBus_read_index + 4'd1 == dBus_read_count)
                dBus_read_busy <= 1'b0;
            else
                dBus_read_index <= dBus_read_index + 4'd1;
        end
    end
end

VexRiscv Processor (
    .timerInterrupt        (0),
    .externalInterrupt     (0),
    .softwareInterrupt     (0),
    .debug_bus_cmd_valid   (1'b0),
    .debug_bus_cmd_ready   (),
    .debug_bus_cmd_payload_wr(1'b0),
    .debug_bus_cmd_payload_address(8'b0),
    .debug_bus_cmd_payload_data(32'b0),
    .debug_bus_rsp_data    (),
    .debug_resetOut        (),
    .debugReset            (1'b0),
    .iBus_cmd_valid        (iBus_cmd_valid),
    .iBus_cmd_ready        (iBus_cmd_ready),
    .iBus_cmd_payload_address(iBus_cmd_address),
    .iBus_cmd_payload_size (iBus_cmd_size),
    .iBus_rsp_valid        (iBus_rsp_valid),
    .iBus_rsp_payload_data (iBus_rsp_data),
    .iBus_rsp_payload_error(1'b0),
    .dBus_cmd_valid        (dBus_cmd_valid),
    .dBus_cmd_ready        (dBus_cmd_ready),
    .dBus_cmd_payload_wr   (dBus_cmd_wr),
    .dBus_cmd_payload_uncached(),
    .dBus_cmd_payload_address(dBus_cmd_address),
    .dBus_cmd_payload_data (dBus_cmd_data),
    .dBus_cmd_payload_mask (dBus_cmd_mask),
    .dBus_cmd_payload_size (dBus_cmd_size),
    .dBus_cmd_payload_last (dBus_cmd_last),
    .dBus_rsp_valid        (dBus_rsp_valid),
    .dBus_rsp_payload_last (dBus_rsp_last),
    .dBus_rsp_payload_data (dBus_rsp_data),
    .dBus_rsp_payload_error(1'b0),
    .clk                   (clk_core),
    .reset                 (rst_core)
);

// assign mappings

assign core_we = 1'b0;
assign core_sel = 4'b1111;
assign core_data_out = 32'b0;

endmodule
