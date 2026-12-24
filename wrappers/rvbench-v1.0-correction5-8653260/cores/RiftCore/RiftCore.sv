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
logic [63:0] mem_araddr, mem_awaddr, mem_wdata;
logic [7:0] mem_arlen, mem_awlen, mem_wstrb;
logic [2:0] mem_arsize;
logic [1:0] mem_arburst;
logic mem_arid, mem_awid, mem_arvalid, mem_rready;
logic mem_awvalid, mem_wvalid, mem_bready, mem_wlast;
logic [31:0] sys_awaddr, sys_araddr;
logic [63:0] sys_wdata;
logic [7:0] sys_wstrb;
logic sys_awvalid, sys_wvalid, sys_bready, sys_arvalid, sys_rready;

logic [63:0] read_base, read_data;
logic [31:0] read_low;
logic [7:0] read_len, read_beat;
logic read_id;
logic [1:0] read_state;
localparam R_IDLE=2'd0, R_LOW=2'd1, R_HIGH=2'd2, R_RESP=2'd3;
wire [31:0] read_address = read_base[31:0] + {21'b0,read_beat,3'b0};
assign core_cyc = (write_state == W_LOW && mem_wvalid && |mem_wstrb[3:0]) ||
                  (write_state == W_HIGH && |write_high_mask) ||
                  write_state == W_IDLE;
assign core_stb = core_cyc;
assign core_we = write_state == W_LOW || write_state == W_HIGH;
assign core_sel = write_state == W_LOW ? mem_wstrb[3:0] :
                  write_state == W_HIGH ? write_high_mask : 4'b1111;
assign core_data_out = write_state == W_LOW ? mem_wdata[31:0] : write_high;
wire [31:0] core_bus_address = write_state == W_LOW ? write_address :
                               write_state == W_HIGH ? write_address + 32'd4 :
                               read_state == R_IDLE ? mem_araddr[31:0] :
                               read_address + (read_state == R_HIGH ? 32'd4 : 32'd0);
assign core_addr = core_bus_address[31] ? core_bus_address - 32'h8000_0000 : core_bus_address;
assign mem_arready = read_state == R_IDLE && write_state == W_IDLE;
assign mem_rvalid = read_state == R_RESP;
assign mem_rdata = read_data;
assign mem_rlast = read_beat == read_len;
assign mem_rid = read_id;
always_ff @(posedge clk_core) begin
    if (rst_core) begin
        read_state <= R_IDLE;
        read_base <= 0;
        read_low <= 0;
        read_data <= 0;
        read_len <= 0;
        read_beat <= 0;
        read_id <= 0;
    end else begin
        case (read_state)
            R_IDLE: if (mem_arvalid) begin
                read_base <= mem_araddr;
                read_len <= mem_arlen;
                read_beat <= 0;
                read_id <= mem_arid;
                read_low <= _core_data_in;
                read_state <= R_HIGH;
            end
            R_LOW: begin
                read_low <= _core_data_in;
                read_state <= R_HIGH;
            end
            R_HIGH: begin
                read_data <= {_core_data_in,read_low};
                read_state <= R_RESP;
            end
            R_RESP: if (mem_rready) begin
                if (read_beat == read_len) read_state <= R_IDLE;
                else begin
                    read_beat <= read_beat + 8'd1;
                    read_state <= R_LOW;
                end
            end
        endcase
    end
end

logic mem_arready, mem_rvalid, mem_rlast, mem_rid;
logic [63:0] mem_rdata;

logic [63:0] write_base;
logic [31:0] write_high;
logic [3:0] write_high_mask;
logic [7:0] write_beat;
logic write_id, write_last;
logic [1:0] write_state;
localparam W_IDLE=2'd0, W_LOW=2'd1, W_HIGH=2'd2, W_RESP=2'd3;
wire [31:0] write_address = write_base[31:0] + {21'b0,write_beat,3'b0};
assign mem_awready = write_state == W_IDLE && read_state == R_IDLE && !mem_arvalid;
assign mem_wready = write_state == W_LOW;
assign mem_bvalid = write_state == W_RESP;
assign mem_bid = write_id;
always_ff @(posedge clk_core) begin
    if (rst_core) begin
        write_state <= W_IDLE;
        write_base <= 0;
        write_high <= 0;
        write_high_mask <= 0;
        write_beat <= 0;
        write_id <= 0;
        write_last <= 0;
    end else begin
        case (write_state)
            W_IDLE: if (mem_awvalid) begin
                write_base <= mem_awaddr;
                write_id <= mem_awid;
                write_beat <= 0;
                write_state <= W_LOW;
            end
            W_LOW: if (mem_wvalid) begin
                write_high <= mem_wdata[63:32];
                write_high_mask <= mem_wstrb[7:4];
                write_last <= mem_wlast;
                write_state <= W_HIGH;
            end
            W_HIGH: begin
                if (write_last) write_state <= W_RESP;
                else begin
                    write_beat <= write_beat + 8'd1;
                    write_state <= W_LOW;
                end
            end
            W_RESP: if (mem_bready) write_state <= W_IDLE;
        endcase
    end
end
logic mem_awready, mem_wready, mem_bvalid, mem_bid;

// The system bus is an AXI-Lite-like 64-bit port with aligned addresses.
logic [31:0] sys_addr_reg;
logic [63:0] sys_wdata_reg, sys_rdata_reg;
logic [7:0] sys_wstrb_reg;
logic [31:0] sys_read_low;
logic [2:0] sys_state;
localparam S_IDLE=3'd0, S_WLOW=3'd1, S_WHIGH=3'd2,
           S_BRESP=3'd3, S_RHIGH=3'd4, S_RRESP=3'd5;
wire sys_accept_write = sys_state == S_IDLE && write_state == W_IDLE && sys_awvalid && sys_wvalid;
wire sys_accept_read = sys_state == S_IDLE && write_state == W_IDLE && !sys_accept_write && sys_arvalid;
assign sys_awready = sys_state == S_IDLE && write_state == W_IDLE && sys_wvalid;
assign sys_wready = sys_state == S_IDLE && write_state == W_IDLE && sys_awvalid;
assign sys_bvalid = sys_state == S_BRESP;
assign sys_arready = sys_state == S_IDLE && write_state == W_IDLE && !sys_accept_write;
assign sys_rvalid = sys_state == S_RRESP;
assign sys_rdata = sys_rdata_reg;
assign data_mem_cyc = (sys_state == S_WLOW && |sys_wstrb_reg[3:0]) ||
                      (sys_state == S_WHIGH && |sys_wstrb_reg[7:4]) ||
                      sys_accept_read || sys_state == S_RHIGH;
assign data_mem_stb = data_mem_cyc;
assign data_mem_we = sys_state == S_WLOW || sys_state == S_WHIGH;
assign data_mem_addr = sys_state == S_IDLE ? {sys_araddr[31:3],3'b000} :
                       sys_addr_reg + (sys_state == S_WHIGH || sys_state == S_RHIGH ? 32'd4 : 32'd0);
assign data_mem_sel = sys_state == S_WHIGH ? sys_wstrb_reg[7:4] : sys_wstrb_reg[3:0];
assign data_mem_data_out = sys_state == S_WHIGH ? sys_wdata_reg[63:32] : sys_wdata_reg[31:0];
always_ff @(posedge clk_core) begin
    if (rst_core) begin
        sys_state <= S_IDLE;
        sys_addr_reg <= 0;
        sys_wdata_reg <= 0;
        sys_wstrb_reg <= 0;
        sys_read_low <= 0;
        sys_rdata_reg <= 0;
    end else begin
        case (sys_state)
            S_IDLE: if (sys_accept_write) begin
                sys_addr_reg <= {sys_awaddr[31:3],3'b000};
                sys_wdata_reg <= sys_wdata;
                sys_wstrb_reg <= sys_wstrb;
                sys_state <= S_WLOW;
            end else if (sys_accept_read) begin
                sys_addr_reg <= {sys_araddr[31:3],3'b000};
                sys_read_low <= _data_mem_data_in;
                sys_state <= S_RHIGH;
            end
            S_WLOW: sys_state <= S_WHIGH;
            S_WHIGH: sys_state <= S_BRESP;
            S_BRESP: if (sys_bready) sys_state <= S_IDLE;
            S_RHIGH: begin
                sys_rdata_reg <= {_data_mem_data_in,sys_read_low};
                sys_state <= S_RRESP;
            end
            S_RRESP: if (sys_rready) sys_state <= S_IDLE;
            default: sys_state <= S_IDLE;
        endcase
    end
end
logic sys_awready, sys_wready, sys_bvalid, sys_arready, sys_rvalid;
logic [63:0] sys_rdata;

riftCore Processor (
    .MEM_AWID(mem_awid), .MEM_AWADDR(mem_awaddr), .MEM_AWLEN(mem_awlen),
    .MEM_AWSIZE(), .MEM_AWBURST(), .MEM_AWLOCK(), .MEM_AWCACHE(),
    .MEM_AWPROT(), .MEM_AWQOS(), .MEM_AWUSER(),
    .MEM_AWVALID(mem_awvalid), .MEM_AWREADY(mem_awready),
    .MEM_WDATA(mem_wdata), .MEM_WSTRB(mem_wstrb), .MEM_WLAST(mem_wlast),
    .MEM_WUSER(), .MEM_WVALID(mem_wvalid), .MEM_WREADY(mem_wready),
    .MEM_BID(mem_bid), .MEM_BRESP(2'b0), .MEM_BUSER(1'b0),
    .MEM_BVALID(mem_bvalid), .MEM_BREADY(mem_bready),
    .MEM_ARID(mem_arid), .MEM_ARADDR(mem_araddr), .MEM_ARLEN(mem_arlen),
    .MEM_ARSIZE(mem_arsize), .MEM_ARBURST(mem_arburst), .MEM_ARLOCK(),
    .MEM_ARCACHE(), .MEM_ARPROT(), .MEM_ARQOS(), .MEM_ARUSER(),
    .MEM_ARVALID(mem_arvalid), .MEM_ARREADY(mem_arready),
    .MEM_RID(mem_rid), .MEM_RDATA(mem_rdata), .MEM_RRESP(2'b0),
    .MEM_RLAST(mem_rlast), .MEM_RUSER(1'b0), .MEM_RVALID(mem_rvalid),
    .MEM_RREADY(mem_rready),
    .SYS_AWADDR(sys_awaddr), .SYS_AWVALID(sys_awvalid), .SYS_AWREADY(sys_awready),
    .SYS_WDATA(sys_wdata), .SYS_WSTRB(sys_wstrb), .SYS_WVALID(sys_wvalid),
    .SYS_WREADY(sys_wready), .SYS_BRESP(2'b0), .SYS_BVALID(sys_bvalid),
    .SYS_BREADY(sys_bready),
    .SYS_ARADDR(sys_araddr), .SYS_ARVALID(sys_arvalid), .SYS_ARREADY(sys_arready),
    .SYS_RDATA(sys_rdata), .SYS_RRESP(2'b0), .SYS_RVALID(sys_rvalid),
    .SYS_RREADY(sys_rready),
    .isExternInterrupt(1'b0), .isRTimerInterrupt(1'b0),
    .isSoftwvInterrupt(1'b0), .CLK(clk_core), .RSTn(~rst_core)
);
endmodule
