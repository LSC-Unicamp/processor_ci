`timescale 1ns / 1ps

`ifndef SIMULATION
`include "processor_ci_defines.vh"
`endif

// Bus type: Avalon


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
    output logic [31:0] imem_fetch_addr,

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

logic [31:0] pc_q100h;
logic [31:0] inst_fetch_q101h;
logic        ctrl_mem_rd;
lotr_pkg::t_core_cr core_cr;

// The frontend interleaves four independent architectural PC streams.  Keep
// the thread identity with each accepted fetch so behavioral trace consumers
// never reconstruct a redirect or target transition across threads.
logic        probe_fetch_valid;
logic [31:0] probe_fetch_pc;
logic [3:0]  probe_fetch_context;
logic [2:0]  probe_context_count;
assign probe_fetch_valid   = 1'b1;
assign probe_fetch_pc      = pc_q100h;
assign probe_fetch_context = Processor.ThreadQ100H;
assign probe_context_count = 3'd4;

assign core_cr = '{
    en_pc_0: 1'b1,
    en_pc_1: 1'b1,
    en_pc_2: 1'b1,
    en_pc_3: 1'b1,
    rst_pc_0: 1'b0,
    rst_pc_1: 1'b0,
    rst_pc_2: 1'b0,
    rst_pc_3: 1'b0
};

`ifdef SIMULATION
logic [31:0] instr_mem [0:1023];

initial begin
    string rvbench_memory_hex_file;
    if (!$value$plusargs("MEMORY_HEX=%s", rvbench_memory_hex_file))
        $fatal(1, "MEMORY_HEX plusarg is required for verification memory");
    $readmemh(rvbench_memory_hex_file, instr_mem);
end

always_ff @(posedge clk_core) begin
    if (imem_prog_we)
        instr_mem[imem_prog_addr[11:2]] <= imem_prog_data;
end

always_ff @(posedge clk_core) begin
    inst_fetch_q101h <= instr_mem[pc_q100h[11:2]];
end
`endif





core_4t Processor (
    .QClk              (clk_core),
    .RstQnnnH          (rst_core),
    .PcQ100H           (pc_q100h),
    .InstFetchQ101H    (inst_fetch_q101h),
    .MemAdrsQ103H      (core_addr),
    .MemWrDataQ103H    (core_data_out),
    .CtrlMemWrQ103H    (core_we),
    .CtrlMemRdQ103H    (ctrl_mem_rd),
    .MemByteEnQ103H    (core_sel),
    .ThreadQ103H       (),
    .PcQ103H           (),
    .MemRdDataQ104H    (_core_data_in),
    .C2F_RspMatchQ104H (0),
    .T0RcAccess        (0),
    .T1RcAccess        (0),
    .T2RcAccess        (0),
    .T3RcAccess        (0),
    // .var               (0),  // Removed: phantom port in generated wrapper
    // .t_core_cr         (0),  // Removed: typedef, not a port
    .CRQnnnH           (core_cr)
);

// assign mappings

assign core_stb = ctrl_mem_rd || core_we;
assign core_cyc = core_stb;
assign imem_fetch_addr = pc_q100h;

endmodule
