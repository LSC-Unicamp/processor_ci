-- Bus type: Custom

library ieee;
use ieee.std_logic_1164.all;
use ieee.numeric_std.all;

use ieee.std_logic_1164.all;
use ieee.std_logic_misc.all;
use ieee.numeric_std.all;
use ieee.math_real.all;
use std.textio.all;
use work.riscv_klessydra.all;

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

  component klessydra_t1_3th_core is
  generic (
    THREAD_POOL_SIZE : integer := 3;
    LUTRAM_RF : natural := 1;
    RV32E : natural := 0;
    RV32M : natural := 1;
    superscalar_exec_en : natural := 1;
    accl_en : natural := 1;
    replicate_accl_en : natural := 0;
    multithreaded_accl_en : natural := 0;
    SPM_NUM : natural := 4;
    Addr_Width : natural := 14;
    SPM_STRT_ADDR : std_logic_vector(31 downto 0) := x"1000_0000";
    SIMD : natural := 1;
    MCYCLE_EN : natural := 0;
    MINSTRET_EN : natural := 0;
    MHPMCOUNTER_EN : natural := 0;
    count_all : natural := 1;
    debug_en : natural := 0;
    tracer_en : natural := 0;
    N_EXT_PERF_COUNTERS : integer := 0;
    INSTR_RDATA_WIDTH : integer := 32;
    N_HWLP : integer := 2;
    N_HWLP_BITS : integer := 4
  );
  port (
    clk_i : in std_logic;
    clock_en_i : in std_logic;
    rst_ni : in std_logic;
    test_en_i : in std_logic;
    boot_addr_i : in std_logic_vector(31 downto 0);
    core_id_i : in std_logic_vector(3 downto 0);
    cluster_id_i : in std_logic_vector(5 downto 0);
    instr_req_o : out std_logic;
    instr_gnt_i : in std_logic;
    instr_rvalid_i : in std_logic;
    instr_addr_o : out std_logic_vector(31 downto 0);
    instr_rdata_i : in std_logic_vector(31 downto 0);
    data_req_o : out std_logic;
    data_gnt_i : in std_logic;
    data_rvalid_i : in std_logic;
    data_we_o : out std_logic;
    data_be_o : out std_logic_vector(3 downto 0);
    data_addr_o : out std_logic_vector(31 downto 0);
    data_wdata_o : out std_logic_vector(31 downto 0);
    data_rdata_i : in std_logic_vector(31 downto 0);
    data_err_i : in std_logic;
    irq_i : in std_logic;
    irq_id_i : in std_logic_vector(4 downto 0);
    irq_ack_o : out std_logic;
    irq_id_o : out std_logic_vector(4 downto 0);
    irq_sec_i : in std_logic;
    sec_lvl_o : out std_logic;
    debug_req_i : in std_logic;
    debug_gnt_o : out std_logic;
    debug_rvalid_o : out std_logic;
    debug_addr_i : in std_logic_vector(14 downto 0);
    debug_we_i : in std_logic;
    debug_wdata_i : in std_logic_vector(31 downto 0);
    debug_rdata_o : out std_logic_vector(31 downto 0);
    debug_halted_o : out std_logic;
    debug_halt_i : in std_logic;
    debug_resume_i : in std_logic;
    fetch_enable_i : in std_logic;
    core_busy_o : out std_logic;
    ext_perf_counters_i : in std_logic_vector(N_EXT_PERF_COUNTERS to 1)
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
  

  u_processor : klessydra_t1_3th_core
  port map (
    clk_i               => clk_core,
    clock_en_i          => '1',
    rst_ni              => not rst_core,
    test_en_i           => '0',
    boot_addr_i         => (others => '0'),
    core_id_i           => (others => '0'),
    cluster_id_i        => (others => '0'),
    instr_req_o         => core_cyc,
    instr_gnt_i         => core_cyc,
    instr_rvalid_i      => core_ack_mux,
    instr_addr_o        => core_addr,
    instr_rdata_i       => core_data_in_mux,
    data_req_o          => data_mem_cyc,
    data_gnt_i          => data_mem_cyc,
    data_rvalid_i       => data_mem_ack_mux,
    data_we_o           => data_mem_we,
    data_be_o           => data_mem_sel,
    data_addr_o         => data_mem_addr,
    data_wdata_o        => data_mem_data_out,
    data_rdata_i        => data_mem_data_in_mux,
    data_err_i          => '0',
    irq_i               => '0',
    irq_id_i            => (others => '0'),
    irq_ack_o           => open,
    irq_id_o            => open,
    irq_sec_i           => '0',
    sec_lvl_o           => open,
    debug_req_i         => '0',
    debug_gnt_o         => open,
    debug_rvalid_o      => open,
    debug_addr_i        => (others => '0'),
    debug_we_i          => '0',
    debug_wdata_i       => (others => '0'),
    debug_rdata_o       => open,
    debug_halted_o      => open,
    debug_halt_i        => '0',
    debug_resume_i      => '0',
    fetch_enable_i      => '1',
    core_busy_o         => open,
    ext_perf_counters_i => (others => '0') 
  );

  -- assign mappings
  core_data_out <= (others => '0');
  core_we <= '0';
  core_sel <= (others => '1');
  core_stb <= core_cyc;
  data_mem_stb <= data_mem_cyc;

end architecture rtl;
