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
// Vroom's CPU has two 512-bit cache-line read ports and a 512-bit data
// writeback port. The adapters below use one 32-bit harness word per cycle.
logic [49:0] ic_line_addr, dc_line_addr, dc_write_addr;
logic [5:0] ic_read_tag, dc_read_tag, dc_write_tag;
logic ic_read_req, ic_read_ack, ic_response_req, ic_response_ack;
logic dc_read_req, dc_read_ack, dc_response_req, dc_response_ack;
logic dc_write_req, dc_write_ack, dc_write_done;
logic [511:0] ic_line_data, dc_line_data, dc_write_data;
logic [5:0] ic_response_tag, dc_response_tag, dc_write_done_tag;
logic ic_word_req, dc_read_word_req, dc_write_word_req;
logic [31:0] ic_word_addr, dc_read_word_addr, dc_write_word_addr;
logic [31:0] dc_write_word_data;
logic io_addr_req, io_addr_ack, io_data_req, io_data_ack;
logic [55:0] io_addr;
logic io_read;
logic [7:0] io_mask;
logic [63:0] io_write_data;

vroom_line_reader instruction_memory (
    .clk(clk_core), .reset(rst_core),
    .line_addr(ic_line_addr), .line_tag(ic_read_tag),
    .line_req(ic_read_req), .line_ack(ic_read_ack),
    .response_data(ic_line_data), .response_tag(ic_response_tag),
    .response_req(ic_response_req), .response_ack(ic_response_ack),
    .word_req(ic_word_req), .word_addr(ic_word_addr),
    .word_data(_core_data_in), .word_ack(_core_ack)
);
assign core_cyc = ic_word_req;
assign core_stb = ic_word_req;
assign core_we = 1'b0;
assign core_sel = 4'hf;
assign core_addr = ic_word_addr;
assign core_data_out = 32'b0;

vroom_line_reader data_memory_read (
    .clk(clk_core), .reset(rst_core),
    .line_addr(dc_line_addr), .line_tag(dc_read_tag),
    .line_req(dc_read_req), .line_ack(dc_read_ack),
    .response_data(dc_line_data), .response_tag(dc_response_tag),
    .response_req(dc_response_req), .response_ack(dc_response_ack),
    .word_req(dc_read_word_req), .word_addr(dc_read_word_addr),
    .word_data(_data_mem_data_in),
    .word_ack(_data_mem_ack && !dc_write_word_req && !mirror_pending)
);
vroom_line_writer data_memory_write (
    .clk(clk_core), .reset(rst_core),
    .line_addr(dc_write_addr), .line_tag(dc_write_tag),
    .line_data(dc_write_data), .line_req(dc_write_req),
    .line_ack(dc_write_ack), .done(dc_write_done),
    .done_tag(dc_write_done_tag),
    .word_req(dc_write_word_req), .word_addr(dc_write_word_addr),
    .word_data(dc_write_word_data), .word_ack(_data_mem_ack && !mirror_pending)
);
// The CPU keeps short stores in its write-back D-cache. Mirror accepted
// cache writes to the validator's data memory, preserving byte enables.
logic mirror_pending, mirror_upper, mirror_more_upper;
logic [31:0] mirror_base;
logic [63:0] mirror_data;
logic [7:0] mirror_mask;
always_ff @(posedge clk_core) begin
    if (rst_core) begin
        mirror_pending <= 1'b0;
        mirror_upper <= 1'b0;
        mirror_more_upper <= 1'b0;
        mirror_base <= '0;
        mirror_data <= '0;
        mirror_mask <= '0;
    end else if (mirror_pending && _data_mem_ack) begin
        if (mirror_more_upper) begin
            mirror_upper <= 1'b1;
            mirror_more_upper <= 1'b0;
        end else mirror_pending <= 1'b0;
    end else if (!mirror_pending && Processor.load_store.dc_wr_enable[0]) begin
        mirror_pending <= 1'b1;
        mirror_base <= {Processor.load_store.dc_wr_addr[0][31:3], 3'b000};
        mirror_data <= Processor.load_store.wdata[0];
        mirror_mask <= Processor.load_store.dc_wr_mask[0];
        mirror_upper <= !(|Processor.load_store.dc_wr_mask[0][3:0]);
        mirror_more_upper <= (|Processor.load_store.dc_wr_mask[0][3:0]) &&
                             (|Processor.load_store.dc_wr_mask[0][7:4]);
    end
end
assign data_mem_cyc = mirror_pending || dc_read_word_req || dc_write_word_req;
assign data_mem_stb = data_mem_cyc;
assign data_mem_we = mirror_pending || dc_write_word_req;
assign data_mem_sel = mirror_pending ?
    (mirror_upper ? mirror_mask[7:4] : mirror_mask[3:0]) : 4'hf;
assign data_mem_addr = mirror_pending ? mirror_base + (mirror_upper ? 32'd4 : 32'd0) :
    (dc_write_word_req ? dc_write_word_addr : dc_read_word_addr);
assign data_mem_data_out = mirror_pending ?
    (mirror_upper ? mirror_data[63:32] : mirror_data[31:0]) : dc_write_word_data;

// The boot ROM reads GPIO before jumping to address zero. Return a clear
// boot-option bit and acknowledge other simple I/O requests.
logic io_pending;
assign io_addr_ack = !io_pending;
assign io_data_req = io_pending;
always_ff @(posedge clk_core) begin
    if (rst_core) io_pending <= 1'b0;
    else begin
        if (io_addr_req && io_addr_ack) io_pending <= 1'b1;
        if (io_pending && io_data_ack) io_pending <= 1'b0;
    end
end

cpu #(.NCOMMIT(32), .NLDSTQ(32)) Processor (
    .clk(clk_core), .reset(rst_core), .cpu_id(8'b0),
    .simd_enable(1'b0), .pipe_enable(1'b0),
    .simd_trace_enable(1'b0),
    .rand_valid(1'b1), .rand_data(1'b0), .rand_dead(1'b0),
    .ic_raddr(ic_line_addr), .ic_raddr_req(ic_read_req),
    .ic_raddr_ack(ic_read_ack), .ic_raddr_trans(ic_read_tag),
    .ic_rdata(ic_line_data), .ic_rdata_req(ic_response_req),
    .ic_rdata_ack(ic_response_ack), .ic_rdata_trans(ic_response_tag),
    .ic_rdata_resp(3'b001),
    .ic_snoop_addr('0), .ic_snoop_addr_req(1'b0),
    .ic_snoop_snoop(2'b0),
    .dc_raddr(dc_line_addr), .dc_raddr_req(dc_read_req),
    .dc_raddr_ack(dc_read_ack), .dc_raddr_trans(dc_read_tag),
    .dc_rdata(dc_line_data), .dc_rdata_req(dc_response_req),
    .dc_rdata_ack(dc_response_ack), .dc_rdata_trans(dc_response_tag),
    .dc_rdata_resp(3'b011),
    .dc_waddr(dc_write_addr), .dc_waddr_req(dc_write_req),
    .dc_waddr_ack(dc_write_ack), .dc_waddr_trans(dc_write_tag),
    .dc_wdata(dc_write_data), .dc_wdata_trans(dc_write_done_tag),
    .dc_wdata_done(dc_write_done),
    .dc_snoop_addr('0), .dc_snoop_addr_req(1'b0),
    .dc_snoop_snoop(2'b0),
    .io_cpu_addr_req(io_addr_req), .io_cpu_addr_ack(io_addr_ack),
    .io_cpu_addr(io_addr), .io_cpu_read(io_read),
    .io_cpu_mask(io_mask), .io_cpu_wdata(io_write_data),
    .io_cpu_data_req(io_data_req), .io_cpu_data_ack(io_data_ack),
    .io_cpu_rdata(64'b0), .io_cpu_data_err(1'b0),
    .io_clic_m_il(8'b0), .io_clic_m_int('0),
    .io_clic_m_pending(1'b0), .io_clic_m_vec(1'b0),
    .io_clic_h_il(8'b0), .io_clic_h_int('0),
    .io_clic_h_pending(1'b0), .io_clic_h_vec(1'b0),
    .io_clic_s_il(8'b0), .io_clic_s_int('0),
    .io_clic_s_pending(1'b0), .io_clic_s_vec(1'b0),
    .io_clic_u_il(8'b0), .io_clic_u_int('0),
    .io_clic_u_pending(1'b0), .io_clic_u_vec(1'b0),
    .io_timer(64'b0), .io_interrupts('0)
);
endmodule

module vroom_line_reader (
    input logic clk, reset,
    input logic [49:0] line_addr,
    input logic [5:0] line_tag,
    input logic line_req,
    output logic line_ack,
    output logic [511:0] response_data,
    output logic [5:0] response_tag,
    output logic response_req,
    input logic response_ack,
    output logic word_req,
    output logic [31:0] word_addr,
    input logic [31:0] word_data,
    input logic word_ack
);
    typedef enum logic [1:0] {IDLE, READ_WORD, RESP} state_t;
    state_t state;
    logic [31:0] base_addr;
    logic [3:0] word_index;
    assign line_ack = state == IDLE;
    assign word_req = state == READ_WORD;
    assign word_addr = base_addr + {26'b0, word_index, 2'b0};
    assign response_req = state == RESP;
    always_ff @(posedge clk) begin
        if (reset) begin
            state <= IDLE;
            base_addr <= '0;
            word_index <= '0;
            response_data <= '0;
            response_tag <= '0;
        end else begin
            case (state)
                IDLE: if (line_req) begin
                    base_addr <= {line_addr[25:0], 6'b0};
                    response_tag <= line_tag;
                    word_index <= '0;
                    state <= READ_WORD;
                end
                READ_WORD: if (word_ack) begin
                    response_data[32*word_index +: 32] <= word_data;
                    if (word_index == 4'd15) state <= RESP;
                    else word_index <= word_index + 1'b1;
                end
                RESP: if (response_ack) state <= IDLE;
                default: state <= IDLE;
            endcase
        end
    end
endmodule

module vroom_line_writer (
    input logic clk, reset,
    input logic [49:0] line_addr,
    input logic [5:0] line_tag,
    input logic [511:0] line_data,
    input logic line_req,
    output logic line_ack,
    output logic done,
    output logic [5:0] done_tag,
    output logic word_req,
    output logic [31:0] word_addr, word_data,
    input logic word_ack
);
    typedef enum logic [1:0] {IDLE, WRITE_WORD, RESP} state_t;
    state_t state;
    logic [31:0] base_addr;
    logic [3:0] word_index;
    logic [511:0] buffer;
    assign line_ack = state == IDLE;
    assign word_req = state == WRITE_WORD;
    assign word_addr = base_addr + {26'b0, word_index, 2'b0};
    assign word_data = buffer[32*word_index +: 32];
    assign done = state == RESP;
    always_ff @(posedge clk) begin
        if (reset) begin
            state <= IDLE;
            base_addr <= '0;
            word_index <= '0;
            buffer <= '0;
            done_tag <= '0;
        end else begin
            case (state)
                IDLE: if (line_req) begin
                    base_addr <= {line_addr[25:0], 6'b0};
                    done_tag <= line_tag;
                    buffer <= line_data;
                    word_index <= '0;
                    state <= WRITE_WORD;
                end
                WRITE_WORD: if (word_ack) begin
                    if (word_index == 4'd15) state <= RESP;
                    else word_index <= word_index + 1'b1;
                end
                RESP: state <= IDLE;
                default: state <= IDLE;
            endcase
        end
    end
endmodule
