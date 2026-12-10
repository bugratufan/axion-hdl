# Core Requirements

This document tracks all functional and non-functional requirements for the Axion-HDL core tool.
Testing and verification are automated via `make test`, which maps tests back to these requirement IDs.

## Requirement Categories

| Prefix | Category | Definition |
|--------|----------|------------|
| **AXION** | Core Protocol | Core AXI4/AXI4-Lite register interaction and compliance. |
| **AXI-LITE** | Bus Protocol | Specific AXI4-Lite handshake and signaling rules. |
| **PARSER** | VHDL Parsing | Parsing of VHDL entities, signals, and `@axion` annotations. |
| **XML-INPUT** | XML Parsing | Parsing of XML register definition files. |
| **YAML-INPUT** | YAML Parsing | Parsing of YAML register definition files. |
| **JSON-INPUT** | JSON Parsing | Parsing of JSON register definition files. |
| **GEN** | Code Generation | Generation of VHDL register wrappers, C headers, and data formats. |
| **ERR** | Error Handling | Detection and reporting of invalid configurations or conflicts. |
| **CLI** | Interface | Command-line interface arguments and behavior. |
| **CDC** | Clock Crossing | Clock Domain Crossing synchronization logic. |
| **ADDR** | Addressing | Automatic and manual register address assignment. |
| **STRESS** | Performance | Handling of large modules, wide signals, and massive generation. |
| **SUB** | Subregisters | Support for packed registers (multiple fields in one 32-bit word). |
| **DEF** | Default Values | Support for reset values via `DEFAULT` attribute. |
| **VAL** | Validation | Validation of inputs, error visibility, and diagnostics. |
| **EQUIV** | Format Equivalence | Cross-format parsing and output equivalence. |
| **AXION-TYPES** | Typed AXI Ports | Optional typed AXI4-Lite port generation using `axion_common_pkg` record types. |
| **HIER** | Hierarchy | Centralized base address assignment and multi-instance generation via `--hier` flag. |
| **XDC** | Timing Constraints | Generation of instance-independent Xilinx XDC false-path constraint files. |
| **BUS** | Bus Selection | Selection of the bus protocol per module and register behaviour that must hold on every bus. |
| **APB** | APB Protocol | APB3/APB4 signaling rules of the generated register interface. |
| **AHB** | AHB-Lite Protocol | AHB-Lite signaling rules of the generated register interface. |
| **AVALON** | Avalon-MM Protocol | Avalon-MM slave signaling rules of the generated register interface. |
| **WB** | Wishbone Protocol | Wishbone B4 classic and pipelined slave rules of the generated register interface. |
| **OBI** | OBI Protocol | OBI 1.x subordinate rules of the generated register interface. |

---

## 1. Core Protocol (AXION)

The AXION and AXI-LITE requirements below are verified on the default AXI4-Lite bus. The register behaviour they
describe (access modes, address mapping, strobes, byte writes, reset, CDC) is required on every supported bus;
for APB3, APB4 and AHB-Lite it is verified by BUS-013 to BUS-022, and the bus signaling itself by the
APB and AHB sections at the end of this document.

| ID | Definition | Acceptance Criteria | Test Method |
|----|------------|---------------------|-------------|
| AXION-001 | Read-Only Register Read Access | A read transaction to a RO register address must return the signal value. | VHDL Simulation (`vhdl.req.axion_001`) |
| AXION-002 | Read-Only Register Write Protection | A write transaction to a RO register address must be ignored (no signal change). | VHDL Simulation (`vhdl.req.axion_002`) |
| AXION-003 | Write-Only Register Write Access | A write transaction to a WO register address must update the signal value. | VHDL Simulation (`vhdl.req.axion_003`) |
| AXION-004 | Write-Only Register Read Protection | A read transaction to a WO register address must return 0x00000000 (or predictable value). | VHDL Simulation (`vhdl.req.axion_004`) |
| AXION-005 | Read-Write Register Full Access | RW registers must be readable (return current value) and writable (update value). | VHDL Simulation (`vhdl.req.axion_005`) |
| AXION-006 | Register Address Mapping | Registers must be mapped to their assigned offset addresses relative to base. | VHDL Simulation (`vhdl.req.axion_006`) |
| AXION-007 | Base Address Offset Calculation | The module base address must be added to the register offset for final addressing. | VHDL Simulation (`vhdl.req.axion_007`) |
| AXION-008 | Module Address Space Isolation | Transactions outside the module's address range must be ignored or pass-through. | VHDL Simulation (`vhdl.req.axion_008`) |
| AXION-009 | AXI Write Response Error Signaling | Write errors (e.g. invalid address) must assert BRESP with SLVERR. | VHDL Simulation (`vhdl.req.axion_009`) |
| AXION-010 | AXI Read Response Error Signaling | Read errors must assert RRESP with SLVERR. | VHDL Simulation (`vhdl.req.axion_010`) |
| AXION-011 | AXI Write Transaction Handshake | AWVALID/AWREADY, WVALID/WREADY, BVALID/BREADY handshakes must complete correctly. | VHDL Simulation (`vhdl.req.axion_011`) |
| AXION-012 | AXI Read Transaction Handshake | ARVALID/ARREADY, RVALID/RREADY handshakes must complete correctly. | VHDL Simulation (`vhdl.req.axion_012`) |
| AXION-013 | Read Strobe Signal Generation | Read strobe must assert for 1 cycle when a register is read. | VHDL Simulation (`vhdl.req.axion_013`) |
| AXION-014 | Write Strobe Signal Generation | Write strobe must assert for 1 cycle when a register is written. | VHDL Simulation (`vhdl.req.axion_014`) |
| AXION-015 | Write Enable Signal Generation | Write enable must assert on valid write data. | VHDL Simulation (`vhdl.req.axion_015`) |
| AXION-016 | Byte-Level Write Strobe Support | Partial writes (via WSTRB) must update only appropriate bytes. | VHDL Simulation (`vhdl.req.axion_016`) |
| AXION-017 | Synchronous Reset | Signal reset must occur synchronously on rising clock edge when reset_n is low. | VHDL Simulation (`vhdl.req.axion_017`) |
| AXION-018 | Clock Domain Crossing | Signals crossing domains must pass through synchronizers (if enabled). | VHDL Simulation (`vhdl.req.axion_018`) |
| AXION-019 | Documentation Generation | Helper documentation must be generated for register map. | VHDL Simulation (`vhdl.req.axion_019`) |
| AXION-020 | Unaligned Address Access | Access to unaligned addresses (not 4-byte boundaries) should error or align. | VHDL Simulation (`vhdl.req.axion_020`) |
| AXION-021 | Out-of-Range Address Access | Access to undefined offsets within base range returns SLVERR or DECERR. | VHDL Simulation (`vhdl.req.axion_021`) |
| AXION-022 | Concurrent Read and Write Operations | Simultaneous Read and Write channels must operate independently. | VHDL Simulation (`vhdl.req.axion_022`) |
| AXION-023 | Default Register Values | Registers must initialize to defined default values on reset. | VHDL Simulation (`vhdl.req.axion_023`) |
| AXION-024 | Register Bit Field Support | Partial field updates must preserve other bits in the register. | VHDL Simulation (`vhdl.req.axion_024`) |
| AXION-025 | Wide Signal Support | Signals >32 bits must span multiple consecutive registers. | VHDL Simulation (`vhdl.req.axion_025x`) |
| AXION-026 | Multi-register access | Reads/Writes to parts of wide signals must correctly update specific bits. | VHDL Simulation (`vhdl.req.axion_026x`) |
| AXION-027 | Existing File Overwrite | The tool must overwrite existing files in the output directory. | Python Unit Test (`python.gen.overwrite`) |

## 2. Bus Protocol (AXI-LITE)

| ID | Definition | Acceptance Criteria | Test Method |
|----|------------|---------------------|-------------|
| AXI-LITE-001 | Reset State Requirements | On reset, outgoing valid/ready signals must be deasserted. | VHDL Simulation (`vhdl.req.axi_lite_001`) |
| AXI-LITE-002 | Single Transfer Per Transaction | AXI-Lite does not support burst; burst length is always 1. | VHDL Simulation (`vhdl.req.axi_lite_002`) |
| AXI-LITE-003 | VALID Before READY Dependency | VALID signals must not depend on READY signals to be asserted. | VHDL Simulation (`vhdl.req.axi_lite_003`) |
| AXI-LITE-004 | VALID Stability Rule | Once VALID is asserted, it must remain high until READY is asserted. | VHDL Simulation (`vhdl.req.axi_lite_004`) |
| AXI-LITE-005 | Write Address/Data Independence | Core must accept Address and Data phases in any order. | VHDL Simulation (`vhdl.req.axi_lite_005`) |
| AXI-LITE-006 | Back-to-Back Transaction Support | Core handles transactions arriving immediately after previous one completes. | VHDL Simulation (`vhdl.req.axi_lite_006`) |
| AXI-LITE-007 | Write Response Timing | BRESP must not be asserted until both WVALID and AWVALID have arrived. | VHDL Simulation (`vhdl.req.axi_lite_007`) |
| AXI-LITE-008 | Read Response Timing | RVALID must not be asserted until ARVALID has arrived. | VHDL Simulation (`vhdl.req.axi_lite_008`) |
| AXI-LITE-014 | Response Code Compliance | OKAY for success, SLVERR/DECERR for errors. | VHDL Simulation (`vhdl.req.axi_lite_014`) |
| AXI-LITE-015 | Clock Edge Alignment | All outputs change on rising clock edge. | VHDL Simulation (`vhdl.req.axi_lite_015`) |
| AXI-LITE-016 | Delayed READY Handling | Core waits indefinitely for READY to be asserted by master/slave. | VHDL Simulation (`vhdl.req.axi_lite_016`) |
| AXI-LITE-017 | Early READY Handling | Core can assert READY before VALID is asserted. | VHDL Simulation (`vhdl.req.axi_lite_017`) |

## 3. VHDL Parsing (PARSER)

| ID | Definition | Acceptance Criteria | Test Method |
|----|------------|---------------------|-------------|
| PARSER-001 | Basic entity name extraction and whitespace handling | Parser correctly identifies `entity <name>` regardless of whitespace. | Python Unit Test (`parser.test_parser_001`) |
| PARSER-002 | Parse std_logic and std_logic_vector types | Correctly identifies signal width (1 for std_logic, N for vector). | Python Unit Test (`parser.test_parser_002`) |
| PARSER-003 | Parse Access Modes and strobe flags | extracts RW/RO/WO and R_STROBE/W_STROBE from `@axion` comments. | Python Unit Test (`parser.test_parser_003`) |
| PARSER-004 | Parse Attributes | Extracts `BASE_ADDR`, `CDC_EN` (flag/kv), `CDC_STAGE` key-values. | Python Unit Test (`parser.test_parser_004`) |
| PARSER-005 | Parse Hex/Decimal addresses | Handles `0x10` and `16` as valid address inputs. | Python Unit Test (`parser.test_parser_005`) |
| PARSER-006 | Parse Descriptions | Extracts description string from comments, handling quotes. | Python Unit Test (`parser.test_parser_006`) |
| PARSER-007 | Exclude directories | Skips directories specified in exclude list. | Python Unit Test (`parser.test_parser_007`) |
| PARSER-008 | Recursive scanning | Recursively finds `.vhd` files in subfolders. | Python Unit Test (`parser.test_parser_008`) |
| PARSER-009 | signal_type Format Compatibility | The `signal_type` field in the register dict produced by VHDLParser must be parseable by downstream generators (CHeaderGenerator, DocGenerator) to extract the correct bit width. | Python Unit Test (`parser.test_parser_009`) |

## 4. Code Generation (GEN)

| ID | Definition | Acceptance Criteria | Test Method |
|----|------------|---------------------|-------------|
| GEN-001 | VHDL Entity Naming and File Generation | Output file is named `<module>_axion_reg.vhd` and can be compiled. | Python Unit Test (`gen.test_gen_001`) |
| GEN-002 | Architecture RTL and Signal Declarations | Defines `architecture rtl` and declares necessary internal signals. | Python Unit Test (`gen.test_gen_002`) |
| GEN-003 | AXI Channel Signal Generation | Generates all standard AXI4-Lite interface ports. | Python Unit Test (`gen.test_gen_003`) |
| GEN-004 | Register Direction (IN/OUT) | RO signals mapped to inputs, internal regs mapped to outputs. | Python Unit Test (`gen.test_gen_004`) |
| GEN-005 | Read Strobe Port Generation | Generates output port `<signal>_rd_strobe` if requested. | Python Unit Test (`gen.test_gen_005`) |
| GEN-006 | Write Strobe Port Generation | Generates output port `<signal>_wr_strobe` if requested. | Python Unit Test (`gen.test_gen_006`) |
| GEN-007 | State Machine Logic | Includes AXI state machine (Idle, Read, Write, Resp). | Python Unit Test (`gen.test_gen_007`) |
| GEN-008 | Address Decoder Logic | Generates `case` statement for address decoding. | Python Unit Test (`gen.test_gen_008`) |
| GEN-009 | C Header Generation | Generates valid `.h` file with offset macros and structs. | Python Unit Test (`gen.test_gen_009`) |
| GEN-010 | C Struct Definition | Generates typedef struct representing register map. | Python Unit Test (`gen.test_gen_010`) |
| GEN-011 | XML Map Generation | Generates `.xml` file describing the register map. | Python Unit Test (`gen.test_gen_011`) |
| GEN-012 | Markdown Documentation Generation | Generates `.md` file with register tables. | Python Unit Test (`gen.test_gen_012`) |
| GEN-013 | YAML Map Generation | Generates `{module}_regs.yaml` with valid YAML syntax. | Python Unit Test (`gen.test_gen_013`) |
| GEN-014 | JSON Map Generation | Generates `{module}_regs.json` with valid JSON syntax. | Python Unit Test (`gen.test_gen_014`) |
| GEN-015 | HTML Documentation Generation | Generates styled `register_map.html` with embedded CSS. | Python Unit Test (`gen.test_gen_015`) |
| GEN-016 | PDF Documentation Generation | Generates `register_map.pdf` file (optional, requires weasyprint). | Python Unit Test (`gen.test_gen_016`) |
| GEN-017 | Address Range Calculation | Calculates and displays address range (start-end) for each module. | Python Unit Test (`gen.test_gen_017`) |
| GEN-018 | Base Address Generic | VHDL entity includes `BASE_ADDR` generic used for offset calculation. | Python Unit Test (`gen.test_gen_018`) |
| GEN-019 | C Header Width Propagation (YAML) | `CHeaderGenerator._get_signal_width` must correctly extract width from `signal_type` strings produced by the YAML parser (`std_logic`, `std_logic_vector(N downto 0)`). WIDTH and NUM_REGS macros must reflect the declared width. | Python Unit Test (`gen.test_gen_019`) |
| GEN-020 | C Header Width Propagation (VHDL Annotation) | Same as GEN-019 but for `signal_type` strings produced by the VHDL-annotation parser (`[N:0]` format). WIDTH and NUM_REGS macros must reflect the declared width. | Python Unit Test (`gen.test_gen_020`) |
| GEN-021 | C Header Struct Layout for Wide Signals | Registers wider than 32 bits must appear as multiple `_reg0`, `_reg1` … members in the generated struct. Registers ≤ 32 bits must appear as a single member with no suffix. | Python Unit Test (`gen.test_gen_021`) |
| GEN-022 | Markdown Width Column Accuracy (YAML) | The Width column in the generated `register_map.md` table must show the actual declared register width, not a hardcoded value, for registers defined via YAML. | Python Unit Test (`gen.test_gen_022`) |
| GEN-023 | Markdown Width Column Accuracy (VHDL Annotation) | Same as GEN-022 but for registers defined via VHDL `@axion` annotations. | Python Unit Test (`gen.test_gen_023`) |
| GEN-024 | Packed Register MASK/SHIFT Macros (YAML) | For packed (subregister) fields defined via YAML, the generated header must contain correct MASK and SHIFT `#define` macros matching each field's `bit_offset` and `width`. | Python Unit Test (`gen.test_gen_024`) |
| GEN-025 | Packed Register MASK/SHIFT Macros (VHDL Annotation) | Same as GEN-024 but for packed fields defined via VHDL `@axion` annotations with `REG_NAME`/`BIT_OFFSET`. | Python Unit Test (`gen.test_gen_025`) |
| GEN-026 | Packed Register Container is 32-bit | A packed register container must appear as exactly one `uint32_t` member in the struct (no `_reg0` split). | Python Unit Test (`gen.test_gen_026`) |
| GEN-027 | VHDL Entity Port Width – YAML source | For registers defined via YAML, the generated VHDL entity port must use the declared width (e.g. `std_logic` for 1-bit, `std_logic_vector(4 downto 0)` for 5-bit). Must not default to 32-bit. | Python Unit Test (`gen.test_gen_027`) |
| GEN-028 | VHDL Entity Port Width – VHDL-annotation source | Same as GEN-027 but for registers defined via VHDL `@axion` annotations. | Python Unit Test (`gen.test_gen_028`) |
| GEN-029 | SV `_signal_type_to_sv` handles both signal_type formats | `_signal_type_to_sv` must correctly convert both internal bracket format (`[N:0]`) and VHDL format (`std_logic_vector(N downto 0)` / `std_logic`) to the corresponding SystemVerilog type. | Python Unit Test (`gen.test_gen_029`) |
| GEN-030 | SV Module Port Width – YAML source | For registers defined via YAML, the generated SV module port must use the declared width. Must not default to `logic [31:0]`. | Python Unit Test (`gen.test_gen_030`) |
| GEN-031 | SV Module Port Width – VHDL-annotation source | Same as GEN-030 but for registers defined via VHDL `@axion` annotations. | Python Unit Test (`gen.test_gen_031`) |
| GEN-032 | SV Module Port Width – SV-annotation source | Same as GEN-030 but for registers defined via SystemVerilog `@axion` annotations. | Python Unit Test (`gen.test_gen_032`) |
| GEN-033 | XML Output Register Width | The generated SPIRIT XML `spirit:size` and `spirit:bitWidth` fields must reflect the declared register width, not a hardcoded 32. | Python Unit Test (`gen.test_gen_033`) |
| GEN-034 | Documentation Type Column Accuracy | The Type column in generated HTML/Markdown register tables and port description sections must display the actual declared signal type, not a hardcoded string. | Python Unit Test (`gen.test_gen_034`) |
| GEN-035 | Default Value Zero Rendered Correctly | A register with `default: 0` must display `0x0` (not `-`) in generated HTML/Markdown documentation. The `-` placeholder is reserved for registers with no declared default. | Python Unit Test (`gen.test_gen_035`) |
| GEN-036 | Documentation Port Direction Accuracy | The port direction shown in the Port Descriptions section must reflect the access mode: `out` for RW/WO registers, `in` for RO registers. | Python Unit Test (`gen.test_gen_036`) |

## 5. Error Handling (ERR)

| ID | Definition | Acceptance Criteria | Test Method |
|----|------------|---------------------|-------------|
| ERR-001 | Address Conflict Detection | Raises `AddressConflictError` if two registers share an address. | Python Unit Test (`err.test_err_001`) |
| ERR-002 | Non-VHDL/Binary File Handling | Gracefully skips non-text files without crashing. | Python Unit Test (`err.test_err_002`) |
| ERR-003 | Skipped Files | Skips files missing `@axion` or valid entities. | Python Unit Test (`err.test_err_003`) |
| ERR-004 | Invalid Hex Address Reporting | Reports error for malformed hex strings. | Python Unit Test (`err.test_err_004`) |
| ERR-005 | No Entity Declaration Handling | Handles files missing entity declarations. | Python Unit Test (`err.test_err_005`) |
| ERR-006 | Duplicate Signal Detection | Detects and reports duplicate signal names within a module. | Python Unit Test (`err.test_err_006`) |
| ERR-007 | Address Overlap Detection | Warns when multiple modules have overlapping address ranges. | Python Unit Test (`err.test_err_007`) |
| ERR-013 | Parsing Error Reason Printed | When generation is blocked by a parsing error, each error message is printed on an `Error:` line with its module name, so it also appears in the CLI diagnostic summary. | Python Unit Test (`err.test_err_013`) |

## 6. Command Line Interface (CLI)

| ID | Definition | Acceptance Criteria | Test Method |
|----|------------|---------------------|-------------|
| CLI-001 | Help Options (-h, --help) | Prints usage information and exits with 0. | Python Unit Test (`cli.test_cli_001`) |
| CLI-002 | Version Option (--version) | Prints tool version and exits with 0. | Python Unit Test (`cli.test_cli_002`) |
| CLI-003 | Source Path Options (-s, --source) | Accepts source files (.vhd, .vhdl, .xml, .yaml, .yml, .json) or directories with auto-detection by extension. | Python Unit Test (`cli.test_cli_003`) |
| CLI-004 | Multiple Source Paths | Accepts multiple `-s` flags for any combination of files and directories. | Python Unit Test (`cli.test_cli_004`) |
| CLI-005 | Output Directory Options (-o, --output) | Accepts output path argument. | Python Unit Test (`cli.test_cli_005`) |
| CLI-006 | Exclude Options (-e) | Excludes matching patterns from processing. | Python Unit Test (`cli.test_cli_006`) |
| CLI-009 | Invalid Source Handling | Returns error code if source path invalid. | Python Unit Test (`cli.test_cli_009`) |
| CLI-010 | Output Directory Creation | Creates output directory if it doesn't exist. | Python Unit Test (`cli.test_cli_010`) |
| CLI-011 | YAML Output Flag (--yaml) | `--yaml` generates YAML register map output. | Python Unit Test (`cli.test_cli_011`) |
| CLI-012 | JSON Output Flag (--json) | `--json` generates JSON register map output. | Python Unit Test (`cli.test_cli_012`) |
| CLI-013 | Configuration File Support (-c, --config) | `--config <file>` loads settings (sources, excludes) from JSON file. | Python Unit Test (`cli.test_cli_013`) |
| CLI-014 | Save Configuration to Persistent File | The tool must provide a mechanism to save the current configuration to a persistent file (e.g., `.axion_conf`). | GUI Integration Test |
| CLI-015 | Auto-load Configuration | The tool must automatically load configuration from `.axion_conf` in the current working directory if it exists and no specific config file is provided via `--config`. | Python Unit Test (`cli.test_cli_015`) |

> [!NOTE]
> The `-x/--xml-source` option is deprecated but still supported for backward compatibility. Use `-s/--source` for all source types instead.

## 7. Clock Domain Crossing (CDC)

| ID | Definition | Acceptance Criteria | Test Method |
|----|------------|---------------------|-------------|
| CDC-001 | Configurable Stage Count | `CDC_STAGE=N` setting changes synchronizer depth. | Python Unit Test (`cdc.test_cdc_001`) |
| CDC-002 | Default Stage Count | Defaults to 2 stages if not specified. | Python Unit Test (`cdc.test_cdc_002`) |
| CDC-003 | Sync Signal Declaration | Internal sync signals declared in VHDL. | Python Unit Test (`cdc.test_cdc_003`) |
| CDC-004 | Module Clock Port Generation | Generates `module_clk` port when CDC enabled. | Python Unit Test (`cdc.test_cdc_004`) |
| CDC-005 | CDC Disable Behavior | No sync logic generated if `CDC_EN` is missing/false. | Python Unit Test (`cdc.test_cdc_005`) |
| CDC-006 | Read-Only (RO) Path Synchronization | RO inputs synced to AXI clock domain. | Python Unit Test (`cdc.test_cdc_006`) |
| CDC-007 | Read-Write (RW) Path Synchronization | RW outputs synced to module clock domain. | Python Unit Test (`cdc.test_cdc_007`) |
| CDC-008 | CDC Flag Equivalence | `CDC_EN` flag form is equivalent to `CDC_EN=true`. | Python Unit Test (`cdc.test_cdc_008`) |
| CDC-009 | Write-Only (WO) Path Synchronization | WO outputs are driven from a `module_clk`-clocked synchronizer chain, not directly from the AXI-domain storage register. | Python Unit Test (`cdc.test_cdc_009`) |
| CDC-010 | Packed Register RO Field Synchronization | RO fields inside packed (mixed-access) registers get the same `axi_aclk`-domain synchronizer chain as full RO registers before entering the AXI read path. | Python Unit Test (`cdc.test_cdc_010`) |
| CDC-011 | Packed Register RW/WO Field Output Synchronization | RW/WO field outputs of packed registers are driven from a `module_clk`-clocked synchronizer chain of the register storage; AXI readback still uses the `axi_aclk`-domain storage. | Python Unit Test (`cdc.test_cdc_011`) |
| CDC-012 | ASYNC_REG Attribute | All generated synchronizer signals carry the `ASYNC_REG` attribute (VHDL attribute / SV `(* ASYNC_REG *)`) so synthesis keeps the flop pairs adjacent and out of SRLs. | Python Unit Test (`cdc.test_cdc_012`) |
| CDC-013 | Stage Count Honored in All Chains | The configured `CDC_STAGE` depth is applied to every synchronizer chain, including packed register field chains. | Python Unit Test (`cdc.test_cdc_013`) |
| CDC-014 | Wide Register CDC | Registers wider than 32 bits are synchronized chunk-by-chunk and the output port is driven from the last synchronizer stage of all chunks. | Python Unit Test (`cdc.test_cdc_014`) |
| CDC-015 | SystemVerilog CDC Parity | SystemVerilog outputs implement the same CDC structure as VHDL outputs: packed registers expose per-field ports, RO fields (full and packed) are synchronized into the `axi_aclk` domain, writable registers and packed storage are synchronized into the `module_clk` domain with field outputs sliced from the last stage, the configured stage count is honored in every chain, and wide registers are chunk-addressed with a full-width synchronizer. | Python Unit Test (`cdc.test_cdc_015`) |
| CDC-016 | Input-Format Independence | Enabling CDC via source annotations (`@axion_def CDC_EN CDC_STAGE=N`) or via structured config (`cdc_en`/`cdc_stage` in YAML/JSON/TOML/XML) produces equivalent synchronizer logic for the same register definitions, in both VHDL and SystemVerilog outputs. | Python Unit Test (`cdc.test_cdc_016`) |
| CDC-017 | GUI Template Round-Trip | VHDL module templates created from the GUI carry `@axion_def`/`@axion` annotations that the analyzer parses, so CDC settings (`CDC_EN`, `CDC_STAGE`), access modes, strobes, defaults and descriptions survive a template-then-analyze round trip. | Python Unit Test (`cdc.test_cdc_017`) |
| CDC-018 | Strobe Pulse Toggle Synchronizer | When CDC is enabled, `_rd_strobe`/`_wr_strobe` outputs are driven by a toggle synchronizer (axi_aclk-domain toggle flip-flop -> ASYNC_REG-tagged sync chain -> module_clk-domain edge detector), not by the raw axi_aclk-domain pulse condition directly. The toggle sync stages carry `ASYNC_REG`; the same-domain edge-detect delay register does not. With CDC disabled, strobes keep the original direct combinational assignment, in both VHDL and SystemVerilog. | Python Unit Test (`cdc.test_cdc_018`) |
| CDC-019 | Strobe Synchronizer Stage Count | The strobe toggle sync chain depth follows the configured `CDC_STAGE` exactly like the data-signal sync chains (including for packed-register parent-level strobes), in both VHDL and SystemVerilog. | Python Unit Test (`cdc.test_cdc_019`) |

> [!NOTE]
> Multi-bit values are synchronized with per-bit multi-FF chains. This is safe for quasi-static
> values (configuration/control registers that change rarely relative to both clocks), which is the
> intended use of AXI register files. Signals that change every clock and need coherent multi-bit
> capture (e.g. streaming counters) require gray coding or handshake CDC and should not rely on the
> generated register synchronizers.

## 8. Address Management (ADDR)

| ID | Definition | Acceptance Criteria | Test Method |
|----|------------|---------------------|-------------|
| ADDR-001 | Auto-assign Sequential Addresses | Assigns 0x00, 0x04, 0x08... automatically if unspecified. | Python Unit Test (`addr.test_addr_001`) |
| ADDR-002 | Manual Address Assignment | `ADDR=0xNN` allows specific address placement. | Python Unit Test (`addr.test_addr_002`) |
| ADDR-003 | Mixed Auto/Manual Assignment | Auto assignment skips manually assigned addresses. | Python Unit Test (`addr.test_addr_003`) |
| ADDR-004 | Address Alignment | All addresses must be 4-byte aligned. | Python Unit Test (`addr.test_addr_004`) |
| ADDR-005 | Conflict Detection | Manual assignment collision raises error. | Python Unit Test (`addr.test_addr_005`) |
| ADDR-006 | Wide Signal Address Reservation | Signals >32 bits reserve multiple 4-byte slots. | Python Unit Test (`addr.test_addr_006`) |
| ADDR-007 | Gap Preservation | Gaps created by manual addressing are preserved. | Python Unit Test (`addr.test_addr_007`) |
| ADDR-008 | Base Address Offset Addition | Manual addresses are relative to module base. | Python Unit Test (`addr.test_addr_008`) |
| ADDR-009 | Base Address Offset - SystemVerilog | In SystemVerilog annotations `ADDR=` is an offset from `BASE_ADDR`; an address at or above a non-zero base is taken as absolute and converted to an offset, as in VHDL. The generated register bank never contains a negative offset. | Python Unit Test (`addr.test_addr_009`) |

## 9. Stress Testing (STRESS)

| ID | Definition | Acceptance Criteria | Test Method |
|----|------------|---------------------|-------------|
| STRESS-001 | Support High Register Count | Can generate module with 100+ registers. | Python Unit Test (`stress.test_stress_001`) |
| STRESS-002 | Support Very Wide Signals | Can handle 256-bit+ signals correctly. | Python Unit Test (`stress.test_stress_002`) |
| STRESS-003 | Repeated Analysis Stability | Multiple runs produce consistent results. | Python Unit Test (`stress.test_stress_003`) |
| STRESS-004 | Repeated Generation Stability | Generation is deterministic. | Python Unit Test (`stress.test_stress_004`) |
| STRESS-005 | Random Address Patterns | Handles non-sequential manual addressing without error. | Python Unit Test (`stress.test_stress_005`) |
| STRESS-006 | Boundary Value Handling | Robust to min/max address and width values. | Python Unit Test (`stress.test_stress_006`) |

## 10. Subregisters (SUB)

| ID | Definition | Acceptance Criteria | Test Method |
|----|------------|---------------------|-------------|
| SUB-001 | Parse `REG_NAME` Attribute | Parser identifies `REG_NAME` to group signals. | Python Unit Test (`sub.test_sub_001`) |
| SUB-002 | Parse `BIT_OFFSET` Attribute | Parser identifies start bit for fields. | Python Unit Test (`sub.test_sub_002`) |
| SUB-003 | Group signals by `REG_NAME` | Signals with same `REG_NAME` are grouped into one 32-bit register. | Python Unit Test (`sub.test_sub_003`) |
| SUB-004 | Auto-calculate Register Width | Register width determined by fields (always 32-bit container). | Python Unit Test (`sub.test_sub_004`) |
| SUB-005 | Detect Bit Overlaps | Overlapping bit ranges raise `BitOverlapError`. | Python Unit Test (`sub.test_sub_005`) |
| SUB-006 | Auto-pack signals | Fields without `BIT_OFFSET` pack sequentially. | Python Unit Test (`sub.test_sub_006`) |
| SUB-007 | Subregister Field Width in Header (VHDL) | MASK and SHIFT macros generated for packed fields defined via VHDL `@axion` annotations must match the declared `BIT_OFFSET` and signal width exactly. | Python Unit Test (`sub.test_sub_007`) |
| SUB-008 | Subregister Field Width in Header (YAML) | MASK and SHIFT macros generated for packed fields defined via YAML `reg_name` / `bit_offset` must match the declared `bit_offset` and `width` exactly. | Python Unit Test (`sub.test_sub_008`) |
| SUB-011 | Backward Compatibility | Standard signals still processed correctly mixed with subregs. | Python Unit Test (`sub.test_sub_011`) |

## 11. Default Values (DEF)

| ID | Definition | Acceptance Criteria | Test Method |
|----|------------|---------------------|-------------|
| DEF-001 | Parse `DEFAULT` Hex Value | `DEFAULT=0x...` parsed correctly. | Python Unit Test (`def.test_def_001`) |
| DEF-002 | Parse `DEFAULT` Decimal Value | `DEFAULT=100` parsed correctly. | Python Unit Test (`def.test_def_002`) |
| DEF-003 | Validate Default fits Width | Value larger than signal width raises error/warning. | Python Unit Test (`def.test_def_003`) |
| DEF-004 | Default to 0 if unspecified | Signals default to 0x0 if no attribute. | Python Unit Test (`def.test_def_004`) |
| DEF-009 | Combine Subregister Defaults | Packed register default is OR-combination of field defaults. | Python Unit Test (`def.test_def_009`) |
| DEF-010 | Backward Compatibility | Existing modules unaffected. | Python Unit Test (`def.test_def_010`) |

## 12. Validation & Diagnostics (VAL)

| ID | Definition | Acceptance Criteria | Test Method |
|----|------------|---------------------|-------------|
| VAL-001 | Required Field Validation | Missing 'module' or other required fields in source files (YAML/JSON/XML) must be reported as Errors. | Python Unit Test (`val.test_val_001`) |
| VAL-002 | Format Error Visibility | Parsing errors (malformed syntax) must be visible in Rule Check results. | Python Unit Test (`val.test_val_002`) |
| VAL-003 | Logical Integrity Check | Validates integrity of loaded modules (e.g. non-empty register lists). | Python Unit Test (`val.test_val_003`) |
| VAL-004 | Description Presence | Warns if registers are missing descriptions/documentation. | Python Unit Test (`val.test_val_004`) |
| VAL-005 | Duplicate Module Name | Error if multiple modules share the same name. | Python Unit Test (`val.test_val_005`) |
| VAL-006 | Numeric Attribute Validation | Invalid numeric values for `base_addr`, `addr`, `width`, `bit_offset`, and `cdc_stage` must be reported as Parsing Errors. | Python Unit Test |
| VAL-007 | Generation Safety Lock | The tool must block all code and documentation generation if any analyzed module contains parsing errors. | Python Unit Test |

## 13. XML Input (XML-INPUT)

| ID | Definition | Acceptance Criteria | Test Method |
|----|------------|---------------------|-------------|
| XML-INPUT-001 | XML File Detection | Parser detects and loads `.xml` files from directories. | Python Unit Test (`xml_input.test_xml_input_001`) |
| XML-INPUT-002 | Module Name Extraction | Correctly extracts `module` attribute from root element. | Python Unit Test (`xml_input.test_xml_input_002`) |
| XML-INPUT-003 | Base Address Parsing | Parses `base_addr` as hex string or decimal value. | Python Unit Test (`xml_input.test_xml_input_003`) |
| XML-INPUT-004 | Register Definition Parsing | Parses `<register>` elements with name, addr, access, width attributes. | Python Unit Test (`xml_input.test_xml_input_004`) |
| XML-INPUT-005 | Access Mode Support | Handles RO, RW, WO access modes (case-insensitive). | Python Unit Test (`xml_input.test_xml_input_005`) |
| XML-INPUT-006 | Strobe Signal Support | Parses `r_strobe` and `w_strobe` attributes ("true"/"false"). | Python Unit Test (`xml_input.test_xml_input_006`) |
| XML-INPUT-007 | CDC Configuration Parsing | Parses `<config>` element for `cdc_en` and `cdc_stage` settings. | Python Unit Test (`xml_input.test_xml_input_007`) |
| XML-INPUT-008 | Description Support | Parses `description` attribute on register elements. | Python Unit Test (`xml_input.test_xml_input_008`) |
| XML-INPUT-009 | Address Auto-Assignment | Assigns sequential 4-byte addresses if `addr` is omitted. | Python Unit Test (`xml_input.test_xml_input_009`) |
| XML-INPUT-010 | Error Handling | Returns None for malformed XML or missing files, populates errors list. | Python Unit Test (`xml_input.test_xml_input_010`) |
| XML-INPUT-011 | CLI Integration | Works with `AxionHDL.add_source()` and `-s` CLI flag. | Python Unit Test (`xml_input.test_xml_input_011`) |
| XML-INPUT-012 | Output Equivalence | XML with same content as VHDL produces equivalent VHDL output. | Python Unit Test (`xml_input.test_xml_input_012`) |
| XML-INPUT-013 | Generator Compatibility | Parses XML files generated by XMLGenerator (SPIRIT format). | Python Unit Test (`xml_input.test_xml_input_013`) |
| XML-INPUT-014 | Roundtrip Integrity | Parse → Generate → Parse produces identical module dictionary. | Python Unit Test (`xml_input.test_xml_input_014`) |
| XML-INPUT-015 | Unified Attribute Naming | Uses consistent attribute names between parser and generator. | Python Unit Test (`xml_input.test_xml_input_015`) |
| XML-INPUT-016 | Generated IP-XACT Round Trip | XML written by the XML generator reads back to the same register bank: the `axion:config` vendor extension restores bus and CDC settings, `spirit:reset` restores register and field defaults, the generator's whole-register `<name>_data` field is read as a plain register (enum values kept, widths above 32 bits allowed). Regenerated VHDL, SystemVerilog, C header and XML are identical to the first run for every bus and for SystemVerilog sources with a non-zero `BASE_ADDR`. | Python Unit Test (`xml_input.test_xml_input_016`) |

## 14. YAML Input (YAML-INPUT)

| ID | Definition | Acceptance Criteria | Test Method |
|----|------------|---------------------|-------------|
| YAML-INPUT-001 | YAML File Detection | Parser detects and loads `.yaml` and `.yml` files. | Python Unit Test (`yaml_input.test_yaml_input_001`) |
| YAML-INPUT-002 | Module Name Extraction | Correctly extracts `module` field. | Python Unit Test (`yaml_input.test_yaml_input_002`) |
| YAML-INPUT-003 | Hex Base Address Parsing | Parses `base_addr` as hex string. | Python Unit Test (`yaml_input.test_yaml_input_003`) |
| YAML-INPUT-004 | Decimal Base Address Parsing | Parses `base_addr` as decimal integer. | Python Unit Test (`yaml_input.test_yaml_input_004`) |
| YAML-INPUT-005 | Register List Parsing | Parses registers array with name, addr, access, width. | Python Unit Test (`yaml_input.test_yaml_input_005`) |
| YAML-INPUT-006 | Access Mode Support | Handles RO, RW, WO (case-insensitive). | Python Unit Test (`yaml_input.test_yaml_input_006`) |
| YAML-INPUT-007 | Strobe Signal Parsing | Parses `r_strobe` and `w_strobe` boolean flags. | Python Unit Test (`yaml_input.test_yaml_input_007`) |
| YAML-INPUT-008 | CDC Configuration Parsing | Parses `config.cdc_en` and `config.cdc_stage`. | Python Unit Test (`yaml_input.test_yaml_input_008`) |
| YAML-INPUT-009 | Description Field | Parses register description string. | Python Unit Test (`yaml_input.test_yaml_input_009`) |
| YAML-INPUT-010 | Auto Address Assignment | Assigns sequential 4-byte addresses when `addr` omitted. | Python Unit Test (`yaml_input.test_yaml_input_010`) |
| YAML-INPUT-011 | Invalid YAML Handling | Returns None for malformed YAML syntax. | Python Unit Test (`yaml_input.test_yaml_input_011`) |
| YAML-INPUT-012 | Missing Module Name | Returns None when `module` field is absent. | Python Unit Test (`yaml_input.test_yaml_input_012`) |
| YAML-INPUT-013 | Packed Register Parsing | Parses `reg_name` and `bit_offset` for subregister fields. | Python Unit Test (`yaml_input.test_yaml_input_013`) |
| YAML-INPUT-014 | Default Value Parsing | Parses `default` as hex string or decimal integer. | Python Unit Test (`yaml_input.test_yaml_input_014`) |
| YAML-INPUT-015 | Wide Signal Width Storage | Stores `width > 32` correctly in the register dict. | Python Unit Test (`yaml_input.test_yaml_input_015`) |
| YAML-INPUT-016 | signal_type Format Compatibility | The `signal_type` field produced by YAMLInputParser must be parseable by downstream generators (CHeaderGenerator, DocGenerator) to extract the correct bit width for all register widths (1, sub-32, 32, >32). | Python Unit Test (`yaml_input.test_yaml_input_016`) |


## 15. SystemVerilog Generation (SV-GEN)

| ID | Definition | Acceptance Criteria | Test Method |
|----|------------|---------------------|-------------|
| SV-GEN-001 | Valid SystemVerilog Output | Generates syntactically correct `.sv` files compilable by Verilator/Vivado. | Syntax Test (`test_sv_syntax`) |
| SV-GEN-002 | Reset Value Support | Registers initialize to `default` value defined in source (or 0 if undefined) upon reset. | SystemVerilog Test (`test_sv_db_001`) |
| SV-GEN-003 | Wide Register Access | Registers >32 bits are mapped to multiple 32-bit addresses for full access. | SystemVerilog Test (`test_sv_wide_001`) |
| SV-GEN-004 | Native Struct Support | Packed registers are generated as `struct packed` types for bitfield access. | SystemVerilog Test (`test_sv_struct_001`) |
| SV-GEN-005 | Functional Verification | Generated modules support signal driving/sampling in Cocotb simulation. | Cocotb Test (`test_sv_cocotb`) |
| SV-GEN-006 | Lint Compliance | Generated code passes `verilator --lint-only -Wall` with zero errors. | Lint Test (`test_sv_lint`) |
| SV-GEN-007 | Equivalence with VHDL | SystemVerilog behavior (address map, reset, strobe) matches VHDL implementation. | Equivalence Test (`test_sv_equiv`) |
| SV-GEN-008 | Bare Annotation Support | A bare `// @axion` annotation with no attributes is recognized and defaults to RW access, auto-assigned address, no strobes. | SystemVerilog Test (`test_sv_axion_033`, `test_sv_axion_034`) |
| SV-GEN-009 | Address Conflict Recovery | When two signals are manually assigned the same address, the conflicting register is reassigned to the next available address instead of being dropped. A warning is recorded in `parsing_errors`. | SystemVerilog Test (`test_sv_axion_027`) |


## 16. Enumerated Values Requirements

| ID | Definition | Acceptance Criteria | Test Method |
|----|------------|---------------------|-------------|
| ENUM-001 | BitField Data Model | `BitField` dataclass includes optional `enum_values: Dict[int, str]` field. | Python Unit Test (`test_enum_001_bitfield_model`) |
| ENUM-002 | VHDL Annotation Parsing | `ENUM=` attribute in `@axion` comment is parsed to `Dict[int, str]`. | Python Unit Test (`test_enum_002_vhdl_annotation_parse`) |
| ENUM-003 | SV Annotation Parsing | `ENUM=` attribute in `// @axion` comment is parsed to `Dict[int, str]`. | Python Unit Test (`test_enum_003_sv_annotation_parse`) |
| ENUM-004 | YAML Field Enum | YAML field `enum_values` dict (int or string keys) is parsed to `Dict[int, str]`. | Python Unit Test (`test_enum_004_yaml_field_enum`) |
| ENUM-005 | JSON Field Enum | JSON field `enum_values` dict (string keys) is parsed to `Dict[int, str]`. | Python Unit Test (`test_enum_005_json_field_enum`) |
| ENUM-006 | TOML Field Enum | TOML field `enum_values` dict (string keys) is parsed to `Dict[int, str]`. | Python Unit Test (`test_enum_006_toml_field_enum`) |
| ENUM-007 | XML Flat Enum Attribute | Flat XML `enum` attribute is parsed via `parse_enum_values()`. | Python Unit Test (`test_enum_007_xml_flat_enum_attr`) |
| ENUM-008 | XML Nested Enum Elements | `<enum_value value="..." name="..."/>` children within `<field>` are parsed to enum dict. | Python Unit Test (`test_enum_008_xml_nested_enum_elements`) |
| ENUM-009 | XML SPIRIT Enum | `spirit:enumeratedValues/spirit:enumeratedValue` elements are parsed to enum dict. | Python Unit Test (`test_enum_009_xml_spirit_enum`) |
| ENUM-010 | Markdown/HTML Enum Column | Doc generator adds "Enum Values" column to packed register field table when any field has enum_values. | Python Unit Test (`test_enum_010_markdown_enum_column`) |
| ENUM-011 | C Header Enum Macros | C header generator emits `#define MODULE_REG_FIELD_NAME 0xVAL` for each enum value. | Python Unit Test (`test_enum_011_c_header_macros`) |
| ENUM-012 | YAML Export Round-Trip | YAML generator includes `enum_values` with string keys; re-parsed result matches original. | Python Unit Test (`test_enum_012_yaml_export_roundtrip`) |
| ENUM-013 | JSON Export Round-Trip | JSON generator includes `enum_values` with string keys; re-parsed result matches original. | Python Unit Test (`test_enum_013_json_export_roundtrip`) |
| ENUM-014 | XML SPIRIT Export | XML generator emits `<spirit:enumeratedValues>` block for fields with enum_values. | Python Unit Test (`test_enum_014_xml_spirit_export`) |
| ENUM-015 | VHDL Comment Annotation | VHDL generator appends `-- NAME=VALUE` comment for fields with enum_values. | Python Unit Test (`test_enum_015_vhdl_comment_only`) |
| ENUM-016 | SV Comment Annotation | SV generator appends `// NAME=VALUE` comment for signals with enum_values. | Python Unit Test (`test_enum_016_sv_comment_only`) |
| ENUM-018 | No-Enum Regression | Modules without enum_values generate identical output to pre-feature baseline. | Python Unit Test (`test_enum_018_no_enum_regression`) |
| ENUM-019 | Numeric Notations | Enum values expressed as decimal, hex (`0x`), and binary (`0b`) in source are all parsed correctly. | Python Unit Test (`test_enum_019_numeric_notations`) |
| ENUM-020 | VHDL Pkg Constants | `generate_vhdl_pkg()` produces a `.vhd` package file with `constant C_REG_FIELD_NAME` for each enum value. | Python Unit Test (`test_enum_020_vhdl_pkg_constants`) |
| ENUM-021 | SV Pkg Typedef | `generate_sv_pkg()` produces a `.sv` package file with `typedef enum logic` for each field. | Python Unit Test (`test_enum_021_sv_pkg_typedef`) |
| ENUM-022 | Value Overflow Validation | `add_field()` raises `ValueError` when an enum value exceeds `2**width - 1`; numeric notation length does not affect the check. | Python Unit Test (`test_enum_022_value_overflow_validation`) |
| ENUM-023 | One-Bit Field | 1-bit fields with `{0: 'INACTIVE', 1: 'ACTIVE'}` enum produce correct VHDL `std_logic` constants and SV `typedef enum logic`. | Python Unit Test (`test_enum_023_one_bit_field`) |
| ENUM-024 | Rule Checker Overflow | `RuleChecker.check_enum_value_overflow()` reports an error for each enum value exceeding field width. | Python Unit Test (`test_enum_024_rule_check_reports_overflow`) |
| ENUM-025 | Rule Checker Standalone Overflow | `RuleChecker.check_enum_value_overflow()` detects overflow in standalone (non-packed) registers with `enum_values`. | Python Unit Test (`test_enum_025_rule_checker_standalone_overflow`) |
| ENUM-026 | VHDL Standalone Overflow E2E | A VHDL annotation with an overflowing enum value on a standalone signal triggers a rule-check error in the full parse pipeline. | Python Unit Test (`test_enum_026_vhdl_standalone_overflow_e2e`) |
| ENUM-027 | SV Standalone Overflow E2E | An SV annotation with an overflowing enum value on a standalone signal triggers a rule-check error in the full parse pipeline. | Python Unit Test (`test_enum_027_sv_standalone_overflow_e2e`) |
| ENUM-028 | All Overflows Reported | `add_field()` raises `ValueError` naming every overflowing enum value in a single message, not just the first. | Python Unit Test (`test_enum_028_all_overflows_reported`) |
| ENUM-029 | Negative Value Rejected (BitField) | `add_field()` raises `ValueError` when an enum value is negative. | Python Unit Test (`test_enum_029_negative_value_bitfield`) |
| ENUM-030 | Negative Value Rejected (RuleChecker) | `RuleChecker.check_enum_value_overflow()` reports an error for a negative enum value. | Python Unit Test (`test_enum_030_negative_value_rule_checker`) |
| ENUM-031 | YAML Field Invalid Enum Key | YAML parser records a parsing error when a field-level enum key cannot be parsed as an integer. | Python Unit Test (`test_enum_031_yaml_field_invalid_enum_key`) |
| ENUM-032 | YAML Standalone Invalid Enum Key | YAML parser records a parsing error when a standalone-register enum key cannot be parsed as an integer. | Python Unit Test (`test_enum_032_yaml_standalone_invalid_enum_key`) |
| ENUM-033 | VHDL Pkg Identifier Sanitization | `generate_vhdl_pkg()` replaces non-alphanumeric characters in constant names with `_`, collapses adjacent underscores, and strips leading/trailing underscores. | Python Unit Test (`test_enum_033_vhdl_pkg_identifier_sanitization`) |
| ENUM-034 | SV Pkg Identifier Sanitization | `generate_sv_pkg()` replaces non-alphanumeric characters in typedef/member names with `_`. | Python Unit Test (`test_enum_034_sv_pkg_identifier_sanitization`) |
| ENUM-035 | C Header Identifier Sanitization | C header generator sanitizes enum labels to valid C identifiers in `#define` macros. | Python Unit Test (`test_enum_035_c_header_identifier_sanitization`) |
| ENUM-036 | VHDL Pkg Returns None (No Enum) | `generate_vhdl_pkg()` returns `None` when the module has no fields with `enum_values`. | Python Unit Test (`test_enum_036_vhdl_pkg_returns_none_no_enum`) |
| ENUM-037 | SV Pkg Returns None (No Enum) | `generate_sv_pkg()` returns `None` when the module has no fields with `enum_values`. | Python Unit Test (`test_enum_037_sv_pkg_returns_none_no_enum`) |
| ENUM-038 | VHDL Port Comment No Double Dash | VHDL generator enum port comment uses parentheses format rather than embedding `--` which would create invalid VHDL. | Python Unit Test (`test_enum_038_vhdl_port_comment_no_double_dash`) |
| ENUM-039 | generate_module Co-generates Pkg | `generate_module()` automatically produces `_regs_pkg.vhd` alongside the register module when enum fields are present. | Python Unit Test (`test_enum_039_generate_module_cogenerates_pkg`) |
| ENUM-040 | XML Simple Invalid Enum Value Reported | XML parser records an error when a simple-format `<enum_value>` has a non-integer `value` attribute instead of silently dropping it. | Python Unit Test (`test_enum_040_xml_simple_invalid_enum_value_recorded`) |
| ENUM-041 | XML SPIRIT Invalid Enum Value Reported | XML parser records an error when a SPIRIT `<spirit:value>` element contains a non-integer string instead of silently dropping it. | Python Unit Test (`test_enum_041_xml_spirit_invalid_enum_value_recorded`) |
| ENUM-042 | VHDL Identifier Adjacent Underscores | `_sanitize_vhdl_identifier()` collapses adjacent underscores to one, strips leading and trailing underscores, and prepends `v_` when the result starts with a digit. | Python Unit Test (`test_enum_042_vhdl_identifier_no_adjacent_underscores`) |

---

## Typed AXI Ports (AXION-TYPES)

Covers optional generation of typed `t_axi_lite_m2s` / `t_axi_lite_s2m` record ports (VHDL) and struct ports (SystemVerilog) from `axion_common_pkg`, instead of the default flat individual signals.

| ID | Definition | Acceptance Criteria | Test Method |
|----|------------|---------------------|-------------|
| AXION-TYPES-001 | YAML Config Parsing | `use_axion_types: true` in a YAML `config:` block sets `module_data['use_axion_types'] = True`; absence or `false` sets `False`. | Python Unit Test (`test_axion_types_001_yaml_config_parsing`) |
| AXION-TYPES-002 | TOML Config Parsing | `use_axion_types = true` in a TOML `[config]` table sets `module_data['use_axion_types'] = True`. | Python Unit Test (`test_axion_types_002_toml_config_parsing`) |
| AXION-TYPES-003 | XML Config Parsing | `use_axion_types="true"` attribute on the `<config>` element sets `module_data['use_axion_types'] = True`. | Python Unit Test (`test_axion_types_003_xml_config_parsing`) |
| AXION-TYPES-004 | JSON Config Parsing | `"use_axion_types": true` in a JSON `config` object (passed through YAML parser) sets `module_data['use_axion_types'] = True`. | Python Unit Test (`test_axion_types_004_json_config_parsing`) |
| AXION-TYPES-005 | Default Disabled | When `use_axion_types` is absent from all config blocks, `module_data['use_axion_types']` defaults to `False`. | Python Unit Test (`test_axion_types_005_default_disabled`) |
| AXION-TYPES-006 | CLI Flag Override | `--use-axion-types` CLI flag sets `use_axion_types = True` on every analyzed module, overriding any per-module config value. | Python Unit Test (`test_axion_types_006_cli_flag_override`) |
| AXION-TYPES-007 | VHDL Library Clause | When `use_axion_types` is enabled, generated VHDL includes `use work.axion_common_pkg.all;` in the library/use clause section. | Python Unit Test (`test_axion_types_007_vhdl_library_clause`) |
| AXION-TYPES-008 | VHDL Entity Typed Ports | When `use_axion_types` is enabled, the VHDL entity port list contains `axi_m2s : in t_axi_lite_m2s` and `axi_s2m : out t_axi_lite_s2m` instead of the 19 flat individual AXI signals. | Python Unit Test (`test_axion_types_008_vhdl_entity_typed_ports`) |
| AXION-TYPES-009 | VHDL No Flat AXI Ports | When `use_axion_types` is enabled, no flat AXI port names (`axi_awaddr`, `axi_wdata`, etc.) appear in the entity port list. | Python Unit Test (`test_axion_types_009_vhdl_no_flat_axi_ports`) |
| AXION-TYPES-010 | VHDL Intermediate Signal Declarations | When `use_axion_types` is enabled, the architecture declaration region contains `signal axi_awaddr`, `signal axi_wdata`, and all other M2S and S2M intermediate signal declarations. | Python Unit Test (`test_axion_types_010_vhdl_intermediate_signals`) |
| AXION-TYPES-011 | VHDL M2S Unpack Assignments | When `use_axion_types` is enabled, the architecture body contains concurrent signal assignments unpacking every `axi_m2s` record field to the corresponding intermediate signal (e.g. `axi_awaddr <= axi_m2s.awaddr`). | Python Unit Test (`test_axion_types_011_vhdl_m2s_unpack`) |
| AXION-TYPES-012 | VHDL S2M Pack Assignments | When `use_axion_types` is enabled, the architecture body contains concurrent signal assignments packing every intermediate signal into the corresponding `axi_s2m` record field (e.g. `axi_s2m.awready <= axi_awready`). | Python Unit Test (`test_axion_types_012_vhdl_s2m_pack`) |
| AXION-TYPES-013 | VHDL Default Unchanged | When `use_axion_types` is `False`, generated VHDL output is identical to the pre-feature baseline (flat individual AXI ports, no axion_common_pkg clause). | Python Unit Test (`test_axion_types_013_vhdl_default_unchanged`) |
| AXION-TYPES-014 | SV Package Import | When `use_axion_types` is enabled, the generated SystemVerilog file includes `import axion_common_pkg::*;` before the module declaration. | Python Unit Test (`test_axion_types_014_sv_package_import`) |
| AXION-TYPES-015 | SV Module Typed Ports | When `use_axion_types` is enabled, the SystemVerilog module port list contains `input t_axi_lite_m2s axi_m2s` and `output t_axi_lite_s2m axi_s2m` instead of the flat individual AXI signals. | Python Unit Test (`test_axion_types_015_sv_module_typed_ports`) |
| AXION-TYPES-016 | SV No Flat AXI Ports | When `use_axion_types` is enabled, no flat AXI port names (`axi_awaddr`, `axi_wdata`, etc.) appear in the module port list. | Python Unit Test (`test_axion_types_016_sv_no_flat_axi_ports`) |
| AXION-TYPES-017 | SV Intermediate Signal Declarations | When `use_axion_types` is enabled, the SystemVerilog module body contains `logic` declarations for all M2S and S2M intermediate signals. | Python Unit Test (`test_axion_types_017_sv_intermediate_signals`) |
| AXION-TYPES-018 | SV M2S Unpack Assigns | When `use_axion_types` is enabled, the SystemVerilog module body contains `assign axi_awaddr = axi_m2s.awaddr;` and equivalent assigns for all M2S fields. | Python Unit Test (`test_axion_types_018_sv_m2s_unpack`) |
| AXION-TYPES-019 | SV S2M Pack Assigns | When `use_axion_types` is enabled, the SystemVerilog module body contains `assign axi_s2m.awready = axi_awready;` and equivalent assigns for all S2M fields. | Python Unit Test (`test_axion_types_019_sv_s2m_pack`) |
| AXION-TYPES-020 | SV Default Unchanged | When `use_axion_types` is `False`, generated SystemVerilog output is identical to the pre-feature baseline (flat individual AXI ports, no package import). | Python Unit Test (`test_axion_types_020_sv_default_unchanged`) |
| AXION-TYPES-021 | Per-Module Independence | Setting `use_axion_types: true` on one module does not affect sibling modules parsed from the same source directory. | Python Unit Test (`test_axion_types_021_per_module_independence`) |

## 18. Hierarchy File Support (HIER)

| ID | Definition | Acceptance Criteria | Test Method |
|----|------------|---------------------|-------------|
| HIER-001 | CLI `--hier` flag | `--hier <file>` argument is accepted by the CLI, the file is parsed, and hierarchy is applied before generation. | Python Unit Test (`test_hier_001_cli_flag`) |
| HIER-002 | YAML hierarchy parse | A YAML-format hierarchy file is parsed correctly into a list of instance dicts. | Python Unit Test (`test_hier_002_yaml_parse`) |
| HIER-003 | TOML hierarchy parse | A TOML-format hierarchy file is parsed correctly into a list of instance dicts. | Python Unit Test (`test_hier_003_toml_parse`) |
| HIER-004 | JSON hierarchy parse | A JSON-format hierarchy file is parsed correctly into a list of instance dicts. | Python Unit Test (`test_hier_004_json_parse`) |
| HIER-005 | XML hierarchy parse | An XML-format hierarchy file is parsed correctly into a list of instance dicts. | Python Unit Test (`test_hier_005_xml_parse`) |
| HIER-006 | base_addr override (single instance) | When `--hier` is provided, the `base_addr` declared inside the individual module file is ignored and replaced by the hierarchy value. | Python Unit Test (`test_hier_006_base_addr_override_single`) |
| HIER-007 | Single-instance output naming | When a module appears only once in the hierarchy and no `instance` field is given, the output files keep the original module name (no suffix change). If an `instance` field is explicitly provided, the instance name is used for output naming instead. | Python Unit Test (`test_hier_007_single_instance_filename`) |
| HIER-008 | Multi-instance output naming | When a module appears more than once in the hierarchy, each instance generates separate output files named after the `instance` field (e.g. `spi_master_0_axion_reg.vhd`). | Python Unit Test (`test_hier_008_multi_instance_filename`) |
| HIER-009 | `instance` field required for duplicates | When the same module appears more than once in the hierarchy file and **more than one** entry omits the `instance` field, `HierarchyParser.parse()` raises `ValueError`. Exactly one canonical entry (without `instance` name) alongside named instances is allowed (see HIER-017). | Python Unit Test (`test_hier_009_missing_instance_field`) |
| HIER-010 | Duplicate instance name rejected | When the same instance name appears more than once in the hierarchy file, `RuleChecker.check_hierarchy()` reports an error. | Python Unit Test (`test_hier_010_duplicate_instance_name`) |
| HIER-011 | Address overlap detection | When two instances have overlapping address ranges, `RuleChecker.check_hierarchy()` reports an error naming both instances and their ranges. | Python Unit Test (`test_hier_011_address_overlap`) |
| HIER-012 | Unknown module error | When a module name in the hierarchy file is not found in the analyzed sources, `RuleChecker.check_hierarchy()` reports an error. | Python Unit Test (`test_hier_012_unknown_module_error`) |
| HIER-013 | address_map.html generation | When `--hier` is provided, `address_map.html` is written to the output directory. | Python Unit Test (`test_hier_013_address_map_html_generated`) |
| HIER-014 | address_map.html table correctness | The generated `address_map.html` contains a table with Instance Name, Module, Base Address, End Address, and Size columns; row values match the hierarchy and module register definitions. | Python Unit Test (`test_hier_014_address_map_html_content`) |
| HIER-015 | Backward compatibility | When `--hier` is not provided, all existing outputs are generated with the original naming and base addresses unchanged. | Python Unit Test (`test_hier_015_no_hier_backward_compat`) |
| HIER-016 | Unsupported format error | `HierarchyParser.parse()` raises `ValueError` when given a file with an unsupported extension. | Python Unit Test (`test_hier_016_unsupported_format`) |
| HIER-017 | Canonical entry allowed alongside named instances | When a module appears in the hierarchy with exactly one entry that has no `instance` field (canonical) and one or more entries that do (named instances), `HierarchyParser.parse()` succeeds without error. | Python Unit Test (`test_hier_017_canonical_and_instances_parse`) |
| HIER-018 | Canonical entry register space generation | The canonical entry generates its own register-space output files (VHDL, SV, C header, etc.) using the original module name and the canonical base address from the hierarchy. | Python Unit Test (`test_hier_018_canonical_register_space`) |
| HIER-019 | Named instance register space generation | Each named instance entry generates its own register-space output files named after the `instance` field and using its base address. | Python Unit Test (`test_hier_019_instance_register_space`) |
| HIER-020 | HTML/MD docs show only named instances | When canonical + named instances exist for a module, `generate_html()` and `generate_markdown()` include only the named instances; the canonical entry is excluded from the documentation. | Python Unit Test (`test_hier_020_docs_exclude_canonical`) |
| HIER-021 | address_map.html excludes canonical entries | `address_map.html` shows only named instances; canonical entries (`_hide_from_docs=True`) are excluded so the canonical module does not appear anywhere in the documentation. | Python Unit Test (`test_hier_021_address_map_excludes_canonical`) |
| HIER-022 | Combined address-map files generated | When `--hier` is provided, `address_map.h`, `address_map_pkg.vhd`, and `address_map_pkg.sv` are written to the output directory. | Python Unit Test (`test_hier_022_address_map_files_generated`) |
| HIER-023 | Combined map includes canonical entries | Unlike `address_map.html`, the combined `address_map.h/.vhd/.sv` files include canonical entries (e.g. `SPI_MASTER_BASE_ADDR`) alongside named instances, in all three formats. | Python Unit Test (`test_hier_023_export_includes_canonical`) |
| HIER-024 | Combined map lists base addresses only | The combined `address_map.h/.vhd/.sv` files define exactly one `<INSTANCE>_BASE_ADDR` constant per instance and contain no per-register address constants. | Python Unit Test (`test_hier_024_export_base_addresses_only`) |
| HIER-025 | CLI generates combined map files | Running the CLI with `--hier` writes `address_map.h`, `address_map_pkg.vhd`, and `address_map_pkg.sv` to the output directory. | Python Unit Test (`test_hier_025_cli_generates_export_files`) |

## 20. Python Register Model (REG-MODEL)

| ID | Definition | Acceptance Criteria | Test Method |
|----|------------|---------------------|-------------|
| REG-MODEL-001 | FieldModel constructed correctly | name, bit_low, bit_high, width, mask, default_value match field dict | Python Unit Test (`test_register_model_001_field_model_construction`) |
| REG-MODEL-002 | FieldModel.value bit masking read | Correct bits extracted from parent raw_value via mask and shift | Python Unit Test (`test_register_model_002_field_value_bit_masking_read`) |
| REG-MODEL-003 | FieldModel.value setter bit masking | Only field bits updated; other register bits are preserved | Python Unit Test (`test_register_model_003_field_value_setter_bit_masking`) |
| REG-MODEL-004 | RO field write raises ReadOnlyError | FieldModel.value.setter raises ReadOnlyError for RO fields | Python Unit Test (`test_register_model_004_ro_field_write_raises`) |
| REG-MODEL-005 | FieldModel.enum_name lookup | Returns string from enum_values table for current value; None if no mapping | Python Unit Test (`test_register_model_005_enum_name`) |
| REG-MODEL-006 | FieldModel.reset() bypasses RO | Restores default value via _force_write_field without RO check | Python Unit Test (`test_register_model_006_field_reset_bypasses_ro`) |
| REG-MODEL-010 | RegisterModel construction | name, address, access_mode, default_value, width correctly set | Python Unit Test (`test_register_model_010_register_construction`) |
| REG-MODEL-011 | RW/RO/WO .value read semantics | WO returns 0; RO and RW return raw_value | Python Unit Test (`test_register_model_011_rw_read_returns_raw`) |
| REG-MODEL-012 | RO write() raises ReadOnlyError | write() raises ReadOnlyError for RO registers | Python Unit Test (`test_register_model_012_ro_write_raises`) |
| REG-MODEL-013 | WO read() returns 0 | read() returns 0 for WO registers (bus read semantics) | Python Unit Test (`test_register_model_013_wo_read_returns_zero`) |
| REG-MODEL-014 | RegisterModel.reset() | _raw_value restored to default_value; no callback, no RO check | Python Unit Test (`test_register_model_014_reset_restores_default`) |
| REG-MODEL-015 | Packed register fields dict | is_packed registers have fields dict with correct FieldModel entries | Python Unit Test (`test_register_model_015_packed_register_fields`) |
| REG-MODEL-016 | RegisterModel attribute access | reg.fieldname returns reg.fields['fieldname'] | Python Unit Test (`test_register_model_016_getattr_field_access`) |
| REG-MODEL-017 | RegisterModel.dump() format | Returns non-empty string containing register name and access mode | Python Unit Test (`test_register_model_017_dump_contains_name_and_value`) |
| REG-MODEL-018 | Write strobe callback fires | on_write() callback triggered exactly once when write_strobe=True | Python Unit Test (`test_register_model_018_write_strobe_callback_fires`) |
| REG-MODEL-019 | Write strobe callback silent | on_write() callback not triggered when write_strobe=False | Python Unit Test (`test_register_model_019_write_strobe_silent_when_false`) |
| REG-MODEL-020 | Read strobe callback fires | on_read() callback triggered when read_strobe=True and read() called | Python Unit Test (`test_register_model_020_read_strobe_callback_fires`) |
| REG-MODEL-021 | Callback argument correctness | Callback receives (register_name: str, value: int) with correct values | Python Unit Test (`test_register_model_021_callback_arguments`) |
| REG-MODEL-022 | raw_value WO bypass | raw_value always returns _raw_value regardless of WO access mode | Python Unit Test (`test_register_model_022_raw_value_wo_bypass`) |
| REG-MODEL-030 | RegisterSpaceModel construction | from_module_dict() loads all registers; name and base_address correct | Python Unit Test (`test_register_model_030_from_module_dict_loads_all`) |
| REG-MODEL-031 | Bus read by address | space.read(addr) returns register value at absolute address | Python Unit Test (`test_register_model_031_bus_read_returns_value`) |
| REG-MODEL-032 | Bus write by address | space.write(addr, val) updates register raw value | Python Unit Test (`test_register_model_032_bus_write_updates_register`) |
| REG-MODEL-033 | RO bus write raises | space.write() to RO register address raises ReadOnlyError | Python Unit Test (`test_register_model_033_ro_bus_write_raises`) |
| REG-MODEL-034 | Unknown address read raises | space.read() at unregistered address raises AddressError | Python Unit Test (`test_register_model_034_unknown_address_read_raises`) |
| REG-MODEL-035 | Unknown address write raises | space.write() at unregistered address raises AddressError | Python Unit Test (`test_register_model_035_unknown_address_write_raises`) |
| REG-MODEL-036 | Space reset restores defaults | space.reset() restores all registers to their default_value | Python Unit Test (`test_register_model_036_space_reset_restores_defaults`) |
| REG-MODEL-037 | Space attribute access | space.regname returns correct RegisterModel instance | Python Unit Test (`test_register_model_037_space_attribute_access`) |
| REG-MODEL-038 | Field chain access | space.status.fields['ready'] returns correct FieldModel | Python Unit Test (`test_register_model_038_field_chain_access`) |
| REG-MODEL-039 | Space on_write() callback | space.on_write(name, cb) attaches callback; fires on next write | Python Unit Test (`test_register_model_039_space_on_write_attaches_callback`) |
| REG-MODEL-040 | Space dump output | dump() returns multi-line string covering header and all registers | Python Unit Test (`test_register_model_040_space_dump_covers_all_registers`) |
| REG-MODEL-041 | Space registers property | registers property returns Dict[str, RegisterModel] | Python Unit Test (`test_register_model_041_space_registers_property`) |
| REG-MODEL-042 | Space iteration in address order | Iterating space yields RegisterModels sorted by address | Python Unit Test (`test_register_model_042_space_iteration_address_order`) |
| REG-MODEL-050 | get_model() before analyze raises | RuntimeError raised if analyze() not called before get_model() | Python Unit Test (`test_register_model_050_get_model_before_analyze_raises`) |
| REG-MODEL-051 | get_model() unknown name raises | KeyError raised for module name not found in analyzed_modules | Python Unit Test (`test_register_model_051_get_model_unknown_name_raises`) |
| REG-MODEL-052 | get_model() success | Returns RegisterSpaceModel with matching name after analyze() | Python Unit Test (`test_register_model_052_get_model_returns_space`) |
| REG-MODEL-053 | get_models() all modules | Returns dict mapping all module names to RegisterSpaceModel instances | Python Unit Test (`test_register_model_053_get_models_returns_dict`) |
| REG-MODEL-054 | YAML round-trip | YAML → analyze → get_model → write → read returns correct value | Python Unit Test (`test_register_model_054_yaml_round_trip`) |
| REG-MODEL-055 | get_model() entity_name fallback | Finds module when 'entity_name' key used instead of 'name' | Python Unit Test (`test_register_model_055_get_model_by_entity_name`) |
| REG-MODEL-060 | PythonGenerator creates file | generate() creates *_regs.py in output directory | Python Unit Test (`test_register_model_060_generator_creates_file`) |
| REG-MODEL-061 | Generated file importable | Generated *_regs.py imports without error via importlib | Python Unit Test (`test_register_model_061_generated_file_importable`) |
| REG-MODEL-062 | Generated symbol is RegisterSpaceModel | Uppercase symbol in generated file is a RegisterSpaceModel instance | Python Unit Test (`test_register_model_062_generated_module_symbol`) |
| REG-MODEL-063 | Generated model functional | Generated model supports write/read returning correct values | Python Unit Test (`test_register_model_063_generated_model_functional`) |
| REG-MODEL-064 | generate_python() API | AxionHDL.generate_python() produces *_regs.py files for all modules | Python Unit Test (`test_register_model_064_cli_python_flag`) |
| REG-MODEL-065 | Packed register in generated file | Generated model correctly exposes packed registers and their fields | Python Unit Test (`test_register_model_065_packed_register_generation`) |
| REG-MODEL-066 | SystemVerilog source without defaults | `--py` / `generate_python()` succeeds for SystemVerilog-annotated registers without `DEFAULT`; their default value is 0, explicit defaults are kept | Python Unit Test (`test_register_model_066_sv_source_without_defaults`) |
| REG-MODEL-067 | Default value forms | Missing, integer and hex-string default values are converted to integers when the model is generated | Python Unit Test (`test_register_model_067_default_value_forms`) |

## 21. XDC Constraint Generation (XDC)

XDC files are only generated for CDC-enabled modules. Axion-HDL always knows the exact internal
crossing point of its own synchronizer chains (source register/port -> first sync stage), so every
constraint is scoped to that single hop rather than to the module's boundary ports - downstream
logic in the consuming clock domain still receives normal, un-exempted timing analysis.

| ID | Definition | Acceptance Criteria | Test Method |
|----|------------|---------------------|-------------|
| XDC-001 | CLI Flag Generation | The `--xdc` CLI flag must generate one `<module>_axion_reg.xdc` file for every analyzed module that has CDC enabled. | Python Unit Test (`test_xdc_001_cli_flag_generation`) |
| XDC-002 | Instance Independence | The generated XDC must locate cells via `REF_NAME`/`ORIG_REF_NAME` equality matching on `<module>_axion_reg`, so constraints apply to every instance without knowing user instance names. No hard-coded instance path may appear in the file. | Python Unit Test (`test_xdc_002_instance_independence`) |
| XDC-003 | RO Crossing Constraint | Every non-packed RO register produces exactly one `set_false_path -to` its first synchronizer stage `<name>_sync0` only (`get_cells`), with no `-from` side: the source is integrator logic outside the register module, and module port pins are neither preserved by synthesis nor valid timing startpoints. No later stage is referenced. | Python Unit Test (`test_xdc_003_ro_crossing_constraint`) |
| XDC-004 | RW/WO Crossing Constraint | Every non-packed RW/WO register produces exactly one `set_false_path` from its internal AXI-domain storage cell `<name>_reg` (`get_cells`) to its first synchronizer stage `<name>_sync0` only (`get_cells`). | Python Unit Test (`test_xdc_004_rw_wo_crossing_constraint`) |
| XDC-005 | Packed Field Crossing Constraints | Each packed RO field produces one crossing constraint (`-to <reg>_<field>_sync0`, no `-from` side); all writable fields of a packed register share one crossing constraint on the shared storage word (`<reg>_reg` -> `<reg>_reg_sync0`), not one per field. | Python Unit Test (`test_xdc_005_packed_field_constraints`) |
| XDC-006 | Strobe Toggle Crossing Constraint | Each `_rd_strobe`/`_wr_strobe` with CDC enabled produces one crossing constraint on its toggle synchronizer (`<name>_rd/wr_toggle` -> `<name>_rd/wr_toggle_sync0`, both `get_cells`). The regenerated pulse on the actual strobe port is never constrained - it is a normal, fully-synchronized module_clk-domain signal. | Python Unit Test (`test_xdc_006_strobe_toggle_crossing`) |
| XDC-007 | Vector Cell Coverage | Every cell filter matches both the scalar flip-flop (`<sig>_reg`) and the vector bit flip-flops (`<sig>_reg[*]`) inferred for a signal, so scalar and vector registers are covered. | Python Unit Test (`test_xdc_007_vector_cell_coverage`) |
| XDC-008 | AXI Port Exclusion | No false-path constraint may target the AXI4-Lite bus pins (`axi_*`). | Python Unit Test (`test_xdc_008_axi_port_exclusion`) |
| XDC-009 | CDC-Disabled Modules Produce No File | A module with CDC disabled has no internal synchronizer to scope a false path to (any crossing, if it exists, happens entirely in logic Axion-HDL cannot see) - no `.xdc` file is generated for it. | Python Unit Test (`test_xdc_009_cdc_disabled_no_file`) |
| XDC-010 | Explicit Opt-In | `--xdc` alone must generate only XDC output (no implicit `--all` fallback), and `--all` must not emit XDC files. | Python Unit Test (`test_xdc_010_explicit_opt_in`) |
| XDC-011 | Input Format Independence | XDC generation must work for modules parsed from any supported input format (VHDL annotations, YAML, etc.). | Python Unit Test (`test_xdc_011_input_format_independence`) |
| XDC-012 | API Safety | `AxionHDL.generate_xdc()` must return False when called before `analyze()` and True after successful generation. | Python Unit Test (`test_xdc_012_api_safety`) |
| XDC-013 | Stage-Count Independence | Constraints always target `<name>_sync0` (the first synchronizer stage) regardless of the configured `CDC_STAGE` value - later stages are same-clock-domain hops that need no exception, so XDC output is identical across different `CDC_STAGE` settings for the same register set. | Python Unit Test (`test_xdc_013_stage_count_independence`) |
| XDC-021 | Vivado-Valid Object Queries | The generated XDC must be accepted by Vivado without errors or critical warnings: no `get_cells -of_objects <cells>` query (Vivado 17-679) and only Tcl commands the XDC reader supports (no `foreach`/`if`/`string`, Designutils 20-1307). Cells are restricted to the register module instances through a `PARENT ==` scope expression built once with `join` from the `REF_NAME`/`ORIG_REF_NAME` lookup, and used by every cell query. | Python Unit Test (`test_xdc_021_vivado_valid_object_queries`), Vivado synthesis (manual) |
| XDC-022 | Inferred Flip-Flop Cell Names | Cell filters name the flip-flops Vivado infers from the HDL signals (`<signal>_reg`, `<signal>_reg[<bit>]`), not the bare HDL signal names. Filter patterns use literal brackets only (Vivado has no character classes such as `[0-9]`), backslash-escaped inside double-quoted filter strings. | Python Unit Test (`test_xdc_022_inferred_cell_names`), Vivado synthesis (manual) |
| XDC-023 | Wide Register Chunk Names | For registers wider than 32 bits the constraint names the signals the selected backend really declares: VHDL 32-bit chunks (`<name>_reg<i>` -> `<name><i>_sync0`, one pair per chunk) or the single full-width SystemVerilog vectors (`<name>_reg` -> `<name>_sync0`). | Python Unit Test (`test_xdc_023_wide_register_chunks`) |

## 22. Bus Selection (BUS)

A register module is generated for one bus protocol: AXI4-Lite (default), APB3, APB4, AHB-Lite, Avalon-MM,
Wishbone B4 classic, Wishbone B4 pipelined or OBI. The register
core is shared; only the bus frontend differs. BUS-001 to BUS-012 and BUS-022 to BUS-024 are generation-level
requirements. BUS-013 to BUS-022 are behavioural requirements that are simulated for every non-AXI bus in both
HDL backends (VHDL with GHDL, SystemVerilog with Verilator) through a common driver API, while a passive protocol
monitor checks the bus rules on every cycle.

| ID | Definition | Acceptance Criteria | Test Method |
|----|------------|---------------------|-------------|
| BUS-001 | Bus Config Parsing | A `bus` key in the `config` block of a YAML, JSON, TOML or XML source (YAML/JSON also at top level) sets `module_data['bus']`. Accepted values are `axi4lite`, `apb3`, `apb4`, `ahblite`, `avalonmm`, `wishbone`, `wishbonepipelined`, `obi`; matching is case-insensitive and ignores `-` and `_`; `apb` means `apb4`, `ahb` means `ahblite`, `avalon` means `avalonmm`, `wishbone_classic` means `wishbone`. | Python Unit Test (`test_bus_001_yaml_config_parsing`, `test_bus_001_yaml_top_level_key`, `test_bus_001_json_config_parsing`, `test_bus_001_toml_config_parsing`, `test_bus_001_xml_config_parsing`) |
| BUS-002 | Bus Annotation Parsing | `BUS=<type>` in a VHDL or SystemVerilog `@axion_def` comment sets `module_data['bus']`. | Python Unit Test (`test_bus_002_vhdl_annotation_parsing`, `test_bus_002_sv_annotation_parsing`) |
| BUS-003 | Default Bus | When no bus is specified, `module_data['bus']` is `axi4lite`. | Python Unit Test (`test_bus_003_default_bus`) |
| BUS-004 | Global Bus Override | The `--bus <type>` CLI option and `AxionHDL.set_bus()` set the bus of every analyzed module, overriding per-module settings. | Python Unit Test (`test_bus_004_cli_override`, `test_bus_004_api_override`) |
| BUS-005 | Invalid Bus Rejected | An unknown bus type is reported with the offending value and the list of supported types: as a parsing error that blocks generation (config key, annotation), as a non-zero exit (`--bus`), or as an exception (`set_bus()`). No HDL file is written. | Python Unit Test (`test_bus_005_invalid_bus_in_config`, `test_bus_005_invalid_bus_in_annotation`, `test_bus_005_invalid_bus_on_cli`, `test_bus_005_invalid_bus_via_api`) |
| BUS-006 | AXI4-Lite Output Unchanged | With the default or explicit `axi4lite` bus, generated VHDL and SystemVerilog are identical to each other and contain the unchanged AXI4-Lite interface and state machine, with no bus-frontend symbols. | Python Unit Test (`test_bus_006_axi_output_unchanged_by_explicit_default`, `test_bus_006_axi_output_has_no_frontend_artifacts`) |
| BUS-007 | Register Ports Bus Independent | Register, strobe and `module_clk` ports (names, directions, types, order) are identical for all bus types of the same module, with and without CDC. | Python Unit Test (`test_bus_007_register_ports_bus_independent`) |
| BUS-008 | Per-Module Independence | Modules with different bus types are generated in the same run, each with only its own bus ports. | Python Unit Test (`test_bus_008_per_module_independence`) |
| BUS-009 | Bus-Agnostic Outputs | C headers and register addresses do not depend on the bus. YAML/JSON/TOML exports carry the `bus` key for non-default buses and re-import to the same bus; exports of AXI4-Lite modules contain no `bus` key. | Python Unit Test (`test_bus_009_c_header_and_addresses_bus_independent`, `test_bus_009_export_round_trip`, `test_bus_009_default_bus_not_exported`) |
| BUS-010 | Documentation Names the Bus | HDL file headers and the Markdown register map name the selected bus protocol. | Python Unit Test (`test_bus_010_headers_and_docs_name_the_bus`) |
| BUS-011 | XDC Per Bus | For every bus the XDC constraint commands are identical (same cells) and every constrained cell exists in the generated VHDL; only comment wording and the bus clock name differ. | Python Unit Test (`test_bus_011_xdc_constraints_bus_independent`, `test_bus_011_xdc_cells_exist_in_generated_vhdl`) |
| BUS-012 | Typed Ports AXI4-Lite Only | `use_axion_types` combined with a non-AXI bus fails generation with an error naming the module, the option and the bus, and writes no file; it keeps working with AXI4-Lite. | Python Unit Test (`test_bus_012_typed_ports_rejected_on_non_axi`, `test_bus_012_typed_ports_still_work_on_axi`) |
| BUS-013 | Access Modes On Every Bus | On every bus: RO registers return the port value and reject writes; RW registers are writable, readable and drive their port; WO registers drive their port and reject reads with zero data; registers reset to their defaults; packed fields, 64-bit and 1-bit registers behave as on AXI4-Lite. | Cocotb (`test_bus_reset_defaults`, `test_bus_ro_read_and_write_protect`, `test_bus_rw_write_read`, `test_bus_wo_write_and_read_protect`, `test_nocdc_reset_defaults`, `test_nocdc_packed_fields`, `test_nocdc_wide_and_narrow_registers`) |
| BUS-014 | Address Mapping And Errors | Registers answer at `BASE_ADDR + offset` only. Accesses to unmapped addresses return the bus error response (Avalon-MM: reads only, see AVALON-005), read zero and have no side effect; a valid transfer directly after an error succeeds. | Cocotb (`test_bus_invalid_address`, `test_nocdc_base_address`) |
| BUS-015 | Byte-Level Writes | Only the selected byte lanes of a register are written (`PSTRB` on APB4, `HSIZE`/`HADDR[1:0]` on AHB-Lite, `byteenable` on Avalon-MM, `SEL_I` on Wishbone, `be` on OBI). APB3 has no byte strobes and writes the full word. | Cocotb (`test_bus_byte_strobes`) |
| BUS-016 | Write Strobe Pulse | `<reg>_wr_strobe` is high for exactly one clock cycle per successful write to that register and never for writes to other registers or rejected writes, including in back-to-back/pipelined traffic. | Cocotb (`test_bus_write_strobe_single_pulse`, `test_nocdc_strobes_in_back_to_back_traffic`) |
| BUS-017 | Write Strobe Data Validity | In the cycle `<reg>_wr_strobe` is high the register port already carries the written value: without CDC, and with CDC for `module_clk` slower and faster than the bus clock. | Cocotb (`test_bus_write_strobe_data_valid_slow_module_clk`, `test_bus_write_strobe_data_valid_fast_module_clk`, `test_nocdc_write_strobe_coincides_with_data`) |
| BUS-018 | Read Strobe Pulse | `<reg>_rd_strobe` is high for exactly one clock cycle per successful read of that register and never for other reads, writes or failed reads. | Cocotb (`test_bus_read_strobe_single_pulse`, `test_nocdc_read_strobe`, `test_nocdc_strobes_in_back_to_back_traffic`) |
| BUS-019 | Randomized Back-To-Back Traffic | 300 randomized back-to-back transfers (valid and invalid reads and writes) match a reference model in read data, error flags and final register outputs. | Cocotb (`test_bus_random_back_to_back`) |
| BUS-020 | Reset | Asserting the bus reset restores all register defaults; the bus is fully functional afterwards. | Cocotb (`test_bus_reset_mid_operation`) |
| BUS-021 | CDC On Every Bus | With CDC enabled, RO values cross from `module_clk` into the bus clock domain and read back stable. | Cocotb (`test_bus_ro_cdc_coherent_after_settle`) |
| BUS-022 | Address Decode Width | Non-AXI modules have an `ADDR_DECODE_WIDTH` generic/parameter (default 32). With the default the full address is compared with `BASE_ADDR + offset`; with a smaller value address bits at and above it are ignored while lower bits are still decoded. | Python Unit Test (`test_bus_022_addr_decode_width_generic`), Cocotb (`test_bus_addr_decode_width`, run with the default and with `ADDR_DECODE_WIDTH=8`) |
| BUS-023 | No AXI Remnants | Non-AXI output contains no `axi_*` identifier and no AXI wording; text from user register descriptions is never reworded. | Python Unit Test (`test_bus_023_no_axi_identifiers_in_non_axi_output`, `test_bus_023_user_descriptions_are_not_reworded`) |
| BUS-024 | Generated HDL Compiles | For every non-AXI bus the generated VHDL analyzes with GHDL (`--std=08`) and the generated SystemVerilog passes Verilator lint (`-Wall`) without warnings, for CDC, packed and wide-register modules. | Python Unit Test (`test_bus_024_vhdl_analyzes_with_ghdl`, `test_bus_024_sv_lints_with_verilator`) |

## 23. APB Protocol (APB)

Applies to modules generated with `bus: apb3` or `bus: apb4`. Port names use the `apb_` prefix.

| ID | Definition | Acceptance Criteria | Test Method |
|----|------------|---------------------|-------------|
| APB-001 | APB4 Port List | The entity/module exposes exactly `apb_pclk`, `apb_presetn`, `apb_paddr[31:0]`, `apb_psel`, `apb_penable`, `apb_pwrite`, `apb_pwdata[31:0]`, `apb_pstrb[3:0]`, `apb_pprot[2:0]`, `apb_prdata[31:0]`, `apb_pready`, `apb_pslverr` as bus ports and no AXI ports. | Python Unit Test (`test_apb_001_apb4_port_list`) |
| APB-002 | APB3 Port List | With `apb3` the bus ports are those of APB-001 without `apb_pstrb` and `apb_pprot`. | Python Unit Test (`test_apb_002_apb3_port_list`) |
| APB-003 | Reset State | During and directly after reset `apb_pready` and `apb_pslverr` are low, and a transfer attempted during reset does not write a register. | Cocotb (`test_apb_003_reset_state`) |
| APB-004 | Write Transfer | A write updates the addressed register exactly once, on the clock edge that ends the access phase. | Cocotb (`test_apb_006_zero_wait_states`, `test_bus_rw_write_read`) |
| APB-005 | Read Transfer | `apb_prdata` carries the register value in the cycle in which `apb_psel`, `apb_penable` and `apb_pready` are high. | Cocotb (`test_apb_006_zero_wait_states`, `test_bus_ro_read_and_write_protect`) |
| APB-006 | Zero Wait States | Every transfer (read, write, failed) completes in the first access-phase cycle. | Cocotb (`test_apb_006_zero_wait_states`) |
| APB-007 | No Action Without PSEL | Activity on the other APB inputs while `apb_psel` is low causes no register write, no strobe and no `apb_pready`. | Cocotb (`test_apb_007_no_action_without_psel`, protocol monitor) |
| APB-008 | PSLVERR On Invalid Address | An access to an unmapped address completes with `apb_pslverr` high. | Cocotb (`test_apb_008_pslverr`) |
| APB-009 | PSLVERR On Access Violation | A write to a read-only register and a read of a write-only register complete with `apb_pslverr` high. | Cocotb (`test_apb_008_pslverr`) |
| APB-010 | PSLVERR Qualification | `apb_pslverr` is only ever high together with `apb_psel`, `apb_penable` and `apb_pready`. | Cocotb (protocol monitor in every test, `test_apb_008_pslverr`) |
| APB-011 | PSTRB Byte Writes | On APB4 only bytes whose `apb_pstrb` bit is set are written; a write with `apb_pstrb = 0` completes without changing the register. | Cocotb (`test_bus_byte_strobes`, `test_apb_011_pstrb_zero_is_noop`) |
| APB-012 | APB3 Full-Word Writes | On APB3 every write updates all four bytes. | Cocotb (`test_bus_byte_strobes` on APB3) |
| APB-013 | Back-To-Back Transfers | Consecutive transfers with `apb_psel` held high and no idle cycle complete correctly, two cycles per transfer. | Cocotb (`test_apb_013_back_to_back`, `test_bus_random_back_to_back`) |
| APB-014 | Clock And Reset Naming | All bus-domain logic, including CDC synchronizers, is clocked by `apb_pclk` and reset by `apb_presetn`. | Python Unit Test (`test_apb_014_clock_reset_naming`) |
| APB-015 | PPROT Ignored | Every `apb_pprot` value yields identical behaviour. | Cocotb (`test_apb_015_pprot_ignored`) |

## 24. AHB-Lite Protocol (AHB)

Applies to modules generated with `bus: ahblite`. Port names use the `ahb_` prefix. `ahb_hready` is the bus-wide
ready input and `ahb_hreadyout` the ready output of the generated slave.

| ID | Definition | Acceptance Criteria | Test Method |
|----|------------|---------------------|-------------|
| AHB-001 | Port List | The entity/module exposes exactly `ahb_hclk`, `ahb_hresetn`, `ahb_hsel`, `ahb_haddr[31:0]`, `ahb_htrans[1:0]`, `ahb_hwrite`, `ahb_hsize[2:0]`, `ahb_hburst[2:0]`, `ahb_hprot[3:0]`, `ahb_hwdata[31:0]`, `ahb_hready`, `ahb_hreadyout`, `ahb_hrdata[31:0]`, `ahb_hresp` as bus ports. | Python Unit Test (`test_ahb_001_port_list`) |
| AHB-002 | Reset State | During and after reset `ahb_hreadyout` is high and `ahb_hresp` is low (OKAY). | Cocotb (`test_ahb_002_reset_state`) |
| AHB-003 | Address Phase Capture | Address and control are captured in the address phase and used in the following data phase, also when the next address phase is already on the bus. | Cocotb (`test_ahb_006_pipelined_transfers`) |
| AHB-004 | IDLE And BUSY Transfers | `IDLE` and `BUSY` transfers get an OKAY response with zero wait states and cause no register access. | Cocotb (`test_ahb_004_idle_busy_ignored`) |
| AHB-005 | Write Data Phase | Write data is taken from `ahb_hwdata` in the data phase of the transfer. | Cocotb (`test_ahb_006_pipelined_transfers`, `test_bus_random_back_to_back`) |
| AHB-006 | Pipelined Transfers | Back-to-back transfers with overlapping address and data phases complete correctly, one cycle per transfer apart from documented stretch cycles. | Cocotb (`test_ahb_006_pipelined_transfers`) |
| AHB-007 | Read After Write | A read whose address phase overlaps the data phase of a write to the same register returns the newly written value. | Cocotb (`test_ahb_007_read_after_write`) |
| AHB-008 | HSIZE Byte Lanes | `ahb_hsize` and `ahb_haddr[1:0]` select the written byte lanes (little-endian) for byte and halfword writes; other bytes and neighbouring registers are unchanged; reads return the full word. | Cocotb (`test_ahb_008_hsize_byte_lanes`, `test_bus_byte_strobes`) |
| AHB-009 | Two-Cycle ERROR Response | An invalid access is answered with `ahb_hresp` high for two cycles, `ahb_hreadyout` low in the first and high in the second; `ahb_hresp` is never high otherwise. Holds whether or not the master cancels the following transfer. | Cocotb (`test_ahb_009_error_response`, protocol monitor in every test) |
| AHB-010 | Errors Have No Side Effect | Transfers answered with ERROR change no register, and the transfer following an ERROR completes normally. | Cocotb (`test_ahb_009_error_response`) |
| AHB-011 | Burst Beats | Burst beats (`NONSEQ` followed by `SEQ`) are handled as individual transfers. | Cocotb (`test_ahb_011_incr_burst`) |
| AHB-012 | HSEL / HREADY Qualification | An address phase with `ahb_hsel` low or `ahb_hready` low is ignored: no write, no strobe, no response. | Cocotb (`test_ahb_012_hsel_hready_qualification`) |
| AHB-013 | Clock And Reset Naming | All bus-domain logic, including CDC synchronizers, is clocked by `ahb_hclk` and reset by `ahb_hresetn`. | Python Unit Test (`test_ahb_013_clock_reset_naming`) |

## 25. Avalon-MM Protocol (AVALON)

Applies to modules generated with `bus: avalonmm`. Port names use the `avs_` prefix; addresses are byte addresses
(in Platform Designer set `addressUnits` to SYMBOLS). The interface uses `waitrequest` and has no
`readdatavalid` and no `writeresponsevalid`.

| ID | Definition | Acceptance Criteria | Test Method |
|----|------------|---------------------|-------------|
| AVALON-001 | Port List | The entity/module exposes exactly `avs_clk`, `avs_reset_n`, `avs_address[31:0]`, `avs_read`, `avs_write`, `avs_writedata[31:0]`, `avs_byteenable[3:0]`, `avs_readdata[31:0]`, `avs_waitrequest`, `avs_response[1:0]` as bus ports. | Python Unit Test (`test_avalon_001_port_list`) |
| AVALON-002 | Reset State | A request during reset writes no register and gets no error response; after reset an idle bus sees `avs_waitrequest` low and `avs_response` OKAY. | Cocotb (`test_avalon_002_reset_state`) |
| AVALON-003 | One Wait State | Every transfer (read, write, failed access) is held by `avs_waitrequest` for exactly one cycle and completes in the next; `avs_readdata` is valid in that cycle. | Cocotb (`test_avalon_003_one_wait_state`, protocol monitor in every test) |
| AVALON-004 | Back-To-Back Transfers | Transfers issued without idle cycles complete correctly, two cycles per transfer. | Cocotb (`test_avalon_004_back_to_back`, `test_bus_random_back_to_back`) |
| AVALON-005 | Read Error Response | A read of an unmapped or write-only address completes with `avs_response` = SLVERROR (`10`) and zero data. Invalid writes complete without an error code (no write response) and change nothing. `avs_response` is OKAY in every other cycle. | Cocotb (`test_avalon_005_read_error_response`, protocol monitor in every test) |
| AVALON-006 | Byteenable | Only bytes whose `avs_byteenable` bit is set are written; `byteenable = 0` changes nothing. | Cocotb (`test_bus_byte_strobes`, `test_avalon_006_byteenable_zero_is_noop`) |
| AVALON-007 | No Action Without Request | Activity on address, data and byteenable while `avs_read` and `avs_write` are low causes no access, no strobe and no `avs_waitrequest`. | Cocotb (`test_avalon_007_no_action_without_request`) |
| AVALON-008 | Clock And Reset Naming | All bus-domain logic, including CDC synchronizers, is clocked by `avs_clk` and reset by the active-low `avs_reset_n`. | Python Unit Test (`test_avalon_008_clock_reset_naming`) |

## 26. Wishbone B4 Protocol (WB)

Applies to modules generated with `bus: wishbone` (B4 classic) or `bus: wishbonepipelined` (B4 pipelined).
Port names use the `wb_` prefix and the `_i`/`_o` suffixes of the specification; `wb_rst_i` is active high;
addresses are byte addresses (`wb_sel_i` selects bytes, 32-bit port, 8-bit granularity).

| ID | Definition | Acceptance Criteria | Test Method |
|----|------------|---------------------|-------------|
| WB-001 | Classic Port List | With `wishbone` the entity/module exposes exactly `wb_clk_i`, `wb_rst_i`, `wb_cyc_i`, `wb_stb_i`, `wb_we_i`, `wb_adr_i[31:0]`, `wb_dat_i[31:0]`, `wb_sel_i[3:0]`, `wb_dat_o[31:0]`, `wb_ack_o`, `wb_err_o` as bus ports. | Python Unit Test (`test_wb_001_classic_port_list`) |
| WB-002 | Pipelined Port List | With `wishbonepipelined` the bus ports are those of WB-001 plus `wb_stall_o`. | Python Unit Test (`test_wb_002_pipelined_port_list`) |
| WB-003 | Reset State | While `wb_rst_i` is high a request is ignored and neither `wb_ack_o` nor `wb_err_o` is asserted. | Cocotb (`test_wb_003_reset_state`) |
| WB-004 | Error Termination | Invalid accesses (unmapped, write to read-only, read of write-only) are terminated with `wb_err_o`, never with `wb_ack_o`, return zero data and have no side effect; `wb_ack_o` and `wb_err_o` are never high together. | Cocotb (`test_wb_004_err_response`, protocol monitor in every test) |
| WB-005 | CYC And STB Qualification | `wb_stb_i` without `wb_cyc_i`, or `wb_cyc_i` without `wb_stb_i`, starts no transfer; terminations are only given inside a bus cycle (classic: only while `wb_cyc_i` and `wb_stb_i` are high). | Cocotb (`test_wb_005_no_action_without_cyc_and_stb`, protocol monitor in every test) |
| WB-006 | Classic Single-Cycle Termination | (classic) Every transfer is terminated in the clock cycle after the one in which it was presented. | Cocotb (`test_wb_006_single_cycle_ack`) |
| WB-007 | Classic Back-To-Back | (classic) Consecutive transfers with `wb_cyc_i`/`wb_stb_i` held high complete correctly, two cycles per transfer. | Cocotb (`test_wb_007_classic_back_to_back`, `test_bus_random_back_to_back`) |
| WB-008 | Byte Select | Only bytes whose `wb_sel_i` bit is set are written; `wb_sel_i = 0` changes nothing. | Cocotb (`test_bus_byte_strobes`, `test_wb_008_sel_zero_is_noop`) |
| WB-009 | Clock And Reset Naming | All bus-domain logic, including CDC synchronizers, is clocked by `wb_clk_i` and reset by `wb_rst_i` (through an internal active-low copy). | Python Unit Test (`test_wb_009_clock_reset_naming`) |
| WB-010 | Pipelined Throughput | (pipelined) A request can be issued every cycle; each is terminated one cycle later, in order, also with random idle cycles between requests. | Cocotb (`test_pipelined_one_request_per_cycle`, `test_pipelined_random_gaps`) |
| WB-011 | Pipelined Read After Write | (pipelined) A read issued in the cycle after a write to the same register returns the newly written value. | Cocotb (`test_pipelined_read_after_write`) |
| WB-012 | STALL Never Asserted | (pipelined) `wb_stall_o` is low in every cycle. | Cocotb (`test_wb_012_stall_never_asserted`) |

## 27. OBI Protocol (OBI)

Applies to modules generated with `bus: obi` (OBI 1.x, as used by the CV32E40P and Ibex cores). Port names use
the `obi_` prefix. Every request, read or write, receives one response.

| ID | Definition | Acceptance Criteria | Test Method |
|----|------------|---------------------|-------------|
| OBI-001 | Port List | The entity/module exposes exactly `obi_clk`, `obi_rst_n`, `obi_req`, `obi_gnt`, `obi_addr[31:0]`, `obi_we`, `obi_be[3:0]`, `obi_wdata[31:0]`, `obi_rvalid`, `obi_rdata[31:0]`, `obi_err` as bus ports. | Python Unit Test (`test_obi_001_port_list`) |
| OBI-002 | Reset State | A request during reset gets no `obi_rvalid` and writes nothing; after reset `obi_gnt` is high. | Cocotb (`test_obi_002_reset_state`) |
| OBI-003 | Throughput And Ordering | `obi_gnt` is always high, so a request can be issued every cycle; each request gets exactly one `obi_rvalid` one cycle later, in order, also with random idle cycles between requests. | Cocotb (`test_pipelined_one_request_per_cycle`, `test_pipelined_random_gaps`) |
| OBI-004 | Write Response | Writes are answered with `obi_rvalid` like reads; `obi_err` is low for valid writes and high for unmapped or read-only targets. `obi_err` is never high without `obi_rvalid`. | Cocotb (`test_obi_004_write_response`, protocol monitor in every test) |
| OBI-005 | Read After Write | A read issued in the cycle after a write to the same register returns the newly written value. | Cocotb (`test_pipelined_read_after_write`) |
| OBI-006 | No Response Without Request | Activity on the other inputs while `obi_req` is low causes no response and no access. | Cocotb (`test_obi_006_no_response_without_req`) |
| OBI-007 | Byte Enables | Only bytes whose `obi_be` bit is set are written; `be = 0` changes nothing. | Cocotb (`test_bus_byte_strobes`, `test_obi_007_be_zero_is_noop`) |
| OBI-008 | Clock And Reset Naming | All bus-domain logic, including CDC synchronizers, is clocked by `obi_clk` and reset by `obi_rst_n`. | Python Unit Test (`test_obi_008_clock_reset_naming`) |
