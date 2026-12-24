-- Bus type: AHB

library ieee;
library grlib;
library gaisler;
use ieee.std_logic_1164.all;
use ieee.numeric_std.all;

use ieee.std_logic_1164.all;
use grlib.amba.all;
use grlib.stdlib.all;
use gaisler.noelvint.all;
use gaisler.noelv.all;
use gaisler.arith.all;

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

  component noelvcpu is
  generic (
    hindex : integer := 0;
    fabtech : integer := 0;
    memtech : integer := 0;
    mularch : integer := 0;
    cached : integer := 0;
    wbmask : integer := 0;
    busw : integer := 64;
    cmemconf : integer := 0;
    rfconf : integer := 0;
    fpuconf : integer := 0;
    disas : integer := 0;
    pbaddr : integer := 16#90000#;
    cfg : integer := 0;
    scantest : integer := 0
  );
  port (
    clk : in std_ulogic;
    rstn : in std_ulogic;
    ahbi : in ahb_mst_in_type;
    ahbo : out ahb_mst_out_type;
    ahbsi : in ahb_slv_in_type;
    ahbso : in ahb_slv_out_vector;
    irqi : in nv_irq_in_type;
    irqo : out nv_irq_out_type;
    dbgi : in nv_debug_in_type;
    dbgo : out nv_debug_out_type;
    cnt : out nv_counter_out_type
  );
end component;

  signal clk_core : std_logic;
  signal rst_core : std_logic;



  signal core_data_in_mux : std_logic_vector(31 downto 0);
  signal core_ack_mux     : std_logic;
  signal cpu_ahbi : ahb_mst_in_type;
  signal cpu_ahbo : ahb_mst_out_type;
  signal debug_in : nv_debug_in_type;
  signal transfer_valid, transfer_write : std_logic := '0';
  signal transfer_addr : std_logic_vector(31 downto 0) := (others => '0');
  signal transfer_size : std_logic_vector(2 downto 0) := (others => '0');



  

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



  -- Core space
  
-- The harness memory is always ready. AHB presents address/control one
-- cycle before write data or read response, so hold those controls through
-- the corresponding data phase.
process (core_data_in)
  variable response : ahb_mst_in_type;
begin
  response := ahbm_in_none;
  response.hgrant := (others => '1');
  response.hready := '1';
  response.hresp := "00";
  response.hrdata := core_data_in;
  cpu_ahbi <= response;
end process;

process (clk_core)
begin
  if rising_edge(clk_core) then
    if rst_core = '1' then
      transfer_valid <= '0';
      transfer_write <= '0';
      transfer_addr <= (others => '0');
      transfer_size <= (others => '0');
    else
      transfer_valid <= cpu_ahbo.htrans(1);
      transfer_write <= cpu_ahbo.hwrite;
      transfer_addr <= cpu_ahbo.haddr;
      transfer_size <= cpu_ahbo.hsize;
    end if;
  end if;
end process;

core_cyc <= transfer_valid;
core_stb <= transfer_valid;
core_we <= transfer_write;
core_addr <= transfer_addr;
core_data_out <= cpu_ahbo.hwdata(31 downto 0);
process (transfer_size, transfer_addr)
  variable mask : unsigned(3 downto 0);
begin
  case transfer_size is
    when "000" => mask := shift_left(to_unsigned(1, 4), to_integer(unsigned(transfer_addr(1 downto 0))));
    when "001" => mask := shift_left(to_unsigned(3, 4), to_integer(unsigned(transfer_addr(1 downto 0))));
    when others => mask := to_unsigned(15, 4);
  end case;
  core_sel <= std_logic_vector(mask);
end process;

debug_in <= (
  dsuen => '0', halt => '0', resume => '0', reset => '0',
  haltonrst => '0', denable => '0', dcmd => (others => '0'),
  dwrite => '0', dsize => (others => '0'), daddr => (others => '0'),
  ddata => (others => '0'), pbdata => (others => '0')
);


  u_processor : entity gaisler.noelvcpu
  generic map (busw => 32)
  port map (
    clk   => clk_core,
    rstn  => rst_n,
    ahbi  => cpu_ahbi,
    ahbo  => cpu_ahbo,
    ahbsi => ahbs_in_none,
    ahbso => ahbsv_none,
    irqi  => nv_irq_in_none,
    irqo  => open,
    dbgi  => debug_in,
    dbgo  => open,
    cnt   => open 
  );

  -- assign mappings
  

end architecture rtl;
