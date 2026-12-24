-- Bus type: Custom

library ieee;
use ieee.std_logic_1164.all;
use ieee.numeric_std.all;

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

  component cpu_step is
  port (
    ap_clk : in STD_LOGIC;
    ap_rst : in STD_LOGIC;
    ap_start : in STD_LOGIC;
    ap_done : out STD_LOGIC;
    ap_idle : out STD_LOGIC;
    ap_ready : out STD_LOGIC;
    pc_i : in STD_LOGIC_VECTOR (31 downto 0);
    pc_o : out STD_LOGIC_VECTOR (31 downto 0);
    pc_o_ap_vld : out STD_LOGIC;
    hbkpt_active_address0 : out STD_LOGIC_VECTOR (4 downto 0);
    hbkpt_active_ce0 : out STD_LOGIC;
    hbkpt_active_q0 : in STD_LOGIC_VECTOR (0 downto 0);
    hbkpt_target_address0 : out STD_LOGIC_VECTOR (4 downto 0);
    hbkpt_target_ce0 : out STD_LOGIC;
    hbkpt_target_q0 : in STD_LOGIC_VECTOR (31 downto 0);
    mem0_address0 : out STD_LOGIC_VECTOR (13 downto 0);
    mem0_ce0 : out STD_LOGIC;
    mem0_we0 : out STD_LOGIC;
    mem0_d0 : out STD_LOGIC_VECTOR (7 downto 0);
    mem0_q0 : in STD_LOGIC_VECTOR (7 downto 0);
    mem1_address0 : out STD_LOGIC_VECTOR (13 downto 0);
    mem1_ce0 : out STD_LOGIC;
    mem1_we0 : out STD_LOGIC;
    mem1_d0 : out STD_LOGIC_VECTOR (7 downto 0);
    mem1_q0 : in STD_LOGIC_VECTOR (7 downto 0);
    mem2_address0 : out STD_LOGIC_VECTOR (13 downto 0);
    mem2_ce0 : out STD_LOGIC;
    mem2_we0 : out STD_LOGIC;
    mem2_d0 : out STD_LOGIC_VECTOR (7 downto 0);
    mem2_q0 : in STD_LOGIC_VECTOR (7 downto 0);
    mem3_address0 : out STD_LOGIC_VECTOR (13 downto 0);
    mem3_ce0 : out STD_LOGIC;
    mem3_we0 : out STD_LOGIC;
    mem3_d0 : out STD_LOGIC_VECTOR (7 downto 0);
    mem3_q0 : in STD_LOGIC_VECTOR (7 downto 0);
    x_address0 : out STD_LOGIC_VECTOR (4 downto 0);
    x_ce0 : out STD_LOGIC;
    x_we0 : out STD_LOGIC;
    x_d0 : out STD_LOGIC_VECTOR (31 downto 0);
    x_q0 : in STD_LOGIC_VECTOR (31 downto 0);
    x_address1 : out STD_LOGIC_VECTOR (4 downto 0);
    x_ce1 : out STD_LOGIC;
    x_q1 : in STD_LOGIC_VECTOR (31 downto 0);
    halted : out STD_LOGIC_VECTOR (0 downto 0);
    halted_ap_vld : out STD_LOGIC
  );
end component;

  signal clk_core : std_logic;
  signal rst_core : std_logic;



  signal core_data_in_mux : std_logic_vector(31 downto 0);
  signal core_ack_mux     : std_logic;



    signal x_address0_processorci_bridge : STD_LOGIC_VECTOR (4 downto 0);
    signal ap_done_s, pc_valid_s : std_logic;
    signal pc_s, next_pc_s : std_logic_vector(31 downto 0);
    signal mem0_addr_s, mem1_addr_s, mem2_addr_s, mem3_addr_s : std_logic_vector(13 downto 0);
    signal mem0_ce_s, mem1_ce_s, mem2_ce_s, mem3_ce_s : std_logic;
    signal mem0_we_s, mem1_we_s, mem2_we_s, mem3_we_s : std_logic;
    signal mem0_d_s, mem1_d_s, mem2_d_s, mem3_d_s : std_logic_vector(7 downto 0);
    signal x_ce0_s, x_we0_s, x_ce1_s : std_logic;
    signal x_d0_s, x_q0_s, x_q1_s : std_logic_vector(31 downto 0);
    signal x_address1_s : std_logic_vector(4 downto 0);
    signal mem_q_s : std_logic_vector(31 downto 0) := (others => '0');
    type register_file_t is array (0 to 31) of std_logic_vector(31 downto 0);
    signal registers_s : register_file_t := (others => (others => '0'));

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

  -- cpu_step is an HLS transaction block: one asserted ap_start executes one
  -- instruction. Keep the PC and its external register-file storage here.
  process (clk_core)
  begin
    if rising_edge(clk_core) then
      if rst_core = '1' then
        pc_s <= (others => '0');
        registers_s <= (others => (others => '0'));
        mem_q_s <= (others => '0');
        x_q0_s <= (others => '0');
        x_q1_s <= (others => '0');
      else
        if pc_valid_s = '1' then
          pc_s <= next_pc_s;
        end if;
        -- Vivado HLS generated synchronous BRAM interfaces. Capture each
        -- enabled read and retain it while the corresponding CE is low.
        if (mem0_ce_s or mem1_ce_s or mem2_ce_s or mem3_ce_s) = '1' and
           (mem0_we_s or mem1_we_s or mem2_we_s or mem3_we_s) = '0' then
          mem_q_s <= core_data_in_mux;
        end if;
        if x_ce0_s = '1' and x_we0_s = '0' then
          x_q0_s <= registers_s(to_integer(unsigned(x_address0_processorci_bridge)));
        end if;
        if x_ce1_s = '1' then
          x_q1_s <= registers_s(to_integer(unsigned(x_address1_s)));
        end if;
        if x_ce0_s = '1' and x_we0_s = '1' and x_address0_processorci_bridge /= "00000" then
          registers_s(to_integer(unsigned(x_address0_processorci_bridge))) <= x_d0_s;
        end if;
        registers_s(0) <= (others => '0');
      end if;
    end if;
  end process;

  -- The HLS core exposes four byte lanes with a common word address.
  mem0_q_from_bus : block
  begin
    core_cyc <= mem0_ce_s or mem1_ce_s or mem2_ce_s or mem3_ce_s;
    core_stb <= core_cyc;
    core_we <= mem0_we_s or mem1_we_s or mem2_we_s or mem3_we_s;
    -- The HLS memories are arrays of byte lanes indexed by 32-bit word.
    -- RV-Bench exposes byte addresses, so restore the two low address bits.
    core_addr <= std_logic_vector(
      shift_left(resize(unsigned(mem0_addr_s), core_addr'length), 2)
    );
    core_data_out <= mem3_d_s & mem2_d_s & mem1_d_s & mem0_d_s;
    core_sel <= (mem3_we_s & mem2_we_s & mem1_we_s & mem0_we_s)
                when core_we = '1' else "1111";
  end block;

  u_processor : cpu_step
  port map (
    ap_clk                => clk_core,
    ap_rst                => rst_core,
    ap_start              => not rst_core,
    ap_done               => ap_done_s,
    ap_idle               => open,
    ap_ready              => open,
    pc_i                  => pc_s,
    pc_o                  => next_pc_s,
    pc_o_ap_vld           => pc_valid_s,
    hbkpt_active_address0 => open,
    hbkpt_active_ce0      => open,
    hbkpt_active_q0       => (others => '0'),
    hbkpt_target_address0 => open,
    hbkpt_target_ce0      => open,
    hbkpt_target_q0       => (others => '0'),
    mem0_address0         => mem0_addr_s,
    mem0_ce0              => mem0_ce_s,
    mem0_we0              => mem0_we_s,
    mem0_d0               => mem0_d_s,
    mem0_q0               => mem_q_s(7 downto 0),
    mem1_address0         => mem1_addr_s,
    mem1_ce0              => mem1_ce_s,
    mem1_we0              => mem1_we_s,
    mem1_d0               => mem1_d_s,
    mem1_q0               => mem_q_s(15 downto 8),
    mem2_address0         => mem2_addr_s,
    mem2_ce0              => mem2_ce_s,
    mem2_we0              => mem2_we_s,
    mem2_d0               => mem2_d_s,
    mem2_q0               => mem_q_s(23 downto 16),
    mem3_address0         => mem3_addr_s,
    mem3_ce0              => mem3_ce_s,
    mem3_we0              => mem3_we_s,
    mem3_d0               => mem3_d_s,
    mem3_q0               => mem_q_s(31 downto 24),
    x_address0            => x_address0_processorci_bridge,
    x_ce0                 => x_ce0_s,
    x_we0                 => x_we0_s,
    x_d0                  => x_d0_s,
    x_q0                  => x_q0_s,
    x_address1            => x_address1_s,
    x_ce1                 => x_ce1_s,
    x_q1                  => x_q1_s,
    halted                => open,
    halted_ap_vld         => open 
  );

end architecture rtl;
