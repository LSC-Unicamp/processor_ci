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

// CVA6 uses a 64-bit AXI port. The validation memory is 32 bits wide.
`include "axi/typedef.svh"
localparam config_pkg::cva6_cfg_t Cfg = cva6_config_pkg::cva6_cfg;
typedef logic [Cfg.AxiAddrWidth-1:0] axi_addr_t;
typedef logic [Cfg.AxiIdWidth-1:0] axi_id_t;
typedef logic [Cfg.AxiDataWidth-1:0] axi_data_t;
typedef logic [Cfg.AxiDataWidth/8-1:0] axi_strb_t;
typedef logic [Cfg.AxiUserWidth-1:0] axi_user_t;
`AXI_TYPEDEF_ALL(cva6_axi, axi_addr_t, axi_id_t, axi_data_t, axi_strb_t, axi_user_t)

cva6_axi_req_t noc_req;
cva6_axi_resp_t noc_resp;
cva6 #(
    .noc_req_t(cva6_axi_req_t),
    .noc_resp_t(cva6_axi_resp_t),
    .axi_ar_chan_t(cva6_axi_ar_chan_t),
    .axi_aw_chan_t(cva6_axi_aw_chan_t),
    .axi_w_chan_t(cva6_axi_w_chan_t),
    .b_chan_t(cva6_axi_b_chan_t),
    .r_chan_t(cva6_axi_r_chan_t)
) Processor (
    .clk_i(clk_core),
    .rst_ni(~rst_core),
    .boot_addr_i('0),
    .hart_id_i('0),
    .irq_i('0),
    .ipi_i(1'b0),
    .time_irq_i(1'b0),
    .debug_req_i(1'b0),
    .clic_irq_valid_i(1'b0),
    .clic_irq_id_i('0),
    .clic_irq_level_i('0),
    .clic_irq_priv_i(riscv::PRIV_LVL_M),
    .clic_irq_shv_i(1'b0),
    .clic_irq_ready_o(),
    .clic_kill_req_i(1'b0),
    .clic_kill_ack_o(),
    .rvfi_probes_o(),
    .cvxif_req_o(),
    .cvxif_resp_i('0),
    .noc_req_o(noc_req),
    .noc_resp_i(noc_resp)
);

typedef enum logic [3:0] {
    Idle, ReadLo, ReadHi, ReadResp, WaitWrite,
    WriteLo, WriteHi, WriteResp
} state_t;
state_t state;
logic [63:0] base_addr;
logic [7:0] burst_len, beat;
logic [2:0] burst_size;
logic [1:0] burst_type;
logic [Cfg.AxiIdWidth-1:0] txn_id;
logic [63:0] read_data, write_data;
logic [7:0] write_strb;
logic write_last;

function automatic logic [63:0] beat_addr(
    input logic [63:0] base,
    input logic [7:0] len,
    input logic [7:0] index,
    input logic [2:0] size,
    input logic [1:0] burst
);
    logic [63:0] offset, wrap_mask;
    begin
        offset = 64'(index) << size;
        wrap_mask = (64'(len) + 64'd1) << size;
        wrap_mask = wrap_mask - 64'd1;
        case (burst)
            2'b01: beat_addr = base + offset;
            2'b10: beat_addr = (base & ~wrap_mask) | ((base + offset) & wrap_mask);
            default: beat_addr = base;
        endcase
    end
endfunction

wire [63:0] current_addr = beat_addr(base_addr, burst_len, beat, burst_size, burst_type);
assign core_cyc = state == ReadLo || state == ReadHi ||
                  state == WriteLo || state == WriteHi;
assign core_stb = core_cyc;
assign core_we = state == WriteLo || state == WriteHi;
// AXI byte lanes refer to an aligned 64-bit word even for a 32-bit access
// whose AWADDR points at the upper half (the signature store is at 0x3c).
assign core_addr = (current_addr[31:0] & 32'hfffffff8) +
                   ((state == ReadHi || state == WriteHi) ? 32'd4 : 32'd0);
assign core_data_out = state == WriteHi ? write_data[63:32] : write_data[31:0];
assign core_sel = state == WriteHi ? write_strb[7:4] : write_strb[3:0];

always_comb begin
    noc_resp = '0;
    noc_resp.ar_ready = state == Idle && !noc_req.aw_valid;
    noc_resp.aw_ready = state == Idle;
    noc_resp.w_ready = state == WaitWrite;
    noc_resp.r_valid = state == ReadResp;
    noc_resp.r.id = txn_id;
    noc_resp.r.data = read_data;
    noc_resp.r.resp = axi_pkg::RESP_OKAY;
    noc_resp.r.last = beat == burst_len;
    noc_resp.b_valid = state == WriteResp;
    noc_resp.b.id = txn_id;
    noc_resp.b.resp = axi_pkg::RESP_OKAY;
end

always_ff @(posedge clk_core) begin
    if (rst_core) begin
        state <= Idle;
        base_addr <= '0;
        burst_len <= '0;
        beat <= '0;
        burst_size <= '0;
        burst_type <= '0;
        txn_id <= '0;
        read_data <= '0;
        write_data <= '0;
        write_strb <= '0;
        write_last <= 1'b0;
    end else begin
        case (state)
            Idle: if (noc_req.aw_valid) begin
                base_addr <= noc_req.aw.addr;
                burst_len <= noc_req.aw.len;
                burst_size <= noc_req.aw.size;
                burst_type <= noc_req.aw.burst;
                txn_id <= noc_req.aw.id;
                beat <= '0;
                state <= WaitWrite;
            end else if (noc_req.ar_valid) begin
                base_addr <= noc_req.ar.addr;
                burst_len <= noc_req.ar.len;
                burst_size <= noc_req.ar.size;
                burst_type <= noc_req.ar.burst;
                txn_id <= noc_req.ar.id;
                beat <= '0;
                state <= ReadLo;
            end
            ReadLo: if (_core_ack) begin
                read_data[31:0] <= _core_data_in;
                state <= ReadHi;
            end
            ReadHi: if (_core_ack) begin
                read_data[63:32] <= _core_data_in;
                state <= ReadResp;
            end
            ReadResp: if (noc_req.r_ready) begin
                if (beat == burst_len) state <= Idle;
                else begin
                    beat <= beat + 1'b1;
                    state <= ReadLo;
                end
            end
            WaitWrite: if (noc_req.w_valid) begin
                write_data <= noc_req.w.data;
                write_strb <= noc_req.w.strb;
                write_last <= noc_req.w.last;
                if (|noc_req.w.strb[3:0]) state <= WriteLo;
                else if (|noc_req.w.strb[7:4]) state <= WriteHi;
                else if (noc_req.w.last) state <= WriteResp;
                else begin beat <= beat + 1'b1; state <= WaitWrite; end
            end
            WriteLo: if (_core_ack) begin
                if (|write_strb[7:4]) state <= WriteHi;
                else if (write_last) state <= WriteResp;
                else begin beat <= beat + 1'b1; state <= WaitWrite; end
            end
            WriteHi: if (_core_ack) begin
                if (write_last) state <= WriteResp;
                else begin beat <= beat + 1'b1; state <= WaitWrite; end
            end
            WriteResp: if (noc_req.b_ready) state <= Idle;
            default: state <= Idle;
        endcase
    end
end

endmodule
