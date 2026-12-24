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

    input  logic        core_ack,      // Confirmação da transação
    output logic        probe_fetch_valid,
    output logic [31:0] probe_fetch_pc,
    output logic        probe_prediction_valid,
    output logic [31:0] probe_prediction_pc,
    output logic        probe_prediction_taken,
    output logic        probe_resolution_valid,
    output logic [31:0] probe_resolution_pc,
    output logic        probe_resolution_taken,
    output logic [31:0] probe_resolution_target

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

logic cpu_data_read;
logic cpu_data_write;





cpu Processor (
    .clk               (clk_core),
    .rst               (rst_core),
    .instr_read        (core_stb),
    .instr_mem_address (core_addr),
    .instr_mem_rdata   (_core_data_in),
    .instr_mem_resp    (_core_ack),
    .continue_i_cache  (),
    .data_read         (cpu_data_read),
    .data_write        (cpu_data_write),
    .data_mem_address  (data_mem_addr),
    .data_mem_rdata    (_data_mem_data_in),
    .data_mbe          (data_mem_sel),
    .data_mem_wdata    (data_mem_data_out),
    .data_mem_resp     (_data_mem_ack)
);

// assign mappings

assign core_data_out = 0;
assign core_we = 0;
assign data_mem_we = cpu_data_write;
assign data_mem_stb = cpu_data_read | cpu_data_write;
assign data_mem_cyc = data_mem_stb | data_mem_we;
assign core_cyc = core_stb;
assign core_sel = 4'b1111;
// Capture each interface at the edge where its pipeline transfer occurs. This
// keeps PC, instruction, and tournament decision from the same transaction;
// observing the combinational records after the edge mixes adjacent stages.
always_ff @(posedge clk_core) begin
    if (rst_core) begin
        probe_fetch_valid       <= 1'b0;
        probe_fetch_pc          <= 32'b0;
        probe_prediction_valid  <= 1'b0;
        probe_prediction_pc     <= 32'b0;
        probe_prediction_taken  <= 1'b0;
        probe_resolution_valid  <= 1'b0;
        probe_resolution_pc     <= 32'b0;
        probe_resolution_taken  <= 1'b0;
        probe_resolution_target <= 32'b0;
    end else begin
        probe_fetch_valid <= Processor.if_id_reg_load;
        probe_prediction_valid <= Processor.if_id_reg_load &&
                                  (Processor.if_id_in.ir[6:0] == 7'b1100011);
        if (Processor.if_id_reg_load) begin
            probe_fetch_pc <= Processor.if_id_in.pc;
            probe_prediction_pc <= Processor.if_id_in.pc;
            probe_prediction_taken <= Processor.if_id_in.br_pr;
        end

        probe_resolution_valid <= Processor.if_id_reg_load &&
                                  (Processor.if_id_out.ir[6:0] == 7'b1100011);
        if (Processor.if_id_reg_load &&
            (Processor.if_id_out.ir[6:0] == 7'b1100011)) begin
            probe_resolution_pc <= Processor.if_id_out.pc;
            probe_resolution_taken <= Processor.id_ex_in.br_en;
            probe_resolution_target <= Processor.id_ex_in.br_en ?
                                       Processor.id_ex_in.target_address :
                                       Processor.if_id_out.pc + 32'd4;
        end
    end
end

endmodule
