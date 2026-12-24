-- Bus type: Wishbone

library ieee;
use ieee.std_logic_1164.all;
use ieee.numeric_std.all;

use IEEE.STD_LOGIC_1164.ALL;
use IEEE.numeric_std.all;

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
    PIPELINED_WISHBONE  : boolean := false;
    REGISTER_INSTRUCTION : boolean := false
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
    core_ack       : in  std_logic;  -- Confirmação da transação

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

  component riscv_cpu is
  port (
    clk : in STD_LOGIC;
    pc_next : out STD_LOGIC_VECTOR(31 downto 0);
    instr_reg : in STD_LOGIC_VECTOR(31 downto 0);
    reset : in STD_LOGIC;
    minimize_size : in STD_LOGIC := '0';
    bus_busy : in STD_LOGIC;
    bus_addr : out STD_LOGIC_VECTOR(31 downto 0);
    bus_width : out STD_LOGIC_VECTOR(1 downto 0);
    bus_dout : out STD_LOGIC_VECTOR(31 downto 0);
    bus_write : out STD_LOGIC;
    bus_enable : out STD_LOGIC;
    bus_din : in STD_LOGIC_VECTOR(31 downto 0);
    debug_pc : out STD_LOGIC_VECTOR(31 downto 0);
    debug_sel : in STD_LOGIC_VECTOR(4 downto 0);
    debug_data : out STD_LOGIC_VECTOR(31 downto 0)
  );
end component;

  signal clk_core : std_logic;
  signal rst_core : std_logic;



  signal core_data_in_mux : std_logic_vector(31 downto 0);
  signal core_ack_mux     : std_logic;
  signal data_mem_data_in_mux : std_logic_vector(31 downto 0);
  signal data_mem_ack_mux     : std_logic;



    signal bus_width_processorci_bridge : STD_LOGIC_VECTOR(1 downto 0);

begin

  clk_core <= sys_clk;
  rst_core <= not rst_n;



  core_ack_mux <= core_ack;

  p_instruction_register : if REGISTER_INSTRUCTION generate
    process (clk_core)
    begin
      if rising_edge(clk_core) then
        -- The CPU drives its reset-vector fetch address during reset. Keep
        -- filling the instruction register so the first instruction is
        -- already present when reset is released.
        core_data_in_mux <= core_data_in;
      end if;
    end process;
  end generate;

  p_instruction_passthrough : if not REGISTER_INSTRUCTION generate
    core_data_in_mux <= core_data_in;
  end generate;

  p_data_pipeline : if PIPELINED_WISHBONE generate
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

  p_data_passthrough : if not PIPELINED_WISHBONE generate
    data_mem_ack_mux     <= data_mem_ack;
    data_mem_data_in_mux <= data_mem_data_in;
  end generate;



  -- Core space
  

  u_processor : riscv_cpu
  port map (
    clk           => clk_core,
    pc_next       => core_addr,
    instr_reg     => core_data_in_mux,
    reset         => rst_core,
    minimize_size => '0',
    bus_busy      => data_mem_cyc and not data_mem_ack_mux,
    bus_addr      => data_mem_addr,
    bus_width     => bus_width_processorci_bridge,
    bus_dout      => data_mem_data_out,
    bus_write     => data_mem_we,
    bus_enable    => data_mem_cyc,
    bus_din       => data_mem_data_in_mux,
    debug_pc      => open,
    debug_sel     => (others => '0'),
    debug_data    => open 
  );

  -- assign mappings
  with bus_width_processorci_bridge select
data_mem_sel <=
  "0001" when "00",
  "0011" when "01",
  "1111" when "10",
  (others => '1') when others;
core_cyc      <= '1';
core_stb      <= '1';
core_we       <= '0';
core_sel      <= (others => '1');
core_data_out <= (others => '0');
data_mem_stb  <= data_mem_cyc;

end architecture rtl;
