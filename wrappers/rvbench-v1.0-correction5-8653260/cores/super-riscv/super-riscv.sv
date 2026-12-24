`timescale 1ns / 1ps

`ifndef SIMULATION
`include "processor_ci_defines.vh"
`endif

// Bus type: AHB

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
    output logic [31:0] imem_fetch_addr_hi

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

logic [31:0] HADDR;
logic        HWRITE;
logic [2:0]  HSIZE;
logic [2:0]  HBURST;
logic        HMASTLOCK;
logic [3:0]  HPROT;
logic [1:0]  HTRANS;
logic [31:0] HWDATA;
logic [31:0] HRDATA;
logic        HREADY;
logic        HREADYOUT;
logic [1:0]  HRESP;
logic [63:0] IMEM_HWDATA;
logic [63:0] IMEM_HRDATA;

`ifdef SIMULATION
localparam int IMEM_WORDS = 4096;
logic [31:0] imem_rom [0:IMEM_WORDS-1];
logic [31:0] imem_word0;
logic [31:0] imem_word1;
logic [11:0] imem_index;
logic [63:0] imem_hrdata_q;

initial begin
    string rvbench_memory_hex_file;
    if (!$value$plusargs("MEMORY_HEX=%s", rvbench_memory_hex_file))
        $fatal(1, "MEMORY_HEX plusarg is required for verification memory");
    $readmemh(rvbench_memory_hex_file, imem_rom);
end

always_comb begin
    imem_word0 = 32'b0;
    imem_word1 = 32'b0;
    imem_index = {HADDR[13:3], 1'b0};
    if (imem_index < IMEM_WORDS) begin
        imem_word0 = imem_rom[imem_index];
    end
    if (imem_index + 1 < IMEM_WORDS) begin
        imem_word1 = imem_rom[imem_index + 1];
    end

    // Keep the legacy core-side Wishbone signals quiescent in simulation.
    core_cyc = 1'b0;
    core_stb = 1'b0;
    core_we = 1'b0;
    core_sel = 4'b0000;
    core_addr = 32'b0;
    core_data_out = 32'b0;

    HREADYOUT = 1'b1;
    HRESP = 2'b00;
end

always_ff @(posedge clk_core) begin
    if (imem_prog_we) begin
        imem_rom[imem_prog_addr[13:2]] <= imem_prog_data;
    end
    if (rst_core) begin
        imem_hrdata_q <= 64'b0;
    end else begin
        imem_hrdata_q <= {imem_word1, imem_word0};
    end
end

assign HRDATA = imem_hrdata_q[31:0];
assign IMEM_HRDATA = imem_hrdata_q;
assign imem_fetch_addr = HADDR;
// The instruction AHB port returns two 32-bit instructions per request.
assign imem_fetch_addr_hi = HADDR + 32'd4;
`else
ahb_to_wishbone #( // bus adapter
    .ADDR_WIDTH(32),
    .DATA_WIDTH(32)
) data_ahb2wb_inst (
    // Clock & Reset
    .HCLK       (clk_core),
    .HRESETn    (~rst_core),

    // AHB interface
    .HADDR      (HADDR),
    .HTRANS     (HTRANS),
    .HWRITE     (HWRITE),
    .HSIZE      (HSIZE),
    .HBURST     (HBURST),
    .HPROT      (HPROT),
    .HLOCK      (HMASTLOCK),
    .HWDATA     (HWDATA),
    .HREADY     (1'b1),
    .HRDATA     (HRDATA),
    .HREADYOUT  (HREADYOUT),
    .HRESP      (HRESP),

    // Wishbone interface
    .wb_cyc     (core_cyc),
    .wb_stb     (core_stb),
    .wb_we      (core_we),
    .wb_wstrb   (core_sel),
    .wb_adr     (core_addr),
    .wb_dat_w   (core_data_out),
    .wb_dat_r   (core_data_in),
    .wb_ack     (core_ack)
);
`endif


// AHB - Data bus
// AHB - Instruction bus
logic [31:0] DATA_HADDR;
logic        DATA_HWRITE;
logic [2:0]  DATA_HSIZE;
logic [2:0]  DATA_HBURST;
logic        DATA_HMASTLOCK;
logic [3:0]  DATA_HPROT;
logic [1:0]  DATA_HTRANS;
logic [31:0] DATA_HWDATA;
logic [31:0] DATA_HRDATA;
logic        DATA_HREADY;
logic        DATA_HREADYOUT;
logic [1:0]  DATA_HRESP;

`ifdef SIMULATION
logic [31:0] sim_data_haddr;
logic [2:0]  sim_data_hsize;
logic [1:0]  sim_data_htrans;
logic        sim_data_hwrite;

always_ff @(posedge clk_core) begin
    if (rst_core) begin
        sim_data_haddr <= 32'b0;
        sim_data_hsize <= 3'b000;
        sim_data_htrans <= 2'b00;
        sim_data_hwrite <= 1'b0;
    end else begin
        sim_data_haddr <= DATA_HADDR;
        sim_data_hsize <= DATA_HSIZE;
        sim_data_htrans <= DATA_HTRANS;
        sim_data_hwrite <= DATA_HWRITE;
    end
end

always_comb begin
    unique case (sim_data_hsize)
        3'b000: data_mem_sel = 4'b0001 << sim_data_haddr[1:0];
        3'b001: data_mem_sel = 4'b0011 << {sim_data_haddr[1], 1'b0};
        3'b010: data_mem_sel = 4'b1111;
        default: data_mem_sel = 4'b1111;
    endcase

    data_mem_addr = sim_data_haddr;
    data_mem_data_out = DATA_HWDATA;
    data_mem_we = sim_data_htrans == 2'b10 && sim_data_hwrite;
    data_mem_stb = sim_data_htrans == 2'b10;
    data_mem_cyc = data_mem_stb;

    DATA_HRDATA = data_mem_data_in;
    DATA_HREADYOUT = 1'b1;
    DATA_HRESP = 2'b00;
end
`else
ahb_to_wishbone #( // bus adapter
    .ADDR_WIDTH(32),
    .DATA_WIDTH(32)
) ahb2wb_inst (
    // Clock & Reset
    .HCLK       (clk_core),
    .HRESETn    (~rst_core),

    // AHB interface
    .HADDR      (DATA_HADDR),
    .HTRANS     (DATA_HTRANS),
    .HWRITE     (DATA_HWRITE),
    .HSIZE      (DATA_HSIZE),
    .HBURST     (DATA_HBURST),
    .HPROT      (DATA_HPROT),
    .HLOCK      (DATA_HMASTLOCK),
    .HWDATA     (DATA_HWDATA),
    .HREADY     (1'b1),
    .HRDATA     (DATA_HRDATA),
    .HREADYOUT  (DATA_HREADYOUT),
    .HRESP      (DATA_HRESP),

    // Wishbone interface
    .wb_cyc     (data_mem_cyc),
    .wb_stb     (data_mem_stb),
    .wb_we      (data_mem_we),
    .wb_wstrb   (data_mem_sel),
    .wb_adr     (data_mem_addr),
    .wb_dat_w   (data_mem_data_out),
    .wb_dat_r   (data_mem_data_in),
    .wb_ack     (data_mem_ack)
);
`endif


super_riscv Processor (
    .clk            (clk_core),
    .rst            (rst_core),
    .rst_vec        (32'h0000_0000),
    .imem_haddr     (HADDR),
    .imem_hburst    (HBURST),
    .imem_hmastlock (HMASTLOCK),
    .imem_hprot     (HPROT),
    .imem_hsize     (HSIZE),
    .imem_htrans    (HTRANS),
    .imem_hwdata    (IMEM_HWDATA),
    .imem_hwrite    (HWRITE),
    .imem_hrdata    (IMEM_HRDATA),
    .imem_hready    (HREADYOUT),
    .imem_hresp     (HRESP[0]),
    .dmem_haddr     (DATA_HADDR),
    .dmem_hburst    (DATA_HBURST),
    .dmem_hmastlock (DATA_HMASTLOCK),
    .dmem_hprot     (DATA_HPROT),
    .dmem_hsize     (DATA_HSIZE),
    .dmem_htrans    (DATA_HTRANS),
    .dmem_hwdata    (DATA_HWDATA),
    .dmem_hwrite    (DATA_HWRITE),
    .dmem_hrdata    (DATA_HRDATA),
    .dmem_hready    (DATA_HREADYOUT),
    .dmem_hresp     (DATA_HRESP[0])
);

// Core exposes 64-bit imem data lanes; the simulation ROM provides both words.
assign HWDATA = IMEM_HWDATA[31:0];

// assign mappings

endmodule
