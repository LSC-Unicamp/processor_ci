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

wire        wb_rd_cyc;
wire        wb_rd_stb;
wire [4:0]  wb_rd_adr;

wire        wb_wr_cyc;
wire        wb_wr_stb;
wire        wb_wr_we;
wire [3:0]  wb_wr_sel;
wire [4:0]  wb_wr_adr;
wire [31:0] wb_wr_dat;

logic wb_rd_ack;
logic wb_wr_ack;

wire [20:0] mem_addr;
wire        mem_read_en;
wire [3:0]  mem_write_en;
wire [31:0] mem_write_data;

logic [20:0] mem_addr_ack;
logic [31:0] mem_read_data;
logic        mem_write_ack;
logic        mem_read_ack;

typedef enum logic [0:0] {
    BUS_IDLE = 1'b0,
    BUS_WAIT_ACK = 1'b1
} bus_state_t;

typedef enum logic [2:0] {
    SRC_NONE  = 3'd0,
    SRC_MEM_R = 3'd1,
    SRC_MEM_W = 3'd2,
    SRC_WB_R  = 3'd3,
    SRC_WB_W  = 3'd4
} bus_src_t;

bus_state_t bus_state;
bus_src_t active_src;

logic bus_cyc;
logic bus_stb;
logic bus_we;
logic [31:0] bus_addr;
logic [31:0] bus_wdata;
logic [3:0] bus_sel;

logic [20:0] latched_mem_addr;

assign core_cyc = bus_cyc;
assign core_stb = bus_stb;
assign core_we = bus_we;
assign core_addr = bus_addr;
assign core_data_out = bus_wdata;
assign core_sel = bus_sel;

always_ff @(posedge clk_core) begin
    if (rst_core) begin
        bus_state <= BUS_IDLE;
        active_src <= SRC_NONE;

        bus_cyc <= 1'b0;
        bus_stb <= 1'b0;
        bus_we <= 1'b0;
        bus_addr <= 32'b0;
        bus_wdata <= 32'b0;
        bus_sel <= 4'b1111;

        wb_rd_ack <= 1'b0;
        wb_wr_ack <= 1'b0;
        mem_read_ack <= 1'b0;
        mem_write_ack <= 1'b0;

        mem_read_data <= 32'b0;
        mem_addr_ack <= '0;
        latched_mem_addr <= '0;
    end else begin
        // Default: ack pulses are one cycle.
        wb_rd_ack <= 1'b0;
        wb_wr_ack <= 1'b0;
        mem_read_ack <= 1'b0;
        mem_write_ack <= 1'b0;

        case (bus_state)
            BUS_IDLE: begin
                if (|mem_write_en) begin
                    active_src <= SRC_MEM_W;
                    bus_cyc <= 1'b1;
                    bus_stb <= 1'b1;
                    bus_we <= 1'b1;
                    bus_addr <= {9'b0, mem_addr, 2'b00};
                    bus_wdata <= mem_write_data;
                    bus_sel <= mem_write_en;
                    latched_mem_addr <= mem_addr;
                    bus_state <= BUS_WAIT_ACK;
                end else if (mem_read_en) begin
                    active_src <= SRC_MEM_R;
                    bus_cyc <= 1'b1;
                    bus_stb <= 1'b1;
                    bus_we <= 1'b0;
                    bus_addr <= {9'b0, mem_addr, 2'b00};
                    bus_wdata <= 32'b0;
                    bus_sel <= 4'b1111;
                    latched_mem_addr <= mem_addr;
                    bus_state <= BUS_WAIT_ACK;
                end else if (wb_wr_cyc && wb_wr_stb && wb_wr_we && (|wb_wr_sel)) begin
                    active_src <= SRC_WB_W;
                    bus_cyc <= 1'b1;
                    bus_stb <= 1'b1;
                    bus_we <= wb_wr_we;
                    bus_addr <= {25'b0, wb_wr_adr, 2'b00};
                    bus_wdata <= wb_wr_dat;
                    bus_sel <= wb_wr_sel;
                    bus_state <= BUS_WAIT_ACK;
                end else if (wb_rd_cyc && wb_rd_stb) begin
                    active_src <= SRC_WB_R;
                    bus_cyc <= 1'b1;
                    bus_stb <= 1'b1;
                    bus_we <= 1'b0;
                    bus_addr <= {25'b0, wb_rd_adr, 2'b00};
                    bus_wdata <= 32'b0;
                    bus_sel <= 4'b1111;
                    bus_state <= BUS_WAIT_ACK;
                end else begin
                    active_src <= SRC_NONE;
                    bus_cyc <= 1'b0;
                    bus_stb <= 1'b0;
                    bus_we <= 1'b0;
                    bus_addr <= 32'b0;
                    bus_wdata <= 32'b0;
                    bus_sel <= 4'b1111;
                end
            end

            BUS_WAIT_ACK: begin
                if (_core_ack) begin
                    bus_cyc <= 1'b0;
                    bus_stb <= 1'b0;
                    bus_we <= 1'b0;
                    bus_addr <= 32'b0;
                    bus_wdata <= 32'b0;
                    bus_sel <= 4'b1111;

                    case (active_src)
                        SRC_MEM_R: begin
                            mem_read_data <= _core_data_in;
                            mem_addr_ack <= latched_mem_addr;
                            mem_read_ack <= 1'b1;
                        end
                        SRC_MEM_W: begin
                            mem_addr_ack <= latched_mem_addr;
                            mem_write_ack <= 1'b1;
                        end
                        SRC_WB_R: wb_rd_ack <= 1'b1;
                        SRC_WB_W: wb_wr_ack <= 1'b1;
                        default: ;
                    endcase

                    active_src <= SRC_NONE;
                    bus_state <= BUS_IDLE;
                end
            end
        endcase
    end
end

PulseRain_Reindeer_core Processor (
    .clk                (clk_core),
    .reset_n            (~rst_core),
    .sync_reset         (rst_core),
    .ocd_read_enable    (0),
    .ocd_write_enable   (0),
    .ocd_rw_addr        (0),
    .ocd_write_word     (0),
    .ocd_mem_enable_out (),
    .ocd_mem_word_out   (),
    .ocd_reg_read_addr  (0),
    .ocd_reg_we         (0),
    .ocd_reg_write_addr (0),
    .ocd_reg_write_data (0),
    .ext_int_triggered  (0),
    .clear_ext_int      (),
    .WB_RD_CYC_O        (wb_rd_cyc),
    .WB_RD_STB_O        (wb_rd_stb),
    .WB_RD_ADR_O        (wb_rd_adr),
    .WB_RD_DAT_I        (_core_data_in),
    .WB_RD_ACK_I        (wb_rd_ack),
    .WB_WR_CYC_O        (wb_wr_cyc),
    .WB_WR_STB_O        (wb_wr_stb),
    .WB_WR_WE_O         (wb_wr_we),
    .WB_WR_SEL_O        (wb_wr_sel),
    .WB_WR_ADR_O        (wb_wr_adr),
    .WB_WR_DAT_O        (wb_wr_dat),
    .WB_WR_ACK_I        (wb_wr_ack),
    .start              (1'b1),
    // The simulation workload and its Spike reference are linked at zero.
    // Keep the board memory map for hardware builds.
`ifdef SIMULATION
    .start_address      (32'h00000000),
`else
    .start_address      (32'h80000000),
`endif
    .peek_pc            (),
    .peek_ir            (),
    .mem_addr           (mem_addr),
    .mem_read_en        (mem_read_en),
    .mem_write_en       (mem_write_en),
    .mem_write_data     (mem_write_data),
    .mem_read_data      (mem_read_data),
    .mem_write_ack      (mem_write_ack),
    .mem_read_ack       (mem_read_ack),
    .processor_paused   (),
    .dram_rw_pending    (1'b0),
    .mem_addr_ack       (mem_addr_ack)
);

endmodule
