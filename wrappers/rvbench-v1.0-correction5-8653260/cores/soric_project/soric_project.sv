`timescale 1ns / 1ps

`ifndef SIMULATION
`include "processor_ci_defines.vh"
`endif

// Bus type: Wishbone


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
    output logic [31:0] imem_fetch_addr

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

logic [31:0] unused_wbs_dat_o;




soric_core #(
    .NCORE (2)
) Processor (
    .debug_req_1_i          (0),
    .fetch_enable_1_i       (1'b1),
    .irq_ack_1_o            (),
    .irq_1_i                (0),
    .irq_id_1_i             (0),
    .irq_id_1_o             (),
    .eFPGA_operand_a_1_o    (),
    .eFPGA_operand_b_1_o    (),
    .eFPGA_result_a_1_i     (0),
    .eFPGA_result_b_1_i     (0),
    .eFPGA_result_c_1_i     (0),
    .eFPGA_write_strobe_1_o (),
    .eFPGA_fpga_done_1_i    (0),
    .eFPGA_en_1_o           (),
    .eFPGA_operator_1_o     (),
    .eFPGA_delay_1_o        (),
    .debug_req_2_i          (0),
    .fetch_enable_2_i       (1'b0),
    .irq_ack_2_o            (),
    .irq_2_i                (0),
    .irq_id_2_i             (0),
    .irq_id_2_o             (),
    .eFPGA_operand_a_2_o    (),
    .eFPGA_operand_b_2_o    (),
    .eFPGA_result_a_2_i     (0),
    .eFPGA_result_b_2_i     (0),
    .eFPGA_result_c_2_i     (0),
    .eFPGA_write_strobe_2_o (),
    .eFPGA_fpga_done_2_i    (0),
    .eFPGA_en_2_o           (),
    .eFPGA_operator_2_o     (),
    .eFPGA_delay_2_o        (),
    .rxd_uart               (0),
    .txd_uart               (),
    .rxd_uart_to_mem        (0),
    .txd_uart_to_mem        (),
    .error_uart_to_mem      (),
    .wb_clk_i               (clk_core),
    .wb_rst_i               (rst_core),
    .wbs_stb_i              (1'b0),
    .wbs_cyc_i              (1'b0),
    .wbs_we_i               (1'b0),
    .wbs_sel_i              (4'b0),
    .wbs_dat_i              (32'b0),
    .wbs_adr_i              (32'b0),
    .wbs_ack_o              (_core_ack),
    .wbs_dat_o              (unused_wbs_dat_o)
);

// assign mappings

`ifdef SIMULATION
logic [31:0] sim_program [0:511];
integer sim_program_index;
logic sim_program_loaded;

initial begin
    string rvbench_memory_hex_file;
    if (!$value$plusargs("MEMORY_HEX=%s", rvbench_memory_hex_file))
        $fatal(1, "MEMORY_HEX plusarg is required for verification memory");
    $readmemh(rvbench_memory_hex_file, sim_program);
    sim_program_loaded = 1'b0;
end

always_ff @(posedge clk_core) begin
    if (rst_core && !sim_program_loaded) begin
        for (sim_program_index = 0; sim_program_index < 512; sim_program_index = sim_program_index + 1) begin
            Processor.sram_1_i.mem[sim_program_index] = sim_program[sim_program_index];
        end
        Processor.sram_1_i.mem[1] = sim_program[0];
        sim_program_loaded <= 1'b1;
    end
    if (imem_prog_we) begin
        // Ibex starts at boot_addr_i + 0x80 after reset.
        Processor.sram_1_i.mem[9'd32 + imem_prog_addr[10:2]] <= imem_prog_data;
    end
end

assign imem_fetch_addr = {19'b0, Processor.master_data_addr_to_inter_ro[12:0]};
`endif

assign core_stb = Processor.master_data_req_to_inter[0];
assign core_cyc = core_stb;
assign core_we = Processor.master_data_we_to_inter[0];
assign core_addr = {18'b0, Processor.master_data_addr_to_inter[13:0]};
assign core_data_out = Processor.master_data_wdata_to_inter[31:0];
assign core_sel = Processor.master_data_be_to_inter[3:0];


endmodule
