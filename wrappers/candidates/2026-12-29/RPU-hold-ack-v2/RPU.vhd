-- Bus type: Wishbone

library ieee;
use ieee.std_logic_1164.all;
use ieee.numeric_std.all;

use IEEE.STD_LOGIC_1164.all;
use work.constants.all;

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



  );
end entity processorci_top;

architecture rtl of processorci_top is

  component core is
  port (
    I_clk : in STD_LOGIC;
    I_reset : in STD_LOGIC;
    I_halt : in STD_LOGIC;
    I_int_data : in STD_LOGIC_VECTOR(31 downto 0);
    I_int : in STD_LOGIC;
    O_int_ack : out STD_LOGIC;
    MEM_I_ready : in std_logic;
    MEM_O_cmd : out std_logic;
    MEM_O_we : out std_logic;
    MEM_O_byteEnable : out std_logic_vector(1 downto 0);
    MEM_O_addr : out std_logic_vector(XLEN32M1 downto 0);
    MEM_O_data : out std_logic_vector(XLEN32M1 downto 0);
    MEM_I_data : in std_logic_vector(XLEN32M1 downto 0);
    MEM_I_dataReady : in std_logic;
    O_halted : out std_logic;
    O_DBG : out std_logic_vector(63 downto 0)
  );
end component;

  signal clk_core : std_logic;
  signal rst_core : std_logic;



  signal core_data_in_mux : std_logic_vector(31 downto 0);
  signal core_ack_mux     : std_logic;

  -- RPU emits MEM_O_cmd for one core clock. Buffer that command until the
  -- external Wishbone sink accepts it, without changing the core source.
  signal mem_cmd           : std_logic;
  signal mem_we            : std_logic;
  signal mem_addr          : std_logic_vector(31 downto 0);
  signal mem_data          : std_logic_vector(31 downto 0);
  signal mem_ready         : std_logic;
  signal wb_pending        : std_logic := '0';
  signal wb_we             : std_logic := '0';
  signal wb_addr           : std_logic_vector(31 downto 0) := (others => '0');
  signal wb_data           : std_logic_vector(31 downto 0) := (others => '0');
  signal wb_read_ack_pulse : std_logic := '0';
  signal wb_read_data      : std_logic_vector(31 downto 0) := (others => '0');



begin

  clk_core <= sys_clk;
  rst_core <= not rst_n;
  mem_ready <= not wb_pending;

  core_cyc      <= wb_pending;
  core_stb      <= wb_pending;
  core_we       <= wb_we;
  core_addr     <= wb_addr;
  core_data_out <= wb_data;

  p_wb_request : process (clk_core)
  begin
    if rising_edge(clk_core) then
      wb_read_ack_pulse <= '0';
      if rst_core = '1' then
        wb_pending   <= '0';
        wb_we        <= '0';
        wb_addr      <= (others => '0');
        wb_data      <= (others => '0');
        wb_read_data <= (others => '0');
      elsif wb_pending = '1' then
        if core_ack = '1' then
          wb_pending <= '0';
          if wb_we = '0' then
            wb_read_ack_pulse <= '1';
            wb_read_data <= core_data_in;
          end if;
        end if;
      elsif mem_cmd = '1' then
        wb_pending <= '1';
        wb_we      <= mem_we;
        wb_addr    <= mem_addr;
        wb_data    <= mem_data;
      end if;
    end if;
  end process;



  p_core_pipeline : if PIPELINED_WISHBONE generate
    process (clk_core)
    begin
      if rising_edge(clk_core) then
        if rst_core = '1' then
          core_ack_mux     <= '0';
          core_data_in_mux <= (others => '0');
        else
          core_ack_mux     <= wb_read_ack_pulse;
          core_data_in_mux <= wb_read_data;
        end if;
      end if;
    end process;
  end generate;

  p_core_passthrough : if not PIPELINED_WISHBONE generate
    core_ack_mux     <= wb_read_ack_pulse;
    core_data_in_mux <= wb_read_data;
  end generate;



  -- Core space




  u_processor : core
  port map (
    I_clk            => clk_core,
    I_reset          => rst_core,
    I_halt           => '0',
    I_int_data       => (others => '0'),
    I_int            => '0',
    O_int_ack        => open,
    MEM_I_ready      => mem_ready,
    MEM_O_cmd        => mem_cmd,
    MEM_O_we         => mem_we,
    MEM_O_byteEnable => open,
    MEM_O_addr       => mem_addr,
    MEM_O_data       => mem_data,
    MEM_I_data       => core_data_in_mux,
    MEM_I_dataReady  => core_ack_mux,
    O_halted         => open,
    O_DBG            => open
  );

  -- assign mappings
  core_sel <= (others => '1');

end architecture rtl;
