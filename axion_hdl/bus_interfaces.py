"""
Bus Interface Definitions for Axion HDL

Central place for everything that depends on the CPU-side bus protocol of a
generated register module:

- which bus types exist and how user input is normalized to them
- the HDL "frontend" of each non-AXI bus for both backends (VHDL and
  SystemVerilog): port list, internal declarations and the protocol logic that
  drives the bus-neutral register core

The register core (storage, address decode, read mux, CDC, strobes) is shared
by all buses. AXI4-Lite is the historical default and its frontend still lives
inline in the generators so its output stays byte-identical; the frontends of
the other buses are produced here.

Supported bus types
-------------------
axi4lite           AMBA AXI4-Lite (default)
apb3               AMBA 3 APB (PREADY / PSLVERR, no PSTRB / PPROT)
apb4               AMBA APB4 (adds PSTRB / PPROT)
ahblite            AMBA 3 AHB-Lite
avalonmm           Intel Avalon-MM slave (waitrequest, response)
wishbone           Wishbone B4 classic (STB / ACK / ERR)
wishbonepipelined  Wishbone B4 pipelined (adds STALL)
obi                OBI 1.x (req / gnt / rvalid / err)
"""

from typing import Any, Dict, List

DEFAULT_BUS = 'axi4lite'

SUPPORTED_BUSES = ('axi4lite', 'apb3', 'apb4', 'ahblite', 'avalonmm', 'wishbone',
                   'wishbonepipelined', 'obi')

# Buses whose frontend answers in the cycle after the request
# (shared frontend, see _vhdl_resp_logic / _sv_resp_logic).
RESP_BUSES = ('avalonmm', 'wishbone', 'wishbonepipelined', 'obi')

# Accepted spellings (compared after lower-casing and stripping '-', '_', ' ').
_BUS_ALIASES = {
    'axi4lite': 'axi4lite',
    'axilite': 'axi4lite',
    'axil': 'axi4lite',
    'axi': 'axi4lite',
    'apb3': 'apb3',
    'apb4': 'apb4',
    'apb': 'apb4',
    'ahblite': 'ahblite',
    'ahb3lite': 'ahblite',
    'ahb': 'ahblite',
    'avalonmm': 'avalonmm',
    'avalon': 'avalonmm',
    'avmm': 'avalonmm',
    'wishbone': 'wishbone',
    'wishboneclassic': 'wishbone',
    'wishboneb4': 'wishbone',
    'wishboneb4classic': 'wishbone',
    'wb': 'wishbone',
    'wbclassic': 'wishbone',
    'wishbonepipelined': 'wishbonepipelined',
    'wishboneb4pipelined': 'wishbonepipelined',
    'wishbonepipeline': 'wishbonepipelined',
    'wbpipelined': 'wishbonepipelined',
    'obi': 'obi',
    'obi1': 'obi',
}

# Per-bus naming facts shared by generators and documentation.
BUS_INFO = {
    'axi4lite': {
        'display': 'AXI4-Lite', 'short': 'AXI',
        'clk': 'axi_aclk', 'rst': 'axi_aresetn',
    },
    'apb3': {
        'display': 'APB3', 'short': 'APB',
        'clk': 'apb_pclk', 'rst': 'apb_presetn',
    },
    'apb4': {
        'display': 'APB4', 'short': 'APB',
        'clk': 'apb_pclk', 'rst': 'apb_presetn',
    },
    'ahblite': {
        'display': 'AHB-Lite', 'short': 'AHB',
        'clk': 'ahb_hclk', 'rst': 'ahb_hresetn',
    },
    'avalonmm': {
        'display': 'Avalon-MM', 'short': 'Avalon',
        'clk': 'avs_clk', 'rst': 'avs_reset_n',
    },
    # Wishbone resets are active high (wb_rst_i); the core uses the internal
    # active-low wb_rst_n derived from it.
    'wishbone': {
        'display': 'Wishbone B4 Classic', 'short': 'Wishbone',
        'clk': 'wb_clk_i', 'rst': 'wb_rst_n',
    },
    'wishbonepipelined': {
        'display': 'Wishbone B4 Pipelined', 'short': 'Wishbone',
        'clk': 'wb_clk_i', 'rst': 'wb_rst_n',
    },
    'obi': {
        'display': 'OBI', 'short': 'OBI',
        'clk': 'obi_clk', 'rst': 'obi_rst_n',
    },
}

# Per-bus signal names of the shared request/response frontend.
#   accept   request seen this cycle (before the "one at a time" qualification)
#   we       write enable of the request
#   single   True: one transfer at a time (no new request in the response cycle)
_RESP_FRONTEND = {
    'avalonmm': {'addr': 'avs_address', 'wdata': 'avs_writedata', 'strb': 'avs_byteenable',
                 'rdata': 'avs_readdata', 'single': True},
    'wishbone': {'addr': 'wb_adr_i', 'wdata': 'wb_dat_i', 'strb': 'wb_sel_i',
                 'rdata': 'wb_dat_o', 'single': True},
    'wishbonepipelined': {'addr': 'wb_adr_i', 'wdata': 'wb_dat_i', 'strb': 'wb_sel_i',
                          'rdata': 'wb_dat_o', 'single': False},
    'obi': {'addr': 'obi_addr', 'wdata': 'obi_wdata', 'strb': 'obi_be',
            'rdata': 'obi_rdata', 'single': False},
}


class BusConfigError(ValueError):
    """Raised for an unknown bus type or an unsupported bus/option combination."""


def normalize_bus(value: Any) -> str:
    """
    Normalize a user supplied bus name to one of SUPPORTED_BUSES.

    None and empty strings select the default bus. Matching is
    case-insensitive and ignores '-', '_' and spaces, so "AXI4-Lite",
    "axi4_lite" and "axi4lite" are all equivalent.

    Raises:
        BusConfigError: if the value does not name a supported bus.
    """
    if value is None:
        return DEFAULT_BUS
    key = str(value).strip().lower()
    if not key:
        return DEFAULT_BUS
    key = key.replace('-', '').replace('_', '').replace(' ', '')
    bus = _BUS_ALIASES.get(key)
    if bus is None:
        raise BusConfigError(
            f"Unknown bus type '{value}'. Supported bus types: "
            f"{', '.join(SUPPORTED_BUSES)}"
        )
    return bus


def get_bus(module_data: Dict) -> str:
    """Return the normalized bus type of a module dictionary (default if unset)."""
    return normalize_bus(module_data.get('bus'))


def bus_display_name(bus: Any) -> str:
    """Human readable protocol name, e.g. 'AXI4-Lite' or 'APB4'."""
    return BUS_INFO[normalize_bus(bus)]['display']


def check_module_bus(module_data: Dict) -> str:
    """
    Validate the bus related configuration of a module before generation.

    Returns the normalized bus type.

    Raises:
        BusConfigError: unknown bus, or typed record ports requested for a
        bus that has no record types in axion_common_pkg.
    """
    name = module_data.get('name', '<unnamed>')
    try:
        bus = get_bus(module_data)
    except BusConfigError as exc:
        raise BusConfigError(f"Module '{name}': {exc}") from None
    if bus != 'axi4lite' and module_data.get('use_axion_types', False):
        raise BusConfigError(
            f"Module '{name}': use_axion_types is only supported with bus "
            f"'axi4lite' (requested bus: '{bus}')"
        )
    return bus


def retarget_core_text(text: str, bus: str, comment_token: str) -> str:
    """
    Adapt bus-neutral core HDL text that was written with AXI4-Lite names.

    The register core is emitted with the AXI clock/reset names and with
    "AXI" wording in its comments. For another bus the clock and reset
    identifiers are renamed everywhere, and the wording is fixed in full-line
    comments only (never in code or in trailing comments).

    Args:
        text: Complete generated HDL source
        bus: Normalized bus type (not 'axi4lite')
        comment_token: Line comment introducer ('--' for VHDL, '//' for SV)
    """
    info = BUS_INFO[bus]
    text = text.replace('axi_aclk', info['clk']).replace('axi_aresetn', info['rst'])
    text = text.replace(f"{comment_token} AXI storage", f"{comment_token} {info['short']} storage")

    out = []
    for line in text.split('\n'):
        # Full-line comments only: trailing comments may carry user text
        # (register descriptions) that must never be reworded.
        if line.lstrip().startswith(comment_token):
            line = line.replace('AXI4-Lite', info['display'])
            line = line.replace('AXI-Lite', info['display'])
            line = line.replace('AXI', info['short'])
        out.append(line)
    return '\n'.join(out)


# =============================================================================
# VHDL frontends
# =============================================================================
#
# Contract with the VHDL register core (all in the bus clock domain):
#
#   bus_addr         decode address (word aligned, upper bits above
#                    ADDR_DECODE_WIDTH replaced by BASE_ADDR)
#   wr_addr_valid_n  \ combinational "address is not writable / readable"
#   rd_addr_valid_n  / flags, decoded by the core from bus_addr
#   wr_addr_reg, wr_data_reg, wr_strb_reg, wr_access_error
#                    must be valid while do_reg_write = '1'; the core commits
#                    the write on that clock edge
#   rd_addr_reg, rd_access_error
#                    select rd_data_reg (combinational read mux in the core)
#   bus_wr_pulse     one cycle, high in the first cycle the written value is
#                    visible on the register outputs (drives W_STROBE)
#   bus_wr_pulse_addr  address of the write bus_wr_pulse belongs to. It is a
#                    separate register because with pipelined buses
#                    wr_addr_reg may already hold the next write.
#   bus_rd_pulse     one cycle, high when a successful read completes
#                    (drives R_STROBE)

def vhdl_entity_head(module_name: str, base_addr: int, bus: str, has_more: bool) -> List[str]:
    """Entity declaration up to and including the bus ports (non-AXI buses)."""
    info = BUS_INFO[bus]
    lines = [
        f"entity {module_name}_axion_reg is",
        "    generic (",
        f"        BASE_ADDR : std_logic_vector(31 downto 0) := x\"{base_addr:08X}\";",
        "        -- Number of low address bits taken from the bus for decoding. Bits above",
        "        -- it are assumed to match BASE_ADDR (the interconnect selects this slave).",
        "        ADDR_DECODE_WIDTH : natural := 32",
        "    );",
        "    port (",
        f"        -- {info['display']} Interface",
    ]

    if bus in ('apb3', 'apb4'):
        ports = [
            "apb_pclk    : in  std_logic",
            "apb_presetn : in  std_logic",
            "apb_paddr   : in  std_logic_vector(31 downto 0)",
            "apb_psel    : in  std_logic",
            "apb_penable : in  std_logic",
            "apb_pwrite  : in  std_logic",
            "apb_pwdata  : in  std_logic_vector(31 downto 0)",
        ]
        if bus == 'apb4':
            ports += [
                "apb_pstrb   : in  std_logic_vector(3 downto 0)",
                "apb_pprot   : in  std_logic_vector(2 downto 0)",
            ]
        ports += [
            "apb_prdata  : out std_logic_vector(31 downto 0)",
            "apb_pready  : out std_logic",
            "apb_pslverr : out std_logic",
        ]
    elif bus == 'avalonmm':
        ports = [
            "avs_clk         : in  std_logic",
            "avs_reset_n     : in  std_logic",
            "avs_address     : in  std_logic_vector(31 downto 0)",
            "avs_read        : in  std_logic",
            "avs_write       : in  std_logic",
            "avs_writedata   : in  std_logic_vector(31 downto 0)",
            "avs_byteenable  : in  std_logic_vector(3 downto 0)",
            "avs_readdata    : out std_logic_vector(31 downto 0)",
            "avs_waitrequest : out std_logic",
            "avs_response    : out std_logic_vector(1 downto 0)",
        ]
    elif bus in ('wishbone', 'wishbonepipelined'):
        ports = [
            "wb_clk_i : in  std_logic",
            "wb_rst_i : in  std_logic",
            "wb_cyc_i : in  std_logic",
            "wb_stb_i : in  std_logic",
            "wb_we_i  : in  std_logic",
            "wb_adr_i : in  std_logic_vector(31 downto 0)",
            "wb_dat_i : in  std_logic_vector(31 downto 0)",
            "wb_sel_i : in  std_logic_vector(3 downto 0)",
            "wb_dat_o : out std_logic_vector(31 downto 0)",
            "wb_ack_o : out std_logic",
            "wb_err_o : out std_logic",
        ]
        if bus == 'wishbonepipelined':
            ports.append("wb_stall_o : out std_logic")
    elif bus == 'obi':
        ports = [
            "obi_clk    : in  std_logic",
            "obi_rst_n  : in  std_logic",
            "obi_req    : in  std_logic",
            "obi_gnt    : out std_logic",
            "obi_addr   : in  std_logic_vector(31 downto 0)",
            "obi_we     : in  std_logic",
            "obi_be     : in  std_logic_vector(3 downto 0)",
            "obi_wdata  : in  std_logic_vector(31 downto 0)",
            "obi_rvalid : out std_logic",
            "obi_rdata  : out std_logic_vector(31 downto 0)",
            "obi_err    : out std_logic",
        ]
    else:  # ahblite
        ports = [
            "ahb_hclk      : in  std_logic",
            "ahb_hresetn   : in  std_logic",
            "ahb_hsel      : in  std_logic",
            "ahb_haddr     : in  std_logic_vector(31 downto 0)",
            "ahb_htrans    : in  std_logic_vector(1 downto 0)",
            "ahb_hwrite    : in  std_logic",
            "ahb_hsize     : in  std_logic_vector(2 downto 0)",
            "ahb_hburst    : in  std_logic_vector(2 downto 0)",
            "ahb_hprot     : in  std_logic_vector(3 downto 0)",
            "ahb_hwdata    : in  std_logic_vector(31 downto 0)",
            "ahb_hready    : in  std_logic",
            "ahb_hreadyout : out std_logic",
            "ahb_hrdata    : out std_logic_vector(31 downto 0)",
            "ahb_hresp     : out std_logic",
        ]

    for i, port in enumerate(ports):
        last = (i == len(ports) - 1)
        lines.append(f"        {port}{'' if (last and not has_more) else ';'}")
    return lines


def vhdl_declarations(bus: str) -> List[str]:
    """Architecture declarations of the bus frontend (replaces the AXI FSM type)."""
    info = BUS_INFO[bus]
    lines = [
        f"    -- {info['display']} bus frontend",
        "    signal bus_addr     : std_logic_vector(31 downto 0);  -- Decode address",
        "    signal bus_wr_pulse : std_logic;  -- Written value visible (W_STROBE source)",
        "    signal bus_wr_pulse_addr : std_logic_vector(31 downto 0);  -- Address of that write",
        "    signal bus_rd_pulse : std_logic;  -- Successful read completes (R_STROBE source)",
    ]
    if bus == 'ahblite':
        lines += [
            "    signal ahb_xfer_req    : std_logic;  -- Address phase accepted this cycle",
            "    signal ahb_wr_pend     : std_logic;  -- Write data phase in progress",
            "    signal ahb_rd_pend     : std_logic;  -- Read data phase in progress",
            "    signal ahb_err_q       : std_logic;  -- Current data phase ends with ERROR",
            "    signal ahb_err_second  : std_logic;  -- Second cycle of the ERROR response",
            "    signal ahb_hreadyout_i : std_logic;",
            "    signal ahb_addr_q      : std_logic_vector(31 downto 0);",
            "    signal ahb_strb        : std_logic_vector(3 downto 0);  -- Byte lanes from HSIZE/HADDR",
            "    signal ahb_strb_q      : std_logic_vector(3 downto 0);",
        ]
    elif bus in RESP_BUSES:
        lines += [
            "    signal bus_accept    : std_logic;  -- Request taken this cycle",
            "    signal bus_resp      : std_logic;  -- Response cycle of the previous request",
            "    signal bus_resp_err  : std_logic;  -- That response is an error",
        ]
        if bus in ('wishbone', 'wishbonepipelined'):
            lines.append("    signal wb_rst_n      : std_logic;  -- Active-low copy of wb_rst_i")
    return lines


def _vhdl_bus_addr_process(addr_port: str, word_align: bool) -> List[str]:
    lines = [
        "    -- Decode address: low ADDR_DECODE_WIDTH bits come from the bus, the rest",
        "    -- from BASE_ADDR, so truncated/offset-only address buses decode correctly.",
        f"    process({addr_port})",
        "    begin",
        "        for i in 0 to 31 loop",
        "            if i < ADDR_DECODE_WIDTH then",
        f"                bus_addr(i) <= {addr_port}(i);",
        "            else",
        "                bus_addr(i) <= BASE_ADDR(i);",
        "            end if;",
        "        end loop;",
    ]
    if word_align:
        lines += [
            "        -- Registers are word addressed; byte lanes are selected by HSIZE/HADDR(1:0)",
            "        bus_addr(1 downto 0) <= \"00\";",
        ]
    lines += [
        "    end process;",
        "    ",
    ]
    return lines


def vhdl_frontend_logic(bus: str) -> List[str]:
    """Protocol logic of the bus frontend (replaces the AXI state machine)."""
    if bus in ('apb3', 'apb4'):
        return _vhdl_apb_logic(bus)
    if bus in RESP_BUSES:
        return _vhdl_resp_logic(bus)
    return _vhdl_ahb_logic()


_RESP_HEADER = {
    'avalonmm': [
        "Avalon-MM slave Interface",
        "  - A request (read or write) is answered in the following cycle:",
        "    waitrequest is high in the request cycle and low in the next one,",
        "    so every transfer takes two cycles; readdata is valid with it",
        "  - response = SLVERROR (\"10\") for a read of an unmapped or",
        "    write-only address; such writes are ignored (no write response)",
        "  - byteenable selects the written byte lanes",
    ],
    'wishbone': [
        "Wishbone B4 classic slave Interface",
        "  - CYC_I and STB_I start a transfer; ACK_O (or ERR_O for an invalid",
        "    access) is high for one cycle in the following clock cycle",
        "  - A new transfer is accepted in the cycle after the acknowledge",
        "  - SEL_I selects the written byte lanes; byte addresses on ADR_I",
    ],
    'wishbonepipelined': [
        "Wishbone B4 pipelined slave Interface",
        "  - STALL_O is never asserted: one request can be issued every cycle",
        "  - Each request is acknowledged (ACK_O or ERR_O) one cycle later",
        "  - SEL_I selects the written byte lanes; byte addresses on ADR_I",
    ],
    'obi': [
        "OBI 1.x slave Interface",
        "  - gnt is always high: one request can be issued every cycle",
        "  - The response (rvalid, with rdata and err) follows one cycle later,",
        "    for reads and writes; err marks an invalid access",
        "  - be selects the written byte lanes",
    ],
}


def _vhdl_resp_logic(bus: str) -> List[str]:
    fe = _RESP_FRONTEND[bus]
    lines = [
        "    ",
        "    ---------------------------------------------------------------------------",
    ]
    lines += [f"    -- {t}" for t in _RESP_HEADER[bus]]
    lines += [
        "    --   - Invalid accesses have no side effects",
        "    ---------------------------------------------------------------------------",
    ]
    if bus in ('wishbone', 'wishbonepipelined'):
        lines += [
            "    wb_rst_n <= not wb_rst_i;",
            "    ",
        ]
    lines += _vhdl_bus_addr_process(fe['addr'], word_align=False)

    single = " and not bus_resp" if fe['single'] else ""
    if bus == 'avalonmm':
        req, we = "(avs_read or avs_write)", "avs_write"
    elif bus in ('wishbone', 'wishbonepipelined'):
        req, we = "(wb_cyc_i and wb_stb_i)", "wb_we_i"
    else:
        req, we = "obi_req", "obi_we"
    lines += [
        f"    bus_accept <= {req}{single};",
        "    ",
    ]
    if bus == 'avalonmm':
        lines += [
            "    avs_waitrequest <= (avs_read or avs_write) and not bus_resp;",
            "    avs_response    <= \"10\" when (bus_resp = '1' and bus_resp_err = '1') else \"00\";",
        ]
    elif bus in ('wishbone', 'wishbonepipelined'):
        lines += [
            "    wb_ack_o <= bus_resp and not bus_resp_err and wb_cyc_i;",
            "    wb_err_o <= bus_resp and bus_resp_err and wb_cyc_i;",
        ]
        if bus == 'wishbonepipelined':
            lines.append("    wb_stall_o <= '0';")
    else:
        lines += [
            "    obi_gnt    <= '1';",
            "    obi_rvalid <= bus_resp;",
            "    obi_err    <= bus_resp and bus_resp_err;",
        ]
    # Avalon-MM has no write response (no writeresponsevalid): only reads
    # carry an error code; an invalid write is ignored silently.
    if bus == 'avalonmm':
        wr_err_line = "                        bus_resp_err <= '0';  -- no write response on Avalon-MM"
    else:
        wr_err_line = "                        bus_resp_err <= wr_addr_valid_n;"
    lines += [
        "    ",
        f"    process({BUS_INFO[bus]['clk']})",
        "    begin",
        f"        if rising_edge({BUS_INFO[bus]['clk']}) then",
        f"            if {BUS_INFO[bus]['rst']} = '0' then",
        "                bus_resp <= '0';",
        "                bus_resp_err <= '0';",
        "                wr_access_error <= '0';",
        "                rd_access_error <= '0';",
        "                do_reg_write <= '0';",
        "                bus_wr_pulse <= '0';",
        "                bus_rd_pulse <= '0';",
        "            else",
        "                -- Default: clear one-shot signals",
        "                bus_resp <= '0';",
        "                bus_resp_err <= '0';",
        "                do_reg_write <= '0';",
        "                bus_rd_pulse <= '0';",
        "                bus_wr_pulse <= do_reg_write and not wr_access_error;",
        "                bus_wr_pulse_addr <= wr_addr_reg;",
        "                ",
        "                -- Request: capture it, respond in the next cycle",
        "                if bus_accept = '1' then",
        "                    bus_resp <= '1';",
        f"                    if {we} = '1' then",
        "                        wr_addr_reg <= bus_addr;",
        f"                        wr_data_reg <= {fe['wdata']};",
        f"                        wr_strb_reg <= {fe['strb']};",
        "                        wr_access_error <= wr_addr_valid_n;",
        wr_err_line,
        "                        do_reg_write <= '1';",
        "                    else",
        "                        rd_addr_reg <= bus_addr;",
        "                        rd_access_error <= rd_addr_valid_n;",
        "                        bus_resp_err <= rd_addr_valid_n;",
        "                        bus_rd_pulse <= not rd_addr_valid_n;",
        "                    end if;",
        "                end if;",
        "            end if;",
        "        end if;",
        "    end process;",
        "    ",
    ]
    return lines


def _vhdl_apb_logic(bus: str) -> List[str]:
    display = BUS_INFO[bus]['display']
    strb = "apb_pstrb" if bus == 'apb4' else "\"1111\""
    lines = [
        "    ",
        "    ---------------------------------------------------------------------------",
        f"    -- {display} Interface",
        "    --   - Zero wait states: PREADY is high in the first access-phase cycle",
        "    --   - Address, data and strobes are captured in the setup phase",
        "    --     (PSEL = '1', PENABLE = '0'); the register write is committed on the",
        "    --     clock edge that ends the access phase",
        "    --   - PSLVERR is only asserted together with PREADY, in the access phase",
        "    ---------------------------------------------------------------------------",
    ]
    lines += _vhdl_bus_addr_process("apb_paddr", word_align=False)
    lines += [
        "    process(apb_pclk)",
        "    begin",
        "        if rising_edge(apb_pclk) then",
        "            if apb_presetn = '0' then",
        "                apb_pready <= '0';",
        "                apb_pslverr <= '0';",
        "                wr_access_error <= '0';",
        "                rd_access_error <= '0';",
        "                do_reg_write <= '0';",
        "                bus_wr_pulse <= '0';",
        "                bus_rd_pulse <= '0';",
        "            else",
        "                -- Default: clear one-shot signals",
        "                apb_pready <= '0';",
        "                apb_pslverr <= '0';",
        "                do_reg_write <= '0';",
        "                bus_rd_pulse <= '0';",
        "                bus_wr_pulse <= do_reg_write and not wr_access_error;",
        "                bus_wr_pulse_addr <= wr_addr_reg;",
        "                ",
        "                -- Setup phase: capture the transfer, respond in the access phase",
        "                if apb_psel = '1' and apb_penable = '0' then",
        "                    apb_pready <= '1';",
        "                    if apb_pwrite = '1' then",
        "                        wr_addr_reg <= bus_addr;",
        "                        wr_data_reg <= apb_pwdata;",
        f"                        wr_strb_reg <= {strb};",
        "                        wr_access_error <= wr_addr_valid_n;",
        "                        apb_pslverr <= wr_addr_valid_n;",
        "                        do_reg_write <= '1';",
        "                    else",
        "                        rd_addr_reg <= bus_addr;",
        "                        rd_access_error <= rd_addr_valid_n;",
        "                        apb_pslverr <= rd_addr_valid_n;",
        "                        bus_rd_pulse <= not rd_addr_valid_n;",
        "                    end if;",
        "                end if;",
        "            end if;",
        "        end if;",
        "    end process;",
        "    ",
    ]
    return lines


def _vhdl_ahb_logic() -> List[str]:
    lines = [
        "    ",
        "    ---------------------------------------------------------------------------",
        "    -- AHB-Lite Interface",
        "    --   - Address phase is accepted when HSEL, HREADY and HTRANS(1) are high;",
        "    --     IDLE and BUSY transfers get a zero wait-state OKAY response",
        "    --   - Write data is taken at the end of the data phase and committed on",
        "    --     the following clock edge; a read whose data phase overlaps that",
        "    --     commit is stretched by one wait state so it returns the new value",
        "    --   - Invalid accesses get the two-cycle ERROR response and have no side",
        "    --     effects",
        "    --   - HSIZE/HADDR(1:0) select the written byte lanes (little-endian)",
        "    ---------------------------------------------------------------------------",
    ]
    lines += _vhdl_bus_addr_process("ahb_haddr", word_align=True)
    lines += [
        "    -- Byte lane decode from transfer size and address offset",
        "    process(ahb_hsize, ahb_haddr)",
        "    begin",
        "        ahb_strb <= \"1111\";",
        "        if ahb_hsize = \"000\" then",
        "            case ahb_haddr(1 downto 0) is",
        "                when \"00\"   => ahb_strb <= \"0001\";",
        "                when \"01\"   => ahb_strb <= \"0010\";",
        "                when \"10\"   => ahb_strb <= \"0100\";",
        "                when others => ahb_strb <= \"1000\";",
        "            end case;",
        "        elsif ahb_hsize = \"001\" then",
        "            if ahb_haddr(1) = '0' then",
        "                ahb_strb <= \"0011\";",
        "            else",
        "                ahb_strb <= \"1100\";",
        "            end if;",
        "        end if;",
        "    end process;",
        "    ",
        "    ahb_xfer_req    <= ahb_hsel and ahb_hready and ahb_htrans(1);",
        "    ahb_hreadyout_i <= '0' when (ahb_rd_pend = '1' and do_reg_write = '1')",
        "                             or ((ahb_wr_pend = '1' or ahb_rd_pend = '1')",
        "                                 and ahb_err_q = '1' and ahb_err_second = '0')",
        "                       else '1';",
        "    ahb_hreadyout   <= ahb_hreadyout_i;",
        "    ahb_hresp       <= ahb_err_q and (ahb_wr_pend or ahb_rd_pend);",
        "    bus_rd_pulse    <= ahb_rd_pend and ahb_hreadyout_i and not ahb_err_q;",
        "    ",
        "    process(ahb_hclk)",
        "    begin",
        "        if rising_edge(ahb_hclk) then",
        "            if ahb_hresetn = '0' then",
        "                ahb_wr_pend <= '0';",
        "                ahb_rd_pend <= '0';",
        "                ahb_err_q <= '0';",
        "                ahb_err_second <= '0';",
        "                wr_access_error <= '0';",
        "                rd_access_error <= '0';",
        "                do_reg_write <= '0';",
        "                bus_wr_pulse <= '0';",
        "            else",
        "                -- Default: clear one-shot signals",
        "                do_reg_write <= '0';",
        "                bus_wr_pulse <= do_reg_write and not wr_access_error;",
        "                bus_wr_pulse_addr <= wr_addr_reg;",
        "                ",
        "                if ahb_hreadyout_i = '0' then",
        "                    -- Wait state: first ERROR cycle or read-after-write stretch",
        "                    if ahb_err_q = '1' then",
        "                        ahb_err_second <= '1';",
        "                    end if;",
        "                else",
        "                    -- Current data phase (if any) completes on this edge",
        "                    if ahb_wr_pend = '1' and ahb_err_q = '0' then",
        "                        wr_addr_reg <= ahb_addr_q;",
        "                        wr_strb_reg <= ahb_strb_q;",
        "                        wr_data_reg <= ahb_hwdata;",
        "                        wr_access_error <= '0';",
        "                        do_reg_write <= '1';",
        "                    end if;",
        "                    ahb_wr_pend <= '0';",
        "                    ahb_rd_pend <= '0';",
        "                    ahb_err_q <= '0';",
        "                    ahb_err_second <= '0';",
        "                    ",
        "                    -- Address phase of the next transfer",
        "                    if ahb_xfer_req = '1' then",
        "                        if ahb_hwrite = '1' then",
        "                            ahb_wr_pend <= '1';",
        "                            ahb_addr_q <= bus_addr;",
        "                            ahb_strb_q <= ahb_strb;",
        "                            ahb_err_q <= wr_addr_valid_n;",
        "                        else",
        "                            ahb_rd_pend <= '1';",
        "                            rd_addr_reg <= bus_addr;",
        "                            rd_access_error <= rd_addr_valid_n;",
        "                            ahb_err_q <= rd_addr_valid_n;",
        "                        end if;",
        "                    end if;",
        "                end if;",
        "            end if;",
        "        end if;",
        "    end process;",
        "    ",
    ]
    return lines


def vhdl_rdata_assignment(bus: str) -> str:
    """Concurrent assignment driving the bus read data from the core read mux."""
    if bus in ('apb3', 'apb4'):
        return "    apb_prdata <= rd_data_reg;"
    if bus in RESP_BUSES:
        return f"    {_RESP_FRONTEND[bus]['rdata']} <= rd_data_reg;"
    return "    ahb_hrdata <= rd_data_reg;"


# =============================================================================
# SystemVerilog frontends
# =============================================================================
#
# Contract with the SystemVerilog register core (all in the bus clock domain):
#
#   write_addr, read_addr   registered transfer addresses (owned by frontend)
#   bus_wr_en               the core commits bus_wdata (masked by bus_wmask)
#                           to the register at write_addr on this clock edge
#   bus_wr_err              combinational: write_addr is not a writable register
#   rdata_reg, rresp_reg    combinational read mux / status for read_addr
#   bus_rd_pulse            one cycle, high when a successful read completes

def sv_ports(bus: str) -> List[str]:
    """Bus port lines of the module declaration (non-AXI buses)."""
    info = BUS_INFO[bus]
    if bus in ('apb3', 'apb4'):
        lines = [
            f"    // {info['display']} Interface",
            "    input  logic                      apb_pclk,",
            "    input  logic                      apb_presetn,",
            "    input  logic [ADDR_WIDTH-1:0]     apb_paddr,",
            "    input  logic                      apb_psel,",
            "    input  logic                      apb_penable,",
            "    input  logic                      apb_pwrite,",
            "    input  logic [DATA_WIDTH-1:0]     apb_pwdata,",
        ]
        if bus == 'apb4':
            lines += [
                "    input  logic [(DATA_WIDTH/8)-1:0] apb_pstrb,",
                "    input  logic [2:0]                apb_pprot,",
            ]
        lines += [
            "    output logic [DATA_WIDTH-1:0]     apb_prdata,",
            "    output logic                      apb_pready,",
            "    output logic                      apb_pslverr,",
            "",
        ]
        return lines
    if bus == 'avalonmm':
        return [
            f"    // {info['display']} Interface",
            "    input  logic                      avs_clk,",
            "    input  logic                      avs_reset_n,",
            "    input  logic [ADDR_WIDTH-1:0]     avs_address,",
            "    input  logic                      avs_read,",
            "    input  logic                      avs_write,",
            "    input  logic [DATA_WIDTH-1:0]     avs_writedata,",
            "    input  logic [(DATA_WIDTH/8)-1:0] avs_byteenable,",
            "    output logic [DATA_WIDTH-1:0]     avs_readdata,",
            "    output logic                      avs_waitrequest,",
            "    output logic [1:0]                avs_response,",
            "",
        ]
    if bus in ('wishbone', 'wishbonepipelined'):
        lines = [
            f"    // {info['display']} Interface",
            "    input  logic                      wb_clk_i,",
            "    input  logic                      wb_rst_i,",
            "    input  logic                      wb_cyc_i,",
            "    input  logic                      wb_stb_i,",
            "    input  logic                      wb_we_i,",
            "    input  logic [ADDR_WIDTH-1:0]     wb_adr_i,",
            "    input  logic [DATA_WIDTH-1:0]     wb_dat_i,",
            "    input  logic [(DATA_WIDTH/8)-1:0] wb_sel_i,",
            "    output logic [DATA_WIDTH-1:0]     wb_dat_o,",
            "    output logic                      wb_ack_o,",
            "    output logic                      wb_err_o,",
        ]
        if bus == 'wishbonepipelined':
            lines.append("    output logic                      wb_stall_o,")
        return lines + [""]
    if bus == 'obi':
        return [
            f"    // {info['display']} Interface",
            "    input  logic                      obi_clk,",
            "    input  logic                      obi_rst_n,",
            "    input  logic                      obi_req,",
            "    output logic                      obi_gnt,",
            "    input  logic [ADDR_WIDTH-1:0]     obi_addr,",
            "    input  logic                      obi_we,",
            "    input  logic [(DATA_WIDTH/8)-1:0] obi_be,",
            "    input  logic [DATA_WIDTH-1:0]     obi_wdata,",
            "    output logic                      obi_rvalid,",
            "    output logic [DATA_WIDTH-1:0]     obi_rdata,",
            "    output logic                      obi_err,",
            "",
        ]
    return [
        f"    // {info['display']} Interface",
        "    input  logic                      ahb_hclk,",
        "    input  logic                      ahb_hresetn,",
        "    input  logic                      ahb_hsel,",
        "    input  logic [ADDR_WIDTH-1:0]     ahb_haddr,",
        "    input  logic [1:0]                ahb_htrans,",
        "    input  logic                      ahb_hwrite,",
        "    input  logic [2:0]                ahb_hsize,",
        "    input  logic [2:0]                ahb_hburst,",
        "    input  logic [3:0]                ahb_hprot,",
        "    input  logic [DATA_WIDTH-1:0]     ahb_hwdata,",
        "    input  logic                      ahb_hready,",
        "    output logic                      ahb_hreadyout,",
        "    output logic [DATA_WIDTH-1:0]     ahb_hrdata,",
        "    output logic                      ahb_hresp,",
        "",
    ]


def sv_declarations(bus: str, base_addr: int, packed_sink: str) -> List[str]:
    """Internal declarations of the bus frontend (replaces the AXI state enum)."""
    info = BUS_INFO[bus]
    lines = [
        f"    // {info['display']} bus frontend",
        f"    localparam logic [31:0] BUS_BASE_ADDR = 32'h{base_addr:08X};",
        "",
        "    logic [ADDR_WIDTH-1:0] bus_addr;      // Decode address",
        "    logic                  bus_wr_en;     // Commit write this cycle",
        "    logic [DATA_WIDTH-1:0] bus_wdata;",
        "    logic [DATA_WIDTH-1:0] bus_wmask;     // Bit mask from byte strobes",
        "    logic                  bus_wr_err;    // write_addr is not writable",
        "    logic                  bus_rd_pulse;  // Successful read completes",
    ]
    if bus in ('apb3', 'apb4'):
        lines += [
            "    logic                  apb_wr_q;      // Write access phase",
            "    logic                  apb_rd_q;      // Read access phase",
            "    logic [3:0]            apb_strb_q;",
        ]
        unused = "apb_pprot, " if bus == 'apb4' else ""
    elif bus in RESP_BUSES:
        lines += [
            "    logic                  bus_accept;    // Request taken this cycle",
            "    logic                  bus_wr_q;      // Write response cycle",
            "    logic                  bus_rd_q;      // Read response cycle",
            "    logic [3:0]            bus_strb_q;",
        ]
        if bus in ('wishbone', 'wishbonepipelined'):
            lines.append("    logic                  wb_rst_n;      // Active-low copy of wb_rst_i")
        unused = ""
    else:
        lines += [
            "    logic                  ahb_xfer_req;  // Address phase accepted this cycle",
            "    logic                  ahb_wr_pend;   // Write data phase in progress",
            "    logic                  ahb_rd_pend;   // Read data phase in progress",
            "    logic                  ahb_err;       // Current data phase ends with ERROR",
            "    logic                  ahb_err_second;",
            "    logic                  ahb_hreadyout_i;",
            "    logic [3:0]            ahb_strb;      // Byte lanes from HSIZE/HADDR",
            "    logic [3:0]            ahb_strb_q;",
        ]
        unused = "ahb_hburst, ahb_hprot, ahb_htrans[0], "
    lines += [
        "",
        "    // Sink for unused signals to silence lint warnings",
        "    logic _unused_ok;",
        f"    assign _unused_ok = &{{1'b0, {unused}bresp_reg, bus_addr{packed_sink}, 1'b0}};",
        "",
    ]
    return lines


def _sv_bus_addr_block(addr_port: str, word_align: bool) -> List[str]:
    lines = [
        "    // Decode address: low ADDR_DECODE_WIDTH bits come from the bus, the rest",
        "    // from the module base address, so truncated/offset-only address buses",
        "    // decode correctly.",
        "    always_comb begin",
        "        for (int i = 0; i < ADDR_WIDTH; i++) begin",
        f"            bus_addr[i] = (i < ADDR_DECODE_WIDTH) ? {addr_port}[i] : BUS_BASE_ADDR[i];",
        "        end",
    ]
    if word_align:
        lines += [
            "        // Registers are word addressed; byte lanes are selected by HSIZE/HADDR[1:0]",
            "        bus_addr[1:0] = 2'b00;",
        ]
    lines += [
        "    end",
        "",
    ]
    return lines


def _sv_wr_err_block(writable_addr_exprs: List[str]) -> List[str]:
    lines = [
        "    // Write address check (combinational)",
        "    always_comb begin",
        "        bus_wr_err = 1'b1;",
        "        case (write_addr)",
    ]
    for expr in writable_addr_exprs:
        lines.append(f"            {expr}: bus_wr_err = 1'b0;")
    lines += [
        "            default: bus_wr_err = 1'b1;",
        "        endcase",
        "    end",
        "",
    ]
    return lines


def sv_frontend_logic(bus: str, writable_addr_exprs: List[str]) -> str:
    """Protocol logic of the bus frontend (replaces the AXI state machine)."""
    if bus in ('apb3', 'apb4'):
        lines = _sv_apb_logic(bus)
    elif bus in RESP_BUSES:
        lines = _sv_resp_logic(bus)
    else:
        lines = _sv_ahb_logic()
    lines += _sv_wr_err_block(writable_addr_exprs)
    return '\n'.join(lines)


def _sv_apb_logic(bus: str) -> List[str]:
    display = BUS_INFO[bus]['display']
    strb = "apb_pstrb" if bus == 'apb4' else "4'b1111"
    lines = [
        "    //-------------------------------------------------------------------------",
        f"    // {display} Interface",
        "    //   - Zero wait states: PREADY is high in the first access-phase cycle",
        "    //   - Address, data and strobes are captured in the setup phase",
        "    //     (PSEL && !PENABLE); the register write is committed on the clock",
        "    //     edge that ends the access phase",
        "    //   - PSLVERR is only asserted together with PREADY, in the access phase",
        "    //-------------------------------------------------------------------------",
        "",
    ]
    lines += _sv_bus_addr_block("apb_paddr", word_align=False)
    lines += [
        "    always_ff @(posedge apb_pclk or negedge apb_presetn) begin",
        "        if (!apb_presetn) begin",
        "            write_addr <= '0;",
        "            read_addr  <= '0;",
        "            bus_wdata  <= '0;",
        "            apb_strb_q <= '0;",
        "            apb_wr_q   <= 1'b0;",
        "            apb_rd_q   <= 1'b0;",
        "        end else begin",
        "            apb_wr_q <= 1'b0;",
        "            apb_rd_q <= 1'b0;",
        "            // Setup phase: capture the transfer, respond in the access phase",
        "            if (apb_psel && !apb_penable) begin",
        "                if (apb_pwrite) begin",
        "                    write_addr <= bus_addr;",
        "                    bus_wdata  <= apb_pwdata;",
        f"                    apb_strb_q <= {strb};",
        "                    apb_wr_q   <= 1'b1;",
        "                end else begin",
        "                    read_addr <= bus_addr;",
        "                    apb_rd_q  <= 1'b1;",
        "                end",
        "            end",
        "        end",
        "    end",
        "",
        "    assign bus_wr_en    = apb_wr_q && !bus_wr_err;",
        "    assign bus_wmask    = {{8{apb_strb_q[3]}}, {8{apb_strb_q[2]}}, {8{apb_strb_q[1]}}, {8{apb_strb_q[0]}}};",
        "    assign bus_rd_pulse = apb_rd_q && (rresp_reg == OKAY);",
        "",
        "    assign apb_pready  = apb_wr_q || apb_rd_q;",
        "    assign apb_prdata  = rdata_reg;",
        "    assign apb_pslverr = (apb_wr_q && bus_wr_err) || (apb_rd_q && (rresp_reg != OKAY));",
        "",
    ]
    return lines


def _sv_resp_logic(bus: str) -> List[str]:
    fe = _RESP_FRONTEND[bus]
    clk, rst = BUS_INFO[bus]['clk'], BUS_INFO[bus]['rst']
    lines = ["    //-------------------------------------------------------------------------"]
    lines += [f"    // {t}" for t in _RESP_HEADER[bus]]
    lines += [
        "    //   - Invalid accesses have no side effects",
        "    //-------------------------------------------------------------------------",
        "",
    ]
    if bus in ('wishbone', 'wishbonepipelined'):
        lines += ["    assign wb_rst_n = ~wb_rst_i;", ""]
    lines += _sv_bus_addr_block(fe['addr'], word_align=False)
    single = " && !(bus_wr_q || bus_rd_q)" if fe['single'] else ""
    if bus == 'avalonmm':
        req, we = "(avs_read || avs_write)", "avs_write"
    elif bus in ('wishbone', 'wishbonepipelined'):
        req, we = "(wb_cyc_i && wb_stb_i)", "wb_we_i"
    else:
        req, we = "obi_req", "obi_we"
    lines += [
        f"    assign bus_accept = {req}{single};",
        "",
        f"    always_ff @(posedge {clk} or negedge {rst}) begin",
        f"        if (!{rst}) begin",
        "            write_addr <= '0;",
        "            read_addr  <= '0;",
        "            bus_wdata  <= '0;",
        "            bus_strb_q <= '0;",
        "            bus_wr_q   <= 1'b0;",
        "            bus_rd_q   <= 1'b0;",
        "        end else begin",
        "            bus_wr_q <= 1'b0;",
        "            bus_rd_q <= 1'b0;",
        "            // Request: capture it, respond in the next cycle",
        "            if (bus_accept) begin",
        f"                if ({we}) begin",
        "                    write_addr <= bus_addr;",
        f"                    bus_wdata  <= {fe['wdata']};",
        f"                    bus_strb_q <= {fe['strb']};",
        "                    bus_wr_q   <= 1'b1;",
        "                end else begin",
        "                    read_addr <= bus_addr;",
        "                    bus_rd_q  <= 1'b1;",
        "                end",
        "            end",
        "        end",
        "    end",
        "",
        "    assign bus_wr_en    = bus_wr_q && !bus_wr_err;",
        "    assign bus_wmask    = {{8{bus_strb_q[3]}}, {8{bus_strb_q[2]}}, {8{bus_strb_q[1]}}, {8{bus_strb_q[0]}}};",
        "    assign bus_rd_pulse = bus_rd_q && (rresp_reg == OKAY);",
        "",
    ]
    resp = "(bus_wr_q || bus_rd_q)"
    err = "((bus_wr_q && bus_wr_err) || (bus_rd_q && (rresp_reg != OKAY)))"
    if bus == 'avalonmm':
        # No write response on Avalon-MM: only reads carry an error code
        err = "(bus_rd_q && (rresp_reg != OKAY))"
    lines.append(f"    assign {fe['rdata']} = rdata_reg;")
    if bus == 'avalonmm':
        lines += [
            f"    assign avs_waitrequest = (avs_read || avs_write) && !{resp};",
            f"    assign avs_response    = ({resp} && {err}) ? 2'b10 : 2'b00;",
        ]
    elif bus in ('wishbone', 'wishbonepipelined'):
        lines += [
            f"    assign wb_ack_o = {resp} && !{err} && wb_cyc_i;",
            f"    assign wb_err_o = {resp} && {err} && wb_cyc_i;",
        ]
        if bus == 'wishbonepipelined':
            lines.append("    assign wb_stall_o = 1'b0;")
    else:
        lines += [
            "    assign obi_gnt    = 1'b1;",
            f"    assign obi_rvalid = {resp};",
            f"    assign obi_err    = {resp} && {err};",
        ]
    lines.append("")
    return lines


def _sv_ahb_logic() -> List[str]:
    lines = [
        "    //-------------------------------------------------------------------------",
        "    // AHB-Lite Interface",
        "    //   - Address phase is accepted when HSEL, HREADY and HTRANS[1] are high;",
        "    //     IDLE and BUSY transfers get a zero wait-state OKAY response",
        "    //   - Write data is committed on the clock edge that ends the data phase",
        "    //   - Invalid accesses get the two-cycle ERROR response and have no side",
        "    //     effects",
        "    //   - HSIZE/HADDR[1:0] select the written byte lanes (little-endian)",
        "    //-------------------------------------------------------------------------",
        "",
    ]
    lines += _sv_bus_addr_block("ahb_haddr", word_align=True)
    lines += [
        "    // Byte lane decode from transfer size and address offset",
        "    always_comb begin",
        "        ahb_strb = 4'b1111;",
        "        if (ahb_hsize == 3'b000) begin",
        "            ahb_strb = 4'b0001 << ahb_haddr[1:0];",
        "        end else if (ahb_hsize == 3'b001) begin",
        "            ahb_strb = ahb_haddr[1] ? 4'b1100 : 4'b0011;",
        "        end",
        "    end",
        "",
        "    assign ahb_xfer_req    = ahb_hsel && ahb_hready && ahb_htrans[1];",
        "    assign ahb_err         = (ahb_wr_pend && bus_wr_err) || (ahb_rd_pend && (rresp_reg != OKAY));",
        "    assign ahb_hreadyout_i = !(ahb_err && !ahb_err_second);",
        "",
        "    always_ff @(posedge ahb_hclk or negedge ahb_hresetn) begin",
        "        if (!ahb_hresetn) begin",
        "            write_addr     <= '0;",
        "            read_addr      <= '0;",
        "            ahb_strb_q     <= '0;",
        "            ahb_wr_pend    <= 1'b0;",
        "            ahb_rd_pend    <= 1'b0;",
        "            ahb_err_second <= 1'b0;",
        "        end else if (!ahb_hreadyout_i) begin",
        "            // First cycle of the two-cycle ERROR response",
        "            ahb_err_second <= 1'b1;",
        "        end else begin",
        "            // Current data phase (if any) completes on this edge",
        "            ahb_err_second <= 1'b0;",
        "            ahb_wr_pend    <= 1'b0;",
        "            ahb_rd_pend    <= 1'b0;",
        "            // Address phase of the next transfer",
        "            if (ahb_xfer_req) begin",
        "                if (ahb_hwrite) begin",
        "                    write_addr  <= bus_addr;",
        "                    ahb_strb_q  <= ahb_strb;",
        "                    ahb_wr_pend <= 1'b1;",
        "                end else begin",
        "                    read_addr   <= bus_addr;",
        "                    ahb_rd_pend <= 1'b1;",
        "                end",
        "            end",
        "        end",
        "    end",
        "",
        "    assign bus_wr_en    = ahb_wr_pend && !ahb_err;",
        "    assign bus_wdata    = ahb_hwdata;",
        "    assign bus_wmask    = {{8{ahb_strb_q[3]}}, {8{ahb_strb_q[2]}}, {8{ahb_strb_q[1]}}, {8{ahb_strb_q[0]}}};",
        "    assign bus_rd_pulse = ahb_rd_pend && !ahb_err;",
        "",
        "    assign ahb_hreadyout = ahb_hreadyout_i;",
        "    assign ahb_hrdata    = rdata_reg;",
        "    assign ahb_hresp     = ahb_err;",
        "",
    ]
    return lines
