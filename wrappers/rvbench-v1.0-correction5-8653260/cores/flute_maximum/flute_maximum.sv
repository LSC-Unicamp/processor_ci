`timescale 1ns / 1ps

`ifndef SIMULATION
`include "processor_ci_defines.vh"
`endif

// Bus type: AXI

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

// AXI masters from mkCore are connected to the Processor CI memory buses.
wire core_reset_n = ~rst_core;
logic reset_sent;
logic reset_ready;
logic reset_response_ready;
logic reset_request;
assign reset_request = core_reset_n && !reset_sent && reset_ready;
always_ff @(posedge clk_core or negedge core_reset_n) begin
    if (!core_reset_n) reset_sent <= 1'b0;
    else if (reset_request) reset_sent <= 1'b1;
end
logic  imem_awvalid;
logic [3 : 0] imem_awid;
logic [63 : 0] imem_awaddr;
logic [7 : 0] imem_awlen;
logic [2 : 0] imem_awsize;
logic [1 : 0] imem_awburst;
logic  imem_awlock;
logic [3 : 0] imem_awcache;
logic [2 : 0] imem_awprot;
logic [3 : 0] imem_awqos;
logic [3 : 0] imem_awregion;
logic  imem_awready;
logic  imem_wvalid;
logic [63 : 0] imem_wdata;
logic [7 : 0] imem_wstrb;
logic  imem_wlast;
logic  imem_wready;
logic  imem_bvalid;
logic [3 : 0] imem_bid;
logic [1 : 0] imem_bresp;
logic  imem_bready;
logic  imem_arvalid;
logic [3 : 0] imem_arid;
logic [63 : 0] imem_araddr;
logic [7 : 0] imem_arlen;
logic [2 : 0] imem_arsize;
logic [1 : 0] imem_arburst;
logic  imem_arlock;
logic [3 : 0] imem_arcache;
logic [2 : 0] imem_arprot;
logic [3 : 0] imem_arqos;
logic [3 : 0] imem_arregion;
logic  imem_arready;
logic  imem_rvalid;
logic [3 : 0] imem_rid;
logic [63 : 0] imem_rdata;
logic [1 : 0] imem_rresp;
logic  imem_rlast;
logic  imem_rready;
logic  dmem_awvalid;
logic [3 : 0] dmem_awid;
logic [63 : 0] dmem_awaddr;
logic [7 : 0] dmem_awlen;
logic [2 : 0] dmem_awsize;
logic [1 : 0] dmem_awburst;
logic  dmem_awlock;
logic [3 : 0] dmem_awcache;
logic [2 : 0] dmem_awprot;
logic [3 : 0] dmem_awqos;
logic [3 : 0] dmem_awregion;
logic  dmem_awready;
logic  dmem_wvalid;
logic [63 : 0] dmem_wdata;
logic [7 : 0] dmem_wstrb;
logic  dmem_wlast;
logic  dmem_wready;
logic  dmem_bvalid;
logic [3 : 0] dmem_bid;
logic [1 : 0] dmem_bresp;
logic  dmem_bready;
logic  dmem_arvalid;
logic [3 : 0] dmem_arid;
logic [63 : 0] dmem_araddr;
logic [7 : 0] dmem_arlen;
logic [2 : 0] dmem_arsize;
logic [1 : 0] dmem_arburst;
logic  dmem_arlock;
logic [3 : 0] dmem_arcache;
logic [2 : 0] dmem_arprot;
logic [3 : 0] dmem_arqos;
logic [3 : 0] dmem_arregion;
logic  dmem_arready;
logic  dmem_rvalid;
logic [3 : 0] dmem_rid;
logic [63 : 0] dmem_rdata;
logic [1 : 0] dmem_rresp;
logic  dmem_rlast;
logic  dmem_rready;
mkCore Processor (
    .RST_N_dm_power_on_reset(core_reset_n),
    .CLK(clk_core),
    .RST_N(core_reset_n),
    .cpu_reset_server_request_put(1'b1),
    .EN_cpu_reset_server_request_put(reset_request),
    .RDY_cpu_reset_server_request_put(reset_ready),
    .EN_cpu_reset_server_response_get(reset_response_ready),
    .cpu_reset_server_response_get(),
    .RDY_cpu_reset_server_response_get(reset_response_ready),
    .cpu_imem_master_awvalid(imem_awvalid),
    .cpu_imem_master_awid(imem_awid),
    .cpu_imem_master_awaddr(imem_awaddr),
    .cpu_imem_master_awlen(imem_awlen),
    .cpu_imem_master_awsize(imem_awsize),
    .cpu_imem_master_awburst(imem_awburst),
    .cpu_imem_master_awlock(imem_awlock),
    .cpu_imem_master_awcache(imem_awcache),
    .cpu_imem_master_awprot(imem_awprot),
    .cpu_imem_master_awqos(imem_awqos),
    .cpu_imem_master_awregion(imem_awregion),
    .cpu_imem_master_awready(imem_awready),
    .cpu_imem_master_wvalid(imem_wvalid),
    .cpu_imem_master_wdata(imem_wdata),
    .cpu_imem_master_wstrb(imem_wstrb),
    .cpu_imem_master_wlast(imem_wlast),
    .cpu_imem_master_wready(imem_wready),
    .cpu_imem_master_bvalid(imem_bvalid),
    .cpu_imem_master_bid(imem_bid),
    .cpu_imem_master_bresp(imem_bresp),
    .cpu_imem_master_bready(imem_bready),
    .cpu_imem_master_arvalid(imem_arvalid),
    .cpu_imem_master_arid(imem_arid),
    .cpu_imem_master_araddr(imem_araddr),
    .cpu_imem_master_arlen(imem_arlen),
    .cpu_imem_master_arsize(imem_arsize),
    .cpu_imem_master_arburst(imem_arburst),
    .cpu_imem_master_arlock(imem_arlock),
    .cpu_imem_master_arcache(imem_arcache),
    .cpu_imem_master_arprot(imem_arprot),
    .cpu_imem_master_arqos(imem_arqos),
    .cpu_imem_master_arregion(imem_arregion),
    .cpu_imem_master_arready(imem_arready),
    .cpu_imem_master_rvalid(imem_rvalid),
    .cpu_imem_master_rid(imem_rid),
    .cpu_imem_master_rdata(imem_rdata),
    .cpu_imem_master_rresp(imem_rresp),
    .cpu_imem_master_rlast(imem_rlast),
    .cpu_imem_master_rready(imem_rready),
    .core_mem_master_awvalid(dmem_awvalid),
    .core_mem_master_awid(dmem_awid),
    .core_mem_master_awaddr(dmem_awaddr),
    .core_mem_master_awlen(dmem_awlen),
    .core_mem_master_awsize(dmem_awsize),
    .core_mem_master_awburst(dmem_awburst),
    .core_mem_master_awlock(dmem_awlock),
    .core_mem_master_awcache(dmem_awcache),
    .core_mem_master_awprot(dmem_awprot),
    .core_mem_master_awqos(dmem_awqos),
    .core_mem_master_awregion(dmem_awregion),
    .core_mem_master_awready(dmem_awready),
    .core_mem_master_wvalid(dmem_wvalid),
    .core_mem_master_wdata(dmem_wdata),
    .core_mem_master_wstrb(dmem_wstrb),
    .core_mem_master_wlast(dmem_wlast),
    .core_mem_master_wready(dmem_wready),
    .core_mem_master_bvalid(dmem_bvalid),
    .core_mem_master_bid(dmem_bid),
    .core_mem_master_bresp(dmem_bresp),
    .core_mem_master_bready(dmem_bready),
    .core_mem_master_arvalid(dmem_arvalid),
    .core_mem_master_arid(dmem_arid),
    .core_mem_master_araddr(dmem_araddr),
    .core_mem_master_arlen(dmem_arlen),
    .core_mem_master_arsize(dmem_arsize),
    .core_mem_master_arburst(dmem_arburst),
    .core_mem_master_arlock(dmem_arlock),
    .core_mem_master_arcache(dmem_arcache),
    .core_mem_master_arprot(dmem_arprot),
    .core_mem_master_arqos(dmem_arqos),
    .core_mem_master_arregion(dmem_arregion),
    .core_mem_master_arready(dmem_arready),
    .core_mem_master_rvalid(dmem_rvalid),
    .core_mem_master_rid(dmem_rid),
    .core_mem_master_rdata(dmem_rdata),
    .core_mem_master_rresp(dmem_rresp),
    .core_mem_master_rlast(dmem_rlast),
    .core_mem_master_rready(dmem_rready),
    .dma_server_awvalid('0),
    .dma_server_awid('0),
    .dma_server_awaddr('0),
    .dma_server_awlen('0),
    .dma_server_awsize('0),
    .dma_server_awburst('0),
    .dma_server_awlock('0),
    .dma_server_awcache('0),
    .dma_server_awprot('0),
    .dma_server_awqos('0),
    .dma_server_awregion('0),
    .dma_server_awready(),
    .dma_server_wvalid('0),
    .dma_server_wdata('0),
    .dma_server_wstrb('0),
    .dma_server_wlast('0),
    .dma_server_wready(),
    .dma_server_bvalid(),
    .dma_server_bid(),
    .dma_server_bresp(),
    .dma_server_bready('0),
    .dma_server_arvalid('0),
    .dma_server_arid('0),
    .dma_server_araddr('0),
    .dma_server_arlen('0),
    .dma_server_arsize('0),
    .dma_server_arburst('0),
    .dma_server_arlock('0),
    .dma_server_arcache('0),
    .dma_server_arprot('0),
    .dma_server_arqos('0),
    .dma_server_arregion('0),
    .dma_server_arready(),
    .dma_server_rvalid(),
    .dma_server_rid(),
    .dma_server_rdata(),
    .dma_server_rresp(),
    .dma_server_rlast(),
    .dma_server_rready('0),
    .core_external_interrupt_sources_0_m_interrupt_req_set_not_clear('0),
    .core_external_interrupt_sources_1_m_interrupt_req_set_not_clear('0),
    .core_external_interrupt_sources_2_m_interrupt_req_set_not_clear('0),
    .core_external_interrupt_sources_3_m_interrupt_req_set_not_clear('0),
    .core_external_interrupt_sources_4_m_interrupt_req_set_not_clear('0),
    .core_external_interrupt_sources_5_m_interrupt_req_set_not_clear('0),
    .core_external_interrupt_sources_6_m_interrupt_req_set_not_clear('0),
    .core_external_interrupt_sources_7_m_interrupt_req_set_not_clear('0),
    .core_external_interrupt_sources_8_m_interrupt_req_set_not_clear('0),
    .core_external_interrupt_sources_9_m_interrupt_req_set_not_clear('0),
    .core_external_interrupt_sources_10_m_interrupt_req_set_not_clear('0),
    .core_external_interrupt_sources_11_m_interrupt_req_set_not_clear('0),
    .core_external_interrupt_sources_12_m_interrupt_req_set_not_clear('0),
    .core_external_interrupt_sources_13_m_interrupt_req_set_not_clear('0),
    .core_external_interrupt_sources_14_m_interrupt_req_set_not_clear('0),
    .core_external_interrupt_sources_15_m_interrupt_req_set_not_clear('0),
    .nmi_req_set_not_clear('0),
    .dm_dmi_read_addr_dm_addr('0),
    .EN_dm_dmi_read_addr('0),
    .RDY_dm_dmi_read_addr(),
    .EN_dm_dmi_read_data('0),
    .dm_dmi_read_data(),
    .RDY_dm_dmi_read_data(),
    .dm_dmi_write_dm_addr('0),
    .dm_dmi_write_dm_word('0),
    .EN_dm_dmi_write('0),
    .RDY_dm_dmi_write(),
    .EN_ndm_reset_client_request_get('0),
    .ndm_reset_client_request_get(),
    .RDY_ndm_reset_client_request_get(),
    .ndm_reset_client_response_put('0),
    .EN_ndm_reset_client_response_put('0),
    .RDY_ndm_reset_client_response_put(),
    .set_verbosity_verbosity('0),
    .set_verbosity_logdelay('0),
    .EN_set_verbosity('0),
    .RDY_set_verbosity(),
    .set_watch_tohost_watch_tohost('0),
    .set_watch_tohost_tohost_addr('0),
    .EN_set_watch_tohost('0),
    .RDY_set_watch_tohost(),
    .mv_tohost_value(),
    .RDY_mv_tohost_value(),
    .EN_ma_ddr4_ready(reset_request),
    .RDY_ma_ddr4_ready(),
    .mv_status()
);
rvbench_axi64_wb32 u_imem_adapter (
    .clk(clk_core),
    .rst_n(core_reset_n),
    .awvalid(imem_awvalid),
    .awid(imem_awid),
    .awaddr(imem_awaddr),
    .awlen(imem_awlen),
    .awsize(imem_awsize),
    .awready(imem_awready),
    .wvalid(imem_wvalid),
    .wdata(imem_wdata),
    .wstrb(imem_wstrb),
    .wlast(imem_wlast),
    .wready(imem_wready),
    .bvalid(imem_bvalid),
    .bid(imem_bid),
    .bresp(imem_bresp),
    .bready(imem_bready),
    .arvalid(imem_arvalid),
    .arid(imem_arid),
    .araddr(imem_araddr),
    .arlen(imem_arlen),
    .arsize(imem_arsize),
    .arready(imem_arready),
    .rvalid(imem_rvalid),
    .rid(imem_rid),
    .rdata(imem_rdata),
    .rresp(imem_rresp),
    .rlast(imem_rlast),
    .rready(imem_rready),
    .wb_cyc(core_cyc),
    .wb_stb(core_stb),
    .wb_we(core_we),
    .wb_sel(core_sel),
    .wb_addr(core_addr),
    .wb_wdata(core_data_out),
    .wb_rdata(_core_data_in),
    .wb_ack(_core_ack)
);
rvbench_axi64_wb32 u_dmem_adapter (
    .clk(clk_core),
    .rst_n(core_reset_n),
    .awvalid(dmem_awvalid),
    .awid(dmem_awid),
    .awaddr(dmem_awaddr),
    .awlen(dmem_awlen),
    .awsize(dmem_awsize),
    .awready(dmem_awready),
    .wvalid(dmem_wvalid),
    .wdata(dmem_wdata),
    .wstrb(dmem_wstrb),
    .wlast(dmem_wlast),
    .wready(dmem_wready),
    .bvalid(dmem_bvalid),
    .bid(dmem_bid),
    .bresp(dmem_bresp),
    .bready(dmem_bready),
    .arvalid(dmem_arvalid),
    .arid(dmem_arid),
    .araddr(dmem_araddr),
    .arlen(dmem_arlen),
    .arsize(dmem_arsize),
    .arready(dmem_arready),
    .rvalid(dmem_rvalid),
    .rid(dmem_rid),
    .rdata(dmem_rdata),
    .rresp(dmem_rresp),
    .rlast(dmem_rlast),
    .rready(dmem_rready),
    .wb_cyc(data_mem_cyc),
    .wb_stb(data_mem_stb),
    .wb_we(data_mem_we),
    .wb_sel(data_mem_sel),
    .wb_addr(data_mem_addr),
    .wb_wdata(data_mem_data_out),
    .wb_rdata(_data_mem_data_in),
    .wb_ack(_data_mem_ack)
);
endmodule
module rvbench_axi64_wb32 #(
    parameter int ID_WIDTH = 4
) (
    input  logic clk,
    input  logic rst_n,
    input  logic awvalid,
    input  logic [ID_WIDTH-1:0] awid,
    input  logic [63:0] awaddr,
    input  logic [7:0] awlen,
    input  logic [2:0] awsize,
    output logic awready,
    input  logic wvalid,
    input  logic [63:0] wdata,
    input  logic [7:0] wstrb,
    input  logic wlast,
    output logic wready,
    output logic bvalid,
    output logic [ID_WIDTH-1:0] bid,
    output logic [1:0] bresp,
    input  logic bready,
    input  logic arvalid,
    input  logic [ID_WIDTH-1:0] arid,
    input  logic [63:0] araddr,
    input  logic [7:0] arlen,
    input  logic [2:0] arsize,
    output logic arready,
    output logic rvalid,
    output logic [ID_WIDTH-1:0] rid,
    output logic [63:0] rdata,
    output logic [1:0] rresp,
    output logic rlast,
    input  logic rready,
    output logic wb_cyc,
    output logic wb_stb,
    output logic wb_we,
    output logic [3:0] wb_sel,
    output logic [31:0] wb_addr,
    output logic [31:0] wb_wdata,
    input  logic [31:0] wb_rdata,
    input  logic wb_ack
);
    typedef enum logic [2:0] {IDLE, READ_LO, READ_HI, WRITE_LO, WRITE_HI, WRITE_RESP} state_t;
    state_t state;
    logic [63:0] beat_addr;
    logic [7:0] beats_left;
    logic [2:0] beat_size;
    logic [ID_WIDTH-1:0] transaction_id;
    logic [31:0] read_lo;
    logic [31:0] mapped_addr;

    always_comb begin
        mapped_addr = beat_addr[31:0];
        if (mapped_addr[31]) mapped_addr = mapped_addr - 32'h8000_0000;
        wb_addr = {mapped_addr[31:3], 3'b000} + ((state == READ_HI || state == WRITE_HI) ? 32'd4 : 32'd0);
        wb_cyc = (state == READ_LO || state == READ_HI || ((state == WRITE_LO || state == WRITE_HI) && wvalid));
        wb_stb = wb_cyc;
        wb_we = (state == WRITE_LO || state == WRITE_HI);
        wb_sel = (state == WRITE_LO) ? wstrb[3:0] :
                 (state == WRITE_HI) ? wstrb[7:4] : 4'hf;
        wb_wdata = (state == WRITE_HI) ? wdata[63:32] : wdata[31:0];
        arready = (state == IDLE);
        awready = (state == IDLE && !arvalid);
        wready = (state == WRITE_HI && wb_ack);
        bvalid = (state == WRITE_RESP);
        bid = transaction_id;
        bresp = 2'b00;
        rvalid = (state == READ_HI && wb_ack);
        rid = transaction_id;
        rdata = {wb_rdata, read_lo};
        rresp = 2'b00;
        rlast = (beats_left == 0);
    end

    always_ff @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            state <= IDLE;
            beat_addr <= '0;
            beats_left <= '0;
            beat_size <= '0;
            transaction_id <= '0;
            read_lo <= '0;
        end else begin
            case (state)
                IDLE: begin
                    if (arvalid) begin
                        beat_addr <= araddr;
                        beats_left <= arlen;
                        beat_size <= arsize;
                        transaction_id <= arid;
                        state <= READ_LO;
                    end else if (awvalid) begin
                        beat_addr <= awaddr;
                        beats_left <= awlen;
                        beat_size <= awsize;
                        transaction_id <= awid;
                        state <= WRITE_LO;
                    end
                end
                READ_LO: if (wb_ack) begin
                    read_lo <= wb_rdata;
                    state <= READ_HI;
                end
                READ_HI: if (wb_ack && rready) begin
                    if (beats_left == 0) state <= IDLE;
                    else begin
                        beats_left <= beats_left - 1'b1;
                        beat_addr <= beat_addr + (64'd1 << beat_size);
                        state <= READ_LO;
                    end
                end
                WRITE_LO: if (wvalid && wb_ack) state <= WRITE_HI;
                WRITE_HI: if (wvalid && wb_ack) begin
                    if (beats_left == 0 || wlast) state <= WRITE_RESP;
                    else begin
                        beats_left <= beats_left - 1'b1;
                        beat_addr <= beat_addr + (64'd1 << beat_size);
                        state <= WRITE_LO;
                    end
                end
                WRITE_RESP: if (bready) state <= IDLE;
                default: state <= IDLE;
            endcase
        end
    end
endmodule
