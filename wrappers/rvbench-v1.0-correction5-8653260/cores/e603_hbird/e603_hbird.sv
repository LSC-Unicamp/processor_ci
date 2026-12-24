`timescale 1ns / 1ps

`ifndef SIMULATION
`include "processor_ci_defines.vh"
`endif

// Bus type: AXI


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

    input  logic        core_ack,      // Confirmação da transação

    output logic [2047:0] processor_ci_gpr_regs_regfile_view,
    output logic          processor_ci_regfile_write_enable,
    output logic [4:0]    processor_ci_regfile_write_addr,
    output logic [63:0]   processor_ci_regfile_write_data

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




logic        mem_arready, mem_arvalid;
logic [31:0] mem_araddr;
logic [7:0]  mem_arlen;
logic [2:0]  mem_arsize;
logic [1:0]  mem_arburst;
logic [2:0]  mem_arid;
logic        mem_rready, mem_rvalid, mem_rlast;
logic [63:0] mem_rdata;
logic [2:0]  mem_rid;

logic        read_active;
logic        read_half;
logic [31:0] read_base;
logic [7:0]  read_beat;
logic [7:0]  read_length;
logic [2:0]  read_id;
logic [31:0] read_low;
logic [31:0] read_high;

logic        mem_awready, mem_awvalid;
logic [31:0] mem_awaddr;
logic [7:0]  mem_awlen;
logic [2:0]  mem_awsize;
logic [1:0]  mem_awburst;
logic [2:0]  mem_awid;
logic        mem_wready, mem_wvalid;
logic [63:0] mem_wdata;
logic [7:0]  mem_wstrb;
logic        mem_wlast;
logic        mem_bready, mem_bvalid;
logic [2:0]  mem_bid;

logic        write_addr_valid;
logic [31:0] write_base;
logic [7:0]  write_length;
logic [7:0]  write_beat;
logic [2:0]  write_size;
logic [2:0]  write_id;
logic        write_data_valid;
logic [63:0] write_data;
logic [7:0]  write_strb;
logic        write_last;
logic        write_half;
logic        write_half_enabled;

assign mem_arready = !read_active && !mem_rvalid;
assign core_cyc = read_active;
assign core_stb = read_active;
assign core_we = 1'b0;
assign core_sel = 4'b1111;
assign core_data_out = 32'b0;
assign core_addr = read_base + {read_beat, 3'b000} + (read_half ? 32'd4 : 32'd0);
assign mem_rdata = {read_high, read_low};
assign mem_rid = read_id;

// AXI writes use independent address and data channels. Buffer one address
// and one 64-bit beat, then present its enabled 32-bit halves to RV-Bench's
// data-memory port. This keeps the wrapper protocol-correct even when AW and W
// arrive in different cycles.
assign mem_awready = !write_addr_valid && !mem_bvalid;
assign mem_wready = write_addr_valid && !write_data_valid && !mem_bvalid;
assign write_half_enabled = write_half ? |write_strb[7:4] : |write_strb[3:0];
assign data_mem_cyc = write_addr_valid && write_data_valid && write_half_enabled;
assign data_mem_stb = data_mem_cyc;
assign data_mem_we = data_mem_cyc;
assign data_mem_sel = write_half ? write_strb[7:4] : write_strb[3:0];
// AWADDR is already the byte address for narrow transfers. The upper strobe
// nibble selects lanes 4..7 of WDATA but must not shift a 32-bit AWADDR again.
// Only split a full 64-bit beat into base and base+4 transactions.
assign data_mem_addr = write_base + (write_beat << write_size)
                     + ((write_size == 3 && write_half) ? 32'd4 : 32'd0);
assign data_mem_data_out = write_half ? write_data[63:32] : write_data[31:0];

always_ff @(posedge clk_core) begin
    if (rst_core) begin
        read_active <= 1'b0;
        read_half <= 1'b0;
        read_base <= 32'b0;
        read_beat <= 8'b0;
        read_length <= 8'b0;
        read_id <= 3'b0;
        read_low <= 32'b0;
        read_high <= 32'b0;
        mem_rvalid <= 1'b0;
        mem_rlast <= 1'b0;
        write_addr_valid <= 1'b0;
        write_base <= 32'b0;
        write_length <= 8'b0;
        write_beat <= 8'b0;
        write_size <= 3'b0;
        write_id <= 3'b0;
        write_data_valid <= 1'b0;
        write_data <= 64'b0;
        write_strb <= 8'b0;
        write_last <= 1'b0;
        write_half <= 1'b0;
        mem_bvalid <= 1'b0;
        mem_bid <= 3'b0;
    end else begin
        if (mem_arvalid && mem_arready) begin
            read_active <= 1'b1;
            read_half <= 1'b0;
            read_base <= mem_araddr;
            read_beat <= 8'b0;
            read_length <= mem_arlen;
            read_id <= mem_arid;
        end

        if (read_active && _core_ack) begin
            if (!read_half) begin
                read_low <= _core_data_in;
                read_half <= 1'b1;
            end else begin
                read_high <= _core_data_in;
                read_active <= 1'b0;
                mem_rvalid <= 1'b1;
                mem_rlast <= (read_beat == read_length);
            end
        end

        if (mem_rvalid && mem_rready) begin
            mem_rvalid <= 1'b0;
            if (read_beat != read_length) begin
                read_beat <= read_beat + 8'd1;
                read_half <= 1'b0;
                read_active <= 1'b1;
            end
        end

        if (mem_awvalid && mem_awready) begin
            write_addr_valid <= 1'b1;
            write_base <= mem_awaddr;
            write_length <= mem_awlen;
            write_beat <= 8'b0;
            write_size <= mem_awsize;
            write_id <= mem_awid;
        end

        if (mem_wvalid && mem_wready) begin
            write_data_valid <= 1'b1;
            write_data <= mem_wdata;
            write_strb <= mem_wstrb;
            write_last <= mem_wlast;
            write_half <= 1'b0;
        end

        if (write_addr_valid && write_data_valid
                && (!write_half_enabled || _data_mem_ack)) begin
            if (!write_half && |write_strb[7:4]) begin
                write_half <= 1'b1;
            end else begin
                write_data_valid <= 1'b0;
                write_half <= 1'b0;
                if (write_last || write_beat == write_length) begin
                    write_addr_valid <= 1'b0;
                    mem_bvalid <= 1'b1;
                    mem_bid <= write_id;
                end else begin
                    write_beat <= write_beat + 8'd1;
                end
            end
        end

        if (mem_bvalid && mem_bready)
            mem_bvalid <= 1'b0;
    end
end


e603_core_rams Processor (
    .jtag_TCK                (0),
    .jtag_TMS_in             (0),
    .jtag_TDI                (0),
    .jtag_TDO                (),
    .jtag_DRV_TDO            (),
    .jtag_TMS_out            (),
    .jtag_DRV_TMS            (),
    .jtag_BK_TMS             (),
    .jtag_dwen               (),
    .jtag_dwbypass           (0),
    .i_dbg_stop              (0),
    .override_dm_sleep       (0),
    .hart_halted             (),
    .dbg_stoptime            (),
    .mem_arready             (mem_arready),
    .mem_arvalid             (mem_arvalid),
    .mem_araddr              (mem_araddr),
    .mem_arlen               (mem_arlen),
    .mem_arsize              (mem_arsize),
    .mem_arburst             (mem_arburst),
    .mem_arlock              (),
    .mem_arcache             (),
    .mem_arprot              (),
    .mem_arid                (mem_arid),
    .mem_awready             (mem_awready),
    .mem_awvalid             (mem_awvalid),
    .mem_awaddr              (mem_awaddr),
    .mem_awlen               (mem_awlen),
    .mem_awsize              (mem_awsize),
    .mem_awburst             (),
    .mem_awlock              (),
    .mem_awcache             (),
    .mem_awprot              (),
    .mem_awid                (mem_awid),
    .mem_wready              (mem_wready),
    .mem_wvalid              (mem_wvalid),
    .mem_wdata               (mem_wdata),
    .mem_wstrb               (mem_wstrb),
    .mem_wlast               (mem_wlast),
    .mem_rready              (mem_rready),
    .mem_rvalid              (mem_rvalid),
    .mem_rdata               (mem_rdata),
    .mem_rresp               (2'b00),
    .mem_rlast               (mem_rlast),
    .mem_rid                 (mem_rid),
    .mem_bready              (mem_bready),
    .mem_bvalid              (mem_bvalid),
    .mem_bresp               (2'b00),
    .mem_bid                 (mem_bid),
    .mem_clk_en              (1'b1),
    .tx_evt                  (),
    .rx_evt                  (0),
    .hart_id                 (0),
    .reset_vector            (40'b0),
    .core_wfi_mode           (),
    .core_sleep_value        (),
    .nice_mem_holdup         (0),
    .nice_req_valid          (),
    .nice_req_ready          (0),
    .nice_req_instr          (),
    .nice_req_rs1            (),
    .nice_req_rs2            (),
    .nice_req_mmode          (),
    .nice_req_smode          (),
    .nice_rsp_1cyc_type      (0),
    .nice_rsp_1cyc_dat       (0),
    .nice_rsp_multicyc_valid (1'b0),
    .nice_rsp_multicyc_ready (),
    .nice_rsp_multicyc_dat   (0),
    .nice_rsp_multicyc_err   (0),
    .nice_icb_cmd_valid      (1'b0),
    .nice_icb_cmd_ready      (),
    .nice_icb_cmd_addr       (0),
    .nice_icb_cmd_read       (0),
    .nice_icb_cmd_wdata      (0),
    .nice_icb_cmd_wmask      (0),
    .nice_icb_cmd_size       (0),
    .nice_icb_cmd_mmode      (0),
    .nice_icb_cmd_smode      (0),
    .nice_icb_rsp_valid      (),
    .nice_icb_rsp_ready      (0),
    .nice_icb_rsp_rdata      (),
    .nice_icb_rsp_err        (),
    .dbg_toggle_a            (0),
    .dcache_disable_init     (1'b1),
    .icache_disable_init     (1'b1),
    .mmu_tlb_disable_init    (0),
    .sysrstreq               (),
    .mtime_toggle_a          (0),
    .nmi                     (0),
    .irq_i                   (0),
    .i0_trace_ivalid         (),
    .i0_trace_iexception     (),
    .i0_trace_interrupt      (),
    .i0_trace_cause          (),
    .i0_trace_tval           (),
    .i0_trace_iaddr          (),
    .i0_trace_instr          (),
    .i0_trace_priv           (),
    .i0_trace_bjp_taken      (),
    .i0_trace_dmode          (),
    .i0_trace_cmt_ena        (),
    .core_clk_aon            (clk_core),
    .clkgate_bypass          (1'b1),
    .stop_on_reset           (1'b0),
    .core_reset_n            (~rst_core),
    .por_reset_n             (~rst_core),
    .reset_bypass            (1'b0)
);

// assign mappings

assign processor_ci_gpr_regs_regfile_view = {
    Processor.u_core.u_core.u_ucore.u_exu.vz5ownb_333[31],
    Processor.u_core.u_core.u_ucore.u_exu.vz5ownb_333[30],
    Processor.u_core.u_core.u_ucore.u_exu.vz5ownb_333[29],
    Processor.u_core.u_core.u_ucore.u_exu.vz5ownb_333[28],
    Processor.u_core.u_core.u_ucore.u_exu.vz5ownb_333[27],
    Processor.u_core.u_core.u_ucore.u_exu.vz5ownb_333[26],
    Processor.u_core.u_core.u_ucore.u_exu.vz5ownb_333[25],
    Processor.u_core.u_core.u_ucore.u_exu.vz5ownb_333[24],
    Processor.u_core.u_core.u_ucore.u_exu.vz5ownb_333[23],
    Processor.u_core.u_core.u_ucore.u_exu.vz5ownb_333[22],
    Processor.u_core.u_core.u_ucore.u_exu.vz5ownb_333[21],
    Processor.u_core.u_core.u_ucore.u_exu.vz5ownb_333[20],
    Processor.u_core.u_core.u_ucore.u_exu.vz5ownb_333[19],
    Processor.u_core.u_core.u_ucore.u_exu.vz5ownb_333[18],
    Processor.u_core.u_core.u_ucore.u_exu.vz5ownb_333[17],
    Processor.u_core.u_core.u_ucore.u_exu.vz5ownb_333[16],
    Processor.u_core.u_core.u_ucore.u_exu.vz5ownb_333[15],
    Processor.u_core.u_core.u_ucore.u_exu.vz5ownb_333[14],
    Processor.u_core.u_core.u_ucore.u_exu.vz5ownb_333[13],
    Processor.u_core.u_core.u_ucore.u_exu.vz5ownb_333[12],
    Processor.u_core.u_core.u_ucore.u_exu.vz5ownb_333[11],
    Processor.u_core.u_core.u_ucore.u_exu.vz5ownb_333[10],
    Processor.u_core.u_core.u_ucore.u_exu.vz5ownb_333[9],
    Processor.u_core.u_core.u_ucore.u_exu.vz5ownb_333[8],
    Processor.u_core.u_core.u_ucore.u_exu.vz5ownb_333[7],
    Processor.u_core.u_core.u_ucore.u_exu.vz5ownb_333[6],
    Processor.u_core.u_core.u_ucore.u_exu.vz5ownb_333[5],
    Processor.u_core.u_core.u_ucore.u_exu.vz5ownb_333[4],
    Processor.u_core.u_core.u_ucore.u_exu.vz5ownb_333[3],
    Processor.u_core.u_core.u_ucore.u_exu.vz5ownb_333[2],
    Processor.u_core.u_core.u_ucore.u_exu.vz5ownb_333[1],
    Processor.u_core.u_core.u_ucore.u_exu.vz5ownb_333[0]
};

// The integer bank has two active writeback ports.  Present their effective
// write as one interface; port 3 wins if both ports target the same cycle,
// matching the bank's generated data mux priority.
assign processor_ci_regfile_write_enable =
    Processor.u_core.u_core.u_ucore.u_exu.rf_wbck_ena1 |
    Processor.u_core.u_core.u_ucore.u_exu.rf_wbck_ena3;
assign processor_ci_regfile_write_addr =
    Processor.u_core.u_core.u_ucore.u_exu.rf_wbck_ena3
        ? Processor.u_core.u_core.u_ucore.u_exu.rf_wbck_rdidx3
        : Processor.u_core.u_core.u_ucore.u_exu.rf_wbck_rdidx1;
assign processor_ci_regfile_write_data =
    Processor.u_core.u_core.u_ucore.u_exu.rf_wbck_ena3
        ? Processor.u_core.u_core.u_ucore.u_exu.rf_wbck_wdat3
        : Processor.u_core.u_core.u_ucore.u_exu.rf_wbck_wdat1;


endmodule
