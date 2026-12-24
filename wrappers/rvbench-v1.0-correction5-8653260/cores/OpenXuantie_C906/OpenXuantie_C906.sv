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
// The C906 fetches 128-bit AXI beats. Each beat is assembled from four
// 32-bit accesses to the validator's program memory.
logic [39:0] ifu_araddr;
logic [1:0] ifu_arlen;
logic ifu_arvalid, ifu_arready;
logic ifu_arid;
logic [127:0] ifu_rdata;
logic ifu_rvalid, ifu_rlast;
logic ifu_rid;
logic [31:0] ifu_word_addr;
logic ifu_word_req;
logic [63:0] cycle_count;

always_ff @(posedge clk_core) begin
    if (rst_core) cycle_count <= '0;
    else cycle_count <= cycle_count + 1'b1;
end

c906_read_adapter #(.ID_WIDTH(1)) instruction_bus (
    .clk(clk_core), .reset(rst_core),
    .araddr(ifu_araddr), .arlen(ifu_arlen), .arid(ifu_arid),
    .arvalid(ifu_arvalid), .arready(ifu_arready),
    .rdata(ifu_rdata), .rid(ifu_rid), .rlast(ifu_rlast),
    .rvalid(ifu_rvalid), .rready(1'b1),
    .word_req(ifu_word_req), .word_addr(ifu_word_addr),
    .word_data(_core_data_in), .word_ack(_core_ack)
);

assign core_cyc = ifu_word_req;
assign core_stb = ifu_word_req;
assign core_we = 1'b0;
assign core_sel = 4'hf;
assign core_addr = ifu_word_addr;
assign core_data_out = 32'b0;

logic [39:0] lsu_araddr, stb_awaddr, vb_awaddr;
logic [1:0] lsu_arlen, stb_awlen, vb_awlen;
logic [3:0] lsu_arid;
logic [1:0] stb_awid, vb_awid;
logic lsu_arvalid, lsu_arready;
logic stb_awvalid, stb_awready, stb_wvalid, stb_wready, stb_wlast;
logic vb_awvalid, vb_awready, vb_wvalid, vb_wready, vb_wlast;
logic [127:0] stb_wdata, vb_wdata;
logic [15:0] stb_wstrb, vb_wstrb;
logic [127:0] lsu_rdata;
logic [3:0] lsu_rid;
logic lsu_rvalid, lsu_rlast;
logic [31:0] data_word_addr, data_word_out;
logic [3:0] data_word_sel;
logic data_word_req, data_word_we;

c906_data_adapter data_bus (
    .clk(clk_core), .reset(rst_core),
    .araddr(lsu_araddr), .arlen(lsu_arlen), .arid(lsu_arid),
    .arvalid(lsu_arvalid), .arready(lsu_arready),
    .rdata(lsu_rdata), .rid(lsu_rid), .rlast(lsu_rlast),
    .rvalid(lsu_rvalid), .rready(1'b1),
    .stb_awaddr(stb_awaddr), .stb_awlen(stb_awlen),
    .stb_awvalid(stb_awvalid), .stb_awready(stb_awready),
    .stb_wdata(stb_wdata), .stb_wstrb(stb_wstrb),
    .stb_wlast(stb_wlast), .stb_wvalid(stb_wvalid),
    .stb_wready(stb_wready),
    .vb_awaddr(vb_awaddr), .vb_awlen(vb_awlen),
    .vb_awvalid(vb_awvalid), .vb_awready(vb_awready),
    .vb_wdata(vb_wdata), .vb_wstrb(vb_wstrb),
    .vb_wlast(vb_wlast), .vb_wvalid(vb_wvalid),
    .vb_wready(vb_wready),
    .word_req(data_word_req), .word_we(data_word_we),
    .word_addr(data_word_addr), .word_data_out(data_word_out),
    .word_sel(data_word_sel), .word_data_in(_data_mem_data_in),
    .word_ack(_data_mem_ack && !shadow_store_req)
);

// C906 has a write-back D-cache. Mirror each committed store-buffer request
// into the test memory so short programs expose their stores without waiting
// for a cache-line eviction. The regular BIU path handles reads/writebacks.
wire shadow_store_req = Processor.x_aq_core.x_aq_lsu_top.dc_stb_req;
wire [39:0] shadow_store_addr = Processor.x_aq_core.x_aq_lsu_top.dc_stb_pa;
wire [63:0] shadow_store_data = Processor.x_aq_core.x_aq_lsu_top.dc_stb_data;
wire [7:0] shadow_store_mask = Processor.x_aq_core.x_aq_lsu_top.dc_stb_bytes_vld;
wire [3:0] shadow_word_mask = shadow_store_addr[2] ?
    shadow_store_mask[7:4] : shadow_store_mask[3:0];
wire [31:0] shadow_word_data = shadow_store_addr[2] ?
    shadow_store_data[63:32] : shadow_store_data[31:0];

assign data_mem_cyc = shadow_store_req || data_word_req;
assign data_mem_stb = data_mem_cyc;
assign data_mem_we = shadow_store_req || data_word_we;
assign data_mem_sel = shadow_store_req ? shadow_word_mask : data_word_sel;
assign data_mem_addr = shadow_store_req ? shadow_store_addr[31:0] : data_word_addr;
assign data_mem_data_out = shadow_store_req ? shadow_word_data : data_word_out;

aq_top Processor (
    .forever_cpuclk(clk_core), .cpurst_b(~rst_core),
    .sys_apb_clk(clk_core), .sys_apb_rst_b(~rst_core),
    .clint_cpuio_time(cycle_count),
    .pad_biu_coreid(3'b0), .pad_yy_icg_scan_en(1'b0),
    .pad_yy_scan_mode(1'b0), .sysio_cp0_apb_base(40'b0),
    .sysio_cpuio_me_int(1'b0), .sysio_cpuio_ms_int(1'b0),
    .sysio_cpuio_mt_int(1'b0), .sysio_cpuio_se_int(1'b0),
    .sysio_cpuio_ss_int(1'b0), .sysio_cpuio_st_int(1'b0),
    .sysio_xx_rvba(40'b0),
    .tdt_dm_dtu_ack_havereset(1'b0),
    .tdt_dm_dtu_async_halt_req(1'b0),
    .tdt_dm_dtu_halt_on_reset(1'b0), .tdt_dm_dtu_halt_req(1'b0),
    .tdt_dm_dtu_itr(32'b0), .tdt_dm_dtu_itr_vld(1'b0),
    .tdt_dm_dtu_resume_req(1'b0), .tdt_dm_dtu_wdata(64'b0),
    .tdt_dm_dtu_wr_flg(2'b0), .tdt_dm_dtu_wr_vld(1'b0),
    .biu_ifu_arready(ifu_arready), .biu_ifu_rdata(ifu_rdata),
    .biu_ifu_rid(ifu_rid), .biu_ifu_rlast(ifu_rlast),
    .biu_ifu_rresp(2'b0), .biu_ifu_rvalid(ifu_rvalid),
    .ifu_biu_araddr(ifu_araddr), .ifu_biu_arid(ifu_arid),
    .ifu_biu_arlen(ifu_arlen), .ifu_biu_arvalid(ifu_arvalid),
    .biu_lsu_arready(lsu_arready), .biu_lsu_no_op(1'b1),
    .biu_lsu_rdata(lsu_rdata), .biu_lsu_rid(lsu_rid),
    .biu_lsu_rlast(lsu_rlast), .biu_lsu_rresp(2'b0),
    .biu_lsu_rvalid(lsu_rvalid),
    .lsu_biu_araddr(lsu_araddr), .lsu_biu_arid(lsu_arid),
    .lsu_biu_arlen(lsu_arlen), .lsu_biu_arvalid(lsu_arvalid),
    .biu_lsu_stb_awready(stb_awready),
    .biu_lsu_stb_wready(stb_wready),
    .lsu_biu_stb_awaddr(stb_awaddr),
    .lsu_biu_stb_awid(stb_awid),
    .lsu_biu_stb_awlen(stb_awlen),
    .lsu_biu_stb_awvalid(stb_awvalid),
    .lsu_biu_stb_wdata(stb_wdata),
    .lsu_biu_stb_wstrb(stb_wstrb),
    .lsu_biu_stb_wlast(stb_wlast),
    .lsu_biu_stb_wvalid(stb_wvalid),
    .biu_lsu_vb_awready(vb_awready),
    .biu_lsu_vb_wready(vb_wready),
    .lsu_biu_vb_awaddr(vb_awaddr),
    .lsu_biu_vb_awid(vb_awid),
    .lsu_biu_vb_awlen(vb_awlen),
    .lsu_biu_vb_awvalid(vb_awvalid),
    .lsu_biu_vb_wdata(vb_wdata),
    .lsu_biu_vb_wstrb(vb_wstrb),
    .lsu_biu_vb_wlast(vb_wlast),
    .lsu_biu_vb_wvalid(vb_wvalid)
);
endmodule

module c906_read_adapter #(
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

module c906_data_adapter (
    input logic clk, reset,
    input logic [39:0] araddr,
    input logic [1:0] arlen,
    input logic [3:0] arid,
    input logic arvalid,
    output logic arready,
    output logic [127:0] rdata,
    output logic [3:0] rid,
    output logic rlast, rvalid,
    input logic rready,
    input logic [39:0] stb_awaddr,
    input logic [1:0] stb_awlen,
    input logic stb_awvalid,
    output logic stb_awready,
    input logic [127:0] stb_wdata,
    input logic [15:0] stb_wstrb,
    input logic stb_wlast, stb_wvalid,
    output logic stb_wready,
    input logic [39:0] vb_awaddr,
    input logic [1:0] vb_awlen,
    input logic vb_awvalid,
    output logic vb_awready,
    input logic [127:0] vb_wdata,
    input logic [15:0] vb_wstrb,
    input logic vb_wlast, vb_wvalid,
    output logic vb_wready,
    output logic word_req, word_we,
    output logic [31:0] word_addr, word_data_out,
    output logic [3:0] word_sel,
    input logic [31:0] word_data_in,
    input logic word_ack
);
    typedef enum logic [2:0] {IDLE, READ_WORD, READ_RESP, WRITE_WAIT, WRITE_WORD} state_t;
    state_t state;
    logic [39:0] beat_addr;
    logic [1:0] beat_index, word_index, last_beat;
    logic [3:0] request_id;
    logic [127:0] read_buffer, write_buffer;
    logic [15:0] write_strobe;
    logic write_last, write_vb;
    assign stb_awready = state == IDLE;
    assign vb_awready = state == IDLE && !stb_awvalid;
    assign arready = state == IDLE && !stb_awvalid && !vb_awvalid;
    assign stb_wready = state == WRITE_WAIT && !write_vb;
    assign vb_wready = state == WRITE_WAIT && write_vb;
    assign rdata = read_buffer;
    assign rid = request_id;
    assign rvalid = state == READ_RESP;
    assign rlast = beat_index == last_beat;
    assign word_we = state == WRITE_WORD;
    assign word_sel = word_we ? write_strobe[4*word_index +: 4] : 4'hf;
    assign word_req = state == READ_WORD || (word_we && word_sel != 4'b0);
    assign word_addr = beat_addr[31:0] + {28'b0, word_index, 2'b0};
    assign word_data_out = write_buffer[32*word_index +: 32];
    always_ff @(posedge clk) begin
        if (reset) begin
            state <= IDLE;
            beat_addr <= '0;
            beat_index <= '0;
            word_index <= '0;
            last_beat <= '0;
            request_id <= '0;
            read_buffer <= '0;
            write_buffer <= '0;
            write_strobe <= '0;
            write_last <= 1'b0;
            write_vb <= 1'b0;
        end else begin
            case (state)
                IDLE: begin
                    if (stb_awvalid || vb_awvalid) begin
                        write_vb <= !stb_awvalid;
                        beat_addr <= stb_awvalid ? stb_awaddr : vb_awaddr;
                        last_beat <= stb_awvalid ? stb_awlen : vb_awlen;
                        beat_index <= '0;
                        state <= WRITE_WAIT;
                    end else if (arvalid) begin
                        beat_addr <= araddr;
                        last_beat <= arlen;
                        request_id <= arid;
                        beat_index <= '0;
                        word_index <= '0;
                        state <= READ_WORD;
                    end
                end
                READ_WORD: if (word_ack) begin
                    read_buffer[32*word_index +: 32] <= word_data_in;
                    if (word_index == 2'd3) state <= READ_RESP;
                    else word_index <= word_index + 1'b1;
                end
                READ_RESP: if (rready) begin
                    if (beat_index == last_beat) state <= IDLE;
                    else begin
                        beat_index <= beat_index + 1'b1;
                        beat_addr <= beat_addr + 40'd16;
                        word_index <= '0;
                        state <= READ_WORD;
                    end
                end
                WRITE_WAIT: if ((write_vb && vb_wvalid) || (!write_vb && stb_wvalid)) begin
                    write_buffer <= write_vb ? vb_wdata : stb_wdata;
                    write_strobe <= write_vb ? vb_wstrb : stb_wstrb;
                    write_last <= write_vb ? vb_wlast : stb_wlast;
                    word_index <= '0;
                    state <= WRITE_WORD;
                end
                WRITE_WORD: if (word_sel == 4'b0 || word_ack) begin
                    if (word_index == 2'd3) begin
                        if (write_last || beat_index == last_beat) state <= IDLE;
                        else begin
                            beat_index <= beat_index + 1'b1;
                            beat_addr <= beat_addr + 40'd16;
                            state <= WRITE_WAIT;
                        end
                    end else word_index <= word_index + 1'b1;
                end
                default: state <= IDLE;
            endcase
        end
    end
endmodule
