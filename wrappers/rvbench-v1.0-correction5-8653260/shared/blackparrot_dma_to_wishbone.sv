// Bridge BlackParrot's external BSG-cache DMA interface to a 32-bit
// Wishbone memory.  A BlackParrot DMA packet describes one complete cache
// line; its data channel transfers that line as DMA_DATA_WIDTH-bit beats.
// Wishbone accesses are serialized into WB_DATA_WIDTH-bit words.
module blackparrot_dma_to_wishbone #(
    parameter integer NUM_DMA_PORTS  = 2,
    parameter integer DMA_ADDR_WIDTH = 33,
    parameter integer DMA_DATA_WIDTH = 128,
    parameter integer DMA_BURST_LEN  = 4,
    parameter integer DMA_MASK_WIDTH = DMA_BURST_LEN,
    parameter integer WB_ADDR_WIDTH  = 32,
    parameter integer WB_DATA_WIDTH  = 32,
    localparam integer DMA_PKT_WIDTH = 1 + DMA_ADDR_WIDTH + DMA_MASK_WIDTH,
    localparam integer PORT_WIDTH    = (NUM_DMA_PORTS > 1) ? $clog2(NUM_DMA_PORTS) : 1,
    localparam integer BEAT_WIDTH    = (DMA_BURST_LEN > 1) ? $clog2(DMA_BURST_LEN) : 1,
    localparam integer WORDS_PER_BEAT = DMA_DATA_WIDTH / WB_DATA_WIDTH,
    localparam integer WORD_WIDTH    = (WORDS_PER_BEAT > 1) ? $clog2(WORDS_PER_BEAT) : 1,
    localparam integer LINE_BYTES    = (DMA_DATA_WIDTH / 8) * DMA_BURST_LEN,
    localparam integer LINE_OFFSET_WIDTH = $clog2(LINE_BYTES)
) (
    input  logic clk_i,
    input  logic reset_i,

    input  logic [NUM_DMA_PORTS-1:0][DMA_PKT_WIDTH-1:0] dma_pkt_i,
    input  logic [NUM_DMA_PORTS-1:0]                    dma_pkt_v_i,
    output logic [NUM_DMA_PORTS-1:0]                    dma_pkt_ready_and_o,

    output logic [NUM_DMA_PORTS-1:0][DMA_DATA_WIDTH-1:0] dma_data_o,
    output logic [NUM_DMA_PORTS-1:0]                     dma_data_v_o,
    input  logic [NUM_DMA_PORTS-1:0]                     dma_data_ready_and_i,

    input  logic [NUM_DMA_PORTS-1:0][DMA_DATA_WIDTH-1:0] dma_data_i,
    input  logic [NUM_DMA_PORTS-1:0]                     dma_data_v_i,
    output logic [NUM_DMA_PORTS-1:0]                     dma_data_ready_and_o,

    output logic                         wb_cyc_o,
    output logic                         wb_stb_o,
    output logic                         wb_we_o,
    output logic [WB_DATA_WIDTH/8-1:0]   wb_sel_o,
    output logic [WB_ADDR_WIDTH-1:0]     wb_addr_o,
    output logic [WB_DATA_WIDTH-1:0]     wb_data_o,
    input  logic [WB_DATA_WIDTH-1:0]     wb_data_i,
    input  logic                         wb_ack_i
);

    initial begin
        if ((DMA_DATA_WIDTH % WB_DATA_WIDTH) != 0)
            $error("DMA_DATA_WIDTH must be an integer multiple of WB_DATA_WIDTH");
        if ((LINE_BYTES & (LINE_BYTES - 1)) != 0)
            $error("BlackParrot DMA cache-line size must be a power of two");
    end

    typedef enum logic [2:0] {
        IDLE,
        READ_WISHBONE,
        READ_RESPONSE,
        WRITE_DATA,
        WRITE_WISHBONE
    } state_t;

    state_t state;
    logic [PORT_WIDTH-1:0] selected_port;
    logic [DMA_ADDR_WIDTH-1:0] line_addr;
    logic [DMA_MASK_WIDTH-1:0] write_mask;
    logic [BEAT_WIDTH-1:0] beat_index;
    logic [WORD_WIDTH-1:0] word_index;
    logic [DMA_DATA_WIDTH-1:0] beat_data;

    logic grant_valid;
    logic [PORT_WIDTH-1:0] grant_port;
    integer port_index;

    // The packet layout is the packed bsg_cache_dma_pkt_s layout:
    // {write_not_read, addr, mask}.
    wire packet_is_write =
        dma_pkt_i[grant_port][DMA_PKT_WIDTH-1];
    wire [DMA_ADDR_WIDTH-1:0] packet_addr =
        dma_pkt_i[grant_port][DMA_MASK_WIDTH +: DMA_ADDR_WIDTH];
    wire [DMA_MASK_WIDTH-1:0] packet_mask =
        dma_pkt_i[grant_port][DMA_MASK_WIDTH-1:0];

    always_comb begin
        grant_valid = 1'b0;
        grant_port = '0;
        for (port_index = 0; port_index < NUM_DMA_PORTS; port_index = port_index + 1) begin
            if (!grant_valid && dma_pkt_v_i[port_index]) begin
                grant_valid = 1'b1;
                grant_port = PORT_WIDTH'(port_index);
            end
        end
    end

    always_comb begin
        dma_pkt_ready_and_o = '0;
        dma_data_o = '0;
        dma_data_v_o = '0;
        dma_data_ready_and_o = '0;

        wb_cyc_o = 1'b0;
        wb_stb_o = 1'b0;
        wb_we_o = 1'b0;
        wb_sel_o = '1;
        wb_addr_o = WB_ADDR_WIDTH'(
            line_addr
            + (beat_index * (DMA_DATA_WIDTH / 8))
            + (word_index * (WB_DATA_WIDTH / 8))
        );
        wb_data_o = beat_data[word_index*WB_DATA_WIDTH +: WB_DATA_WIDTH];

        case (state)
            IDLE: begin
                if (grant_valid)
                    dma_pkt_ready_and_o[grant_port] = 1'b1;
            end
            READ_WISHBONE: begin
                wb_cyc_o = 1'b1;
                wb_stb_o = 1'b1;
            end
            READ_RESPONSE: begin
                dma_data_o[selected_port] = beat_data;
                dma_data_v_o[selected_port] = 1'b1;
            end
            WRITE_DATA: begin
                dma_data_ready_and_o[selected_port] = 1'b1;
            end
            WRITE_WISHBONE: begin
                wb_cyc_o = 1'b1;
                wb_stb_o = 1'b1;
                wb_we_o = 1'b1;
            end
            default: begin end
        endcase
    end

    always_ff @(posedge clk_i) begin
        if (reset_i) begin
            state <= IDLE;
            selected_port <= '0;
            line_addr <= '0;
            write_mask <= '0;
            beat_index <= '0;
            word_index <= '0;
            beat_data <= '0;
        end else begin
            case (state)
                IDLE: begin
                    beat_index <= '0;
                    word_index <= '0;
                    if (grant_valid) begin
                        selected_port <= grant_port;
                        // The DMA packet address may point anywhere in its
                        // cache line. Wishbone starts at the aligned line base.
                        line_addr <= {
                            packet_addr[DMA_ADDR_WIDTH-1:LINE_OFFSET_WIDTH],
                            {LINE_OFFSET_WIDTH{1'b0}}
                        };
                        write_mask <= packet_mask;
                        state <= packet_is_write ? WRITE_DATA : READ_WISHBONE;
                    end
                end

                READ_WISHBONE: begin
                    if (wb_ack_i) begin
                        beat_data[word_index*WB_DATA_WIDTH +: WB_DATA_WIDTH] <= wb_data_i;
                        if (word_index == WORDS_PER_BEAT-1) begin
                            word_index <= '0;
                            state <= READ_RESPONSE;
                        end else begin
                            word_index <= word_index + 1'b1;
                        end
                    end
                end

                READ_RESPONSE: begin
                    if (dma_data_ready_and_i[selected_port]) begin
                        if (beat_index == DMA_BURST_LEN-1) begin
                            state <= IDLE;
                        end else begin
                            beat_index <= beat_index + 1'b1;
                            word_index <= '0;
                            state <= READ_WISHBONE;
                        end
                    end
                end

                WRITE_DATA: begin
                    if (dma_data_v_i[selected_port]) begin
                        beat_data <= dma_data_i[selected_port];
                        word_index <= '0;
                        if (write_mask[beat_index]) begin
                            state <= WRITE_WISHBONE;
                        end else if (beat_index == DMA_BURST_LEN-1) begin
                            state <= IDLE;
                        end else begin
                            beat_index <= beat_index + 1'b1;
                        end
                    end
                end

                WRITE_WISHBONE: begin
                    if (wb_ack_i) begin
                        if (word_index == WORDS_PER_BEAT-1) begin
                            word_index <= '0;
                            if (beat_index == DMA_BURST_LEN-1) begin
                                state <= IDLE;
                            end else begin
                                beat_index <= beat_index + 1'b1;
                                state <= WRITE_DATA;
                            end
                        end else begin
                            word_index <= word_index + 1'b1;
                        end
                    end
                end

                default: state <= IDLE;
            endcase
        end
    end

endmodule
