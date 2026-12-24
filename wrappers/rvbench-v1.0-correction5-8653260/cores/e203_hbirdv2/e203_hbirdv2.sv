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





logic data_mem_read;
logic [3:0] data_mem_wmask;
logic data_mem_req_valid;
logic core_rsp_valid_q;
logic [63:0] core_rsp_data_q;
logic data_mem_rsp_valid_q;
logic [31:0] data_mem_rsp_data_q;
logic mem_unused_valid;
logic [31:0] mem_unused_addr;
logic mem_unused_read;
logic [31:0] mem_unused_wdata;
logic [3:0] mem_unused_wmask;
logic [1:0] mem_unused_burst;
logic [1:0] mem_unused_beat;
logic lsu2itcm_valid;
logic [15:0] lsu2itcm_addr;
logic lsu2itcm_read;
logic [31:0] lsu2itcm_wdata;
logic [3:0] lsu2itcm_wmask;
logic lsu2dtcm_unused_valid;
logic [15:0] lsu2dtcm_unused_addr;
logic lsu2dtcm_unused_read;
logic [31:0] lsu2dtcm_unused_wdata;
logic [3:0] lsu2dtcm_unused_wmask;

`ifdef SIMULATION
logic [31:0] sim_program [0:1023];

initial begin
    string rvbench_memory_hex_file;
    if (!$value$plusargs("MEMORY_HEX=%s", rvbench_memory_hex_file))
        $fatal(1, "MEMORY_HEX plusarg is required for verification memory");
    $readmemh(rvbench_memory_hex_file, sim_program);
end

always_ff @(posedge clk_core) begin
    if (imem_prog_we)
        sim_program[imem_prog_addr[11:2]] <= imem_prog_data;
end

function automatic logic [7:0] program_byte(input logic [31:0] addr);
    logic [31:0] word;
    begin
        word = sim_program[addr[11:2]];
        case (addr[1:0])
            2'b00: program_byte = word[7:0];
            2'b01: program_byte = word[15:8];
            2'b10: program_byte = word[23:16];
            default: program_byte = word[31:24];
        endcase
    end
endfunction

function automatic logic [63:0] itcm_fetch_line(input logic [31:0] addr);
    logic [31:0] fetch_base;
    logic [31:0] fetch_next;
    logic [31:0] fetch_word_lo;
    logic [31:0] fetch_word_hi;
    begin
        fetch_base = {addr[31:3], 3'b000};
        fetch_next = fetch_base + 32'd4;
        fetch_word_lo = sim_program[fetch_base[11:2]];
        fetch_word_hi = sim_program[fetch_next[11:2]];
        itcm_fetch_line = {fetch_word_hi, fetch_word_lo};
    end
endfunction
`endif

always_ff @(posedge clk_core) begin
    if (rst_core) begin
        core_rsp_valid_q <= 1'b0;
        core_rsp_data_q <= 64'b0;
        data_mem_rsp_valid_q <= 1'b0;
        data_mem_rsp_data_q <= 32'b0;
    end else begin
        core_rsp_valid_q <= core_stb && _core_ack;
        if (core_stb && _core_ack) begin
`ifdef SIMULATION
            core_rsp_data_q <= itcm_fetch_line(core_addr);
`else
            core_rsp_data_q <= _core_data_in;
`endif
        end

        data_mem_rsp_valid_q <= data_mem_req_valid && _data_mem_ack;
        if (data_mem_req_valid && data_mem_read && _data_mem_ack) begin
            data_mem_rsp_data_q <= _data_mem_data_in;
        end
    end
end

e203_core Processor (
    .inspect_pc               (),
    .core_wfi                 (),
    .tm_stop                  (),
    .core_cgstop              (),
    .tcm_cgstop               (),
    .pc_rtvec                 (0),
    .core_mhartid             (0),
    .dbg_irq_r                (0),
    .lcl_irq_r                (0),
    .evt_r                    (0),
    .ext_irq_r                (0),
    .sft_irq_r                (0),
    .tmr_irq_r                (0),
    .wr_dcsr_ena              (),
    .wr_dpc_ena               (),
    .wr_dscratch_ena          (),
    .wr_csr_nxt               (),
    .dcsr_r                   (0),
    .dpc_r                    (0),
    .dscratch_r               (0),
    .cmt_dpc                  (),
    .cmt_dpc_ena              (),
    .cmt_dcause               (),
    .cmt_dcause_ena           (),
    .dbg_mode                 (0),
    .dbg_halt_r               (0),
    .dbg_step_r               (0),
    .dbg_ebreakm_r            (0),
    .dbg_stopcycle            (0),
    .itcm_region_indic        (0),
    .ifu2itcm_holdup          (0),
    .ifu2itcm_icb_cmd_valid   (core_stb),
    .ifu2itcm_icb_cmd_ready   (1'b1),
    .ifu2itcm_icb_cmd_addr    (core_addr),
    .ifu2itcm_icb_rsp_valid   (core_rsp_valid_q),
    .ifu2itcm_icb_rsp_ready   (),
    .ifu2itcm_icb_rsp_err     (0),
    .ifu2itcm_icb_rsp_rdata   (core_rsp_data_q),
    .ppi_region_indic         (0),
    .ppi_icb_enable           (0),
    .ppi_icb_cmd_valid        (),
    .ppi_icb_cmd_ready        (0),
    .ppi_icb_cmd_addr         (),
    .ppi_icb_cmd_read         (),
    .ppi_icb_cmd_wdata        (),
    .ppi_icb_cmd_wmask        (),
    .ppi_icb_cmd_lock         (),
    .ppi_icb_cmd_excl         (),
    .ppi_icb_cmd_size         (),
    .ppi_icb_rsp_valid        (1),
    .ppi_icb_rsp_ready        (),
    .ppi_icb_rsp_err          (0),
    .ppi_icb_rsp_excl_ok      (0),
    .ppi_icb_rsp_rdata        (0),
    .clint_region_indic       (0),
    .clint_icb_enable         (0),
    .clint_icb_cmd_valid      (),
    .clint_icb_cmd_ready      (0),
    .clint_icb_cmd_addr       (),
    .clint_icb_cmd_read       (),
    .clint_icb_cmd_wdata      (),
    .clint_icb_cmd_wmask      (),
    .clint_icb_cmd_lock       (),
    .clint_icb_cmd_excl       (),
    .clint_icb_cmd_size       (),
    .clint_icb_rsp_valid      (1),
    .clint_icb_rsp_ready      (),
    .clint_icb_rsp_err        (0),
    .clint_icb_rsp_excl_ok    (0),
    .clint_icb_rsp_rdata      (0),
    .plic_region_indic        (0),
    .plic_icb_enable          (0),
    .plic_icb_cmd_valid       (),
    .plic_icb_cmd_ready       (0),
    .plic_icb_cmd_addr        (),
    .plic_icb_cmd_read        (),
    .plic_icb_cmd_wdata       (),
    .plic_icb_cmd_wmask       (),
    .plic_icb_cmd_lock        (),
    .plic_icb_cmd_excl        (),
    .plic_icb_cmd_size        (),
    .plic_icb_rsp_valid       (1),
    .plic_icb_rsp_ready       (),
    .plic_icb_rsp_err         (0),
    .plic_icb_rsp_excl_ok     (0),
    .plic_icb_rsp_rdata       (0),
    .fio_region_indic         (0),
    .fio_icb_enable           (0),
    .fio_icb_cmd_valid        (),
    .fio_icb_cmd_ready        (0),
    .fio_icb_cmd_addr         (),
    .fio_icb_cmd_read         (),
    .fio_icb_cmd_wdata        (),
    .fio_icb_cmd_wmask        (),
    .fio_icb_cmd_lock         (),
    .fio_icb_cmd_excl         (),
    .fio_icb_cmd_size         (),
    .fio_icb_rsp_valid        (1),
    .fio_icb_rsp_ready        (),
    .fio_icb_rsp_err          (0),
    .fio_icb_rsp_excl_ok      (0),
    .fio_icb_rsp_rdata        (0),
    .mem_icb_enable           (0),
    .mem_icb_cmd_valid        (mem_unused_valid),
    .mem_icb_cmd_ready        (1'b1),
    .mem_icb_cmd_addr         (mem_unused_addr),
    .mem_icb_cmd_read         (mem_unused_read),
    .mem_icb_cmd_wdata        (mem_unused_wdata),
    .mem_icb_cmd_wmask        (mem_unused_wmask),
    .mem_icb_cmd_lock         (),
    .mem_icb_cmd_excl         (),
    .mem_icb_cmd_size         (),
    .mem_icb_cmd_burst        (mem_unused_burst),
    .mem_icb_cmd_beat         (mem_unused_beat),
    .mem_icb_rsp_valid        (1'b0),
    .mem_icb_rsp_ready        (),
    .mem_icb_rsp_err          (0),
    .mem_icb_rsp_excl_ok      (0),
    .mem_icb_rsp_rdata        (_data_mem_data_in),
    .lsu2itcm_icb_cmd_valid   (lsu2itcm_valid),
    .lsu2itcm_icb_cmd_ready   (1'b1),
    .lsu2itcm_icb_cmd_addr    (lsu2itcm_addr),
    .lsu2itcm_icb_cmd_read    (lsu2itcm_read),
    .lsu2itcm_icb_cmd_wdata   (lsu2itcm_wdata),
    .lsu2itcm_icb_cmd_wmask   (lsu2itcm_wmask),
    .lsu2itcm_icb_cmd_lock    (),
    .lsu2itcm_icb_cmd_excl    (),
    .lsu2itcm_icb_cmd_size    (),
    .lsu2itcm_icb_rsp_valid   (data_mem_rsp_valid_q),
    .lsu2itcm_icb_rsp_ready   (),
    .lsu2itcm_icb_rsp_err     (0),
    .lsu2itcm_icb_rsp_excl_ok (0),
    .lsu2itcm_icb_rsp_rdata   (data_mem_rsp_data_q),
    .dtcm_region_indic        (0),
    .lsu2dtcm_icb_cmd_valid   (lsu2dtcm_unused_valid),
    .lsu2dtcm_icb_cmd_ready   (1'b1),
    .lsu2dtcm_icb_cmd_addr    (lsu2dtcm_unused_addr),
    .lsu2dtcm_icb_cmd_read    (lsu2dtcm_unused_read),
    .lsu2dtcm_icb_cmd_wdata   (lsu2dtcm_unused_wdata),
    .lsu2dtcm_icb_cmd_wmask   (lsu2dtcm_unused_wmask),
    .lsu2dtcm_icb_cmd_lock    (),
    .lsu2dtcm_icb_cmd_excl    (),
    .lsu2dtcm_icb_cmd_size    (),
    .lsu2dtcm_icb_rsp_valid   (1'b0),
    .lsu2dtcm_icb_rsp_ready   (),
    .lsu2dtcm_icb_rsp_err     (0),
    .lsu2dtcm_icb_rsp_excl_ok (0),
    .lsu2dtcm_icb_rsp_rdata   (32'b0),
    .nice_mem_holdup          (0),
    .nice_req_valid           (),
    .nice_req_ready           (0),
    .nice_req_inst            (),
    .nice_req_rs1             (),
    .nice_req_rs2             (),
    .nice_rsp_multicyc_valid  (1),
    .nice_rsp_multicyc_ready  (),
    .nice_rsp_multicyc_dat    (0),
    .nice_rsp_multicyc_err    (0),
    .nice_icb_cmd_valid       (1),
    .nice_icb_cmd_ready       (),
    .nice_icb_cmd_addr        (0),
    .nice_icb_cmd_read        (0),
    .nice_icb_cmd_wdata       (0),
    .nice_icb_cmd_size        (0),
    .nice_icb_rsp_valid       (),
    .nice_icb_rsp_ready       (0),
    .nice_icb_rsp_rdata       (),
    .nice_icb_rsp_err         (),
    .exu_active               (),
    .ifu_active               (),
    .lsu_active               (),
    .biu_active               (),
    .clk_core_ifu             (clk_core),
    .clk_core_exu             (clk_core),
    .clk_core_lsu             (clk_core),
    .clk_core_biu             (clk_core),
    .clk_aon                  (clk_core),
    .test_mode                (0),
    .rst_n                    (~rst_core)
);

// assign mappings

assign core_data_out = 0;
assign core_we = 0;
`ifdef SIMULATION
assign data_mem_stb = Processor.agu_icb_cmd_valid && !Processor.agu_icb_cmd_read && (|Processor.agu_icb_cmd_wmask);
assign data_mem_addr = Processor.agu_icb_cmd_addr;
assign data_mem_data_out = Processor.agu_icb_cmd_wdata;
assign data_mem_read = Processor.agu_icb_cmd_read;
assign data_mem_wmask = Processor.agu_icb_cmd_wmask;
`else
assign data_mem_stb = lsu2itcm_valid;
assign data_mem_addr = lsu2itcm_addr;
assign data_mem_data_out = lsu2itcm_wdata;
assign data_mem_read = lsu2itcm_read;
assign data_mem_wmask = lsu2itcm_wmask;
`endif
assign data_mem_req_valid = data_mem_stb && (data_mem_read || (|data_mem_wmask)) && !rst_core;
assign data_mem_we = data_mem_req_valid && !data_mem_read;
assign data_mem_cyc = data_mem_req_valid;
assign core_cyc = core_stb;
assign core_sel = 4'b1111;
assign data_mem_sel = data_mem_wmask;

`ifdef E203_DEBUG
always_ff @(posedge clk_core) begin
    if (!rst_core && (core_stb || data_mem_stb || data_mem_req_valid)) begin
        $display("E203DBG pc=%h ifu=%0b iaddr=%h rspv=%0b iline=%h agu=%0b agur=%0b aguaddr=%h arbt=%0b itcmv=%0b biuv=%0b dstb=%0b dreq=%0b dread=%0b dmask=%h dwe=%0b daddr=%h dwdata=%h dack=%0b",
                 Processor.inspect_pc, core_stb, core_addr, core_rsp_valid_q, core_rsp_data_q,
                 Processor.agu_icb_cmd_valid, Processor.agu_icb_cmd_ready, Processor.agu_icb_cmd_addr,
                 Processor.u_e203_lsu.u_e203_lsu_ctrl.arbt_icb_cmd_valid,
                 Processor.u_e203_lsu.u_e203_lsu_ctrl.itcm_icb_cmd_valid,
                 Processor.u_e203_lsu.u_e203_lsu_ctrl.biu_icb_cmd_valid,
                 data_mem_stb, data_mem_req_valid, data_mem_read, data_mem_wmask,
                 data_mem_we, data_mem_addr, data_mem_data_out, _data_mem_ack);
    end
end
`endif

endmodule
