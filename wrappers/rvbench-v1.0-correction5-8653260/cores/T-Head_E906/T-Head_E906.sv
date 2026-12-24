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

// Route the low test address range through IAHBL. Its read and write phases
// share the validation memory.
wire [31:0] instr_addr, instr_wdata, data_addr, data_wdata;
wire [1:0] instr_trans, data_trans;
wire [2:0] instr_size, data_size;
wire instr_write, data_write;
reg [31:0] write_addr_q;
reg [3:0] write_sel_q;
reg write_valid_q;

always_ff @(posedge clk_core) begin
    if (rst_core) begin
        write_valid_q <= 1'b0;
        write_addr_q <= 32'b0;
        write_sel_q <= 4'b0;
    end else begin
        write_valid_q <= instr_trans[1] && instr_write;
        if (instr_trans[1] && instr_write) begin
            write_addr_q <= instr_addr;
            write_sel_q <= instr_size == 3'd0 ? (4'b0001 << instr_addr[1:0]) :
                          instr_size == 3'd1 ? (4'b0011 << {instr_addr[1], 1'b0}) : 4'b1111;
        end
    end
end

pa_core_top Processor (
    .forever_cpuclk             (clk_core),
    .sys_apb_clk                (clk_core),
    .cpurst_b                   (~rst_core),
    .sys_apb_rst_b              (~rst_core),
    .clk_en_f                   (1'b1),
    .pad_yy_icg_scan_en         (1'b1),
    .pad_cpu_rst_addr           (32'b0),
    .pad_bmu_iahbl_base         (12'b0),
    .pad_bmu_iahbl_mask         (12'b0),
    .pad_bmu_dahbl_base         (12'hfff),
    .pad_bmu_dahbl_mask         (12'hfff),
    .pad_cpu_tcip_base          (32'hf0000000),
    .pad_iahbl_hrdata           (_core_data_in),
    .pad_iahbl_hready           (1'b1),
    .pad_iahbl_hresp            (1'b0),
    .iahbl_pad_haddr            (instr_addr),
    .iahbl_pad_htrans           (instr_trans),
    .iahbl_pad_hsize            (instr_size),
    .iahbl_pad_hwrite           (instr_write),
    .iahbl_pad_hwdata           (instr_wdata),
    .pad_dahbl_hrdata           (32'b0),
    .pad_dahbl_hready           (1'b1),
    .pad_dahbl_hresp            (1'b0),
    .dahbl_pad_haddr            (data_addr),
    .dahbl_pad_htrans           (data_trans),
    .dahbl_pad_hsize            (data_size),
    .dahbl_pad_hwrite           (data_write),
    .dahbl_pad_hwdata           (data_wdata),
    .pad_biu_hrdata             (32'b0),
    .pad_biu_hready             (1'b1),
    .pad_biu_hresp              (1'b0),
    .pad_cpu_ext_int_b          (1'b1),
    .pad_cpu_nmi                (1'b0),
    .pad_cpu_sys_cnt            (64'b0),
    .tdt_dm_dtu_ack_havereset   (1'b0),
    .tdt_dm_dtu_halt_on_reset   (1'b0),
    .tdt_dm_dtu_halt_req        (1'b0),
    .tdt_dm_dtu_async_halt_req  (1'b0),
    .tdt_dm_dtu_resume_req      (1'b0)
);

assign core_cyc = instr_trans[1] || write_valid_q;
assign core_stb = core_cyc;
assign core_we = write_valid_q;
assign core_sel = write_valid_q ? write_sel_q : 4'b1111;
assign core_addr = write_valid_q ? write_addr_q :
                   instr_addr >= 32'd4 ? instr_addr - 32'd4 : instr_addr;
assign core_data_out = instr_wdata;

endmodule
