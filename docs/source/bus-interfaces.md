# Bus Interfaces

Axion-HDL generates the CPU-side bus interface of every register module. The
register logic itself (storage, address decode, read mux, CDC synchronizers,
strobes, packed fields) is the same for every bus; only the bus *frontend*
changes.

| Bus | `bus` value | Notes |
|-----|-------------|-------|
| AMBA AXI4-Lite | `axi4lite` | Default. Output is identical to releases without bus selection. |
| AMBA 3 APB | `apb3` | `PREADY` / `PSLVERR`, no `PSTRB` / `PPROT` |
| AMBA APB4 | `apb4` | Adds `PSTRB` (byte writes) and `PPROT` (ignored) |
| AMBA 3 AHB-Lite | `ahblite` | Pipelined, `HSIZE` byte lanes, two-cycle `ERROR` response |
| Intel Avalon-MM | `avalonmm` | `waitrequest`, one wait state, `response` on reads, `byteenable` |
| Wishbone B4 classic | `wishbone` | `CYC`/`STB` → `ACK`/`ERR` in the next cycle, `SEL` byte lanes |
| Wishbone B4 pipelined | `wishbonepipelined` | One request per cycle (`STALL` never asserted) |
| OBI 1.x | `obi` | `req`/`gnt`/`rvalid`/`err`, one request per cycle, responses for writes too |

Names are case-insensitive and `-`/`_` are ignored, so `AXI4-Lite`, `axi4_lite`
and `axi4lite` are equivalent. `apb` selects APB4, `ahb` selects AHB-Lite,
`avalon` selects Avalon-MM, and `wishbone_classic` / `wishbone_pipelined` are
accepted for the two Wishbone modes.

## Selecting the Bus

The bus is a module-level setting. Different modules of one project may use
different buses.

**VHDL / SystemVerilog annotation**

```vhdl
-- @axion_def BASE_ADDR=0x1000 BUS=APB4
```

```systemverilog
// @axion_def BASE_ADDR=0x1000 BUS=AHB-LITE
```

**YAML / JSON / TOML / XML**

```yaml
module: spi_master
base_addr: "0x1000"
config:
  bus: apb4
```

```toml
[config]
bus = "ahblite"
```

```xml
<register_map module="spi_master" base_addr="0x1000">
  <config bus="apb3"/>
</register_map>
```

**Command line** (overrides the per-module setting for every module)

```bash
axion-hdl -s regs.yaml -o output/ --vhdl --sv --bus apb4
```

**Python API**

```python
axion.analyze()
axion.set_bus("ahblite")     # overrides every analyzed module
axion.generate_vhdl()
```

An unknown bus name is reported as an error that lists the supported values,
and no HDL is generated for the affected module.

## What Changes and What Does Not

| Changes with the bus | Identical for every bus |
|----------------------|-------------------------|
| Bus ports of the entity / module | Register, strobe and `module_clk` ports |
| Bus clock and reset names | Register addresses and C header |
| Protocol logic | CDC synchronizers and the cells named in the XDC file |
| `ADDR_DECODE_WIDTH` generic (non-AXI only) | Python register model, YAML/JSON/TOML/XML exports |

The exported YAML/JSON/TOML/XML files carry the `bus` key only for non-default
buses, so AXI4-Lite projects see no change in their exports.

## APB3 / APB4

```vhdl
entity spi_master_axion_reg is
    generic (
        BASE_ADDR         : std_logic_vector(31 downto 0) := x"00001000";
        ADDR_DECODE_WIDTH : natural := 32
    );
    port (
        apb_pclk    : in  std_logic;
        apb_presetn : in  std_logic;
        apb_paddr   : in  std_logic_vector(31 downto 0);
        apb_psel    : in  std_logic;
        apb_penable : in  std_logic;
        apb_pwrite  : in  std_logic;
        apb_pwdata  : in  std_logic_vector(31 downto 0);
        apb_pstrb   : in  std_logic_vector(3 downto 0);   -- APB4 only
        apb_pprot   : in  std_logic_vector(2 downto 0);   -- APB4 only
        apb_prdata  : out std_logic_vector(31 downto 0);
        apb_pready  : out std_logic;
        apb_pslverr : out std_logic;
        -- register ports ...
    );
end entity;
```

Behaviour:

- **Zero wait states.** The transfer is captured in the setup phase
  (`PSEL = 1`, `PENABLE = 0`) and `PREADY` is high in the first access-phase
  cycle, for reads and writes.
- **Writes** are committed on the clock edge that ends the access phase.
- **`PSLVERR`** is asserted for an unmapped address, a write to a read-only
  register or a read of a write-only register. It is only ever high together
  with `PSEL`, `PENABLE` and `PREADY`. A failed transfer has no side effects
  and failed reads return zero.
- **`PSTRB`** (APB4) selects the bytes that are written. APB3 always writes the
  full word.
- **`PPROT`** is accepted and ignored.
- Bus activity while `PSEL` is low is ignored.

## AHB-Lite

```vhdl
    port (
        ahb_hclk      : in  std_logic;
        ahb_hresetn   : in  std_logic;
        ahb_hsel      : in  std_logic;
        ahb_haddr     : in  std_logic_vector(31 downto 0);
        ahb_htrans    : in  std_logic_vector(1 downto 0);
        ahb_hwrite    : in  std_logic;
        ahb_hsize     : in  std_logic_vector(2 downto 0);
        ahb_hburst    : in  std_logic_vector(2 downto 0);
        ahb_hprot     : in  std_logic_vector(3 downto 0);
        ahb_hwdata    : in  std_logic_vector(31 downto 0);
        ahb_hready    : in  std_logic;    -- bus-wide HREADY
        ahb_hreadyout : out std_logic;    -- this slave's ready
        ahb_hrdata    : out std_logic_vector(31 downto 0);
        ahb_hresp     : out std_logic;
        -- register ports ...
    );
```

Behaviour:

- An address phase is accepted when `HSEL`, `HREADY` and `HTRANS[1]` are high.
  `IDLE` and `BUSY` transfers get a zero wait-state `OKAY` response and do
  nothing.
- **Pipelining** is fully supported: the address phase of one transfer may
  overlap the data phase of the previous one.
- **Reads** complete with zero wait states. In the VHDL backend a read whose
  data phase directly follows a write is stretched by one wait state so that
  it returns the newly written value; the SystemVerilog backend commits the
  write at the end of its data phase and needs no stretch.
- **`HSIZE` and `HADDR[1:0]`** select the written byte lanes (little-endian),
  so byte and halfword writes update only their own bytes. Reads always return
  the full register word.
- **Errors** (unmapped address, write to read-only, read of write-only) get the
  two-cycle `ERROR` response and have no side effects.
- **Bursts** need no special handling: every beat (`NONSEQ` or `SEQ`) is an
  individual transfer. `HBURST` and `HPROT` are accepted and ignored.
- In a single-slave system connect `ahb_hready` to `ahb_hreadyout`.

## Avalon-MM

```vhdl
    port (
        avs_clk         : in  std_logic;
        avs_reset_n     : in  std_logic;
        avs_address     : in  std_logic_vector(31 downto 0);   -- byte address
        avs_read        : in  std_logic;
        avs_write       : in  std_logic;
        avs_writedata   : in  std_logic_vector(31 downto 0);
        avs_byteenable  : in  std_logic_vector(3 downto 0);
        avs_readdata    : out std_logic_vector(31 downto 0);
        avs_waitrequest : out std_logic;
        avs_response    : out std_logic_vector(1 downto 0);
        -- register ports ...
    );
```

Behaviour:

- **One wait state.** `waitrequest` is high in the cycle a read or write is
  presented and low in the next, when the transfer completes; `readdata` is
  valid in that cycle. Back-to-back transfers take two cycles each.
- **Errors.** A read of an unmapped or write-only address returns
  `response = "10"` (SLVERROR) and zero data. The interface has no
  `writeresponsevalid`, so invalid writes are ignored without an error code.
- **`byteenable`** selects the written bytes.
- **Platform Designer:** addresses are byte addresses, so set the slave's
  `addressUnits` to `SYMBOLS`; no `readdatavalid`, read latency 0, uses
  `waitrequest`. `avs_reset_n` is active low.

## Wishbone B4 (classic and pipelined)

```vhdl
    port (
        wb_clk_i   : in  std_logic;
        wb_rst_i   : in  std_logic;                        -- active high
        wb_cyc_i   : in  std_logic;
        wb_stb_i   : in  std_logic;
        wb_we_i    : in  std_logic;
        wb_adr_i   : in  std_logic_vector(31 downto 0);   -- byte address
        wb_dat_i   : in  std_logic_vector(31 downto 0);
        wb_sel_i   : in  std_logic_vector(3 downto 0);
        wb_dat_o   : out std_logic_vector(31 downto 0);
        wb_ack_o   : out std_logic;
        wb_err_o   : out std_logic;
        wb_stall_o : out std_logic;                        -- wishbonepipelined only
        -- register ports ...
    );
```

Behaviour:

- **Classic (`wishbone`):** a transfer starts when `CYC_I` and `STB_I` are
  high and is terminated with `ACK_O` (or `ERR_O`) in the following cycle. The
  master may keep `CYC_I`/`STB_I` high and present the next transfer right
  after the acknowledge.
- **Pipelined (`wishbonepipelined`):** `STALL_O` is never asserted, so the
  master can issue one request per cycle; each is acknowledged one cycle
  later, in order.
- **Errors** (unmapped, write to read-only, read of write-only) end with
  `ERR_O` and have no side effects. `ACK_O` and `ERR_O` are only asserted
  inside a bus cycle (`CYC_I` high).
- **`SEL_I`** selects the written bytes (32-bit port, 8-bit granularity).
- `wb_rst_i` is active high, as in the specification.

## OBI

```vhdl
    port (
        obi_clk    : in  std_logic;
        obi_rst_n  : in  std_logic;
        obi_req    : in  std_logic;
        obi_gnt    : out std_logic;
        obi_addr   : in  std_logic_vector(31 downto 0);
        obi_we     : in  std_logic;
        obi_be     : in  std_logic_vector(3 downto 0);
        obi_wdata  : in  std_logic_vector(31 downto 0);
        obi_rvalid : out std_logic;
        obi_rdata  : out std_logic_vector(31 downto 0);
        obi_err    : out std_logic;
        -- register ports ...
    );
```

Behaviour:

- **`gnt` is always high**: a request can be issued every cycle. Each request,
  read or write, gets exactly one `rvalid` one cycle later, in order.
- **`err`** marks an invalid access in the response cycle; it is never high
  without `rvalid`.
- **`be`** selects the written bytes.
- Connects directly to the data interface of OBI cores such as CV32E40P
  (`data_req_o` → `obi_req`, `data_gnt_i` ← `obi_gnt`, and so on). There is no
  `rready`: the subordinate assumes the manager always accepts a response,
  as OBI 1.x requires.

## Connecting Different Buses

The companion library [axion-common](https://github.com/bugratufan/axion-common) has
bridges between AXI4-Lite and every bus above (APB, AHB-Lite, Avalon-MM,
Wishbone classic and pipelined, OBI), in both directions, plus APB and
AHB-Lite address decoders. Its system tests drive the register blocks
generated by Axion-HDL for each of these buses through those bridges.

## Address Decoding (`ADDR_DECODE_WIDTH`)

AXI4-Lite modules compare the full 32-bit address with `BASE_ADDR + offset`.
All other buses do the same by default, but many
interconnects select the slave with a select signal (`PSEL`, `HSEL`, Wishbone
address decoders, Platform Designer) and pass only the low address
bits. For that case set the `ADDR_DECODE_WIDTH` generic (VHDL) or parameter
(SystemVerilog) at instantiation:

```vhdl
u_regs : entity work.spi_master_axion_reg
    generic map (ADDR_DECODE_WIDTH => 12)   -- decode apb_paddr(11 downto 0) only
    port map (...);
```

Address bits at and above `ADDR_DECODE_WIDTH` are ignored (they are taken from
the module base address), so the register block answers anywhere it is
selected. The register window must not cross a `2**ADDR_DECODE_WIDTH` boundary.

## Strobe Timing

For every non-AXI module the strobe ports have a defined relationship to
the data:

- **`<reg>_wr_strobe`** is high for exactly one clock cycle per successful
  write, and in that cycle the register port already carries the written
  value. This also holds when CDC is enabled, for any `module_clk` to bus clock
  ratio, so user logic may sample the register port with the strobe.
- **`<reg>_rd_strobe`** is high for exactly one clock cycle per successful
  read.
- Rejected transfers (error response) never produce a strobe.

## Limitations

- Typed record ports (`use_axion_types` / `--use-axion-types`) are available
  for AXI4-Lite only; requesting them with another bus is reported as an error.
- The address and data width is 32 bits for every bus.
- APB5 extensions (parity, wake-up, user signals) and AHB5 extensions
  (`HWSTRB`, exclusive transfers, `HNONSEC`) are not generated.
- Avalon-MM: no `readdatavalid`/`writeresponsevalid`, no bursts; invalid writes
  are not reported.
- Wishbone: no registered-feedback (`CTI`/`BTE`) bursts, no tags; 32-bit port.
- OBI: OBI 1.x signals only (no OBI 1.2+ `rready`, atomics or user signals).
- The GUI does not offer a bus selector yet.

## Verification

Every bus frontend is simulated in both backends (VHDL with GHDL,
SystemVerilog with Verilator). The same register-level test suite runs on all
buses through a common driver, complemented by protocol-specific tests and a
passive protocol monitor that checks the bus rules on every cycle of every
test. See the `BUS`, `APB`, `AHB`, `AVALON`, `WB` and `OBI` sections of the
[core requirements](requirements-core) and the developer guide for how to run
them.
