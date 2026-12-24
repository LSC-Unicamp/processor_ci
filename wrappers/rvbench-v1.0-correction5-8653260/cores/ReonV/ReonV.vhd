-- Bus type: AHB

library ieee;
library grlib;
library techmap;
library gaisler;
use ieee.std_logic_1164.all;
use ieee.numeric_std.all;

use ieee.std_logic_1164.all;
use grlib.amba.all;
use grlib.stdlib.all;
use techmap.gencomp.all;
use techmap.netcomp.all;
use gaisler.leon3.all;
use gaisler.libiu.all;
use gaisler.libcache.all;
use gaisler.libleon3.all;
use gaisler.libfpu.all;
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

  component leon3x is
  generic (
    hindex : integer                  := 0;
    fabtech : integer range 0 to NTECH := DEFFABTECH;
    memtech : integer                  := DEFMEMTECH;
    nwindows : integer range 2 to 32    := 8;
    dsu : integer range 0 to 1     := 0;
    fpu : integer range 0 to 63    := 0;
    v8 : integer range 0 to 63    := 0;
    cp : integer range 0 to 1     := 0;
    mac : integer range 0 to 1     := 0;
    pclow : integer range 0 to 2     := 2;
    notag : integer range 0 to 1     := 0;
    nwp : integer range 0 to 4     := 0;
    icen : integer range 0 to 1     := 0;
    irepl : integer range 0 to 3     := 2;
    isets : integer range 1 to 4     := 1;
    ilinesize : integer range 4 to 8     := 4;
    isetsize : integer range 1 to 256   := 1;
    isetlock : integer range 0 to 1     := 0;
    dcen : integer range 0 to 1     := 0;
    drepl : integer range 0 to 3     := 2;
    dsets : integer range 1 to 4     := 1;
    dlinesize : integer range 4 to 8     := 4;
    dsetsize : integer range 1 to 256   := 1;
    dsetlock : integer range 0 to 1     := 0;
    dsnoop : integer range 0 to 7     := 0;
    ilram : integer range 0 to 2     := 0;
    ilramsize : integer range 1 to 512   := 1;
    ilramstart : integer range 0 to 255   := 16#8e#;
    dlram : integer range 0 to 2     := 0;
    dlramsize : integer range 1 to 512   := 1;
    dlramstart : integer range 0 to 255   := 16#8f#;
    mmuen : integer range 0 to 1     := 0;
    itlbnum : integer range 2 to 64    := 8;
    dtlbnum : integer range 2 to 64    := 8;
    tlb_type : integer range 0 to 3     := 1;
    tlb_rep : integer range 0 to 1     := 0;
    lddel : integer range 1 to 2     := 2;
    disas : integer range 0 to 2     := 0;
    tbuf : integer range 0 to 128   := 0;
    pwd : integer range 0 to 2     := 2;
    svt : integer range 0 to 1     := 1;
    rstaddr : integer                  := 0;
    smp : integer range 0 to 15    := 0;
    iuft : integer range 0 to 6     := 0;
    fpft : integer range 0 to 6     := 0;
    cmft : integer range 0 to 255     := 0;
    iuinj : integer                  := 0;
    ceinj : integer range 0 to 3     := 0;
    cached : integer                  := 0;
    clk2x : integer                  := 1;
    netlist : integer                  := 0;
    scantest : integer                  := 0;
    mmupgsz : integer range 0 to 5     := 0;
    bp : integer                  := 1;
    npasi : integer range 0 to 1     := 0;
    pwrpsr : integer range 0 to 1     := 0;
    rex : integer                  := 0;
    altwin : integer range 0 to 1     := 0
  );
  port (
    clk : in std_ulogic;
    gclk2 : in std_ulogic;
    gfclk2 : in std_ulogic;
    clk2 : in std_ulogic;
    rstn : in std_ulogic;
    ahbi : in ahb_mst_in_type;
    ahbo : out ahb_mst_out_type;
    ahbsi : in ahb_slv_in_type;
    ahbso : in ahb_slv_out_vector;
    irqi : in l3_irq_in_type;
    irqo : out l3_irq_out_type;
    dbgi : in l3_debug_in_type;
    dbgo : out l3_debug_out_type;
    fpui : out grfpu_in_type;
    fpuo : in grfpu_out_type;
    clken : in std_ulogic
  );
end component;

  signal clk_core : std_logic;
  signal rst_core : std_logic;



  signal core_data_in_mux : std_logic_vector(31 downto 0);
  signal core_ack_mux     : std_logic;
  signal cpu_ahbi : ahb_mst_in_type;
  signal cpu_ahbo : ahb_mst_out_type;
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
  response.hrdata := core_data_in(7 downto 0) & core_data_in(15 downto 8) &
                     core_data_in(23 downto 16) & core_data_in(31 downto 24);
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
core_data_out <= cpu_ahbo.hwdata(7 downto 0) & cpu_ahbo.hwdata(15 downto 8) &
                 cpu_ahbo.hwdata(23 downto 16) & cpu_ahbo.hwdata(31 downto 24);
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


  u_processor : entity gaisler.leon3x
  generic map (clk2x => 0)
  port map (
    clk    => clk_core,
    gclk2  => clk_core,
    gfclk2 => clk_core,
    clk2   => clk_core,
    rstn   => rst_n,
    ahbi   => cpu_ahbi,
    ahbo   => cpu_ahbo,
    ahbsi  => ahbs_in_none,
    ahbso  => ahbsv_none,
    irqi   => (irl => (others => '0'), resume => '0', rstrun => '1',
               rstvec => (others => '0'), index => (others => '0'),
               pwdsetaddr => '0', pwdnewaddr => (others => '0'),
               forceerr => '0', svtclrtt => '0'),
    irqo   => open,
    dbgi   => l3_dbgi_none,
    dbgo   => open,
    fpui   => open,
    fpuo   => grfpu_out_none,
    clken  => '1' 
  );

  -- assign mappings
  

end architecture rtl;
