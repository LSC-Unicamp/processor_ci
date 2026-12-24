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




// AHB - Instruction bus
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
logic        HRESP;

`ifdef SIMULATION
logic [31:0] sim_inst_haddr;
logic [2:0]  sim_inst_hsize;
logic [1:0]  sim_inst_htrans;
logic        sim_inst_hwrite;

always_ff @(posedge clk_core) begin
    if (rst_core) begin
        sim_inst_haddr  <= 32'b0;
        sim_inst_hsize  <= 3'b000;
        sim_inst_htrans <= 2'b00;
        sim_inst_hwrite <= 1'b0;
    end else begin
        sim_inst_haddr  <= HADDR;
        sim_inst_hsize  <= HSIZE;
        sim_inst_htrans <= HTRANS;
        sim_inst_hwrite <= HWRITE;
    end
end

always_comb begin
    core_addr = sim_inst_haddr;
    core_data_out = HWDATA;
    core_we = sim_inst_hwrite;
    core_stb = sim_inst_htrans[1];
    core_cyc = core_stb;

    unique case (sim_inst_hsize)
        3'b000: core_sel = 4'b0001 << sim_inst_haddr[1:0];
        3'b001: core_sel = 4'b0011 << {sim_inst_haddr[1], 1'b0};
        3'b010: core_sel = 4'b1111;
        default: core_sel = 4'b1111;
    endcase

    HRDATA = core_data_in;
    HREADYOUT = 1'b1;
    HRESP = 1'b0;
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
    .HADDR      (HADDR),
    .HTRANS     (HTRANS),
    .HWRITE     (HWRITE),
    .HSIZE      (HSIZE),
    .HBURST     (HBURST),
    .HPROT      (HPROT),
    .HLOCK      (HMASTLOCK),
    .HWDATA     (HWDATA),
    .HREADY     (HREADY),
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
logic        DATA_HRESP;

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
    data_mem_we = sim_data_htrans[1] && sim_data_hwrite;
    data_mem_stb = sim_data_htrans[1];
    data_mem_cyc = data_mem_stb;

    DATA_HRDATA = data_mem_data_in;
    DATA_HREADYOUT = 1'b1;
    DATA_HRESP = 1'b0;
end
`else
ahb_to_wishbone #( // bus adapter
    .ADDR_WIDTH(32),
    .DATA_WIDTH(32)
) data_ahb2wb_inst (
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
    .HREADY     (DATA_HREADY),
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

logic [31:0] RESET_VECTOR_ARR [0:0];

logic        CPUI_M_HSEL      [0:0];
logic [1:0]  CPUI_M_HTRANS    [0:0];
logic        CPUI_M_HWRITE    [0:0];
logic        CPUI_M_HMASTLOCK [0:0];
logic [2:0]  CPUI_M_HSIZE     [0:0];
logic [2:0]  CPUI_M_HBURST    [0:0];
logic [3:0]  CPUI_M_HPROT     [0:0];
logic [31:0] CPUI_M_HADDR     [0:0];
logic [31:0] CPUI_M_HWDATA    [0:0];
logic        CPUI_M_HREADY    [0:0];
logic        CPUI_M_HREADYOUT [0:0];
logic [31:0] CPUI_M_HRDATA    [0:0];
logic        CPUI_M_HRESP     [0:0];

logic        CPUD_M_HSEL      [0:0];
logic [1:0]  CPUD_M_HTRANS    [0:0];
logic        CPUD_M_HWRITE    [0:0];
logic        CPUD_M_HMASTLOCK [0:0];
logic [2:0]  CPUD_M_HSIZE     [0:0];
logic [2:0]  CPUD_M_HBURST    [0:0];
logic [3:0]  CPUD_M_HPROT     [0:0];
logic [31:0] CPUD_M_HADDR     [0:0];
logic [31:0] CPUD_M_HWDATA    [0:0];
logic        CPUD_M_HREADY    [0:0];
logic        CPUD_M_HREADYOUT [0:0];
logic [31:0] CPUD_M_HRDATA    [0:0];
logic        CPUD_M_HRESP     [0:0];

`ifdef RISCV_ISA_RV32A
logic        CPUM_S_HSEL      [0:0];
logic [1:0]  CPUM_S_HTRANS    [0:0];
logic        CPUM_S_HWRITE    [0:0];
logic [31:0] CPUM_S_HADDR     [0:0];
logic        CPUM_S_HREADY    [0:0];
logic        CPUM_S_HREADYOUT [0:0];
`endif

assign RESET_VECTOR_ARR[0] = 32'h0000_0000;

assign HTRANS    = CPUI_M_HTRANS[0];
assign HWRITE    = CPUI_M_HWRITE[0];
assign HMASTLOCK = CPUI_M_HMASTLOCK[0];
assign HSIZE     = CPUI_M_HSIZE[0];
assign HBURST    = CPUI_M_HBURST[0];
assign HPROT     = CPUI_M_HPROT[0];
assign HADDR     = CPUI_M_HADDR[0];
assign HWDATA    = CPUI_M_HWDATA[0];
assign HREADY    = CPUI_M_HREADY[0];
assign CPUI_M_HREADYOUT[0] = HREADYOUT;
assign CPUI_M_HRDATA[0]    = HRDATA;
assign CPUI_M_HRESP[0]     = HRESP;

assign DATA_HTRANS    = CPUD_M_HTRANS[0];
assign DATA_HWRITE    = CPUD_M_HWRITE[0];
assign DATA_HMASTLOCK = CPUD_M_HMASTLOCK[0];
assign DATA_HSIZE     = CPUD_M_HSIZE[0];
assign DATA_HBURST    = CPUD_M_HBURST[0];
assign DATA_HPROT     = CPUD_M_HPROT[0];
assign DATA_HADDR     = CPUD_M_HADDR[0];
assign DATA_HWDATA    = CPUD_M_HWDATA[0];
assign DATA_HREADY    = CPUD_M_HREADY[0];
assign CPUD_M_HREADYOUT[0] = DATA_HREADYOUT;
assign CPUD_M_HRDATA[0]    = DATA_HRDATA;
assign CPUD_M_HRESP[0]     = DATA_HRESP;

`ifdef RISCV_ISA_RV32A
assign CPUM_S_HSEL[0]      = 1'b0;
assign CPUM_S_HTRANS[0]    = 2'b00;
assign CPUM_S_HWRITE[0]    = 1'b0;
assign CPUM_S_HADDR[0]     = 32'h0000_0000;
assign CPUM_S_HREADY[0]    = 1'b0;
assign CPUM_S_HREADYOUT[0] = 1'b0;
`endif


mmRISC #(
    .HART_COUNT (1)
) Processor (
    .RES_ORG                 (0),
    .RES_SYS                 (),
    .CLK                     (clk_core),
    .STBY_REQ                (0),
    .STBY_ACK                (),
    .TRSTn                   (~rst_core),
    .SRSTn_IN                (~rst_core),
    .SRSTn_OUT               (),
    .FORCE_HALT_ON_RESET_REQ (1'b0),
    .FORCE_HALT_ON_RESET_ACK (),
    .JTAG_DR_USER_IN         (0),
    .JTAG_DR_USER_OUT        (),
    .RESET_VECTOR            (RESET_VECTOR_ARR),
    .TCK                     (0),
    .TMS                     (0),
    .TDI                     (0),
    .TDO_D                   (),
    .TDO_E                   (),
    .RTCK                    (),
    .DEBUG_SECURE            (0),
    .DEBUG_SECURE_CODE_0     (0),
    .DEBUG_SECURE_CODE_1     (0),
    .CPUI_M_HSEL             (CPUI_M_HSEL),
    .CPUI_M_HTRANS           (CPUI_M_HTRANS),
    .CPUI_M_HWRITE           (CPUI_M_HWRITE),
    .CPUI_M_HMASTLOCK        (CPUI_M_HMASTLOCK),
    .CPUI_M_HSIZE            (CPUI_M_HSIZE),
    .CPUI_M_HBURST           (CPUI_M_HBURST),
    .CPUI_M_HPROT            (CPUI_M_HPROT),
    .CPUI_M_HADDR            (CPUI_M_HADDR),
    .CPUI_M_HWDATA           (CPUI_M_HWDATA),
    .CPUI_M_HREADY           (CPUI_M_HREADY),
    .CPUI_M_HREADYOUT        (CPUI_M_HREADYOUT),
    .CPUI_M_HRDATA           (CPUI_M_HRDATA),
    .CPUI_M_HRESP            (CPUI_M_HRESP),
    .CPUD_M_HSEL             (CPUD_M_HSEL),
    .CPUD_M_HTRANS           (CPUD_M_HTRANS),
    .CPUD_M_HWRITE           (CPUD_M_HWRITE),
    .CPUD_M_HMASTLOCK        (CPUD_M_HMASTLOCK),
    .CPUD_M_HSIZE            (CPUD_M_HSIZE),
    .CPUD_M_HBURST           (CPUD_M_HBURST),
    .CPUD_M_HPROT            (CPUD_M_HPROT),
    .CPUD_M_HADDR            (CPUD_M_HADDR),
    .CPUD_M_HWDATA           (CPUD_M_HWDATA),
    .CPUD_M_HREADY           (CPUD_M_HREADY),
    .CPUD_M_HREADYOUT        (CPUD_M_HREADYOUT),
    .CPUD_M_HRDATA           (CPUD_M_HRDATA),
    .CPUD_M_HRESP            (CPUD_M_HRESP),
`ifdef RISCV_ISA_RV32A
    .CPUM_S_HSEL             (CPUM_S_HSEL),
    .CPUM_S_HTRANS           (CPUM_S_HTRANS),
    .CPUM_S_HWRITE           (CPUM_S_HWRITE),
    .CPUM_S_HADDR            (CPUM_S_HADDR),
    .CPUM_S_HREADY           (CPUM_S_HREADY),
    .CPUM_S_HREADYOUT        (CPUM_S_HREADYOUT),
`endif
    .DBGD_M_HSEL             (),
    .DBGD_M_HTRANS           (),
    .DBGD_M_HWRITE           (),
    .DBGD_M_HMASTLOCK        (),
    .DBGD_M_HSIZE            (),
    .DBGD_M_HBURST           (),
    .DBGD_M_HPROT            (),
    .DBGD_M_HADDR            (),
    .DBGD_M_HWDATA           (),
    .DBGD_M_HREADY           (),
    .DBGD_M_HREADYOUT        (0),
    .DBGD_M_HRDATA           (0),
    .DBGD_M_HRESP            (0),
    .IRQ_EXT                 (0),
    .IRQ_MSOFT               (0),
    .IRQ_MTIME               (0),
    .IRQ                     (0),
    .MTIME                   (0),
    .MTIMEH                  (0),
    .DBG_STOP_TIMER          ()
);

// assign mappings



endmodule
