"""
VHDL Generator Module for Axion HDL

This module generates VHDL register interface modules from parsed data.
Uses axion_hdl for reusable utilities.

Features:
- Proper access control with SLVERR responses
- Correct continuous assignment syntax for RO registers
- Address decoding with hex values
- Byte-level write strobe support (wstrb)
"""

import os
import re
import sys
from typing import Dict, List, Optional

# Import from axion_hdl (unified package)
from axion_hdl import bus_interfaces
from axion_hdl.code_formatter import CodeFormatter


class VHDLGenerator:
    """Generator for creating AXI register interface VHDL modules."""
    
    def __init__(self, output_dir: str):
        self.output_dir = output_dir
        self.formatter = CodeFormatter()
    
    @staticmethod
    def _signal_type_to_vhdl(signal_type: str) -> str:
        """
        Convert internal signal type format to VHDL type.

        Supported input formats:
            '[31:0]'                          (VHDL-annotation path)
            'std_logic_vector(31 downto 0)'   (YAML-input path)
            'std_logic'                       (1-bit)

        Returns:
            VHDL type string like "std_logic_vector(31 downto 0)" or "std_logic"
        """
        import re
        # Already a valid VHDL type — return as-is
        if signal_type.startswith('std_logic_vector(') or signal_type.strip() == 'std_logic':
            return signal_type
        # Bracket format [high:low] → convert
        match = re.match(r'\[(\d+):(\d+)\]', signal_type)
        if match:
            high = int(match.group(1))
            low = int(match.group(2))
            if high == 0 and low == 0:
                return "std_logic"
            return f"std_logic_vector({high} downto {low})"
        return "std_logic_vector(31 downto 0)"
    
    @staticmethod
    def _parse_signal_bounds(signal_type: str):
        """
        Parse a signal type into (high, low) bit bounds.

        Supported formats:
            '[31:0]'                          (VHDL-annotation path)
            'std_logic_vector(31 downto 0)'   (YAML/JSON/TOML/XML input path)
            'std_logic'                       (1-bit)

        Returns:
            Tuple (high, low) or None if the format is not recognized
        """
        import re
        match = re.match(r'\[(\d+):(\d+)\]', signal_type)
        if match:
            return int(match.group(1)), int(match.group(2))
        match = re.match(r'std_logic_vector\((\d+)\s+downto\s+(\d+)\)', signal_type)
        if match:
            return int(match.group(1)), int(match.group(2))
        if signal_type.strip() == 'std_logic':
            return 0, 0
        return None

    @staticmethod
    def _get_signal_width(signal_type: str) -> int:
        """
        Get the width of a signal from its type.

        Returns:
            Width in bits (defaults to 32 for unrecognized formats)
        """
        bounds = VHDLGenerator._parse_signal_bounds(signal_type)
        if bounds is not None:
            return bounds[0] - bounds[1] + 1
        return 32
    
    @staticmethod
    def _expand_to_32bit(signal_name: str, signal_type: str) -> str:
        """
        Generate VHDL expression to expand a signal to 32-bit for internal register.
        
        Args:
            signal_name: Name of the source signal
            signal_type: Internal format like "[31:0]", "[5:0]", "[0:0]"
            
        Returns:
            VHDL expression for 32-bit value
            
        Examples:
            For std_logic:       '(31 downto 1 => '0') & signal_name'
            For 6-bit vector:    '(31 downto 6 => '0') & signal_name'
            For 32-bit:          'signal_name'
            For >32-bit:         'signal_name(31 downto 0)' (first 32 bits only)
        """
        bounds = VHDLGenerator._parse_signal_bounds(signal_type)
        if bounds is not None:
            high, low = bounds
            width = high - low + 1

            if width > 32:
                # For signals wider than 32 bits, take only the first 32 bits
                return f"{signal_name}(31 downto 0)"
            elif width == 32:
                return signal_name
            elif width == 1:  # std_logic
                return f"(31 downto 1 => '0') & {signal_name}"
            else:
                return f"(31 downto {width} => '0') & {signal_name}"
        return signal_name
    
    @staticmethod
    def _slice_from_32bit(signal_name: str, signal_type: str) -> str:
        """
        Generate VHDL expression to slice from 32-bit register to actual width.
        
        Args:
            signal_name: Name of the 32-bit source register
            signal_type: Internal format like "[31:0]", "[5:0]", "[0:0]"
            
        Returns:
            VHDL expression with proper slicing
            
        Examples:
            For std_logic:       'signal_name(0)'
            For 6-bit vector:    'signal_name(5 downto 0)'
            For 32-bit:          'signal_name'
            For >32-bit:         'signal_name' (only 32 bits available)
        """
        bounds = VHDLGenerator._parse_signal_bounds(signal_type)
        if bounds is not None:
            high, low = bounds
            width = high - low + 1

            if width > 32:
                # For signals wider than 32 bits, only first 32 bits are in the register
                # Return full 32-bit register value
                return signal_name
            elif width == 32:
                return signal_name
            elif width == 1:  # std_logic
                return f"{signal_name}(0)"
            else:
                return f"{signal_name}({high} downto {low})"
        return signal_name
    
    @staticmethod
    def _get_num_regs(signal_type: str) -> int:
        """
        Get number of 32-bit registers needed for a signal.
        
        Args:
            signal_type: Internal format like "[31:0]", "[63:0]" or
                         "std_logic_vector(63 downto 0)"

        Returns:
            Number of 32-bit registers needed
        """
        bounds = VHDLGenerator._parse_signal_bounds(signal_type)
        if bounds is not None:
            width = bounds[0] - bounds[1] + 1
            return (width + 31) // 32
        return 1

    @staticmethod
    def _packed_ro_fields(packed_reg: Dict) -> List[Dict]:
        """Return the RO fields of a packed register (inputs from module domain)."""
        return [f for f in packed_reg.get('fields', []) if f['access_mode'] == 'RO']

    @staticmethod
    def _packed_has_writable_fields(packed_reg: Dict) -> bool:
        """True if the packed register has RW/WO fields (outputs to module domain)."""
        return any(f['access_mode'] in ('RW', 'WO') for f in packed_reg.get('fields', []))

    @staticmethod
    def _get_strobe_cdc_names(module_data: Dict):
        """
        Collect the base names of every read/write strobe that needs CDC.

        Strobes are always generated in the axi_aclk domain (decoded from
        the AXI state machine) and always cross into module_clk when CDC is
        enabled, regardless of the parent register's own access mode.
        Returns (rd_names, wr_names) using the same base name as the
        `<name>_rd_strobe`/`<name>_wr_strobe` port.
        """
        rd_names = []
        wr_names = []
        for reg in module_data['registers']:
            if reg.get('is_packed'):
                continue
            if reg.get('read_strobe'):
                rd_names.append(reg['signal_name'])
            if reg.get('write_strobe'):
                wr_names.append(reg['signal_name'])
        for pr in module_data.get('packed_registers', []):
            if pr.get('read_strobe'):
                rd_names.append(pr['reg_name'])
            if pr.get('write_strobe'):
                wr_names.append(pr['reg_name'])
        return rd_names, wr_names

    @staticmethod
    def _field_type(field: Dict) -> str:
        """VHDL type of a packed register field."""
        width = field['bit_high'] - field['bit_low'] + 1
        return "std_logic" if width == 1 else f"std_logic_vector({width - 1} downto 0)"
        
    @staticmethod
    def _sanitize_vhdl_identifier(name: str) -> str:
        """Return a valid VHDL basic identifier: letters/digits/single underscores, starts with letter."""
        sanitized = re.sub(r'[^A-Za-z0-9_]', '_', name)
        sanitized = re.sub(r'_+', '_', sanitized)
        sanitized = sanitized.strip('_')
        if not sanitized:
            sanitized = 'v'
        if sanitized[0].isdigit():
            sanitized = 'v_' + sanitized
        return sanitized

    def generate_module(self, module_data: Dict) -> str:
        """
        Generate VHDL register module for a parsed module.

        When the module has enum fields, also generates the companion
        _regs_pkg.vhd so the `use work.<module>_regs_pkg.all;` clause
        added to the entity header is always resolvable.

        Args:
            module_data: Parsed module dictionary

        Returns:
            Path to generated file
        """
        effective_name = module_data.get('_effective_name')
        if effective_name:
            module_data = dict(module_data)
            module_data['name'] = self._sanitize_vhdl_identifier(
                os.path.basename(effective_name)
            )

        module_name = module_data['name']
        output_filename = f"{module_name}_axion_reg.vhd"
        output_path = os.path.join(self.output_dir, output_filename)

        vhdl_code = self._generate_vhdl_code(module_data)

        os.makedirs(self.output_dir, exist_ok=True)
        with open(output_path, 'w', encoding='utf-8') as f:
            f.write(vhdl_code)

        # Always co-generate the package when enum fields exist so the
        # `use work.<module>_regs_pkg.all;` in the entity header is satisfied.
        if self._has_enum_fields(module_data):
            self.generate_vhdl_pkg(module_data)

        return output_path

    def generate_vhdl_pkg(self, module_data: Dict) -> Optional[str]:
        """
        Generate a VHDL constants package for enumerated field values.

        Generates <module>_regs_pkg.vhd if any packed register field has enum_values.

        Args:
            module_data: Parsed module dictionary

        Returns:
            Path to generated package file, or None if no enum_values present
        """
        module_name = module_data.get('_effective_name', module_data['name'])

        # Collect all registers/fields with enum_values
        enum_fields = []
        for reg in module_data.get('registers', []):
            reg_name = reg.get('reg_name', reg.get('signal_name', ''))
            if reg.get('is_packed'):
                for field in reg.get('fields', []):
                    if field.get('enum_values'):
                        enum_fields.append((reg_name, field))
            elif reg.get('enum_values'):
                synthetic = {
                    'name': reg_name,
                    'width': reg.get('signal_width', reg.get('width', 32)),
                    'enum_values': reg['enum_values'],
                }
                enum_fields.append((reg_name, synthetic))

        if not enum_fields:
            return None

        output_filename = f"{module_name}_regs_pkg.vhd"
        output_path = os.path.join(self.output_dir, output_filename)

        lines = [
            f"-- Package: {module_name}_regs_pkg",
            f"-- Enumerated constants for {module_name} register fields",
            "",
            "library ieee;",
            "use ieee.std_logic_1164.all;",
            "",
            f"package {module_name}_regs_pkg is",
            "",
        ]

        for reg_name, field in enum_fields:
            width = int(field.get('width', 1))
            field_name = field['name']
            enum_dict = field['enum_values']
            lines.append(f"    -- {reg_name}.{field_name} enumerated values")
            for val, name in sorted(enum_dict.items()):
                safe_reg = self._sanitize_vhdl_identifier(reg_name).upper()
                safe_field = self._sanitize_vhdl_identifier(field_name).upper()
                safe_name = self._sanitize_vhdl_identifier(name).upper()
                const_name = f"C_{safe_reg}_{safe_field}_{safe_name}"
                if width == 1:
                    bit_literal = f"'{val}'"
                    lines.append(f"    constant {const_name} : std_logic := {bit_literal};")
                else:
                    bin_literal = format(int(val), f'0{width}b')
                    lines.append(
                        f"    constant {const_name} : std_logic_vector({width - 1} downto 0) "
                        f":= \"{bin_literal}\";"
                    )
            lines.append("")

        lines.extend([
            f"end package {module_name}_regs_pkg;",
            "",
        ])

        os.makedirs(self.output_dir, exist_ok=True)
        with open(output_path, 'w', encoding='utf-8') as f:
            f.write('\n'.join(lines))

        return output_path

    def _generate_vhdl_code(self, module_data: Dict) -> str:
        """Generate complete VHDL code for register module."""
        bus = bus_interfaces.check_module_bus(module_data)
        lines = []
        
        # Header
        lines.extend(self._generate_header(module_data))
        
        # Entity
        lines.extend(self._generate_entity(module_data))
        
        # Architecture
        lines.extend(self._generate_architecture(module_data))

        code = '\n'.join(lines)
        if bus != 'axi4lite':
            # The shared register core is written with the AXI clock/reset
            # names; rename them for the selected bus.
            code = bus_interfaces.retarget_core_text(code, bus, '--')
        return code
    
    def _has_enum_fields(self, module_data: Dict) -> bool:
        """Return True if any register or packed field has enum_values defined."""
        for reg in module_data.get('registers', []):
            if reg.get('enum_values'):
                return True
            if reg.get('is_packed'):
                for field in reg.get('fields', []):
                    if field.get('enum_values'):
                        return True
        return False

    def _generate_header(self, module_data: Dict) -> List[str]:
        """Generate file header using common formatter."""
        bus = bus_interfaces.get_bus(module_data)
        header = self.formatter.format_vhdl_header(
            filename=f"{module_data['name']}_axion_reg.vhd",
            description=(
                "AXI Register Interface Module" if bus == 'axi4lite'
                else f"{bus_interfaces.bus_display_name(bus)} Register Interface Module"
            ),
            additional_info=[
                f"Module: {module_data['name']}",
                f"Source: {os.path.basename(module_data['file'])}",
                "Author: bugratufan"
            ]
        ) + [
            "",
            "library ieee;",
            "use ieee.std_logic_1164.all;",
            "use ieee.numeric_std.all;",
        ]

        if self._has_enum_fields(module_data):
            header.append(f"use work.{module_data['name']}_regs_pkg.all;")

        if module_data.get('use_axion_types', False):
            header.append("use work.axion_common_pkg.all;")

        header.append("")
        return header
    
    def _generate_entity(self, module_data: Dict) -> List[str]:
        """Generate entity declaration."""
        base_addr = module_data.get('base_address', 0)
        use_axion_types = module_data.get('use_axion_types', False)
        has_more = module_data['cdc_enabled'] or module_data['registers'] or module_data.get('packed_registers', [])

        lines = [
            f"entity {module_data['name']}_axion_reg is",
            "    generic (",
            f"        BASE_ADDR : std_logic_vector(31 downto 0) := x\"{base_addr:08X}\"",
            "    );",
            "    port (",
            "        -- AXI4-Lite Interface",
            "        axi_aclk    : in  std_logic;",
        ]

        if has_more:
            lines.append("        axi_aresetn : in  std_logic;")
        else:
            lines.append("        axi_aresetn : in  std_logic")

        if use_axion_types:
            # Typed record ports from axion_common_pkg
            lines.append("        ")
            lines.append("        -- AXI4-Lite typed record ports (axion_common_pkg)")
            if has_more:
                lines.append("        axi_m2s     : in  t_axi_lite_m2s;")
                lines.append("        axi_s2m     : out t_axi_lite_s2m;")
            else:
                lines.append("        axi_m2s     : in  t_axi_lite_m2s;")
                lines.append("        axi_s2m     : out t_axi_lite_s2m")
        else:
            # Flat individual AXI ports (default)
            lines.extend([
                "        ",
                "        -- AXI Write Address Channel",
                "        axi_awaddr  : in  std_logic_vector(31 downto 0);",
                "        axi_awvalid : in  std_logic;",
                "        axi_awready : out std_logic;",
                "        ",
                "        -- AXI Write Data Channel",
                "        axi_wdata   : in  std_logic_vector(31 downto 0);",
                "        axi_wstrb   : in  std_logic_vector(3 downto 0);",
                "        axi_wvalid  : in  std_logic;",
                "        axi_wready  : out std_logic;",
                "        ",
                "        -- AXI Write Response Channel",
                "        axi_bresp   : out std_logic_vector(1 downto 0);",
                "        axi_bvalid  : out std_logic;",
                "        axi_bready  : in  std_logic;",
                "        ",
                "        -- AXI Read Address Channel",
                "        axi_araddr  : in  std_logic_vector(31 downto 0);",
                "        axi_arvalid : in  std_logic;",
                "        axi_arready : out std_logic;",
                "        ",
                "        -- AXI Read Data Channel",
                "        axi_rdata   : out std_logic_vector(31 downto 0);",
                "        axi_rresp   : out std_logic_vector(1 downto 0);",
                "        axi_rvalid  : out std_logic;",
            ])
            if has_more:
                lines.append("        axi_rready  : in  std_logic;")
            else:
                lines.append("        axi_rready  : in  std_logic")

        bus = bus_interfaces.get_bus(module_data)
        if bus != 'axi4lite':
            # Non-AXI buses: the bus frontend supplies generics and bus ports
            lines = bus_interfaces.vhdl_entity_head(
                module_data['name'], base_addr, bus, bool(has_more))
        
        # Add module clock if CDC enabled
        if module_data['cdc_enabled']:
            lines.extend([
                "        ",
                "        -- Module Clock (for CDC)",
            ])
            # Check if registers follow
            if module_data['registers']:
                lines.append("        module_clk  : in  std_logic;")
            else:
                lines.append("        module_clk  : in  std_logic")
        
        # Add register signals
        if module_data['registers']:
            lines.extend([
                "        ",
                "        -- Register Signals",
            ])
            
            # Build list of all port lines first
            port_lines = []
            for i, reg in enumerate(module_data['registers']):
                # Skip packed registers (handled separately)
                if reg.get('is_packed'):
                    continue
                    
                # Use actual signal type from parsed data
                signal_type = self._signal_type_to_vhdl(reg['signal_type'])
                
                # Port direction based on access mode:
                # RO: in (module provides value, AXI reads)
                # WO: out (AXI writes, module reads)
                # RW: out (AXI writes/reads, module reads)
                if reg['access_mode'] == 'RO':
                    port_dir = "in "
                else:  # WO or RW
                    port_dir = "out"
                
                # Get description if available
                description = reg.get('description', '')
                desc_comment = f"  -- {description}" if description else ""
                
                port_lines.append(f"        {reg['signal_name']} : {port_dir} {signal_type}{desc_comment}")
                
                # Read strobe (always out)
                if reg['read_strobe']:
                    port_lines.append(f"        {reg['signal_name']}_rd_strobe : out std_logic")
                
                # Write strobe (always out)
                if reg['write_strobe']:
                    port_lines.append(f"        {reg['signal_name']}_wr_strobe : out std_logic")
            
            # Add proper separators
            for i, line in enumerate(port_lines):
                # Check if line has a description comment
                if '  -- ' in line:
                    # Split into signal part and comment part
                    signal_part, comment_part = line.split('  -- ', 1)
                    has_packed = len(module_data.get('packed_registers', [])) > 0
                    if i < len(port_lines) - 1 or has_packed:
                        lines.append(f"{signal_part};  -- {comment_part}")
                    else:
                        lines.append(f"{signal_part}  -- {comment_part}")  # Last line, no semicolon
                else:
                    has_packed = len(module_data.get('packed_registers', [])) > 0
                    if i < len(port_lines) - 1 or has_packed:
                        lines.append(line + ";")
                    else:
                        lines.append(line)  # Last line, no semicolon
        
        # Add packed register (subregister) field signals  
        packed_registers = module_data.get('packed_registers', [])
        if packed_registers:
            lines.extend([
                "        ",
                "        -- Packed Register Fields (Subregisters)",
                "        -- Also includes aggregated strobe signals for parent registers",
            ])
            
            packed_port_lines = []
            for packed_reg in packed_registers:
                # Add parent register strobes if enabled (aggregated from fields)
                if packed_reg.get('read_strobe'):
                    packed_port_lines.append(f"        {packed_reg['reg_name']}_rd_strobe : out std_logic")
                if packed_reg.get('write_strobe'):
                    packed_port_lines.append(f"        {packed_reg['reg_name']}_wr_strobe : out std_logic")

                for field in packed_reg.get('fields', []):
                    # Convert field signal type to VHDL
                    signal_type = self._signal_type_to_vhdl(field['signal_type'])

                    # Port direction based on access mode
                    if field['access_mode'] == 'RO':
                        port_dir = "in "
                    else:
                        port_dir = "out"

                    desc = field.get('description', '')
                    enum_dict = field.get('enum_values')
                    if enum_dict:
                        enum_str = ', '.join(f"{n}={v}" for v, n in sorted(enum_dict.items()))
                        desc = f"{desc} ({enum_str})" if desc else enum_str
                    desc_comment = f"  -- {desc}" if desc else ""
                    # User requested <reg_name>_<field_name> format
                    sig_name = f"{packed_reg['reg_name']}_{field['name']}"
                    packed_port_lines.append(f"        {sig_name} : {port_dir} {signal_type}{desc_comment}")
            
            for i, line in enumerate(packed_port_lines):
                if '  -- ' in line:
                    signal_part, comment_part = line.split('  -- ', 1)
                    if i < len(packed_port_lines) - 1:
                        lines.append(f"{signal_part};  -- {comment_part}")
                    else:
                        lines.append(f"{signal_part}  -- {comment_part}")
                else:
                    if i < len(packed_port_lines) - 1:
                        lines.append(line + ";")
                    else:
                        lines.append(line)
                    
        lines.extend([
            "    );",
            f"end entity {module_data['name']}_axion_reg;",
            ""
        ])
        
        return lines
    
    def _generate_architecture(self, module_data: Dict) -> List[str]:
        """Generate architecture body with full AXI4-Lite protocol compliance."""
        use_axion_types = module_data.get('use_axion_types', False)
        bus = bus_interfaces.get_bus(module_data)
        if bus == 'axi4lite':
            # Bus-specific hooks into the bus-neutral register core
            frontend_decl = [
                "    -- AXI4-Lite Compliant State Machine",
                "    -- Supports independent address and data channels per AXI-LITE-005",
                "    type axi_state_type is (IDLE, WR_WAIT_ADDR, WR_WAIT_DATA, WR_DO_WRITE, WR_RESP, RD_ADDR, RD_DATA);",
                "    signal axi_state : axi_state_type;",
            ]
            wr_dec_addr = "axi_awaddr"       # address decoded for write validity
            rd_dec_addr = "axi_araddr"       # address decoded for read validity
            wr_strobe_cond = "axi_state = WR_DO_WRITE"
            wr_strobe_addr = "wr_addr_reg"   # address the write strobe belongs to
            rd_strobe_cond = "axi_state = RD_DATA and axi_rready = '1'"
            rdata_assign = "    axi_rdata <= rd_data_reg;"
        else:
            frontend_decl = bus_interfaces.vhdl_declarations(bus)
            wr_dec_addr = "bus_addr"
            rd_dec_addr = "bus_addr"
            wr_strobe_cond = "bus_wr_pulse = '1'"
            wr_strobe_addr = "bus_wr_pulse_addr"
            rd_strobe_cond = "bus_rd_pulse = '1'"
            rdata_assign = bus_interfaces.vhdl_rdata_assignment(bus)
        lines = [
            f"architecture rtl of {module_data['name']}_axion_reg is",
            "    ",
        ] + frontend_decl + [
            "    ",
            "    -- Internal signals for write transaction",
            "    signal wr_addr_reg : std_logic_vector(31 downto 0);",
            "    signal wr_data_reg : std_logic_vector(31 downto 0);",
            "    signal wr_strb_reg : std_logic_vector(3 downto 0);",
            "    ",
            "    -- Internal signals for read transaction",
            "    signal rd_addr_reg : std_logic_vector(31 downto 0);",
            "    signal rd_data_reg : std_logic_vector(31 downto 0);",
            "    ",
            "    -- Access control",
            "    signal wr_access_error : std_logic;",
            "    signal rd_access_error : std_logic;",
            "    signal wr_addr_valid_n : std_logic;  -- Combinational write address invalid flag",
            "    signal rd_addr_valid_n : std_logic;  -- Combinational read address invalid flag",
            "    ",
            "    -- Write trigger signal",
            "    signal do_reg_write : std_logic;",
            "    ",
            "    -- Register storage",
        ]
        
        # Add register storage signals (32-bit chunks for wide signals)
        for reg in module_data['registers']:
            if reg.get('is_packed'):
                continue
            num_regs = self._get_num_regs(reg['signal_type'])
            if num_regs == 1:
                lines.append(f"    signal {reg['signal_name']}_reg : std_logic_vector(31 downto 0) := (others => '0');")
            else:
                for i in range(num_regs):
                    lines.append(f"    signal {reg['signal_name']}_reg{i} : std_logic_vector(31 downto 0) := (others => '0');")
        
        # Add packed register (subregister) storage signals
        packed_registers = module_data.get('packed_registers', [])
        if packed_registers:
            lines.append("    ")
            lines.append("    -- Internal signals for packed registers (storage for RW/WO, combined for RO)")
            for pr in packed_registers:
                lines.append(f"    signal {pr['reg_name']}_reg : std_logic_vector(31 downto 0) := (others => '0'); -- AXI storage (RW/WO bits)")
                lines.append(f"    signal {pr['reg_name']}_val : std_logic_vector(31 downto 0) := (others => '0'); -- Combined read value")
        
        lines.append("    ")
        if module_data['cdc_enabled']:
            cdc_sync_signals = []
            lines.append("    ")
            lines.append(f"    -- CDC synchronizer ({module_data['cdc_stages']} stages)")
            for reg in module_data['registers']:
                if reg.get('is_packed'):
                    continue
                num_regs = self._get_num_regs(reg['signal_type'])
                if num_regs == 1:
                    for stage in range(module_data['cdc_stages']):
                        sig = f"{reg['signal_name']}_sync{stage}"
                        cdc_sync_signals.append(sig)
                        lines.append(f"    signal {sig} : std_logic_vector(31 downto 0) := (others => '0');")
                else:
                    for i in range(num_regs):
                        for stage in range(module_data['cdc_stages']):
                            sig = f"{reg['signal_name']}{i}_sync{stage}"
                            cdc_sync_signals.append(sig)
                            lines.append(f"    signal {sig} : std_logic_vector(31 downto 0) := (others => '0');")
            # Packed register CDC synchronizers:
            #   - one chain per packed register with writable fields (axi_aclk -> module_clk)
            #   - one chain per RO field (module_clk -> axi_aclk)
            for pr in packed_registers:
                if self._packed_has_writable_fields(pr):
                    for stage in range(module_data['cdc_stages']):
                        sig = f"{pr['reg_name']}_reg_sync{stage}"
                        cdc_sync_signals.append(sig)
                        lines.append(f"    signal {sig} : std_logic_vector(31 downto 0) := (others => '0');")
                for f in self._packed_ro_fields(pr):
                    ftype = self._field_type(f)
                    init = "'0'" if ftype == "std_logic" else "(others => '0')"
                    for stage in range(module_data['cdc_stages']):
                        sig = f"{pr['reg_name']}_{f['name']}_sync{stage}"
                        cdc_sync_signals.append(sig)
                        lines.append(f"    signal {sig} : {ftype} := {init};")

            # Strobe pulse CDC: toggle synchronizer (clock-ratio independent).
            # Strobes are single-cycle pulses, so the level-signal N-stage
            # sync above is not safe for them (a fast pulse can be missed by
            # a slower destination clock). Each strobe gets its own toggle
            # flip-flop in axi_aclk, an ASYNC_REG-tagged sync chain into
            # module_clk, and an edge detector that regenerates a clean
            # single-cycle pulse regardless of the module_clk/axi_aclk ratio.
            rd_strobe_names, wr_strobe_names = self._get_strobe_cdc_names(module_data)
            if rd_strobe_names or wr_strobe_names:
                lines.append("    ")
                lines.append("    -- Strobe pulse CDC (toggle synchronizer)")
                for name in rd_strobe_names:
                    lines.append(f"    signal {name}_rd_strobe_int : std_logic;")
                    lines.append(f"    signal {name}_rd_toggle : std_logic := '0';")
                    for stage in range(module_data['cdc_stages']):
                        sig = f"{name}_rd_toggle_sync{stage}"
                        cdc_sync_signals.append(sig)
                        lines.append(f"    signal {sig} : std_logic := '0';")
                    lines.append(f"    signal {name}_rd_toggle_prev : std_logic := '0';")
                for name in wr_strobe_names:
                    lines.append(f"    signal {name}_wr_strobe_int : std_logic;")
                    lines.append(f"    signal {name}_wr_toggle : std_logic := '0';")
                    for stage in range(module_data['cdc_stages']):
                        sig = f"{name}_wr_toggle_sync{stage}"
                        cdc_sync_signals.append(sig)
                        lines.append(f"    signal {sig} : std_logic := '0';")
                    lines.append(f"    signal {name}_wr_toggle_prev : std_logic := '0';")

            if cdc_sync_signals:
                lines.append("    ")
                lines.append("    -- CDC attributes: keep synchronizer flops adjacent, prevent SRL inference")
                lines.append("    attribute ASYNC_REG : string;")
                for sig in cdc_sync_signals:
                    lines.append(f"    attribute ASYNC_REG of {sig} : signal is \"TRUE\";")

        if use_axion_types:
            lines.extend([
                "    ",
                "    -- Intermediate signals unpacked from axi_m2s / axi_s2m record ports",
                "    signal axi_awaddr  : std_logic_vector(31 downto 0);",
                "    signal axi_awvalid : std_logic;",
                "    signal axi_awprot  : std_logic_vector(2 downto 0);",
                "    signal axi_wdata   : std_logic_vector(31 downto 0);",
                "    signal axi_wstrb   : std_logic_vector(3 downto 0);",
                "    signal axi_wvalid  : std_logic;",
                "    signal axi_bready  : std_logic;",
                "    signal axi_araddr  : std_logic_vector(31 downto 0);",
                "    signal axi_arvalid : std_logic;",
                "    signal axi_arprot  : std_logic_vector(2 downto 0);",
                "    signal axi_rready  : std_logic;",
                "    signal axi_awready : std_logic;",
                "    signal axi_wready  : std_logic;",
                "    signal axi_bresp   : std_logic_vector(1 downto 0);",
                "    signal axi_bvalid  : std_logic;",
                "    signal axi_arready : std_logic;",
                "    signal axi_rdata   : std_logic_vector(31 downto 0);",
                "    signal axi_rresp   : std_logic_vector(1 downto 0);",
                "    signal axi_rvalid  : std_logic;",
            ])

        lines.extend([
            "    ",
            "begin",
            "    ",
        ])

        if use_axion_types:
            lines.extend([
                "    -- Unpack AXI M2S record into intermediate signals",
                "    axi_awaddr  <= axi_m2s.awaddr;",
                "    axi_awvalid <= axi_m2s.awvalid;",
                "    axi_awprot  <= axi_m2s.awprot;",
                "    axi_wdata   <= axi_m2s.wdata;",
                "    axi_wstrb   <= axi_m2s.wstrb;",
                "    axi_wvalid  <= axi_m2s.wvalid;",
                "    axi_bready  <= axi_m2s.bready;",
                "    axi_araddr  <= axi_m2s.araddr;",
                "    axi_arvalid <= axi_m2s.arvalid;",
                "    axi_arprot  <= axi_m2s.arprot;",
                "    axi_rready  <= axi_m2s.rready;",
                "    ",
                "    -- Pack intermediate signals into AXI S2M record",
                "    axi_s2m.awready <= axi_awready;",
                "    axi_s2m.wready  <= axi_wready;",
                "    axi_s2m.bresp   <= axi_bresp;",
                "    axi_s2m.bvalid  <= axi_bvalid;",
                "    axi_s2m.arready <= axi_arready;",
                "    axi_s2m.rdata   <= axi_rdata;",
                "    axi_s2m.rresp   <= axi_rresp;",
                "    axi_s2m.rvalid  <= axi_rvalid;",
                "    ",
            ])

        lines.extend([
            "    ---------------------------------------------------------------------------",
            "    -- Packed Register Mapping (Subregister connections)",
            "    ---------------------------------------------------------------------------",
        ])
        
        # Packed Register Mapping (Subregister connections)
        # With CDC enabled:
        #   - RO field values come from their axi_aclk-domain synchronizer chain
        #   - RW/WO field outputs come from the module_clk-domain synchronizer chain
        #   - AXI readback of RW/WO bits still uses the axi_aclk-domain storage
        pr_cdc = module_data['cdc_enabled']
        pr_last = module_data['cdc_stages'] - 1 if pr_cdc else 0
        for pr in packed_registers:
            # Build sensitivity list for the process
            sens_list = [f"{pr['reg_name']}_reg"]
            if pr_cdc and self._packed_has_writable_fields(pr):
                sens_list.append(f"{pr['reg_name']}_reg_sync{pr_last}")
            for f in pr.get('fields', []):
                if f['access_mode'] == 'RO':
                    if pr_cdc:
                        sens_list.append(f"{pr['reg_name']}_{f['name']}_sync{pr_last}")
                    else:
                        sens_list.append(f"{pr['reg_name']}_{f['name']}")

            lines.append(f"    -- Connections for {pr['reg_name']}")
            lines.append(f"    process({', '.join(sens_list)})")
            lines.append("    begin")
            lines.append(f"        {pr['reg_name']}_val <= (others => '0');")
            for f in pr.get('fields', []):
                high = f['bit_high']
                low = f['bit_low']
                sig_name = f"{pr['reg_name']}_{f['name']}"

                if f['access_mode'] == 'RO':
                    # Driven by module input (synchronized to axi_aclk when CDC enabled)
                    ro_src = f"{sig_name}_sync{pr_last}" if pr_cdc else sig_name
                    if high == low:
                        lines.append(f"        {pr['reg_name']}_val({high}) <= {ro_src};")
                    else:
                        lines.append(f"        {pr['reg_name']}_val({high} downto {low}) <= {ro_src};")
                else:
                    # Readback from AXI storage; output synchronized to module_clk when CDC enabled
                    out_src = f"{pr['reg_name']}_reg_sync{pr_last}" if pr_cdc else f"{pr['reg_name']}_reg"
                    if high == low:
                        lines.append(f"        {pr['reg_name']}_val({high}) <= {pr['reg_name']}_reg({high});")
                        lines.append(f"        {sig_name} <= {out_src}({high});")
                    else:
                        lines.append(f"        {pr['reg_name']}_val({high} downto {low}) <= {pr['reg_name']}_reg({high} downto {low});")
                        lines.append(f"        {sig_name} <= {out_src}({high} downto {low});")
            lines.append("    end process;")
            lines.append("    ")

            
        axi_fsm_lines = [
            "    ",
            "    ---------------------------------------------------------------------------",
            "    -- AXI4-Lite Interface State Machine",
            "    -- Full protocol compliance per ARM AMBA AXI4-Lite specification:",
            "    --   - AXI-LITE-001: Safe reset state for all outputs",
            "    --   - AXI-LITE-004: VALID stability until READY",
            "    --   - AXI-LITE-005: Independent write address and data channels",
            "    --   - AXI-LITE-007/008: Correct response timing",
            "    --   - AXI-LITE-016/017: Delayed and early READY handling",
            "    ---------------------------------------------------------------------------",
            "    process(axi_aclk)",
            "    begin",
            "        if rising_edge(axi_aclk) then",
            "            if axi_aresetn = '0' then",
            "                -- AXI-LITE-001: Reset State Requirements",
            "                axi_state <= IDLE;",
            "                axi_awready <= '0';",
            "                axi_wready <= '0';",
            "                axi_bvalid <= '0';",
            "                axi_bresp <= \"00\";",
            "                axi_arready <= '0';",
            "                axi_rvalid <= '0';",
            "                axi_rresp <= \"00\";",
            "                wr_access_error <= '0';",
            "                rd_access_error <= '0';",
            "                do_reg_write <= '0';",
            "            else",
            "                -- Default: clear one-shot signals",
            "                do_reg_write <= '0';",
            "                ",
            "                case axi_state is",
            "                    ------------------------------------",
            "                    -- IDLE: Wait for transaction start",
            "                    ------------------------------------",
            "                    when IDLE =>",
            "                        -- Check for write transaction (address or data can come first)",
            "                        -- AXI-LITE-005: Write Address and Data Independence",
            "                        if axi_awvalid = '1' and axi_wvalid = '1' then",
            "                            -- Both address and data arrived simultaneously",
            "                            axi_awready <= '1';",
            "                            axi_wready <= '1';",
            "                            wr_addr_reg <= axi_awaddr;",
            "                            wr_data_reg <= axi_wdata;",
            "                            wr_strb_reg <= axi_wstrb;",
            "                            wr_access_error <= wr_addr_valid_n;",
            "                            axi_state <= WR_DO_WRITE;",
            "                        elsif axi_awvalid = '1' then",
            "                            -- Address first - wait for data",
            "                            axi_awready <= '1';",
            "                            wr_addr_reg <= axi_awaddr;",
            "                            wr_access_error <= wr_addr_valid_n;",
            "                            axi_state <= WR_WAIT_DATA;",
            "                        elsif axi_wvalid = '1' then",
            "                            -- Data first - wait for address",
            "                            axi_wready <= '1';",
            "                            wr_data_reg <= axi_wdata;",
            "                            wr_strb_reg <= axi_wstrb;",
            "                            axi_state <= WR_WAIT_ADDR;",
            "                        elsif axi_arvalid = '1' then",
            "                            -- Read transaction",
            "                            axi_arready <= '1';",
            "                            rd_addr_reg <= axi_araddr;",
            "                            rd_access_error <= rd_addr_valid_n;",
            "                            axi_state <= RD_ADDR;",
            "                        end if;",
            "                    ",
            "                    ------------------------------------",
            "                    -- WR_WAIT_ADDR: Data received, waiting for address",
            "                    -- AXI-LITE-005: Data-first ordering support",
            "                    ------------------------------------",
            "                    when WR_WAIT_ADDR =>",
            "                        axi_wready <= '0';",
            "                        if axi_awvalid = '1' then",
            "                            axi_awready <= '1';",
            "                            wr_addr_reg <= axi_awaddr;",
            "                            wr_access_error <= wr_addr_valid_n;",
            "                            axi_state <= WR_DO_WRITE;",
            "                        end if;",
            "                    ",
            "                    ------------------------------------",
            "                    -- WR_WAIT_DATA: Address received, waiting for data",
            "                    -- AXI-LITE-005: Address-first ordering support",
            "                    ------------------------------------",
            "                    when WR_WAIT_DATA =>",
            "                        axi_awready <= '0';",
            "                        if axi_wvalid = '1' then",
            "                            axi_wready <= '1';",
            "                            wr_data_reg <= axi_wdata;",
            "                            wr_strb_reg <= axi_wstrb;",
            "                            axi_state <= WR_DO_WRITE;",
            "                        end if;",
            "                    ",
            "                    ------------------------------------",
            "                    -- WR_DO_WRITE: Perform register write",
            "                    ------------------------------------",
            "                    when WR_DO_WRITE =>",
            "                        axi_awready <= '0';",
            "                        axi_wready <= '0';",
            "                        do_reg_write <= '1';  -- Trigger register write",
            "                        axi_state <= WR_RESP;",
            "                        axi_bvalid <= '1';",
            "                        -- AXI-LITE-014: Response Code Compliance",
            "                        if wr_access_error = '1' then",
            "                            axi_bresp <= \"10\"; -- SLVERR",
            "                        else",
            "                            axi_bresp <= \"00\"; -- OKAY",
            "                        end if;",
            "                    ",
            "                    ------------------------------------",
            "                    -- WR_RESP: Wait for response acknowledgment",
            "                    -- AXI-LITE-007: Write Response Timing",
            "                    ------------------------------------",
            "                    when WR_RESP =>",
            "                        -- AXI-LITE-016/017: READY handling (immediate or delayed)",
            "                        if axi_bready = '1' then",
            "                            axi_bvalid <= '0';",
            "                            axi_bresp <= \"00\";",
            "                            axi_state <= IDLE;",
            "                        end if;",
            "                    ",
            "                    ------------------------------------",
            "                    -- RD_ADDR: Read address received",
            "                    ------------------------------------",
            "                    when RD_ADDR =>",
            "                        axi_arready <= '0';",
            "                        axi_state <= RD_DATA;",
            "                        axi_rvalid <= '1';",
            "                        -- AXI-LITE-014: Response Code Compliance",
            "                        if rd_access_error = '1' then",
            "                            axi_rresp <= \"10\"; -- SLVERR",
            "                        else",
            "                            axi_rresp <= \"00\"; -- OKAY",
            "                        end if;",
            "                    ",
            "                    ------------------------------------",
            "                    -- RD_DATA: Output read data",
            "                    -- AXI-LITE-008: Read Response Timing",
            "                    -- AXI-LITE-016/017: READY handling",
            "                    ------------------------------------",
            "                    when RD_DATA =>",
            "                        if axi_rready = '1' then",
            "                            axi_rvalid <= '0';",
            "                            axi_rresp <= \"00\";",
            "                            axi_state <= IDLE;",
            "                        end if;",
            "                end case;",
            "            end if;",
            "        end if;",
            "    end process;",
            "    ",
        ]
        if bus == 'axi4lite':
            lines.extend(axi_fsm_lines)
        else:
            lines.extend(bus_interfaces.vhdl_frontend_logic(bus))
        
        # Generate CDC synchronizer process if CDC is enabled
        if module_data['cdc_enabled']:
            lines.extend(self._generate_cdc_process(module_data))
            lines.extend(self._generate_strobe_cdc_process(module_data))

        # Generate write address valid detection (combinational, uses axi_awaddr)
        lines.extend([
            "    -- Write Address Valid Detection (combinational)",
            f"    process({wr_dec_addr})",
            "    begin",
            "        wr_addr_valid_n <= '1';  -- Default: invalid",
        ])
        
        for reg in module_data['registers']:
            if reg.get('is_packed'):
                continue
            if reg['access_mode'] in ['WO', 'RW']:
                num_regs = self._get_num_regs(reg['signal_type'])
                if num_regs == 1:
                    offset = reg.get("relative_address_int", reg["address_int"] - module_data.get('base_address', 0))
                    lines.append(f"        if unsigned({wr_dec_addr}) = unsigned(BASE_ADDR) + {offset} then")
                    lines.append("            wr_addr_valid_n <= '0';  -- Valid write address")
                    lines.append("        end if;")
                else:
                    # Multi-register signal - add all chunk addresses
                    base_relative = reg.get("relative_address_int", reg["address_int"] - module_data.get('base_address', 0))
                    for i in range(num_regs):
                        offset = base_relative + (i * 4)
                        lines.append(f"        if unsigned({wr_dec_addr}) = unsigned(BASE_ADDR) + {offset} then")
                        lines.append(f"            wr_addr_valid_n <= '0';  -- Valid write address ({reg['signal_name']} reg{i})")
                        lines.append("        end if;")
        
        # Add packed register write address validation
        for packed_reg in module_data.get('packed_registers', []):
            if packed_reg['access_mode'] in ['WO', 'RW']:
                offset = packed_reg.get("relative_address_int", packed_reg["address_int"] - module_data.get('base_address', 0))
                lines.append(f"        if unsigned({wr_dec_addr}) = unsigned(BASE_ADDR) + {offset} then")
                lines.append(f"            wr_addr_valid_n <= '0';  -- Valid write address ({packed_reg['reg_name']} packed)")
                lines.append("        end if;")
        
        lines.extend([
            "    end process;",
            "    ",
        ])
        
        # Generate read address valid detection (combinational, uses axi_araddr)
        lines.extend([
            "    -- Read Address Valid Detection (combinational)",
            f"    process({rd_dec_addr})",
            "    begin",
            "        rd_addr_valid_n <= '1';  -- Default: invalid",
        ])
        
        for reg in module_data['registers']:
            if reg.get('is_packed'):
                continue
            if reg['access_mode'] in ['RO', 'RW']:
                num_regs = self._get_num_regs(reg['signal_type'])
                if num_regs == 1:
                    offset = reg.get("relative_address_int", reg["address_int"] - module_data.get('base_address', 0))
                    lines.append(f"        if unsigned({rd_dec_addr}) = unsigned(BASE_ADDR) + {offset} then")
                    lines.append("            rd_addr_valid_n <= '0';  -- Valid read address")
                    lines.append("        end if;")
                else:
                    # Multi-register signal - add all chunk addresses
                    base_relative = reg.get("relative_address_int", reg["address_int"] - module_data.get('base_address', 0))
                    for i in range(num_regs):
                        offset = base_relative + (i * 4)
                        lines.append(f"        if unsigned({rd_dec_addr}) = unsigned(BASE_ADDR) + {offset} then")
                        lines.append(f"            rd_addr_valid_n <= '0';  -- Valid read address ({reg['signal_name']} reg{i})")
                        lines.append("        end if;")
        
        # Add packed register read address validation
        for packed_reg in module_data.get('packed_registers', []):
            if packed_reg['access_mode'] in ['RO', 'RW']:
                offset = packed_reg.get("relative_address_int", packed_reg["address_int"] - module_data.get('base_address', 0))
                lines.append(f"        if unsigned({rd_dec_addr}) = unsigned(BASE_ADDR) + {offset} then")
                lines.append(f"            rd_addr_valid_n <= '0';  -- Valid read address ({packed_reg['reg_name']} packed)")
                lines.append("        end if;")
        
        lines.extend([
            "    end process;",
            "    ",
        ])
        
        # Register Write Logic - triggered by do_reg_write signal
        lines.extend([
            "    -- Register Write Logic",
            "    -- Write occurs when do_reg_write is asserted (WR_DO_WRITE state)",
            "    process(axi_aclk)",
            "    begin",
            "        if rising_edge(axi_aclk) then",
            "            if axi_aresetn = '0' then",
        ])
        
        # Reset logic for registers - use default_value if specified
        for reg in module_data['registers']:
            if reg.get('is_packed'):
                continue
            if reg['access_mode'] in ['WO', 'RW']:
                num_regs = self._get_num_regs(reg['signal_type'])
                default_val = reg.get('default_value') or 0
                if num_regs == 1:
                    if default_val != 0:
                        lines.append(f"                {reg['signal_name']}_reg <= x\"{default_val:08X}\";")
                    else:
                        lines.append(f"                {reg['signal_name']}_reg <= (others => '0');")
                else:
                    for i in range(num_regs):
                        # For wide signals, split default across chunks
                        chunk_default = (default_val >> (i * 32)) & 0xFFFFFFFF
                        if chunk_default != 0:
                            lines.append(f"                {reg['signal_name']}_reg{i} <= x\"{chunk_default:08X}\";")
                        else:
                            lines.append(f"                {reg['signal_name']}_reg{i} <= (others => '0');")
        
        # Reset logic for packed registers (subregisters)
        for packed_reg in module_data.get('packed_registers', []):
            # Skip RO packed registers in reset logic (they are driven by inputs)
            if packed_reg['access_mode'] == 'RO':
                continue
                
            default_val = packed_reg.get('default_value') or 0
            if default_val != 0:
                lines.append(f"                {packed_reg['reg_name']}_reg <= x\"{default_val:08X}\";  -- Combined default from subregisters")
            else:
                lines.append(f"                {packed_reg['reg_name']}_reg <= (others => '0');")
        
        lines.extend([
            "            else",
            "                if do_reg_write = '1' and wr_access_error = '0' then",
        ])
        
        # Write address decoder with byte-level strobe support
        # Write address decoder with byte-level strobe support
        for reg in module_data['registers']:
            if reg.get('is_packed'):
                continue
            if reg['access_mode'] in ['WO', 'RW']:
                num_regs = self._get_num_regs(reg['signal_type'])
                base_relative = reg.get("relative_address_int", reg["address_int"] - module_data.get('base_address', 0))
                
                for chunk in range(num_regs):
                    offset = base_relative + (chunk * 4)
                    reg_suffix = f"_reg{chunk}" if num_regs > 1 else "_reg"
                    
                    lines.append(f"                    if unsigned(wr_addr_reg) = unsigned(BASE_ADDR) + {offset} then")
                    lines.append("                        -- Byte-level write strobe")
                    lines.append("                        if wr_strb_reg(0) = '1' then")
                    lines.append(f"                            {reg['signal_name']}{reg_suffix}(7 downto 0) <= wr_data_reg(7 downto 0);")
                    lines.append("                        end if;")
                    lines.append("                        if wr_strb_reg(1) = '1' then")
                    lines.append(f"                            {reg['signal_name']}{reg_suffix}(15 downto 8) <= wr_data_reg(15 downto 8);")
                    lines.append("                        end if;")
                    lines.append("                        if wr_strb_reg(2) = '1' then")
                    lines.append(f"                            {reg['signal_name']}{reg_suffix}(23 downto 16) <= wr_data_reg(23 downto 16);")
                    lines.append("                        end if;")
                    lines.append("                        if wr_strb_reg(3) = '1' then")
                    lines.append(f"                            {reg['signal_name']}{reg_suffix}(31 downto 24) <= wr_data_reg(31 downto 24);")
                    lines.append("                        end if;")
                    lines.append("                    end if;")
        
        # Packed register write logic (subregisters)
        for packed_reg in module_data.get('packed_registers', []):
            if packed_reg['access_mode'] in ['WO', 'RW']:
                offset = packed_reg.get("relative_address_int", packed_reg["address_int"] - module_data.get('base_address', 0))
                
                lines.append(f"                    if unsigned(wr_addr_reg) = unsigned(BASE_ADDR) + {offset} then")
                lines.append("                        -- Byte-level write strobe")
                lines.append("                        if wr_strb_reg(0) = '1' then")
                lines.append(f"                            {packed_reg['reg_name']}_reg(7 downto 0) <= wr_data_reg(7 downto 0);")
                lines.append("                        end if;")
                lines.append("                        if wr_strb_reg(1) = '1' then")
                lines.append(f"                            {packed_reg['reg_name']}_reg(15 downto 8) <= wr_data_reg(15 downto 8);")
                lines.append("                        end if;")
                lines.append("                        if wr_strb_reg(2) = '1' then")
                lines.append(f"                            {packed_reg['reg_name']}_reg(23 downto 16) <= wr_data_reg(23 downto 16);")
                lines.append("                        end if;")
                lines.append("                        if wr_strb_reg(3) = '1' then")
                lines.append(f"                            {packed_reg['reg_name']}_reg(31 downto 24) <= wr_data_reg(31 downto 24);")
                lines.append("                        end if;")
                lines.append("                    end if;")
        
        lines.extend([
            "                end if;",
            "            end if;",
            "        end if;",
            "    end process;",
            "    ",
        ])
        
        # Register Read Logic
        lines.extend([
            "    -- Register Read Logic",
            "    process(rd_addr_reg, rd_access_error",
        ])
        
        # Add read sensitivity list
        for reg in module_data['registers']:
            if reg.get('is_packed'):
                continue
            if reg['access_mode'] in ['RO', 'RW']:
                num_regs = self._get_num_regs(reg['signal_type'])
                if num_regs == 1:
                    lines.append(f"        , {reg['signal_name']}_reg")
                else:
                    for i in range(num_regs):
                        lines.append(f"        , {reg['signal_name']}_reg{i}")
        
        # Add packed register to sensitivity list
        for packed_reg in module_data.get('packed_registers', []):
            if packed_reg['access_mode'] in ['RO', 'RW']:
                lines.append(f"        , {packed_reg['reg_name']}_val")
        
        lines.extend([
            "    )",
            "    begin",
            "        rd_data_reg <= (others => '0');",
            "        if rd_access_error = '0' then",
        ])
        
        # Read address decoder
        for reg in module_data['registers']:
            if reg.get('is_packed'):
                continue
            if reg['access_mode'] in ['RO', 'RW']:
                num_regs = self._get_num_regs(reg['signal_type'])
                base_relative = reg.get("relative_address_int", reg["address_int"] - module_data.get('base_address', 0))
                
                for chunk in range(num_regs):
                    offset = base_relative + (chunk * 4)
                    reg_suffix = f"_reg{chunk}" if num_regs > 1 else "_reg"
                    
                    lines.append(f"            if unsigned(rd_addr_reg) = unsigned(BASE_ADDR) + {offset} then")
                    lines.append(f"                rd_data_reg <= {reg['signal_name']}{reg_suffix};")
                    lines.append("            end if;")
        
        # Packed register read address decoder
        for packed_reg in module_data.get('packed_registers', []):
            if packed_reg['access_mode'] in ['RO', 'RW']:
                offset = packed_reg.get("relative_address_int", packed_reg["address_int"] - module_data.get('base_address', 0))
                lines.append(f"            if unsigned(rd_addr_reg) = unsigned(BASE_ADDR) + {offset} then")
                lines.append(f"                rd_data_reg <= {packed_reg['reg_name']}_val;")
                lines.append("            end if;")
        
        lines.extend([
            "        end if;",
            "    end process;",
            "    ",
            rdata_assign,
            "    ",
        ])
        
        cdc_enabled = module_data['cdc_enabled']
        cdc_last_stage = module_data['cdc_stages'] - 1 if cdc_enabled else 0
        
        # Generate signal assignments based on port direction
        for reg in module_data['registers']:
            if reg.get('is_packed'):
                continue
            signal_type = reg['signal_type']
            num_regs = self._get_num_regs(signal_type)
            signal_width = self._get_signal_width(signal_type)
            
            if reg['access_mode'] == 'RO':
                lines.append(f"    -- Read-Only (in port - module provides value, AXI reads): {reg['signal_name']}")
                if reg['read_strobe']:
                    offset = reg.get("relative_address_int", reg["address_int"] - module_data.get('base_address', 0))
                    # Check all address chunks for wide signals
                    addr_checks = []
                    for i in range(num_regs):
                        chunk_offset = offset + (i * 4)
                        addr_checks.append(f"unsigned(rd_addr_reg) = unsigned(BASE_ADDR) + {chunk_offset}")
                    addr_cond = " or ".join(addr_checks)
                    rd_target = f"{reg['signal_name']}_rd_strobe_int" if cdc_enabled else f"{reg['signal_name']}_rd_strobe"
                    if num_regs > 1:
                        lines.append(f"    {rd_target} <= '1' when ({rd_strobe_cond} and ({addr_cond})) else '0';")
                    else:
                        lines.append(f"    {rd_target} <= '1' when ({rd_strobe_cond} and {addr_cond}) else '0';")

                # RO is 'in' port - assign chunks from input to internal registers
                if num_regs == 1:
                    if cdc_enabled:
                        lines.append(f"    {reg['signal_name']}_reg <= {reg['signal_name']}_sync{cdc_last_stage};")
                    else:
                        expanded_input = self._expand_to_32bit(reg['signal_name'], signal_type)
                        lines.append(f"    {reg['signal_name']}_reg <= {expanded_input};")
                else:
                    # Wide signal - assign each 32-bit chunk
                    for i in range(num_regs):
                        start_bit = i * 32
                        end_bit = min((i + 1) * 32 - 1, signal_width - 1)
                        if cdc_enabled:
                            lines.append(f"    {reg['signal_name']}_reg{i} <= {reg['signal_name']}{i}_sync{cdc_last_stage};")
                        else:
                            if end_bit - start_bit + 1 == 32:
                                lines.append(f"    {reg['signal_name']}_reg{i} <= {reg['signal_name']}({end_bit} downto {start_bit});")
                            else:
                                # Last chunk may be smaller than 32 bits
                                remaining_bits = end_bit - start_bit + 1
                                lines.append(f"    {reg['signal_name']}_reg{i} <= (31 downto {remaining_bits} => '0') & {reg['signal_name']}({end_bit} downto {start_bit});")
                                
            elif reg['access_mode'] == 'WO':
                lines.append(f"    -- Write-Only (out port - AXI writes, module reads): {reg['signal_name']}")
                if reg['write_strobe']:
                    offset = reg.get("relative_address_int", reg["address_int"] - module_data.get('base_address', 0))
                    # Check all address chunks for wide signals
                    addr_checks = []
                    for i in range(num_regs):
                        chunk_offset = offset + (i * 4)
                        addr_checks.append(f"unsigned({wr_strobe_addr}) = unsigned(BASE_ADDR) + {chunk_offset}")
                    addr_cond = " or ".join(addr_checks)
                    wr_target = f"{reg['signal_name']}_wr_strobe_int" if cdc_enabled else f"{reg['signal_name']}_wr_strobe"
                    if num_regs > 1:
                        lines.append(f"    {wr_target} <= '1' when ({wr_strobe_cond} and ({addr_cond})) else '0';")
                    else:
                        lines.append(f"    {wr_target} <= '1' when ({wr_strobe_cond} and {addr_cond}) else '0';")

                # WO is 'out' port - concatenate chunks to output
                if num_regs == 1:
                    sliced_reg = self._slice_from_32bit(f"{reg['signal_name']}_reg", signal_type)
                    if cdc_enabled:
                        sliced_sync = self._slice_from_32bit(f"{reg['signal_name']}_sync{cdc_last_stage}", signal_type)
                        lines.append(f"    {reg['signal_name']} <= {sliced_sync};")
                    else:
                        lines.append(f"    {reg['signal_name']} <= {sliced_reg};")
                else:
                    # Wide signal - concatenate all chunks
                    if cdc_enabled:
                        chunks = [f"{reg['signal_name']}{i}_sync{cdc_last_stage}" for i in range(num_regs-1, -1, -1)]
                    else:
                        chunks = [f"{reg['signal_name']}_reg{i}" for i in range(num_regs-1, -1, -1)]
                    
                    # Handle last chunk if it's smaller than 32 bits
                    last_chunk_bits = signal_width - (num_regs - 1) * 32
                    if last_chunk_bits < 32:
                        chunks[0] = f"{chunks[0]}({last_chunk_bits - 1} downto 0)"
                    
                    lines.append(f"    {reg['signal_name']} <= {' & '.join(chunks)};")
                    
            else:  # RW
                lines.append(f"    -- Read-Write (out port - AXI reads/writes, module reads): {reg['signal_name']}")
                offset = reg.get("relative_address_int", reg["address_int"] - module_data.get('base_address', 0))
                if reg['read_strobe']:
                    # Check all address chunks for wide signals
                    addr_checks_rd = []
                    for i in range(num_regs):
                        chunk_offset = offset + (i * 4)
                        addr_checks_rd.append(f"unsigned(rd_addr_reg) = unsigned(BASE_ADDR) + {chunk_offset}")
                    addr_cond_rd = " or ".join(addr_checks_rd)
                    rd_target = f"{reg['signal_name']}_rd_strobe_int" if cdc_enabled else f"{reg['signal_name']}_rd_strobe"
                    if num_regs > 1:
                        lines.append(f"    {rd_target} <= '1' when ({rd_strobe_cond} and ({addr_cond_rd})) else '0';")
                    else:
                        lines.append(f"    {rd_target} <= '1' when ({rd_strobe_cond} and {addr_cond_rd}) else '0';")

                if reg['write_strobe']:
                    # Check all address chunks for wide signals
                    addr_checks_wr = []
                    for i in range(num_regs):
                        chunk_offset = offset + (i * 4)
                        addr_checks_wr.append(f"unsigned({wr_strobe_addr}) = unsigned(BASE_ADDR) + {chunk_offset}")
                    addr_cond_wr = " or ".join(addr_checks_wr)
                    wr_target = f"{reg['signal_name']}_wr_strobe_int" if cdc_enabled else f"{reg['signal_name']}_wr_strobe"
                    if num_regs > 1:
                        lines.append(f"    {wr_target} <= '1' when ({wr_strobe_cond} and ({addr_cond_wr})) else '0';")
                    else:
                        lines.append(f"    {wr_target} <= '1' when ({wr_strobe_cond} and {addr_cond_wr}) else '0';")
                
                # RW is 'out' port - concatenate chunks to output
                if num_regs == 1:
                    sliced_reg = self._slice_from_32bit(f"{reg['signal_name']}_reg", signal_type)
                    if cdc_enabled:
                        sliced_sync = self._slice_from_32bit(f"{reg['signal_name']}_sync{cdc_last_stage}", signal_type)
                        lines.append(f"    {reg['signal_name']} <= {sliced_sync};")
                    else:
                        lines.append(f"    {reg['signal_name']} <= {sliced_reg};")
                else:
                    # Wide signal - concatenate all chunks
                    if cdc_enabled:
                        chunks = [f"{reg['signal_name']}{i}_sync{cdc_last_stage}" for i in range(num_regs-1, -1, -1)]
                    else:
                        chunks = [f"{reg['signal_name']}_reg{i}" for i in range(num_regs-1, -1, -1)]

                    # Handle last chunk if it's smaller than 32 bits
                    last_chunk_bits = signal_width - (num_regs - 1) * 32
                    if last_chunk_bits < 32:
                        chunks[0] = f"{chunks[0]}({last_chunk_bits - 1} downto 0)"

                    lines.append(f"    {reg['signal_name']} <= {' & '.join(chunks)};")

        # Packed register assignments (Strobes + Field Connections)
        for packed_reg in module_data.get('packed_registers', []):
            offset = packed_reg.get("relative_address_int", packed_reg["address_int"] - module_data.get('base_address', 0))
            
            # Strobe logic (Parent level)
            if packed_reg.get('read_strobe'):
                rd_target = f"{packed_reg['reg_name']}_rd_strobe_int" if cdc_enabled else f"{packed_reg['reg_name']}_rd_strobe"
                lines.append(f"    {rd_target} <= '1' when ({rd_strobe_cond} and unsigned(rd_addr_reg) = unsigned(BASE_ADDR) + {offset}) else '0';")
            if packed_reg.get('write_strobe'):
                wr_target = f"{packed_reg['reg_name']}_wr_strobe_int" if cdc_enabled else f"{packed_reg['reg_name']}_wr_strobe"
                lines.append(f"    {wr_target} <= '1' when ({wr_strobe_cond} and unsigned({wr_strobe_addr}) = unsigned(BASE_ADDR) + {offset}) else '0';")
            
            lines.append("    ")
        

        
        lines.extend([
            f"end architecture rtl;",
            ""
        ])
        
        return lines
    
    def _generate_cdc_process(self, module_data: Dict) -> List[str]:
        """Generate CDC synchronization process for cross-domain signals."""
        lines = []
        cdc_stages = module_data['cdc_stages']
        
        lines.extend([
            "    ---------------------------------------------------------------------------",
            f"    -- CDC Synchronizer Process ({cdc_stages}-stage synchronization)",
            "    -- Synchronizes signals between module_clk and axi_aclk domains",
            "    -- RO registers: module_clk -> axi_aclk (input to AXI)",
            "    -- WO/RW registers: axi_aclk -> module_clk (output from AXI)",
            "    ---------------------------------------------------------------------------",
        ])
        
        packed_registers = module_data.get('packed_registers', [])
        # RO fields of packed registers also cross module_clk -> axi_aclk
        packed_ro_fields = [(pr, f) for pr in packed_registers for f in self._packed_ro_fields(pr)]
        # Packed registers with writable fields cross axi_aclk -> module_clk
        packed_writable = [pr for pr in packed_registers if self._packed_has_writable_fields(pr)]

        # Process for RO registers (module_clk -> axi_aclk)
        # These are inputs from module that AXI needs to read
        ro_regs = [reg for reg in module_data['registers'] if reg['access_mode'] == 'RO' and not reg.get('is_packed')]
        if ro_regs or packed_ro_fields:
            lines.extend([
                "    -- CDC: Module clock domain to AXI clock domain (for RO registers)",
                "    process(axi_aclk)",
                "    begin",
                "        if rising_edge(axi_aclk) then",
                "            if axi_aresetn = '0' then",
            ])
            # Reset all sync stages
            for reg in ro_regs:
                num_regs = self._get_num_regs(reg['signal_type'])
                if num_regs == 1:
                    for stage in range(cdc_stages):
                        lines.append(f"                {reg['signal_name']}_sync{stage} <= (others => '0');")
                else:
                    for i in range(num_regs):
                        for stage in range(cdc_stages):
                            lines.append(f"                {reg['signal_name']}{i}_sync{stage} <= (others => '0');")
            for pr, f in packed_ro_fields:
                reset_val = "'0'" if f['bit_high'] == f['bit_low'] else "(others => '0')"
                for stage in range(cdc_stages):
                    lines.append(f"                {pr['reg_name']}_{f['name']}_sync{stage} <= {reset_val};")
            lines.extend([
                "            else",
            ])
            # Synchronization chain
            for reg in ro_regs:
                num_regs = self._get_num_regs(reg['signal_type'])
                signal_width = self._get_signal_width(reg['signal_type'])
                
                if num_regs == 1:
                    lines.append(f"                -- {reg['signal_name']} synchronization chain")
                    expanded_input = self._expand_to_32bit(reg['signal_name'], reg['signal_type'])
                    lines.append(f"                {reg['signal_name']}_sync0 <= {expanded_input};")
                    for stage in range(1, cdc_stages):
                        lines.append(f"                {reg['signal_name']}_sync{stage} <= {reg['signal_name']}_sync{stage-1};")
                else:
                    lines.append(f"                -- {reg['signal_name']} synchronization chain ({num_regs} chunks)")
                    for i in range(num_regs):
                        start_bit = i * 32
                        end_bit = min((i + 1) * 32 - 1, signal_width - 1)
                        chunk_width = end_bit - start_bit + 1
                        
                        if chunk_width == 32:
                            lines.append(f"                {reg['signal_name']}{i}_sync0 <= {reg['signal_name']}({end_bit} downto {start_bit});")
                        else:
                            lines.append(f"                {reg['signal_name']}{i}_sync0 <= (31 downto {chunk_width} => '0') & {reg['signal_name']}({end_bit} downto {start_bit});")
                        
                        for stage in range(1, cdc_stages):
                            lines.append(f"                {reg['signal_name']}{i}_sync{stage} <= {reg['signal_name']}{i}_sync{stage-1};")
            for pr, f in packed_ro_fields:
                sig_name = f"{pr['reg_name']}_{f['name']}"
                lines.append(f"                -- {sig_name} synchronization chain (packed RO field)")
                lines.append(f"                {sig_name}_sync0 <= {sig_name};")
                for stage in range(1, cdc_stages):
                    lines.append(f"                {sig_name}_sync{stage} <= {sig_name}_sync{stage-1};")
            lines.extend([
                "            end if;",
                "        end if;",
                "    end process;",
                "    ",
            ])
        
        # Process for WO/RW registers (axi_aclk -> module_clk)
        # These are outputs from AXI that module needs to read
        wo_rw_regs = [reg for reg in module_data['registers'] if reg['access_mode'] in ['WO', 'RW'] and not reg.get('is_packed')]
        if wo_rw_regs or packed_writable:
            lines.extend([
                "    -- CDC: AXI clock domain to Module clock domain (for WO/RW registers)",
                "    process(module_clk)",
                "    begin",
                "        if rising_edge(module_clk) then",
            ])
            # Synchronization chain (no reset needed for output sync - follows AXI register values)
            for reg in wo_rw_regs:
                num_regs = self._get_num_regs(reg['signal_type'])
                
                if num_regs == 1:
                    lines.append(f"            -- {reg['signal_name']} synchronization chain")
                    lines.append(f"            {reg['signal_name']}_sync0 <= {reg['signal_name']}_reg;")
                    for stage in range(1, cdc_stages):
                        lines.append(f"            {reg['signal_name']}_sync{stage} <= {reg['signal_name']}_sync{stage-1};")
                else:
                    lines.append(f"            -- {reg['signal_name']} synchronization chain ({num_regs} chunks)")
                    for i in range(num_regs):
                        lines.append(f"            {reg['signal_name']}{i}_sync0 <= {reg['signal_name']}_reg{i};")
                        for stage in range(1, cdc_stages):
                            lines.append(f"            {reg['signal_name']}{i}_sync{stage} <= {reg['signal_name']}{i}_sync{stage-1};")
            for pr in packed_writable:
                lines.append(f"            -- {pr['reg_name']} synchronization chain (packed RW/WO fields)")
                lines.append(f"            {pr['reg_name']}_reg_sync0 <= {pr['reg_name']}_reg;")
                for stage in range(1, cdc_stages):
                    lines.append(f"            {pr['reg_name']}_reg_sync{stage} <= {pr['reg_name']}_reg_sync{stage-1};")
            lines.extend([
                "        end if;",
                "    end process;",
                "    ",
            ])

        return lines

    def _generate_strobe_cdc_process(self, module_data: Dict) -> List[str]:
        """
        Generate toggle-synchronizer CDC for read/write strobe pulses.

        Strobes are single-cycle pulses decoded in the axi_aclk domain. The
        plain N-stage level synchronizer used for register data above is
        not safe for them: if module_clk is slower than axi_aclk, a fast
        pulse can be sampled as high for zero destination cycles and missed
        entirely. Each strobe is instead converted to a toggle in axi_aclk,
        resynchronized into module_clk through the same ASYNC_REG-tagged
        chain used for data signals, and turned back into a clean
        single-cycle pulse via edge detection. This works correctly
        regardless of the module_clk/axi_aclk frequency ratio in either
        direction.
        """
        lines = []
        cdc_stages = module_data['cdc_stages']
        rd_names, wr_names = self._get_strobe_cdc_names(module_data)

        if not rd_names and not wr_names:
            return lines

        lines.extend([
            "    ---------------------------------------------------------------------------",
            "    -- Strobe Pulse CDC (toggle synchronizer, clock-ratio independent)",
            "    -- axi_aclk: strobe pulse -> toggle flip-flop",
            "    -- module_clk: toggle sync chain -> edge detect -> regenerated pulse",
            "    ---------------------------------------------------------------------------",
        ])

        # axi_aclk domain: toggle generation
        lines.extend([
            "    -- CDC: strobe toggle generation (axi_aclk domain)",
            "    process(axi_aclk)",
            "    begin",
            "        if rising_edge(axi_aclk) then",
            "            if axi_aresetn = '0' then",
        ])
        for name in rd_names:
            lines.append(f"                {name}_rd_toggle <= '0';")
        for name in wr_names:
            lines.append(f"                {name}_wr_toggle <= '0';")
        lines.append("            else")
        for name in rd_names:
            lines.append(f"                if {name}_rd_strobe_int = '1' then")
            lines.append(f"                    {name}_rd_toggle <= not {name}_rd_toggle;")
            lines.append("                end if;")
        for name in wr_names:
            lines.append(f"                if {name}_wr_strobe_int = '1' then")
            lines.append(f"                    {name}_wr_toggle <= not {name}_wr_toggle;")
            lines.append("                end if;")
        lines.extend([
            "            end if;",
            "        end if;",
            "    end process;",
            "    ",
        ])

        # module_clk domain: resync + edge detect + pulse regeneration
        lines.extend([
            "    -- CDC: strobe toggle resync and pulse regeneration (module_clk domain)",
            "    process(module_clk)",
            "    begin",
            "        if rising_edge(module_clk) then",
        ])
        for name in rd_names:
            lines.append(f"            -- {name}_rd_strobe toggle resync")
            lines.append(f"            {name}_rd_toggle_sync0 <= {name}_rd_toggle;")
            for stage in range(1, cdc_stages):
                lines.append(f"            {name}_rd_toggle_sync{stage} <= {name}_rd_toggle_sync{stage-1};")
            lines.append(f"            {name}_rd_toggle_prev <= {name}_rd_toggle_sync{cdc_stages-1};")
            lines.append(f"            {name}_rd_strobe <= {name}_rd_toggle_sync{cdc_stages-1} xor {name}_rd_toggle_prev;")
        for name in wr_names:
            lines.append(f"            -- {name}_wr_strobe toggle resync")
            lines.append(f"            {name}_wr_toggle_sync0 <= {name}_wr_toggle;")
            for stage in range(1, cdc_stages):
                lines.append(f"            {name}_wr_toggle_sync{stage} <= {name}_wr_toggle_sync{stage-1};")
            lines.append(f"            {name}_wr_toggle_prev <= {name}_wr_toggle_sync{cdc_stages-1};")
            lines.append(f"            {name}_wr_strobe <= {name}_wr_toggle_sync{cdc_stages-1} xor {name}_wr_toggle_prev;")
        lines.extend([
            "        end if;",
            "    end process;",
            "    ",
        ])

        return lines
