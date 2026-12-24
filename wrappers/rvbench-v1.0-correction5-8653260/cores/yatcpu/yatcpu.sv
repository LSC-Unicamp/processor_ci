`timescale 1ns / 1ps

`ifndef SIMULATION
`include "processor_ci_defines.vh"
`endif

// Bus type: AXI4-Lite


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
logic        aw_valid, aw_ready;
logic [31:0] aw_addr;
logic        w_valid, w_ready;
logic [31:0] w_data;
logic [3:0]  w_strb;
logic        b_valid, b_ready;
logic        ar_valid, ar_ready;
logic [31:0] ar_addr;
logic        r_valid, r_ready;
logic [31:0] r_data;

CPU Processor (
    .clock(clk_core),
    .reset(rst_core),
    .io_axi4_channels_write_address_channel_AWVALID(aw_valid),
    .io_axi4_channels_write_address_channel_AWREADY(aw_ready),
    .io_axi4_channels_write_address_channel_AWADDR(aw_addr),
    .io_axi4_channels_write_data_channel_WVALID(w_valid),
    .io_axi4_channels_write_data_channel_WREADY(w_ready),
    .io_axi4_channels_write_data_channel_WDATA(w_data),
    .io_axi4_channels_write_data_channel_WSTRB(w_strb),
    .io_axi4_channels_write_response_channel_BVALID(b_valid),
    .io_axi4_channels_write_response_channel_BREADY(b_ready),
    .io_axi4_channels_read_address_channel_ARVALID(ar_valid),
    .io_axi4_channels_read_address_channel_ARREADY(ar_ready),
    .io_axi4_channels_read_address_channel_ARADDR(ar_addr),
    .io_axi4_channels_read_data_channel_RVALID(r_valid),
    .io_axi4_channels_read_data_channel_RREADY(r_ready),
    .io_axi4_channels_read_data_channel_RDATA(r_data),
    .io_axi4_channels_read_data_channel_RRESP(2'b00),
    .io_bus_address(),
    .io_interrupt_flag(32'b0),
    .io_stall_flag_bus(1'b0),
    .io_debug_read_address(5'b0),
    .io_debug_read_data(),
    .io_instruction_valid(1'b1),
    .io_bus_busy(),
    .io_debug_0(), .io_debug_1(), .io_debug_2(),
    .io_debug_3(), .io_debug_4(), .io_debug_5()
);

// AXI4-Lite address and data channels may arrive in separate cycles.
typedef enum logic [2:0] {Idle, WaitW, WriteMem, WriteResp,
                          ReadMem, ReadResp} state_t;
state_t state;
logic [31:0] txn_addr, txn_data;
logic [3:0] txn_strb;

assign aw_ready = state == Idle;
assign ar_ready = state == Idle && !aw_valid;
assign w_ready = state == WaitW;
assign b_valid = state == WriteResp;
assign r_valid = state == ReadResp;
assign r_data = txn_data;

assign core_cyc = state == WriteMem || state == ReadMem;
assign core_stb = core_cyc;
assign core_we = state == WriteMem;
assign core_addr = txn_addr;
assign core_data_out = txn_data;
assign core_sel = state == WriteMem ? txn_strb : 4'hf;

always_ff @(posedge clk_core) begin
    if (rst_core) begin
        state <= Idle;
        txn_addr <= '0;
        txn_data <= '0;
        txn_strb <= '0;
    end else begin
        case (state)
            Idle: if (aw_valid) begin
                txn_addr <= aw_addr;
                state <= WaitW;
            end else if (ar_valid) begin
                txn_addr <= ar_addr;
                state <= ReadMem;
            end
            WaitW: if (w_valid) begin
                txn_data <= w_data;
                txn_strb <= w_strb;
                state <= WriteMem;
            end
            WriteMem: if (_core_ack) state <= WriteResp;
            WriteResp: if (b_ready) state <= Idle;
            ReadMem: if (_core_ack) begin
                txn_data <= _core_data_in;
                state <= ReadResp;
            end
            ReadResp: if (r_ready) state <= Idle;
            default: state <= Idle;
        endcase
    end
end







// assign mappings



endmodule
