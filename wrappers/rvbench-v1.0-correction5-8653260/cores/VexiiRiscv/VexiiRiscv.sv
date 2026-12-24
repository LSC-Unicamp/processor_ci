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
    input  logic        imem_prog_we,
    input  logic [31:0] imem_prog_addr,
    input  logic [31:0] imem_prog_data,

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

`ifdef SIMULATION
assign _core_ack = fetch_ack_r;
assign _core_data_in = 32'b0;
`ifdef ENABLE_SECOND_MEMORY
assign _data_mem_ack = lsu_ack_r;
assign _data_mem_data_in = 32'b0;
`endif
`else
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
`endif

// Core space


logic [3:0]  lsu_bus_sel;
logic [3:0]  fetch_bus_sel;
logic [29:0] lsu_bus_adr;
logic [29:0] fetch_bus_adr;
logic [31:0] lsu_bus_d_miso;
logic [31:0] lsu_bus_d_mosi;
logic [31:0] fetch_bus_d_miso;
logic [31:0] fetch_bus_d_mosi;
logic        lsu_cacheless_cyc;
logic        lsu_cacheless_stb;
logic        lsu_cacheless_ack;
logic        lsu_cacheless_we;
logic [3:0]  lsu_cacheless_sel;
logic [29:0] lsu_cacheless_adr;
logic [31:0] lsu_cacheless_d_miso;
logic [31:0] lsu_cacheless_d_mosi;
logic [31:0] lsu_addr_32;

`ifdef SIMULATION
localparam int FETCH_ROM_WORDS = 4096;
logic [31:0] fetch_rom [0:FETCH_ROM_WORDS-1];
logic [11:0] fetch_rom_index;
logic [11:0] lsu_rom_index;

initial begin
    string rvbench_memory_hex_file;
    if (!$value$plusargs("MEMORY_HEX=%s", rvbench_memory_hex_file))
        $fatal(1, "MEMORY_HEX plusarg is required for verification memory");
    $readmemh(rvbench_memory_hex_file, fetch_rom);
end

always_ff @(posedge clk_core) begin
    if (imem_prog_we)
        fetch_rom[imem_prog_addr[13:2]] <= imem_prog_data;
end

    `ifdef SIMULATION
    initial begin
        if ($test$plusargs("vexii_debug")) begin
            #100;
            $display("[DEBUG] ROM loaded. First 4 words:");
            for (int i = 0; i < 4; i++) begin
                $display("  [%0d] = 0x%08h", i, fetch_rom[i]);
            end
        end
    end
    `endif

always_comb begin
    fetch_rom_index = fetch_bus_adr[11:0];
    lsu_rom_index = lsu_bus_adr[11:0];
end
`endif

`ifdef SIMULATION
logic fetch_ack_r, lsu_ack_r;
always_ff @(posedge clk_core) begin
    if (rst_core) begin
        fetch_ack_r <= 1'b0;
        lsu_ack_r <= 1'b0;
    end else begin
        fetch_ack_r <= core_cyc & core_stb;
        lsu_ack_r <= data_mem_cyc & data_mem_stb;
    end
end
`endif

`ifdef SIMULATION
integer vexii_debug_count;
always_ff @(posedge clk_core) begin
    if (rst_core) begin
        vexii_debug_count <= 0;
    end else if ($test$plusargs("vexii_debug") && vexii_debug_count < 128) begin
        vexii_debug_count <= vexii_debug_count + 1;
        $display("[V] rst=%b fetch_cyc=%b fetch_stb=%b fetch_ack=%b fetch_adr=0x%08x data_cyc=%b data_stb=%b data_we=%b data_ack=%b data_adr=0x%08x",
                 rst_core,
                 core_cyc, core_stb, _core_ack, {fetch_bus_adr, 2'b0},
                 data_mem_cyc, data_mem_stb, data_mem_we, _data_mem_ack, lsu_addr_32);
    end
    if ($test$plusargs("vexii_debug") && core_cyc && core_stb) begin
        $display("[F] Fetch req: adr=0x%08x idx=%0d data=0x%08x ack=%b", 
                 {fetch_bus_adr, 2'b0}, fetch_rom_index, fetch_bus_d_miso, fetch_ack_r);
    end
    if ($test$plusargs("vexii_debug") && data_mem_cyc && data_mem_stb) begin
        $display("[L] LSU req: adr=0x%08x idx=%0d we=%b", 
                 lsu_addr_32, lsu_rom_index, data_mem_we);
        if (data_mem_we) begin
            $display("     WRITE: data=0x%08x sel=0x%02x", 
                     lsu_bus_d_mosi[31:0], {lsu_bus_sel[7:4], lsu_bus_sel[3:0]});
        end
    end
end
`endif

VexiiRiscv Processor (
    .PrivilegedPlugin_logic_rdtime                         (0),
    .PrivilegedPlugin_logic_harts_0_int_m_timer            (0),
    .PrivilegedPlugin_logic_harts_0_int_m_software         (0),
    .PrivilegedPlugin_logic_harts_0_int_m_external         (0),
    .LsuCachelessWishbonePlugin_logic_bridge_down_CYC      (lsu_cacheless_cyc),
    .LsuCachelessWishbonePlugin_logic_bridge_down_STB      (lsu_cacheless_stb),
    .LsuCachelessWishbonePlugin_logic_bridge_down_ACK      (lsu_cacheless_ack),
    .LsuCachelessWishbonePlugin_logic_bridge_down_WE       (lsu_cacheless_we),
    .LsuCachelessWishbonePlugin_logic_bridge_down_ADR      (lsu_cacheless_adr),
    .LsuCachelessWishbonePlugin_logic_bridge_down_DAT_MISO (lsu_cacheless_d_miso),
    .LsuCachelessWishbonePlugin_logic_bridge_down_DAT_MOSI (lsu_cacheless_d_mosi),
    .LsuCachelessWishbonePlugin_logic_bridge_down_SEL      (lsu_cacheless_sel),
    .LsuCachelessWishbonePlugin_logic_bridge_down_ERR      (0),
    .LsuCachelessWishbonePlugin_logic_bridge_down_CTI      (),
    .LsuCachelessWishbonePlugin_logic_bridge_down_BTE      (),
    .FetchCachelessWishbonePlugin_logic_bridge_bus_CYC     (core_cyc),
    .FetchCachelessWishbonePlugin_logic_bridge_bus_STB     (core_stb),
    .FetchCachelessWishbonePlugin_logic_bridge_bus_ACK     (_core_ack),
    .FetchCachelessWishbonePlugin_logic_bridge_bus_WE      (core_we),
    .FetchCachelessWishbonePlugin_logic_bridge_bus_ADR     (fetch_bus_adr),
    .FetchCachelessWishbonePlugin_logic_bridge_bus_DAT_MISO(fetch_bus_d_miso),
    .FetchCachelessWishbonePlugin_logic_bridge_bus_DAT_MOSI(fetch_bus_d_mosi),
    .FetchCachelessWishbonePlugin_logic_bridge_bus_SEL     (fetch_bus_sel),
    .FetchCachelessWishbonePlugin_logic_bridge_bus_ERR     (0),
    .FetchCachelessWishbonePlugin_logic_bridge_bus_CTI     (),
    .FetchCachelessWishbonePlugin_logic_bridge_bus_BTE     (),
    .clk                                                   (clk_core),
    .reset                                                 (rst_core)
);

// assign mappings

`ifdef SIMULATION
assign fetch_bus_d_miso = (fetch_rom_index < FETCH_ROM_WORDS) ? fetch_rom[fetch_rom_index] : 32'b0;
assign lsu_bus_d_miso = (lsu_rom_index < FETCH_ROM_WORDS) ? fetch_rom[lsu_rom_index] : 32'b0;
`else
assign fetch_bus_d_miso = _core_data_in;
assign lsu_bus_d_miso = _data_mem_data_in;
`endif

assign lsu_cacheless_d_miso = lsu_bus_d_miso;
assign lsu_bus_adr = lsu_cacheless_adr;
assign lsu_bus_sel = lsu_cacheless_sel;
assign lsu_bus_d_mosi = lsu_cacheless_d_mosi;
assign data_mem_cyc = lsu_cacheless_cyc;
assign data_mem_stb = lsu_cacheless_stb;
assign data_mem_we = lsu_cacheless_we;
assign lsu_cacheless_ack = _data_mem_ack;

assign core_addr = {fetch_bus_adr, 2'b00};
assign core_data_out = fetch_bus_d_mosi;

assign lsu_addr_32 = {lsu_bus_adr, 2'b00};
assign data_mem_addr = lsu_addr_32;
assign data_mem_data_out = lsu_bus_d_mosi;

assign core_sel = fetch_bus_sel;
assign data_mem_sel = lsu_bus_sel;

endmodule
