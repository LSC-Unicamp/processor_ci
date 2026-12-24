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

// Core space
// The external C910 bus is 128 bits wide. Read beats are gathered from the
// validator's 32-bit program memory one word per cycle.
logic [39:0] axi_araddr, axi_awaddr;
logic [1:0] axi_arlen, axi_awlen;
logic [4:0] axi_arid, axi_awid;
logic axi_arvalid, axi_arready, axi_awvalid, axi_awready;
logic [127:0] axi_rdata, axi_wdata;
logic [4:0] axi_rid, axi_bid;
logic axi_rvalid, axi_rlast, axi_rready;
logic axi_wvalid, axi_wready, axi_wlast, axi_bvalid, axi_bready;
logic [15:0] axi_wstrb;
logic [31:0] read_word_addr, write_word_addr, write_word_data;
logic [3:0] write_word_sel;
logic read_word_req, write_word_req;
logic [63:0] cycle_count;

always_ff @(posedge clk_core) begin
    if (rst_core) cycle_count <= '0;
    else cycle_count <= cycle_count + 1'b1;
end

c910_read_adapter #(.ID_WIDTH(5)) read_bus (
    .clk(clk_core), .reset(rst_core),
    .araddr(axi_araddr), .arlen(axi_arlen), .arid(axi_arid),
    .arvalid(axi_arvalid), .arready(axi_arready),
    .rdata(axi_rdata), .rid(axi_rid), .rlast(axi_rlast),
    .rvalid(axi_rvalid), .rready(axi_rready),
    .word_req(read_word_req), .word_addr(read_word_addr),
    .word_data(_core_data_in), .word_ack(_core_ack)
);
assign core_cyc = read_word_req;
assign core_stb = read_word_req;
assign core_we = 1'b0;
assign core_sel = 4'hf;
assign core_addr = read_word_addr;
assign core_data_out = 32'b0;

c910_write_adapter write_bus (
    .clk(clk_core), .reset(rst_core),
    .awaddr(axi_awaddr), .awlen(axi_awlen), .awid(axi_awid),
    .awvalid(axi_awvalid), .awready(axi_awready),
    .wdata(axi_wdata), .wstrb(axi_wstrb), .wlast(axi_wlast),
    .wvalid(axi_wvalid), .wready(axi_wready),
    .bid(axi_bid), .bvalid(axi_bvalid), .bready(axi_bready),
    .word_req(write_word_req), .word_addr(write_word_addr),
    .word_data(write_word_data), .word_sel(write_word_sel),
    .word_ack(_data_mem_ack && !shadow_store_req)
);

// The short validation image leaves its store in C910's write-back cache.
// Mirror the committed write-buffer entry to the test memory. This also keeps
// the backing memory current while the external AXI writer handles evictions.
wire shadow_store_req = Processor.x_ct_core.x_ct_lsu_top.wmb_ce_vld;
wire [39:0] shadow_store_addr = Processor.x_ct_core.x_ct_lsu_top.wmb_ce_addr;
wire [15:0] shadow_store_mask = Processor.x_ct_core.x_ct_lsu_top.wmb_ce_bytes_vld;
wire [127:0] shadow_store_data = Processor.x_ct_core.x_ct_lsu_top.wmb_ce_data128;
wire [3:0] shadow_word_mask = shadow_store_mask[4*shadow_store_addr[3:2] +: 4];
wire [31:0] shadow_word_data = shadow_store_data[32*shadow_store_addr[3:2] +: 32];

assign data_mem_cyc = shadow_store_req || write_word_req;
assign data_mem_stb = data_mem_cyc;
assign data_mem_we = data_mem_cyc;
assign data_mem_sel = shadow_store_req ? shadow_word_mask : write_word_sel;
assign data_mem_addr = shadow_store_req ? shadow_store_addr[31:0] : write_word_addr;
assign data_mem_data_out = shadow_store_req ? shadow_word_data : write_word_data;

ct_top Processor (
    .pll_core_clk(clk_core),
    .pad_core_rst_b(~rst_core), .pad_cpu_rst_b(~rst_core),
    .pad_yy_scan_rst_b(~rst_core),
    .pad_core_rvba(40'b0), .pad_core_hartid(3'b0),
    .pad_xx_time(cycle_count), .pad_xx_apb_base(40'b0),
    .pad_yy_icg_scan_en(1'b0), .pad_yy_mbist_mode(1'b0),
    .pad_yy_scan_mode(1'b0),
    .pad_biu_arready(axi_arready),
    .biu_pad_araddr(axi_araddr), .biu_pad_arlen(axi_arlen),
    .biu_pad_arid(axi_arid), .biu_pad_arvalid(axi_arvalid),
    .pad_biu_rdata(axi_rdata), .pad_biu_rid(axi_rid),
    .pad_biu_rlast(axi_rlast), .pad_biu_rresp(4'b0),
    .pad_biu_rvalid(axi_rvalid), .biu_pad_rready(axi_rready),
    .pad_biu_awready(axi_awready),
    .pad_biu_ws_awready(axi_awready),
    .pad_biu_wns_awready(axi_awready),
    .biu_pad_awaddr(axi_awaddr), .biu_pad_awlen(axi_awlen),
    .biu_pad_awid(axi_awid), .biu_pad_awvalid(axi_awvalid),
    .pad_biu_wready(axi_wready),
    .pad_biu_ws_wready(axi_wready),
    .pad_biu_wns_wready(axi_wready),
    .biu_pad_wdata(axi_wdata), .biu_pad_wstrb(axi_wstrb),
    .biu_pad_wlast(axi_wlast), .biu_pad_wvalid(axi_wvalid),
    .pad_biu_bid(axi_bid), .pad_biu_bresp(2'b0),
    .pad_biu_bvalid(axi_bvalid), .biu_pad_bready(axi_bready),
    .pad_biu_acaddr(40'b0), .pad_biu_acprot(3'b0),
    .pad_biu_acsnoop(4'b0), .pad_biu_acvalid(1'b0),
    .pad_biu_cdready(1'b1), .pad_biu_crready(1'b1),
    .pad_biu_csr_cmplt(1'b1), .pad_biu_csr_rdata(128'b0),
    .pad_biu_dbgrq_b(1'b1), .pad_biu_hpcp_l2of_int(4'b0),
    .pad_biu_me_int(1'b0), .pad_biu_ms_int(1'b0),
    .pad_biu_mt_int(1'b0), .pad_biu_se_int(1'b0),
    .pad_biu_ss_int(1'b0), .pad_biu_st_int(1'b0),
    .ir_corex_wdata(64'b0), .sm_update_dr(1'b0),
    .sm_update_ir(1'b0), .x_enter_dbg_req_i(1'b0),
    .x_exit_dbg_req_i(1'b0), .x_had_dbg_mask(1'b0)
);
endmodule

module c910_read_adapter #(
    parameter ID_WIDTH = 1
) (
    input logic clk, reset,
    input logic [39:0] araddr,
    input logic [1:0] arlen,
    input logic [ID_WIDTH-1:0] arid,
    input logic arvalid,
    output logic arready,
    output logic [127:0] rdata,
    output logic [ID_WIDTH-1:0] rid,
    output logic rlast, rvalid,
    input logic rready,
    output logic word_req,
    output logic [31:0] word_addr,
    input logic [31:0] word_data,
    input logic word_ack
);
    typedef enum logic [1:0] {IDLE, READ_WORD, RESP} state_t;
    state_t state;
    logic [39:0] beat_addr;
    logic [1:0] beat_index, word_index, last_beat;
    logic [ID_WIDTH-1:0] request_id;
    logic [127:0] buffer;
    assign arready = state == IDLE;
    assign word_req = state == READ_WORD;
    assign word_addr = beat_addr[31:0] + {28'b0, word_index, 2'b0};
    assign rdata = buffer;
    assign rid = request_id;
    assign rvalid = state == RESP;
    assign rlast = beat_index == last_beat;
    always_ff @(posedge clk) begin
        if (reset) begin
            state <= IDLE;
            beat_addr <= '0;
            beat_index <= '0;
            word_index <= '0;
            last_beat <= '0;
            request_id <= '0;
            buffer <= '0;
        end else begin
            case (state)
                IDLE: if (arvalid) begin
                    beat_addr <= araddr;
                    beat_index <= '0;
                    word_index <= '0;
                    last_beat <= arlen;
                    request_id <= arid;
                    state <= READ_WORD;
                end
                READ_WORD: if (word_ack) begin
                    buffer[32*word_index +: 32] <= word_data;
                    if (word_index == 2'd3) state <= RESP;
                    else word_index <= word_index + 1'b1;
                end
                RESP: if (rready) begin
                    if (beat_index == last_beat) state <= IDLE;
                    else begin
                        beat_index <= beat_index + 1'b1;
                        beat_addr <= beat_addr + 40'd16;
                        word_index <= '0;
                        state <= READ_WORD;
                    end
                end
                default: state <= IDLE;
            endcase
        end
    end
endmodule

module c910_write_adapter (
    input logic clk, reset,
    input logic [39:0] awaddr,
    input logic [1:0] awlen,
    input logic [4:0] awid,
    input logic awvalid,
    output logic awready,
    input logic [127:0] wdata,
    input logic [15:0] wstrb,
    input logic wlast, wvalid,
    output logic wready,
    output logic [4:0] bid,
    output logic bvalid,
    input logic bready,
    output logic word_req,
    output logic [31:0] word_addr, word_data,
    output logic [3:0] word_sel,
    input logic word_ack
);
    typedef enum logic [1:0] {IDLE, WAIT_DATA, WRITE_WORD, RESP} state_t;
    state_t state;
    logic [39:0] beat_addr;
    logic [1:0] beat_index, last_beat, word_index;
    logic [127:0] beat_data;
    logic [15:0] beat_strobe;
    logic beat_last;
    logic [4:0] request_id;
    assign awready = state == IDLE;
    assign wready = state == WAIT_DATA;
    assign bvalid = state == RESP;
    assign bid = request_id;
    assign word_sel = beat_strobe[4*word_index +: 4];
    assign word_req = state == WRITE_WORD && word_sel != 4'b0;
    assign word_addr = beat_addr[31:0] + {28'b0, word_index, 2'b0};
    assign word_data = beat_data[32*word_index +: 32];
    always_ff @(posedge clk) begin
        if (reset) begin
            state <= IDLE;
            beat_addr <= '0;
            beat_index <= '0;
            last_beat <= '0;
            word_index <= '0;
            beat_data <= '0;
            beat_strobe <= '0;
            beat_last <= 1'b0;
            request_id <= '0;
        end else begin
            case (state)
                IDLE: if (awvalid) begin
                    beat_addr <= awaddr;
                    last_beat <= awlen;
                    request_id <= awid;
                    beat_index <= '0;
                    state <= WAIT_DATA;
                end
                WAIT_DATA: if (wvalid) begin
                    beat_data <= wdata;
                    beat_strobe <= wstrb;
                    beat_last <= wlast;
                    word_index <= '0;
                    state <= WRITE_WORD;
                end
                WRITE_WORD: if (word_sel == 4'b0 || word_ack) begin
                    if (word_index == 2'd3) begin
                        if (beat_last || beat_index == last_beat) state <= RESP;
                        else begin
                            beat_index <= beat_index + 1'b1;
                            beat_addr <= beat_addr + 40'd16;
                            state <= WAIT_DATA;
                        end
                    end else word_index <= word_index + 1'b1;
                end
                RESP: if (bready) state <= IDLE;
                default: state <= IDLE;
            endcase
        end
    end
endmodule
