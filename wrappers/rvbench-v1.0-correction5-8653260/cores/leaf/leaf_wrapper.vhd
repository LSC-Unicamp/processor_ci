library IEEE;
use IEEE.STD_LOGIC_1164.ALL;
use IEEE.NUMERIC_STD.ALL;

entity processorci_top is
    generic (
        ENABLE_SECOND_MEMORY : boolean := false
    );
    port (
        sys_clk         : in  std_logic;
        rst_n           : in  std_logic;

        core_cyc        : out std_logic;
        core_stb        : out std_logic;
        core_we         : out std_logic;
        core_sel      : out std_logic_vector(3 downto 0);
        core_addr       : out std_logic_vector(31 downto 0);
        core_data_out   : out std_logic_vector(31 downto 0);
        core_data_in    : in  std_logic_vector(31 downto 0);
        core_ack        : in  std_logic;

        data_mem_cyc        : out std_logic := '0';
        data_mem_stb        : out std_logic := '0';
        data_mem_we         : out std_logic := '0';
        data_mem_sel      : out std_logic_vector(3 downto 0) := (others => '0');
        data_mem_addr       : out std_logic_vector(31 downto 0) := (others => '0');
        data_mem_data_out   : out std_logic_vector(31 downto 0) := (others => '0');
        data_mem_data_in    : in  std_logic_vector(31 downto 0) := (others => '0');
        data_mem_ack        : in  std_logic := '0'
    );
end entity;

architecture Behavioral of processorci_top is

    signal clk_core    : std_logic;
    signal rst_core    : std_logic;

    -- Componente do core
    component leaf
        port (
            clk_i  : in  std_logic;
            rst_i  : in  std_logic;
            ack_i  : in  std_logic;
            dat_i  : in  std_logic_vector(31 downto 0);
            cyc_o  : out std_logic;
            stb_o  : out std_logic;
            we_o   : out std_logic;
            sel_o  : out std_logic_vector(3 downto 0);
            adr_o  : out std_logic_vector(31 downto 0);
            dat_o  : out std_logic_vector(31 downto 0)
        );
    end component;

begin

    clk_core <= sys_clk;
    rst_core <= not rst_n;

    Processor : leaf
        port map (
            clk_i  => clk_core,
            rst_i  => rst_core,
            ack_i  => core_ack,
            dat_i  => core_data_in,
            cyc_o  => core_cyc,
            stb_o  => core_stb,
            we_o   => core_we,
            sel_o  => core_sel,
            adr_o  => core_addr,
            dat_o  => core_data_out
        );

    -- Dados da memória secundária só são usados se a flag estiver ativada
    second_memory_gen : if ENABLE_SECOND_MEMORY generate
        -- Nenhuma lógica adicional declarada aqui neste trecho
        -- Saídas já estão declaradas no port com valores padrão
    end generate;

end architecture;
