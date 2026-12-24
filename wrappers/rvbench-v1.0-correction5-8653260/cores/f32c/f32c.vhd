-- Bus type: Wishbone

library ieee;
use ieee.std_logic_1164.all;
use ieee.numeric_std.all;

use ieee.std_logic_1164.all;
use work.f32c_pack.all;
use work.mi32_pack.all;
use work.rv32_pack.all;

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

  component f32c_core is
  generic (
    C_arch : integer;
    C_big_endian : boolean;
    C_mult_enable : boolean;
    C_mult_iter : boolean := false;
    C_mult_iter_skip_mux : boolean := true;
    C_mul_acc : boolean := false;
    C_mul_reg : boolean := false;
    C_branch_likely : boolean;
    C_sign_extend : boolean;
    C_movn_movz : boolean := false;
    C_ll_sc : boolean := false;
    C_exceptions : boolean := false;
    C_PC_mask : std_logic_vector(31 downto 0) := x"ffffffff";
    C_init_PC : std_logic_vector(31 downto 0) := x"00000000";
    C_cache : boolean := false;
    C_cpuid : integer := 0;
    C_cop0_count : boolean := false;
    C_cop0_compare : boolean := false;
    C_cop0_config : boolean := false;
    C_result_forwarding : boolean := true;
    C_branch_prediction : boolean := true;
    C_bp_global_depth : integer := 9;
    C_load_aligner : boolean := true;
    C_full_shifter : boolean := true;
    C_reg_IF_PC : boolean := false;
    C_regfile_synchronous_read : boolean := false;
    C_debug : boolean := false
  );
  port (
    clk : in std_logic;
    reset : in std_logic;
    imem_addr_strobe : out std_logic;
    imem_addr : out std_logic_vector(31 downto 2);
    imem_data_in : in std_logic_vector(31 downto 0);
    imem_data_ready : in std_logic;
    dmem_addr_strobe : out std_logic;
    dmem_write : out std_logic;
    dmem_byte_sel : out std_logic_vector(3 downto 0);
    dmem_addr : out std_logic_vector(31 downto 2);
    dmem_data_in : in std_logic_vector(31 downto 0);
    dmem_data_out : out std_logic_vector(31 downto 0);
    dmem_data_ready : in std_logic;
    dmem_cache_wait : in std_logic := '0';
    snoop_cycle : in std_logic;
    snoop_addr : in std_logic_vector(31 downto 2);
    flush_i_line : out std_logic;
    flush_d_line : out std_logic;
    intr : in std_logic_vector(5 downto 0);
    debug_in_data : in std_logic_vector(7 downto 0);
    debug_in_strobe : in std_logic;
    debug_in_busy : out std_logic;
    debug_out_data : out std_logic_vector(7 downto 0);
    debug_out_strobe : out std_logic;
    debug_out_busy : in std_logic;
    debug_clk_ena : out std_logic;
    debug_active : out std_logic
  );
end component;

  signal clk_core : std_logic;
  signal rst_core : std_logic;



  signal core_data_in_mux : std_logic_vector(31 downto 0);
  signal core_ack_mux     : std_logic;


  signal data_mem_data_in_mux : std_logic_vector(31 downto 0);
  signal data_mem_ack_mux     : std_logic;


  signal imem_addr_processorci_bridge : std_logic_vector(31 downto 2);
  signal dmem_addr_processorci_bridge : std_logic_vector(31 downto 2);
  signal imem_stb_processorci_bridge  : std_logic;
  signal dmem_stb_processorci_bridge  : std_logic;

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
  

  u_processor : f32c_core
  generic map (
    C_arch => 1,
    C_big_endian => false,
    C_mult_enable => true,
    C_branch_likely => false,
    C_sign_extend => true,
    C_load_aligner => false
  )
  port map (
    clk              => clk_core,
    reset            => rst_core,
    imem_addr_strobe => imem_stb_processorci_bridge,
    imem_addr        => imem_addr_processorci_bridge,
    imem_data_in     => core_data_in_mux,
    imem_data_ready  => core_ack_mux,
    dmem_addr_strobe => dmem_stb_processorci_bridge,
    dmem_write       => data_mem_we,
    dmem_byte_sel    => data_mem_sel,
    dmem_addr        => dmem_addr_processorci_bridge,
    dmem_data_in     => data_mem_data_in_mux,
    dmem_data_out    => data_mem_data_out,
    dmem_data_ready  => data_mem_ack_mux,
    dmem_cache_wait  => '0',
    snoop_cycle      => '0',
    snoop_addr       => (others => '0'),
    flush_i_line     => open,
    flush_d_line     => open,
    intr             => (others => '0'),
    debug_in_data    => (others => '0'),
    debug_in_strobe  => '0',
    debug_in_busy    => open,
    debug_out_data   => open,
    debug_out_strobe => open,
    debug_out_busy   => '0',
    debug_clk_ena    => open,
    debug_active     => open 
  );

  -- assign mappings
  core_we <= '0';
core_sel <= (others => '1');
core_cyc <= imem_stb_processorci_bridge and not rst_core;
core_stb <= core_cyc;
data_mem_cyc <= dmem_stb_processorci_bridge and not rst_core;
data_mem_stb <= data_mem_cyc;
core_addr <= imem_addr_processorci_bridge & "00";
data_mem_addr <= dmem_addr_processorci_bridge & "00";

end architecture rtl;
