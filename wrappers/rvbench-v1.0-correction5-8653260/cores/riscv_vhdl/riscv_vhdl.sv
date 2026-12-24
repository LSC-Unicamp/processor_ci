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

logic [river_cfg_pkg::MemopType_Total-1:0] o_req_data_type;
logic ic_req_valid, ic_req_ready, ic_resp_valid, ic_resp_ready;
logic [63:0] ic_req_addr, ic_resp_addr, ic_resp_data;
logic dc_req_valid, dc_req_ready, dc_resp_valid, dc_resp_ready;
logic [63:0] dc_req_addr, dc_req_data, dc_resp_addr, dc_resp_data;
logic [7:0] dc_req_strobe;

rv64_word_bridge #(.ALIGN_TO_EIGHT(1'b0)) instruction_bridge (
    .clk(clk_core), .reset(rst_core),
    .req_valid(ic_req_valid), .req_ready(ic_req_ready),
    .req_addr(ic_req_addr), .req_write(1'b0),
    .req_data(64'b0), .req_strobe(8'b0),
    .resp_valid(ic_resp_valid), .resp_ready(ic_resp_ready),
    .resp_addr(ic_resp_addr), .resp_data(ic_resp_data),
    .word_cyc(core_cyc), .word_we(core_we),
    .word_sel(core_sel), .word_addr(core_addr),
    .word_data_out(core_data_out), .word_data_in(_core_data_in),
    .word_ack(_core_ack)
);
assign core_stb = core_cyc;

rv64_word_bridge #(.ALIGN_TO_EIGHT(1'b1)) data_bridge (
    .clk(clk_core), .reset(rst_core),
    .req_valid(dc_req_valid), .req_ready(dc_req_ready),
    .req_addr(dc_req_addr),
    .req_write(o_req_data_type[river_cfg_pkg::MemopType_Store]),
    .req_data(dc_req_data), .req_strobe(dc_req_strobe),
    .resp_valid(dc_resp_valid), .resp_ready(dc_resp_ready),
    .resp_addr(dc_resp_addr), .resp_data(dc_resp_data),
    .word_cyc(data_mem_cyc), .word_we(data_mem_we),
    .word_sel(data_mem_sel), .word_addr(data_mem_addr),
    .word_data_out(data_mem_data_out), .word_data_in(_data_mem_data_in),
    .word_ack(_data_mem_ack)
);
assign data_mem_stb = data_mem_cyc;

Processor #(.tracer_ena(1'b0)) Processor (
    .i_clk                   (clk_core),
    .i_nrst                  (~rst_core),
    .i_mtimer                (0),
    .i_req_ctrl_ready        (ic_req_ready),
    .o_req_ctrl_valid        (ic_req_valid),
    .o_req_ctrl_addr         (ic_req_addr),
    .i_resp_ctrl_valid       (ic_resp_valid),
    .i_resp_ctrl_addr        (ic_resp_addr),
    .i_resp_ctrl_data        (ic_resp_data),
    .i_resp_ctrl_load_fault  (0),
    .o_resp_ctrl_ready       (ic_resp_ready),
    .i_req_data_ready        (dc_req_ready),
    .o_req_data_valid        (dc_req_valid),
    .o_req_data_type         (o_req_data_type),
    .o_req_data_addr         (dc_req_addr),
    .o_req_data_wdata        (dc_req_data),
    .o_req_data_wstrb        (dc_req_strobe),
    .o_req_data_size         (),
    .i_resp_data_valid       (dc_resp_valid),
    .i_resp_data_addr        (dc_resp_addr),
    .i_resp_data_data        (dc_resp_data),
    .i_resp_data_load_fault  (0),
    .i_resp_data_store_fault (0),
    .o_resp_data_ready       (dc_resp_ready),
    .i_irq_pending           (0),
    .o_pmp_ena               (),
    .o_pmp_we                (),
    .o_pmp_region            (),
    .o_pmp_start_addr        (),
    .o_pmp_end_addr          (),
    .o_pmp_flags             (),
    .i_haltreq               (0),
    .i_resumereq             (0),
    .i_dport_req_valid       (1'b0),
    .i_dport_type            (0),
    .i_dport_addr            (0),
    .i_dport_wdata           (0),
    .i_dport_size            (0),
    .o_dport_req_ready       (),
    .i_dport_resp_ready      (0),
    .o_dport_resp_valid      (),
    .o_dport_resp_error      (),
    .o_dport_rdata           (),
    .i_progbuf               (0),
    .o_halted                (),
    .o_flushi_valid          (),
    .o_flushi_addr           (),
    .o_flushd_valid          (),
    .o_flushd_addr           (),
    .i_flushd_end            (0)
);

endmodule

// Adapt the CPU's 64-bit request/response interface to the validator's
// 32-bit memories. Instruction addresses are byte exact; data beats use
// the CPU's eight byte lanes around an aligned 64-bit word.
module rv64_word_bridge #(parameter bit ALIGN_TO_EIGHT = 1'b0) (
    input logic clk, reset,
    input logic req_valid,
    output logic req_ready,
    input logic [63:0] req_addr,
    input logic req_write,
    input logic [63:0] req_data,
    input logic [7:0] req_strobe,
    output logic resp_valid,
    input logic resp_ready,
    output logic [63:0] resp_addr, resp_data,
    output logic word_cyc, word_we,
    output logic [3:0] word_sel,
    output logic [31:0] word_addr, word_data_out,
    input logic [31:0] word_data_in,
    input logic word_ack
);
    typedef enum logic [1:0] {IDLE, LOW, HIGH, RESP} state_t;
    state_t state;
    logic [31:0] base_addr;
    logic write_pending;
    logic [63:0] write_data;
    logic [7:0] write_strobe;

    assign req_ready = state == IDLE;
    assign resp_valid = state == RESP;
    assign word_cyc = state == LOW || state == HIGH;
    assign word_we = write_pending;
    assign word_addr = base_addr + (state == HIGH ? 32'd4 : 32'd0);
    assign word_sel = write_pending ?
        (state == HIGH ? write_strobe[7:4] : write_strobe[3:0]) : 4'hf;
    assign word_data_out = state == HIGH ? write_data[63:32] : write_data[31:0];

    always_ff @(posedge clk) begin
        if (reset) begin
            state <= IDLE;
            base_addr <= '0;
            write_pending <= 1'b0;
            write_data <= '0;
            write_strobe <= '0;
            resp_addr <= '0;
            resp_data <= '0;
        end else begin
            case (state)
                IDLE: if (req_valid) begin
                    base_addr <= ALIGN_TO_EIGHT ? {req_addr[31:3], 3'b000} : req_addr[31:0];
                    resp_addr <= req_addr;
                    write_pending <= req_write;
                    write_data <= req_data;
                    write_strobe <= req_strobe;
                    resp_data <= '0;
                    if (req_write && !(|req_strobe[3:0]))
                        state <= (|req_strobe[7:4]) ? HIGH : RESP;
                    else state <= LOW;
                end
                LOW: if (word_ack) begin
                    if (!write_pending) resp_data[31:0] <= word_data_in;
                    state <= write_pending && !(|write_strobe[7:4]) ? RESP : HIGH;
                end
                HIGH: if (word_ack) begin
                    if (!write_pending) resp_data[63:32] <= word_data_in;
                    state <= RESP;
                end
                RESP: if (resp_ready) state <= IDLE;
                default: state <= IDLE;
            endcase
        end
    end
endmodule
