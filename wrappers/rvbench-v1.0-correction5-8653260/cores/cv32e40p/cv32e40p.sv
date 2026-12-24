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
    .data_mem_sel_i     (data_mem_sel),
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
logic [31:0] instr_rdata_q;
logic        instr_rvalid_q;
logic [31:0] data_rdata_q;
logic        data_rvalid_q;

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

always_ff @(posedge clk_core) begin
    if (rst_core) begin
        instr_rvalid_q <= 1'b0;
        instr_rdata_q <= 32'b0;
        data_rvalid_q <= 1'b0;
        data_rdata_q <= 32'b0;
    end else begin
        instr_rvalid_q <= core_stb && _core_ack;
        if (core_stb && _core_ack) begin
            instr_rdata_q <= _core_data_in;
        end

        // OBI completes stores as well as loads with a response.
        data_rvalid_q <= data_mem_stb && _data_mem_ack;
        if (data_mem_stb && !data_mem_we && _data_mem_ack) begin
            data_rdata_q <= _data_mem_data_in;
        end
    end
end

// Core space





cv32e40p_core #(
    .COREV_PULP (0)
) Processor (
    .clk_i               (clk_core),
    .rst_ni              (~rst_core),
    .pulp_clock_en_i     (clk_core),
    .scan_cg_en_i        (0),
    .boot_addr_i         (0),
    .mtvec_addr_i        (0),
    .dm_halt_addr_i      (0),
    .hart_id_i           (0),
    .dm_exception_addr_i (0),
    .instr_req_o         (core_stb),
    .instr_gnt_i         (_core_ack),
    .instr_rvalid_i      (instr_rvalid_q),
    .instr_addr_o        (core_addr),
    .instr_rdata_i       (instr_rdata_q),
    .data_req_o          (data_mem_stb),
    .data_gnt_i          (_data_mem_ack),
    .data_rvalid_i       (data_rvalid_q),
    .data_we_o           (data_mem_we),
    .data_be_o           (data_mem_sel),
    .data_addr_o         (data_mem_addr),
    .data_wdata_o        (data_mem_data_out),
    .data_rdata_i        (data_rdata_q),
    .apu_busy_o          (),
    .apu_req_o           (),
    .apu_gnt_i           (0),
    .apu_operands_o      (),
    .apu_op_o            (),
    .apu_flags_o         (),
    .apu_rvalid_i        (0),
    .apu_result_i        (0),
    .apu_flags_i         (0),
    .irq_i               (0),
    .irq_ack_o           (),
    .irq_id_o            (),
    .debug_req_i         (0),
    .debug_havereset_o   (),
    .debug_running_o     (),
    .debug_halted_o      (),
    .fetch_enable_i      (1'b1),
    .core_sleep_o        ()
);

// assign mappings

assign core_data_out = 0;
assign core_we = 0;
assign data_mem_cyc = data_mem_stb;
assign core_cyc = core_stb;
assign core_sel = 4'b1111;

`ifdef CV32E40P_DEBUG
always_ff @(posedge clk_core) begin
    if (!rst_core && (core_stb || data_mem_stb)) begin
        $display("CV32DBG ireq=%0b iaddr=%h idata=%h iack=%0b dreq=%0b dwe=%0b daddr=%h dwdata=%h dack=%0b",
                 core_stb, core_addr, _core_data_in, _core_ack,
                 data_mem_stb, data_mem_we, data_mem_addr, data_mem_data_out, _data_mem_ack);
    end
end
`endif

endmodule
