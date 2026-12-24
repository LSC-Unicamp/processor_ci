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

    input  logic        core_ack,      // Confirmação da transação

    input  logic        imem_prog_we,
    input  logic [31:0] imem_prog_addr,
    input  logic [31:0] imem_prog_data,
    output logic [31:0] imem_fetch_addr,
    output logic        probe_prediction_valid,
    output logic [31:0] probe_prediction_pc,
    output logic        probe_prediction_taken,
    output logic [31:0] probe_prediction_target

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





cpu_top Processor (
    .clk      (clk_core),
    .rst_n    (~rst_core),
    .soft_irq (0),
    .time_irq (0),
    .ext_irq  (0)
);

`ifdef SIMULATION
logic [31:0] sim_program [0:255];
integer sim_program_index;
logic sim_program_loaded;
logic sim_program_overridden;

initial begin
    string rvbench_memory_hex_file;
    if (!$value$plusargs("MEMORY_HEX=%s", rvbench_memory_hex_file))
        $fatal(1, "MEMORY_HEX plusarg is required for verification memory");
    $readmemh(rvbench_memory_hex_file, sim_program);
    sim_program_loaded = 1'b0;
    sim_program_overridden = 1'b0;
end

always_ff @(posedge clk_core) begin
    if (imem_prog_we) begin
        Processor.itcm.mem_r[imem_prog_addr[13:0] + 0] <= imem_prog_data[7:0];
        Processor.itcm.mem_r[imem_prog_addr[13:0] + 1] <= imem_prog_data[15:8];
        Processor.itcm.mem_r[imem_prog_addr[13:0] + 2] <= imem_prog_data[23:16];
        Processor.itcm.mem_r[imem_prog_addr[13:0] + 3] <= imem_prog_data[31:24];
        sim_program_overridden <= 1'b1;
    end
    if (rst_core) begin
        sim_program_loaded <= 1'b0;
    end else if (!sim_program_loaded && !sim_program_overridden) begin
        for (sim_program_index = 0; sim_program_index < 256; sim_program_index = sim_program_index + 1) begin
            Processor.itcm.mem_r[(sim_program_index * 4) + 0] = sim_program[sim_program_index][7:0];
            Processor.itcm.mem_r[(sim_program_index * 4) + 1] = sim_program[sim_program_index][15:8];
            Processor.itcm.mem_r[(sim_program_index * 4) + 2] = sim_program[sim_program_index][23:16];
            Processor.itcm.mem_r[(sim_program_index * 4) + 3] = sim_program[sim_program_index][31:24];
        end
        sim_program_loaded <= 1'b1;
    end
end

assign imem_fetch_addr = Processor.pc_to_itcm;
assign probe_prediction_valid = Processor.i1.ifu.itcm_ready && Processor.i1.ifu.bpu.op_bxx;
assign probe_prediction_pc = Processor.i1.ifu.bpu.predict_inst_pc;
assign probe_prediction_taken = Processor.i1.ifu.bpu.pre_bxxhit;
assign probe_prediction_target = Processor.i1.ifu.bpu.pre_bxxhit ?
                                 Processor.i1.ifu.pc_next : Processor.i1.ifu.pc_present + 32'd4;
`endif

// assign mappings

assign core_addr = Processor.addr_to_dtcm;
assign core_data_out = Processor.store_result_to_ram;
assign core_stb = Processor.req_to_dtcm;
assign core_cyc = core_stb;
assign core_we = Processor.store_to_dtcm && Processor.req_to_dtcm;
assign core_sel = (Processor.store_mask_to_ram[3:0] == 4'b0000) ? 4'b1111 :
                  (Processor.store_mask_to_ram[3:0] == 4'b1100) ? 4'b0011 :
                  (Processor.store_mask_to_ram[3:0] == 4'b1110) ? 4'b0001 :
                  Processor.store_mask_to_ram[3:0];
assign data_mem_addr = core_addr;
assign data_mem_data_out = core_data_out;
assign data_mem_stb = core_stb;
assign data_mem_cyc = core_cyc;
assign data_mem_we = core_we;
assign data_mem_sel = core_sel;

endmodule
