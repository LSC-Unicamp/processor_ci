-- Bus type: AXI

library ieee;
use ieee.std_logic_1164.all;
use ieee.numeric_std.all;

use IEEE.STD_LOGIC_1164.all;
use IEEE.NUMERIC_STD.all;
use work.rv_components.all;
use work.utils.all;
use work.constants_pkg.all;

entity processorci_top is
  generic (
    CLK_FREQ            : natural := 50000000;
    BIT_RATE            : natural := 115200;
    PAYLOAD_BITS        : natural := 8;
    BUFFER_SIZE         : natural := 8;
    PULSE_CONTROL_BITS  : natural := 1;
    BUS_WIDTH           : natural := 32;
    WORD_SIZE_BY        : natural := 4;
    ID                  : natural := 0;
    RESET_CLK_CYCLES    : natural := 0;
    MEMORY_FILE         : string  := "";
    MEMORY_SIZE         : natural := 4096;
    PIPELINED_WISHBONE  : boolean := false
  );
  port (

    sys_clk        : in  std_logic;  -- Clock de sistema
    rst_n          : in  std_logic;  -- Reset do sistema

    core_cyc       : out std_logic;  -- Indica uma transação ativa
    core_stb       : out std_logic;  -- Indica uma solicitação ativa
    core_we        : out std_logic;  -- 1 = Write, 0 = Read
    core_sel       : out std_logic_vector(3 downto 0);   -- Seletores de byte
    core_addr      : out std_logic_vector(31 downto 0);  -- Endereço
    core_data_out  : out std_logic_vector(31 downto 0);  -- Dados de entrada (para escrita)
    core_data_in   : in  std_logic_vector(31 downto 0);  -- Dados de saída (para leitura)
    core_ack       : in  std_logic   -- Confirmação da transação

    ;
    data_mem_cyc       : out std_logic;
    data_mem_stb       : out std_logic;
    data_mem_we        : out std_logic;
    data_mem_sel       : out std_logic_vector(3 downto 0);
    data_mem_addr      : out std_logic_vector(31 downto 0);
    data_mem_data_out  : out std_logic_vector(31 downto 0);
    data_mem_data_in   : in  std_logic_vector(31 downto 0);
    data_mem_ack       : in  std_logic



  );
end entity processorci_top;

architecture rtl of processorci_top is

  component orca is
  generic (
    REGISTER_SIZE : positive range 32 to 32 := 32;
    RESET_VECTOR : std_logic_vector(31 downto 0) := X"00000000";
    INTERRUPT_VECTOR : std_logic_vector(31 downto 0) := X"00000200";
    MAX_IFETCHES_IN_FLIGHT : positive                      := 1;
    BTB_ENTRIES : natural                       := 0;
    MULTIPLY_ENABLE : natural range 0 to 1          := 0;
    DIVIDE_ENABLE : natural range 0 to 1          := 0;
    SHIFTER_MAX_CYCLES : positive range 1 to 32        := 1;
    ENABLE_EXCEPTIONS : natural                       := 1;
    PIPELINE_STAGES : natural range 4 to 5          := 5;
    VCP_ENABLE : natural range 0 to 2          := 0;
    ENABLE_EXT_INTERRUPTS : natural range 0 to 1          := 0;
    NUM_EXT_INTERRUPTS : positive range 1 to 32        := 1;
    POWER_OPTIMIZED : natural range 0 to 1          := 0;
    FAMILY : string                        := "GENERIC";
    LOG2_BURSTLENGTH : positive range 1 to 8 := 4;
    AXI_ID_WIDTH : positive              := 2;
    AVALON_AUX : natural range 0 to 1 := 0;
    LMB_AUX : natural range 0 to 1 := 0;
    WISHBONE_AUX : natural range 0 to 1 := 1;
    AUX_MEMORY_REGIONS : natural range 0 to 4          := 1;
    AMR0_ADDR_BASE : std_logic_vector(31 downto 0) := X"00000000";
    AMR0_ADDR_LAST : std_logic_vector(31 downto 0) := X"FFFFFFFF";
    AMR0_READ_ONLY : natural range 0 to 1          := 1;
    UC_MEMORY_REGIONS : natural range 0 to 4          := 0;
    UMR0_ADDR_BASE : std_logic_vector(31 downto 0) := X"00000000";
    UMR0_ADDR_LAST : std_logic_vector(31 downto 0) := X"FFFFFFFF";
    UMR0_READ_ONLY : natural range 0 to 1          := 1;
    ICACHE_SIZE : natural                  := 0;
    ICACHE_LINE_SIZE : positive range 16 to 256 := 32;
    ICACHE_EXTERNAL_WIDTH : positive                 := 32;
    INSTRUCTION_REQUEST_REGISTER : natural range 0 to 2 := 0;
    INSTRUCTION_RETURN_REGISTER : natural range 0 to 1 := 0;
    IUC_REQUEST_REGISTER : natural range 0 to 2 := 0;
    IUC_RETURN_REGISTER : natural range 0 to 1 := 0;
    IAUX_REQUEST_REGISTER : natural range 0 to 2 := 0;
    IAUX_RETURN_REGISTER : natural range 0 to 1 := 0;
    IC_REQUEST_REGISTER : natural range 0 to 2 := 1;
    IC_RETURN_REGISTER : natural range 0 to 1 := 0;
    DCACHE_SIZE : natural                  := 0;
    DCACHE_LINE_SIZE : positive range 16 to 256 := 32;
    DCACHE_EXTERNAL_WIDTH : positive                 := 32;
    DCACHE_WRITEBACK : natural range 0 to 1     := 1;
    DATA_REQUEST_REGISTER : natural range 0 to 2 := 1;
    DATA_RETURN_REGISTER : natural range 0 to 1 := 0;
    DUC_REQUEST_REGISTER : natural range 0 to 2 := 0;
    DUC_RETURN_REGISTER : natural range 0 to 1 := 0;
    DAUX_REQUEST_REGISTER : natural range 0 to 2 := 0;
    DAUX_RETURN_REGISTER : natural range 0 to 1 := 0;
    DC_REQUEST_REGISTER : natural range 0 to 2 := 1;
    DC_RETURN_REGISTER : natural range 0 to 1 := 0
  );
  port (
    clk : in std_logic;
    reset : in std_logic;
    global_interrupts : in std_logic_vector(NUM_EXT_INTERRUPTS-1 downto 0) := (others => '0');
    avm_data_address : out std_logic_vector(REGISTER_SIZE-1 downto 0);
    avm_data_byteenable : out std_logic_vector((REGISTER_SIZE/8)-1 downto 0);
    avm_data_read : out std_logic;
    avm_data_readdata : in std_logic_vector(REGISTER_SIZE-1 downto 0) := (others => '0');
    avm_data_write : out std_logic;
    avm_data_writedata : out std_logic_vector(REGISTER_SIZE-1 downto 0);
    avm_data_waitrequest : in std_logic                                  := '0';
    avm_data_readdatavalid : in std_logic                                  := '0';
    avm_instruction_address : out std_logic_vector(REGISTER_SIZE-1 downto 0);
    avm_instruction_read : out std_logic;
    avm_instruction_readdata : in std_logic_vector(REGISTER_SIZE-1 downto 0) := (others => '0');
    avm_instruction_waitrequest : in std_logic                                  := '0';
    avm_instruction_readdatavalid : in std_logic                                  := '0';
    data_ADR_O : out std_logic_vector(REGISTER_SIZE-1 downto 0);
    data_DAT_I : in std_logic_vector(REGISTER_SIZE-1 downto 0) := (others => '0');
    data_DAT_O : out std_logic_vector(REGISTER_SIZE-1 downto 0);
    data_WE_O : out std_logic;
    data_SEL_O : out std_logic_vector((REGISTER_SIZE/8)-1 downto 0);
    data_STB_O : out std_logic;
    data_ACK_I : in std_logic                                  := '0';
    data_CYC_O : out std_logic;
    data_CTI_O : out std_logic_vector(2 downto 0);
    data_STALL_I : in std_logic                                  := '0';
    instr_ADR_O : out std_logic_vector(REGISTER_SIZE-1 downto 0);
    instr_DAT_I : in std_logic_vector(REGISTER_SIZE-1 downto 0) := (others => '0');
    instr_STB_O : out std_logic;
    instr_ACK_I : in std_logic                                  := '0';
    instr_CYC_O : out std_logic;
    instr_CTI_O : out std_logic_vector(2 downto 0);
    instr_STALL_I : in std_logic                                  := '0';
    IUC_ARID : out std_logic_vector(AXI_ID_WIDTH-1 downto 0);
    IUC_ARADDR : out std_logic_vector(REGISTER_SIZE-1 downto 0);
    IUC_ARLEN : out std_logic_vector(LOG2_BURSTLENGTH-1 downto 0);
    IUC_ARSIZE : out std_logic_vector(2 downto 0);
    IUC_ARBURST : out std_logic_vector(1 downto 0);
    IUC_ARLOCK : out std_logic_vector(1 downto 0);
    IUC_ARCACHE : out std_logic_vector(3 downto 0);
    IUC_ARPROT : out std_logic_vector(2 downto 0);
    IUC_ARVALID : out std_logic;
    IUC_ARREADY : in std_logic := '0';
    IUC_RID : in std_logic_vector(AXI_ID_WIDTH-1 downto 0)  := (others => '0');
    IUC_RDATA : in std_logic_vector(REGISTER_SIZE-1 downto 0) := (others => '0');
    IUC_RRESP : in std_logic_vector(1 downto 0)               := (others => '0');
    IUC_RLAST : in std_logic                                  := '0';
    IUC_RVALID : in std_logic                                  := '0';
    IUC_RREADY : out std_logic;
    IUC_AWID : out std_logic_vector(AXI_ID_WIDTH-1 downto 0);
    IUC_AWADDR : out std_logic_vector(REGISTER_SIZE-1 downto 0);
    IUC_AWLEN : out std_logic_vector(LOG2_BURSTLENGTH-1 downto 0);
    IUC_AWSIZE : out std_logic_vector(2 downto 0);
    IUC_AWBURST : out std_logic_vector(1 downto 0);
    IUC_AWLOCK : out std_logic_vector(1 downto 0);
    IUC_AWCACHE : out std_logic_vector(3 downto 0);
    IUC_AWPROT : out std_logic_vector(2 downto 0);
    IUC_AWVALID : out std_logic;
    IUC_AWREADY : in std_logic := '0';
    IUC_WID : out std_logic_vector(AXI_ID_WIDTH-1 downto 0);
    IUC_WDATA : out std_logic_vector(REGISTER_SIZE-1 downto 0);
    IUC_WSTRB : out std_logic_vector((REGISTER_SIZE/8)-1 downto 0);
    IUC_WLAST : out std_logic;
    IUC_WVALID : out std_logic;
    IUC_WREADY : in std_logic := '0';
    IUC_BID : in std_logic_vector(AXI_ID_WIDTH-1 downto 0) := (others => '0');
    IUC_BRESP : in std_logic_vector(1 downto 0)              := (others => '0');
    IUC_BVALID : in std_logic                                 := '0';
    IUC_BREADY : out std_logic;
    DUC_AWID : out std_logic_vector(AXI_ID_WIDTH-1 downto 0);
    DUC_AWADDR : out std_logic_vector(REGISTER_SIZE-1 downto 0);
    DUC_AWLEN : out std_logic_vector(LOG2_BURSTLENGTH-1 downto 0);
    DUC_AWSIZE : out std_logic_vector(2 downto 0);
    DUC_AWBURST : out std_logic_vector(1 downto 0);
    DUC_AWLOCK : out std_logic_vector(1 downto 0);
    DUC_AWCACHE : out std_logic_vector(3 downto 0);
    DUC_AWPROT : out std_logic_vector(2 downto 0);
    DUC_AWVALID : out std_logic;
    DUC_AWREADY : in std_logic := '0';
    DUC_WID : out std_logic_vector(AXI_ID_WIDTH-1 downto 0);
    DUC_WDATA : out std_logic_vector(REGISTER_SIZE-1 downto 0);
    DUC_WSTRB : out std_logic_vector((REGISTER_SIZE/8)-1 downto 0);
    DUC_WLAST : out std_logic;
    DUC_WVALID : out std_logic;
    DUC_WREADY : in std_logic := '0';
    DUC_BID : in std_logic_vector(AXI_ID_WIDTH-1 downto 0) := (others => '0');
    DUC_BRESP : in std_logic_vector(1 downto 0)              := (others => '0');
    DUC_BVALID : in std_logic                                 := '0';
    DUC_BREADY : out std_logic;
    DUC_ARID : out std_logic_vector(AXI_ID_WIDTH-1 downto 0);
    DUC_ARADDR : out std_logic_vector(REGISTER_SIZE-1 downto 0);
    DUC_ARLEN : out std_logic_vector(LOG2_BURSTLENGTH-1 downto 0);
    DUC_ARSIZE : out std_logic_vector(2 downto 0);
    DUC_ARBURST : out std_logic_vector(1 downto 0);
    DUC_ARLOCK : out std_logic_vector(1 downto 0);
    DUC_ARCACHE : out std_logic_vector(3 downto 0);
    DUC_ARPROT : out std_logic_vector(2 downto 0);
    DUC_ARVALID : out std_logic;
    DUC_ARREADY : in std_logic := '0';
    DUC_RID : in std_logic_vector(AXI_ID_WIDTH-1 downto 0)  := (others => '0');
    DUC_RDATA : in std_logic_vector(REGISTER_SIZE-1 downto 0) := (others => '0');
    DUC_RRESP : in std_logic_vector(1 downto 0)               := (others => '0');
    DUC_RLAST : in std_logic                                  := '0';
    DUC_RVALID : in std_logic                                  := '0';
    DUC_RREADY : out std_logic;
    IC_ARID : out std_logic_vector(AXI_ID_WIDTH-1 downto 0);
    IC_ARADDR : out std_logic_vector(REGISTER_SIZE-1 downto 0);
    IC_ARLEN : out std_logic_vector(LOG2_BURSTLENGTH-1 downto 0);
    IC_ARSIZE : out std_logic_vector(2 downto 0);
    IC_ARBURST : out std_logic_vector(1 downto 0);
    IC_ARLOCK : out std_logic_vector(1 downto 0);
    IC_ARCACHE : out std_logic_vector(3 downto 0);
    IC_ARPROT : out std_logic_vector(2 downto 0);
    IC_ARVALID : out std_logic;
    IC_ARREADY : in std_logic := '0';
    IC_RID : in std_logic_vector(AXI_ID_WIDTH-1 downto 0)          := (others => '0');
    IC_RDATA : in std_logic_vector(ICACHE_EXTERNAL_WIDTH-1 downto 0) := (others => '0');
    IC_RRESP : in std_logic_vector(1 downto 0)                       := (others => '0');
    IC_RLAST : in std_logic                                          := '0';
    IC_RVALID : in std_logic                                          := '0';
    IC_RREADY : out std_logic;
    IC_AWID : out std_logic_vector(AXI_ID_WIDTH-1 downto 0);
    IC_AWADDR : out std_logic_vector(REGISTER_SIZE-1 downto 0);
    IC_AWLEN : out std_logic_vector(LOG2_BURSTLENGTH-1 downto 0);
    IC_AWSIZE : out std_logic_vector(2 downto 0);
    IC_AWBURST : out std_logic_vector(1 downto 0);
    IC_AWLOCK : out std_logic_vector(1 downto 0);
    IC_AWCACHE : out std_logic_vector(3 downto 0);
    IC_AWPROT : out std_logic_vector(2 downto 0);
    IC_AWVALID : out std_logic;
    IC_AWREADY : in std_logic := '0';
    IC_WID : out std_logic_vector(AXI_ID_WIDTH-1 downto 0);
    IC_WDATA : out std_logic_vector(ICACHE_EXTERNAL_WIDTH-1 downto 0);
    IC_WSTRB : out std_logic_vector((ICACHE_EXTERNAL_WIDTH/8)-1 downto 0);
    IC_WLAST : out std_logic;
    IC_WVALID : out std_logic;
    IC_WREADY : in std_logic                                 := '0';
    IC_BID : in std_logic_vector(AXI_ID_WIDTH-1 downto 0) := (others => '0');
    IC_BRESP : in std_logic_vector(1 downto 0)              := (others => '0');
    IC_BVALID : in std_logic                                 := '0';
    IC_BREADY : out std_logic;
    DC_ARID : out std_logic_vector(AXI_ID_WIDTH-1 downto 0);
    DC_ARADDR : out std_logic_vector(REGISTER_SIZE-1 downto 0);
    DC_ARLEN : out std_logic_vector(LOG2_BURSTLENGTH-1 downto 0);
    DC_ARSIZE : out std_logic_vector(2 downto 0);
    DC_ARBURST : out std_logic_vector(1 downto 0);
    DC_ARLOCK : out std_logic_vector(1 downto 0);
    DC_ARCACHE : out std_logic_vector(3 downto 0);
    DC_ARPROT : out std_logic_vector(2 downto 0);
    DC_ARVALID : out std_logic;
    DC_ARREADY : in std_logic := '0';
    DC_RID : in std_logic_vector(AXI_ID_WIDTH-1 downto 0)          := (others => '0');
    DC_RDATA : in std_logic_vector(DCACHE_EXTERNAL_WIDTH-1 downto 0) := (others => '0');
    DC_RRESP : in std_logic_vector(1 downto 0)                       := (others => '0');
    DC_RLAST : in std_logic                                          := '0';
    DC_RVALID : in std_logic                                          := '0';
    DC_RREADY : out std_logic;
    DC_AWID : out std_logic_vector(AXI_ID_WIDTH-1 downto 0);
    DC_AWADDR : out std_logic_vector(REGISTER_SIZE-1 downto 0);
    DC_AWLEN : out std_logic_vector(LOG2_BURSTLENGTH-1 downto 0);
    DC_AWSIZE : out std_logic_vector(2 downto 0);
    DC_AWBURST : out std_logic_vector(1 downto 0);
    DC_AWLOCK : out std_logic_vector(1 downto 0);
    DC_AWCACHE : out std_logic_vector(3 downto 0);
    DC_AWPROT : out std_logic_vector(2 downto 0);
    DC_AWVALID : out std_logic;
    DC_AWREADY : in std_logic := '0';
    DC_WID : out std_logic_vector(AXI_ID_WIDTH-1 downto 0);
    DC_WDATA : out std_logic_vector(DCACHE_EXTERNAL_WIDTH-1 downto 0);
    DC_WSTRB : out std_logic_vector((DCACHE_EXTERNAL_WIDTH/8)-1 downto 0);
    DC_WLAST : out std_logic;
    DC_WVALID : out std_logic;
    DC_WREADY : in std_logic                                 := '0';
    DC_BID : in std_logic_vector(AXI_ID_WIDTH-1 downto 0) := (others => '0');
    DC_BRESP : in std_logic_vector(1 downto 0)              := (others => '0');
    DC_BVALID : in std_logic                                 := '0';
    DC_BREADY : out std_logic;
    ILMB_Addr : out std_logic_vector(0 to REGISTER_SIZE-1);
    ILMB_Byte_Enable : out std_logic_vector(0 to (REGISTER_SIZE/8)-1);
    ILMB_Data_Write : out std_logic_vector(0 to REGISTER_SIZE-1);
    ILMB_AS : out std_logic;
    ILMB_Read_Strobe : out std_logic;
    ILMB_Write_Strobe : out std_logic;
    ILMB_Data_Read : in std_logic_vector(0 to REGISTER_SIZE-1) := (others => '0');
    ILMB_Ready : in std_logic                              := '0';
    ILMB_Wait : in std_logic                              := '0';
    ILMB_CE : in std_logic                              := '0';
    ILMB_UE : in std_logic                              := '0';
    DLMB_Addr : out std_logic_vector(0 to REGISTER_SIZE-1);
    DLMB_Byte_Enable : out std_logic_vector(0 to (REGISTER_SIZE/8)-1);
    DLMB_Data_Write : out std_logic_vector(0 to REGISTER_SIZE-1);
    DLMB_AS : out std_logic;
    DLMB_Read_Strobe : out std_logic;
    DLMB_Write_Strobe : out std_logic;
    DLMB_Data_Read : in std_logic_vector(0 to REGISTER_SIZE-1) := (others => '0');
    DLMB_Ready : in std_logic                              := '0';
    DLMB_Wait : in std_logic                              := '0';
    DLMB_CE : in std_logic                              := '0';
    DLMB_UE : in std_logic                              := '0';
    timer_value : in std_logic_vector(63 downto 0) := (others => '0');
    timer_interrupt : in std_logic                     := '0';
    vcp_data0 : out std_logic_vector(REGISTER_SIZE-1 downto 0);
    vcp_data1 : out std_logic_vector(REGISTER_SIZE-1 downto 0);
    vcp_data2 : out std_logic_vector(REGISTER_SIZE-1 downto 0);
    vcp_instruction : out std_logic_vector(40 downto 0);
    vcp_valid_instr : out std_logic;
    vcp_ready : in std_logic                                  := '1';
    vcp_illegal : in std_logic                                  := '0';
    vcp_writeback_data : in std_logic_vector(REGISTER_SIZE-1 downto 0) := (others => '0');
    vcp_writeback_en : in std_logic                                  := '0';
    vcp_alu_data1 : in std_logic_vector(REGISTER_SIZE-1 downto 0) := (others => '0');
    vcp_alu_data2 : in std_logic_vector(REGISTER_SIZE-1 downto 0) := (others => '0');
    vcp_alu_source_valid : in std_logic                                  := '0';
    vcp_alu_result : out std_logic_vector(REGISTER_SIZE-1 downto 0);
    vcp_alu_result_valid : out std_logic
  );
end component;

  signal clk_core : std_logic;
  signal rst_core : std_logic;



  signal core_data_in_mux : std_logic_vector(31 downto 0);
  signal core_ack_mux     : std_logic;


  signal data_mem_data_in_mux : std_logic_vector(31 downto 0);
  signal data_mem_ack_mux     : std_logic;


  


begin

  clk_core <= sys_clk;
  rst_core <= not rst_n;



  p_core_pipeline : if PIPELINED_WISHBONE generate
    process (clk_core)
    begin
      if rising_edge(clk_core) then
        if rst_core = '1' then
          core_ack_mux     <= '0';
          core_data_in_mux <= (others => '0');
        else
          core_ack_mux     <= core_ack;
          core_data_in_mux <= core_data_in;
        end if;
      end if;
    end process;
  end generate;

  p_core_passthrough : if not PIPELINED_WISHBONE generate
    core_ack_mux     <= core_ack;
    core_data_in_mux <= core_data_in;
  end generate;


  p_data_mem_pipeline : if PIPELINED_WISHBONE generate
    process (clk_core)
    begin
      if rising_edge(clk_core) then
        if rst_core = '1' then
          data_mem_ack_mux     <= '0';
          data_mem_data_in_mux <= (others => '0');
        else
          data_mem_ack_mux     <= data_mem_ack;
          data_mem_data_in_mux <= data_mem_data_in;
        end if;
      end if;
    end process;
  end generate;

  p_data_mem_passthrough : if not PIPELINED_WISHBONE generate
    data_mem_ack_mux     <= data_mem_ack;
    data_mem_data_in_mux <= data_mem_data_in;
  end generate;


  -- Core space
  





  u_processor : orca
  port map (
    clk                           => clk_core,
    reset                         => rst_core,
    global_interrupts             => (others => '0'),
    avm_data_address              => open,
    avm_data_byteenable           => open,
    avm_data_read                 => open,
    avm_data_readdata             => (others => '0'),
    avm_data_write                => open,
    avm_data_writedata            => open,
    avm_data_waitrequest          => '0',
    avm_data_readdatavalid        => '0',
    avm_instruction_address       => open,
    avm_instruction_read          => open,
    avm_instruction_readdata      => (others => '0'),
    avm_instruction_waitrequest   => '0',
    avm_instruction_readdatavalid => '0',
    data_ADR_O                    => data_mem_addr,
    data_DAT_I                    => data_mem_data_in_mux,
    data_DAT_O                    => data_mem_data_out,
    data_WE_O                     => data_mem_we,
    data_SEL_O                    => data_mem_sel,
    data_STB_O                    => data_mem_stb,
    data_ACK_I                    => data_mem_ack_mux,
    data_CYC_O                    => data_mem_cyc,
    data_CTI_O                    => open,
    data_STALL_I                  => '0',
    instr_ADR_O                   => core_addr,
    instr_DAT_I                   => core_data_in_mux,
    instr_STB_O                   => core_stb,
    instr_ACK_I                   => core_ack_mux,
    instr_CYC_O                   => core_cyc,
    instr_CTI_O                   => open,
    instr_STALL_I                 => '0',
    IUC_ARID                      => open,
    IUC_ARADDR                    => open,
    IUC_ARLEN                     => open,
    IUC_ARSIZE                    => open,
    IUC_ARBURST                   => open,
    IUC_ARLOCK                    => open,
    IUC_ARCACHE                   => open,
    IUC_ARPROT                    => open,
    IUC_ARVALID                   => open,
    IUC_ARREADY                   => '0',
    IUC_RID                       => (others => '0'),
    IUC_RDATA                     => (others => '0'),
    IUC_RRESP                     => (others => '0'),
    IUC_RLAST                     => '0',
    IUC_RVALID                    => '0',
    IUC_RREADY                    => open,
    IUC_AWID                      => open,
    IUC_AWADDR                    => open,
    IUC_AWLEN                     => open,
    IUC_AWSIZE                    => open,
    IUC_AWBURST                   => open,
    IUC_AWLOCK                    => open,
    IUC_AWCACHE                   => open,
    IUC_AWPROT                    => open,
    IUC_AWVALID                   => open,
    IUC_AWREADY                   => '0',
    IUC_WID                       => open,
    IUC_WDATA                     => open,
    IUC_WSTRB                     => open,
    IUC_WLAST                     => open,
    IUC_WVALID                    => open,
    IUC_WREADY                    => '0',
    IUC_BID                       => (others => '0'),
    IUC_BRESP                     => (others => '0'),
    IUC_BVALID                    => '0',
    IUC_BREADY                    => open,
    DUC_AWID                      => open,
    DUC_AWADDR                    => open,
    DUC_AWLEN                     => open,
    DUC_AWSIZE                    => open,
    DUC_AWBURST                   => open,
    DUC_AWLOCK                    => open,
    DUC_AWCACHE                   => open,
    DUC_AWPROT                    => open,
    DUC_AWVALID                   => open,
    DUC_AWREADY                   => '0',
    DUC_WID                       => open,
    DUC_WDATA                     => open,
    DUC_WSTRB                     => open,
    DUC_WLAST                     => open,
    DUC_WVALID                    => open,
    DUC_WREADY                    => '0',
    DUC_BID                       => (others => '0'),
    DUC_BRESP                     => (others => '0'),
    DUC_BVALID                    => '0',
    DUC_BREADY                    => open,
    DUC_ARID                      => open,
    DUC_ARADDR                    => open,
    DUC_ARLEN                     => open,
    DUC_ARSIZE                    => open,
    DUC_ARBURST                   => open,
    DUC_ARLOCK                    => open,
    DUC_ARCACHE                   => open,
    DUC_ARPROT                    => open,
    DUC_ARVALID                   => open,
    DUC_ARREADY                   => '0',
    DUC_RID                       => (others => '0'),
    DUC_RDATA                     => (others => '0'),
    DUC_RRESP                     => (others => '0'),
    DUC_RLAST                     => '0',
    DUC_RVALID                    => '0',
    DUC_RREADY                    => open,
    IC_ARID                       => open,
    IC_ARADDR                     => open,
    IC_ARLEN                      => open,
    IC_ARSIZE                     => open,
    IC_ARBURST                    => open,
    IC_ARLOCK                     => open,
    IC_ARCACHE                    => open,
    IC_ARPROT                     => open,
    IC_ARVALID                    => open,
    IC_ARREADY                    => '0',
    IC_RID                        => (others => '0'),
    IC_RDATA                      => (others => '0'),
    IC_RRESP                      => (others => '0'),
    IC_RLAST                      => '0',
    IC_RVALID                     => '0',
    IC_RREADY                     => open,
    IC_AWID                       => open,
    IC_AWADDR                     => open,
    IC_AWLEN                      => open,
    IC_AWSIZE                     => open,
    IC_AWBURST                    => open,
    IC_AWLOCK                     => open,
    IC_AWCACHE                    => open,
    IC_AWPROT                     => open,
    IC_AWVALID                    => open,
    IC_AWREADY                    => '0',
    IC_WID                        => open,
    IC_WDATA                      => open,
    IC_WSTRB                      => open,
    IC_WLAST                      => open,
    IC_WVALID                     => open,
    IC_WREADY                     => '0',
    IC_BID                        => (others => '0'),
    IC_BRESP                      => (others => '0'),
    IC_BVALID                     => '0',
    IC_BREADY                     => open,
    DC_ARID                       => open,
    DC_ARADDR                     => open,
    DC_ARLEN                      => open,
    DC_ARSIZE                     => open,
    DC_ARBURST                    => open,
    DC_ARLOCK                     => open,
    DC_ARCACHE                    => open,
    DC_ARPROT                     => open,
    DC_ARVALID                    => open,
    DC_ARREADY                    => '0',
    DC_RID                        => (others => '0'),
    DC_RDATA                      => (others => '0'),
    DC_RRESP                      => (others => '0'),
    DC_RLAST                      => '0',
    DC_RVALID                     => '0',
    DC_RREADY                     => open,
    DC_AWID                       => open,
    DC_AWADDR                     => open,
    DC_AWLEN                      => open,
    DC_AWSIZE                     => open,
    DC_AWBURST                    => open,
    DC_AWLOCK                     => open,
    DC_AWCACHE                    => open,
    DC_AWPROT                     => open,
    DC_AWVALID                    => open,
    DC_AWREADY                    => '0',
    DC_WID                        => open,
    DC_WDATA                      => open,
    DC_WSTRB                      => open,
    DC_WLAST                      => open,
    DC_WVALID                     => open,
    DC_WREADY                     => '0',
    DC_BID                        => (others => '0'),
    DC_BRESP                      => (others => '0'),
    DC_BVALID                     => '0',
    DC_BREADY                     => open,
    ILMB_Addr                     => open,
    ILMB_Byte_Enable              => open,
    ILMB_Data_Write               => open,
    ILMB_AS                       => open,
    ILMB_Read_Strobe              => open,
    ILMB_Write_Strobe             => open,
    ILMB_Data_Read                => (others => '0'),
    ILMB_Ready                    => '0',
    ILMB_Wait                     => '0',
    ILMB_CE                       => '0',
    ILMB_UE                       => '0',
    DLMB_Addr                     => open,
    DLMB_Byte_Enable              => open,
    DLMB_Data_Write               => open,
    DLMB_AS                       => open,
    DLMB_Read_Strobe              => open,
    DLMB_Write_Strobe             => open,
    DLMB_Data_Read                => (others => '0'),
    DLMB_Ready                    => '0',
    DLMB_Wait                     => '0',
    DLMB_CE                       => '0',
    DLMB_UE                       => '0',
    timer_value                   => (others => '0'),
    timer_interrupt               => '0',
    vcp_data0                     => open,
    vcp_data1                     => open,
    vcp_data2                     => open,
    vcp_instruction               => open,
    vcp_valid_instr               => open,
    vcp_ready                     => '0',
    vcp_illegal                   => '0',
    vcp_writeback_data            => (others => '0'),
    vcp_writeback_en              => '1',
    vcp_alu_data1                 => (others => '0'),
    vcp_alu_data2                 => (others => '0'),
    vcp_alu_source_valid          => '1',
    vcp_alu_result                => open,
    vcp_alu_result_valid          => open 
  );

  core_we <= '0';
  core_sel <= (others => '1');
  core_data_out <= (others => '0');

  -- assign mappings
  

end architecture rtl;