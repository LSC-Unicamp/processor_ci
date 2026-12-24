`timescale 1ns / 1ps

`ifndef SIMULATION
`include "processor_ci_defines.vh"
`endif

// Bus type: AHB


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
wire [31:0] fetch_addr, lsu_addr;
el2_mem_if mem_export ();
wire [31:0] fetch_word_addr;
wire [1:0] fetch_trans, lsu_trans;
wire [2:0] lsu_size;
wire lsu_write;
wire [63:0] lsu_wdata;
reg [31:0] fetch_base_q, fetch_lo_q, fetch_hi_q;
reg [1:0] fetch_state;
reg [31:0] store_addr_q;
reg [3:0] store_sel_q;
reg store_valid_q;

always_ff @(posedge clk_core) begin
    if (rst_core) begin
        fetch_state <= 2'd0;
        fetch_base_q <= 32'b0;
        fetch_lo_q <= 32'b0;
        fetch_hi_q <= 32'b0;
        store_valid_q <= 1'b0;
        store_addr_q <= 32'b0;
        store_sel_q <= 4'b0;
    end else begin
        case (fetch_state)
            2'd0: if (fetch_trans[1]) begin
                fetch_base_q <= {fetch_addr[31:3], 3'b000};
                fetch_lo_q <= _core_data_in;
                fetch_state <= 2'd1;
            end
            2'd1: begin
                fetch_hi_q <= _core_data_in;
                fetch_state <= 2'd2;
            end
            default: fetch_state <= 2'd0;
        endcase
        store_valid_q <= lsu_trans[1] && lsu_write;
        if (lsu_trans[1] && lsu_write) begin
            store_addr_q <= lsu_addr;
            store_sel_q <= lsu_size == 3'd0 ? (4'b0001 << lsu_addr[1:0]) :
                           lsu_size == 3'd1 ? (4'b0011 << {lsu_addr[1], 1'b0}) : 4'b1111;
        end
    end
end

el2_veer_wrapper Processor (
    .el2_mem_export         (mem_export.veer_sram_src),
    .el2_icache_export      (mem_export.veer_icache_src),
    .clk                     (clk_core),
    .rst_l                   (~rst_core),
    .dbg_rst_l               (~rst_core),
    .rst_vec                 (31'b0),
    .nmi_int                 (1'b0),
    .nmi_vec                 (31'b0),
    .jtag_id                 (31'b0),
    .haddr                   (fetch_addr),
    .htrans                  (fetch_trans),
    .hwrite                  (),
    .hrdata                  ({fetch_hi_q, fetch_lo_q}),
    .hready                  (fetch_state == 2'd2 || (fetch_state == 2'd0 && !fetch_trans[1])),
    .hresp                   (1'b0),
    .lsu_haddr               (lsu_addr),
    .lsu_hsize               (lsu_size),
    .lsu_htrans              (lsu_trans),
    .lsu_hwrite              (lsu_write),
    .lsu_hwdata              (lsu_wdata),
    .lsu_hrdata              ({_data_mem_data_in, _data_mem_data_in}),
    .lsu_hready              (1'b1),
    .lsu_hresp               (1'b0),
    .sb_hrdata               (64'b0),
    .sb_hready               (1'b1),
    .sb_hresp                (1'b0),
    .dma_haddr               (32'b0),
    .dma_hburst              (3'b0),
    .dma_hmastlock           (1'b0),
    .dma_hprot               (4'b0),
    .dma_hsize               (3'b0),
    .dma_htrans              (2'b0),
    .dma_hwrite              (1'b0),
    .dma_hwdata              (64'b0),
    .dma_hsel                (1'b0),
    .dma_hreadyin            (1'b1),
    .lsu_bus_clk_en          (1'b1),
    .ifu_bus_clk_en          (1'b1),
    .dbg_bus_clk_en          (1'b1),
    .dma_bus_clk_en          (1'b1),
    .timer_int               (1'b0),
    .soft_int                (1'b0),
    .core_id                 (28'b0),
    .dmi_core_enable         (1'b0),
    .dmi_uncore_enable       (1'b0),
    .dmi_uncore_rdata        (32'b0),
    .extintsrc_req           (1'b0),
    .jtag_tck                (1'b0),
    .jtag_tms                (1'b0),
    .jtag_tdi                (1'b0),
    .jtag_trst_n             (~rst_core),
    .mpc_debug_halt_req      (1'b0),
    .mpc_debug_run_req       (1'b0),
    .mpc_reset_run_req       (1'b1),
    .i_cpu_halt_req          (1'b0),
    .i_cpu_run_req           (1'b0),
    .scan_mode              (1'b0),
    .mbist_mode             (1'b0)
);

assign core_cyc = fetch_state == 2'd0 ? fetch_trans[1] : fetch_state == 2'd1;
assign core_stb = core_cyc;
assign core_we = 1'b0;
assign core_sel = 4'b1111;
assign fetch_word_addr = fetch_state == 2'd1 ? fetch_base_q + 32'd4 :
                         {fetch_addr[31:3], 3'b000};
assign core_addr = fetch_word_addr >= 32'd8 ? fetch_word_addr - 32'd8 : fetch_word_addr;
assign core_data_out = 32'b0;

`ifdef ENABLE_SECOND_MEMORY
assign data_mem_cyc = store_valid_q;
assign data_mem_stb = store_valid_q;
assign data_mem_we = store_valid_q;
assign data_mem_sel = store_sel_q;
assign data_mem_addr = store_addr_q;
assign data_mem_data_out = store_addr_q[2] ? lsu_wdata[63:32] : lsu_wdata[31:0];
`endif

endmodule
