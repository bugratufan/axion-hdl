#!/usr/bin/env python3
"""
test_bus_interfaces.py - Bus protocol selection and bus frontend generation tests

Maps to the BUS, APB, AHB, AVALON, WB and OBI requirements in
docs/source/requirements-core.md.
These are the static (generation-level) tests; the behaviour of the generated
bus frontends is verified in simulation by tests/cocotb/test_bus.py and
tests/cocotb/test_bus_nocdc.py.

Requirement <-> test mapping
----------------------------
BUS-001  config key parsing (YAML / JSON / TOML / XML)   TestBusConfigParsing
BUS-002  @axion_def BUS= annotation (VHDL / SV)          TestBusConfigParsing
BUS-003  default bus                                      TestBusConfigParsing
BUS-004  CLI / API override                               TestBusOverride
BUS-005  invalid bus rejected                             TestBusOverride
BUS-006  AXI4-Lite output unchanged                       TestBusGeneration
BUS-007  register ports independent of the bus            TestBusGeneration
BUS-008  per-module independence                          TestBusGeneration
BUS-009  bus-agnostic outputs and export round trip       TestBusOutputs
BUS-010  documentation and file headers name the bus      TestBusOutputs
BUS-011  XDC constraints per bus                          TestBusOutputs
BUS-012  typed ports rejected on non-AXI buses            TestBusOverride
BUS-022  ADDR_DECODE_WIDTH generic / parameter            TestBusGeneration
BUS-023  no AXI identifiers in non-AXI output             TestBusGeneration
BUS-024  generated HDL compiles for every bus             TestBusCompile
APB-001  APB4 port list                                   TestBusPorts
APB-002  APB3 port list                                   TestBusPorts
APB-014  APB clock / reset naming                         TestBusPorts
AHB-001  AHB-Lite port list                               TestBusPorts
AHB-013  AHB-Lite clock / reset naming                    TestBusPorts
"""

import contextlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..'))

from axion_hdl import AxionHDL                                  # noqa: E402
from axion_hdl import bus_interfaces                            # noqa: E402
from axion_hdl.bus_interfaces import BusConfigError             # noqa: E402

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
VHDL_DIR = os.path.join(PROJECT_ROOT, 'tests', 'vhdl')
NON_AXI_BUSES = ('apb3', 'apb4', 'ahblite', 'avalonmm', 'wishbone', 'wishbonepipelined', 'obi')
BUS_PORT_PREFIXES = ('axi_', 'apb_', 'ahb_', 'avs_', 'wb_', 'obi_')

YAML_TEMPLATE = """\
module: {name}
base_addr: "0x2000"
config:
  cdc_en: {cdc}
{bus_line}registers:
  - name: ctrl
    access: RW
    w_strobe: true
    default: "0x10"
  - name: stat
    access: RO
    r_strobe: true
  - name: cmd
    access: WO
  - name: wide
    access: RW
    width: 64
"""


def _quiet(func, *args, **kwargs):
    """Run func with stdout/stderr captured; returns (result, captured_text)."""
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
        result = func(*args, **kwargs)
    return result, buf.getvalue()


class BusTestBase(unittest.TestCase):
    """Temp-dir helpers shared by all bus tests."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix='axion_bus_')
        self.src_dir = os.path.join(self.tmp, 'src')
        self.out_dir = os.path.join(self.tmp, 'out')
        os.makedirs(self.src_dir)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def write_src(self, filename, content):
        path = os.path.join(self.src_dir, filename)
        with open(path, 'w') as f:
            f.write(content)
        return path

    def yaml_src(self, name='busmod', bus=None, cdc=False, top_level=False):
        if bus is None:
            bus_line = ''
        elif top_level:
            bus_line = ''
        else:
            bus_line = f'  bus: {bus}\n'
        text = YAML_TEMPLATE.format(name=name, cdc='true' if cdc else 'false', bus_line=bus_line)
        if bus is not None and top_level:
            text = f'bus: {bus}\n' + text
        return self.write_src(f'{name}.yaml', text)

    def analyze(self, *sources, out_dir=None):
        axion = AxionHDL(output_dir=out_dir or self.out_dir)
        for src in sources:
            axion.add_source(src)
        _quiet(axion.analyze)
        return axion

    def module(self, axion, name=None):
        if name is None:
            self.assertEqual(len(axion.analyzed_modules), 1)
            return axion.analyzed_modules[0]
        return next(m for m in axion.analyzed_modules if m['name'] == name)

    def generate(self, bus=None, cdc=False, name='busmod', out_dir=None):
        """Generate VHDL + SV for the template module; returns (vhdl, sv, axion)."""
        out_dir = out_dir or os.path.join(self.tmp, f'out_{bus or "default"}_{int(cdc)}')
        axion = self.analyze(self.yaml_src(name=name, bus=bus, cdc=cdc), out_dir=out_dir)
        ok_v, _ = _quiet(axion.generate_vhdl)
        ok_s, _ = _quiet(axion.generate_systemverilog)
        self.assertTrue(ok_v and ok_s, f"generation failed for bus {bus}")
        with open(os.path.join(out_dir, f'{name}_axion_reg.vhd')) as f:
            vhdl = f.read()
        with open(os.path.join(out_dir, f'{name}_axion_reg.sv')) as f:
            sv = f.read()
        return vhdl, sv, axion

    @staticmethod
    def vhdl_entity(vhdl):
        return vhdl[vhdl.index('entity '):vhdl.index('end entity') if 'end entity' in vhdl
                    else vhdl.index('architecture ')]

    @staticmethod
    def sv_module_header(sv):
        start = sv.index('module ')
        return sv[start:sv.index(');', start)]

    @staticmethod
    def strip_timestamps(text):
        return re.sub(r'\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}:\d{2}', 'TS', text)


# =============================================================================
# BUS-001 .. BUS-003: configuration parsing
# =============================================================================

class TestBusConfigParsing(BusTestBase):

    def test_bus_001_yaml_config_parsing(self):
        """BUS-001: YAML config 'bus' key selects the module bus (aliases, case-insensitive)"""
        for spelling, expected in (('apb4', 'apb4'), ('APB3', 'apb3'), ('AHB-Lite', 'ahblite'),
                                   ('ahb_lite', 'ahblite'), ('AXI4-Lite', 'axi4lite'),
                                   ('apb', 'apb4'), ('ahb', 'ahblite'),
                                   ('Avalon-MM', 'avalonmm'), ('avalon', 'avalonmm'),
                                   ('Wishbone', 'wishbone'), ('wishbone_classic', 'wishbone'),
                                   ('Wishbone-Pipelined', 'wishbonepipelined'),
                                   ('wb_pipelined', 'wishbonepipelined'), ('OBI', 'obi')):
            with self.subTest(spelling=spelling):
                axion = self.analyze(self.yaml_src(bus=spelling))
                self.assertEqual(self.module(axion)['bus'], expected)

    def test_bus_001_yaml_top_level_key(self):
        """BUS-001: a top-level YAML 'bus' key is accepted when the config block has none"""
        axion = self.analyze(self.yaml_src(bus='apb4', top_level=True))
        self.assertEqual(self.module(axion)['bus'], 'apb4')

    def test_bus_001_json_config_parsing(self):
        """BUS-001: JSON config 'bus' key selects the module bus"""
        data = {
            'module': 'jsonmod', 'base_addr': '0x0000',
            'config': {'cdc_en': False, 'bus': 'ahblite'},
            'registers': [{'name': 'ctrl', 'access': 'RW'}],
        }
        path = self.write_src('jsonmod.json', json.dumps(data))
        axion = self.analyze(path)
        self.assertEqual(self.module(axion)['bus'], 'ahblite')

    def test_bus_001_toml_config_parsing(self):
        """BUS-001: TOML [config] 'bus' key selects the module bus"""
        path = self.write_src('tomlmod.toml', (
            'module = "tomlmod"\nbase_addr = "0x0000"\n\n'
            '[config]\ncdc_en = false\nbus = "apb3"\n\n'
            '[[registers]]\nname = "ctrl"\naccess = "RW"\n'))
        axion = self.analyze(path)
        self.assertEqual(self.module(axion)['bus'], 'apb3')

    def test_bus_001_xml_config_parsing(self):
        """BUS-001: XML <config bus="..."> attribute selects the module bus"""
        path = self.write_src('xmlmod.xml', (
            '<?xml version="1.0"?>\n'
            '<register_map module="xmlmod" base_addr="0x0000">\n'
            '  <config cdc_en="false" bus="apb4"/>\n'
            '  <register name="ctrl" access="RW"/>\n'
            '</register_map>\n'))
        axion = self.analyze(path)
        self.assertEqual(self.module(axion)['bus'], 'apb4')

    def test_bus_002_vhdl_annotation_parsing(self):
        """BUS-002: '@axion_def BUS=<type>' in a VHDL source selects the module bus"""
        path = self.write_src('vhdlmod.vhd', (
            'library ieee;\nuse ieee.std_logic_1164.all;\n'
            '-- @axion_def BASE_ADDR=0x0000 BUS=APB4\n'
            'entity vhdlmod is\nend entity;\n'
            'architecture rtl of vhdlmod is\n'
            '    signal ctrl : std_logic_vector(31 downto 0); -- @axion RW\n'
            'begin\nend architecture;\n'))
        axion = self.analyze(path)
        self.assertEqual(self.module(axion)['bus'], 'apb4')

    def test_bus_002_sv_annotation_parsing(self):
        """BUS-002: '@axion_def BUS=<type>' in a SystemVerilog source selects the module bus"""
        path = self.write_src('svmod.sv', (
            '// @axion_def BASE_ADDR=0x0000 BUS=AHB-LITE\n'
            'module svmod (\n    input logic clk\n);\n'
            '    logic [31:0] ctrl; // @axion RW\n'
            'endmodule\n'))
        axion = self.analyze(path)
        self.assertEqual(self.module(axion)['bus'], 'ahblite')

    def test_bus_003_default_bus(self):
        """BUS-003: without any bus setting the module bus is axi4lite"""
        axion = self.analyze(self.yaml_src(bus=None))
        self.assertEqual(self.module(axion)['bus'], 'axi4lite')
        axion = self.analyze(os.path.join(VHDL_DIR, 'spi_controller.vhd'))
        self.assertEqual(self.module(axion)['bus'], 'axi4lite')
        self.assertEqual(bus_interfaces.normalize_bus(None), 'axi4lite')
        self.assertEqual(bus_interfaces.normalize_bus(''), 'axi4lite')
        self.assertEqual(bus_interfaces.get_bus({}), 'axi4lite')


# =============================================================================
# BUS-004 / BUS-005 / BUS-012: overrides and rejection
# =============================================================================

class TestBusOverride(BusTestBase):

    def _cli(self, *args):
        return subprocess.run(
            [sys.executable, '-m', 'axion_hdl.cli', *args],
            cwd=PROJECT_ROOT, capture_output=True, text=True, timeout=120,
            env=dict(os.environ, PYTHONPATH=PROJECT_ROOT))

    def test_bus_004_api_override(self):
        """BUS-004: AxionHDL.set_bus() overrides the bus of every analyzed module"""
        axion = self.analyze(self.yaml_src(name='m_a', bus='apb3'),
                             self.yaml_src(name='m_b', bus=None))
        axion.set_bus('AHB-Lite')
        self.assertEqual({m['bus'] for m in axion.analyzed_modules}, {'ahblite'})

    def test_bus_004_cli_override(self):
        """BUS-004: '--bus <type>' overrides the per-module bus configuration"""
        src = self.yaml_src(bus='apb3')
        proc = self._cli('-s', src, '-o', self.out_dir, '--vhdl', '--bus', 'ahblite')
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        with open(os.path.join(self.out_dir, 'busmod_axion_reg.vhd')) as f:
            vhdl = f.read()
        self.assertIn('ahb_haddr', vhdl)
        self.assertNotIn('apb_paddr', vhdl)

    def test_bus_005_invalid_bus_in_config(self):
        """BUS-005: an unknown bus in a config block is a parsing error that blocks generation"""
        axion = self.analyze(self.yaml_src(bus='tilelink'))
        mod = self.module(axion)
        msgs = ' '.join(str(e.get('msg', e)) for e in mod.get('parsing_errors', []))
        self.assertIn('tilelink', msgs)
        for supported in bus_interfaces.SUPPORTED_BUSES:
            self.assertIn(supported, msgs)
        ok, _ = _quiet(axion.generate_vhdl)
        self.assertFalse(ok)
        self.assertFalse(os.path.exists(os.path.join(self.out_dir, 'busmod_axion_reg.vhd')))

    def test_bus_005_invalid_bus_in_annotation(self):
        """BUS-005: an unknown '@axion_def BUS=' value is reported as a parsing error"""
        path = self.write_src('badbus.vhd', (
            '-- @axion_def BUS=TILELINK\n'
            'entity badbus is\nend entity;\n'
            'architecture rtl of badbus is\n'
            '    signal ctrl : std_logic_vector(31 downto 0); -- @axion RW\n'
            'begin\nend architecture;\n'))
        axion = self.analyze(path)
        mod = self.module(axion)
        msgs = ' '.join(str(e.get('msg', e)) for e in mod.get('parsing_errors', []))
        self.assertIn('TILELINK', msgs)
        ok, _ = _quiet(axion.generate_vhdl)
        self.assertFalse(ok)

    def test_bus_005_invalid_bus_on_cli(self):
        """BUS-005: '--bus' with an unknown type exits non-zero and lists the valid types"""
        proc = self._cli('-s', self.yaml_src(), '-o', self.out_dir, '--vhdl', '--bus', 'tilelink')
        self.assertNotEqual(proc.returncode, 0)
        text = proc.stdout + proc.stderr
        self.assertIn('tilelink', text)
        self.assertIn('apb4', text)
        self.assertFalse(os.path.exists(os.path.join(self.out_dir, 'busmod_axion_reg.vhd')))

    def test_bus_005_invalid_bus_via_api(self):
        """BUS-005: set_bus() and normalize_bus() raise for an unknown bus type"""
        axion = self.analyze(self.yaml_src())
        with self.assertRaises(BusConfigError):
            axion.set_bus('tilelink')
        with self.assertRaises(ValueError):
            bus_interfaces.normalize_bus('axi5')
        self.assertEqual(self.module(axion)['bus'], 'axi4lite')

    def test_bus_012_typed_ports_rejected_on_non_axi(self):
        """BUS-012: use_axion_types with a non-AXI bus fails generation with a clear error"""
        for bus in NON_AXI_BUSES:
            with self.subTest(bus=bus):
                out_dir = os.path.join(self.tmp, f'typed_{bus}')
                axion = self.analyze(self.yaml_src(bus=bus), out_dir=out_dir)
                self.module(axion)['use_axion_types'] = True
                ok_v, text_v = _quiet(axion.generate_vhdl)
                ok_s, text_s = _quiet(axion.generate_systemverilog)
                self.assertFalse(ok_v)
                self.assertFalse(ok_s)
                self.assertIn('use_axion_types', text_v)
                self.assertIn(bus, text_v)
                self.assertFalse(os.path.exists(os.path.join(out_dir, 'busmod_axion_reg.vhd')))
                self.assertFalse(os.path.exists(os.path.join(out_dir, 'busmod_axion_reg.sv')))

    def test_bus_012_typed_ports_still_work_on_axi(self):
        """BUS-012: use_axion_types keeps working with the default AXI4-Lite bus"""
        axion = self.analyze(self.yaml_src())
        self.module(axion)['use_axion_types'] = True
        ok, _ = _quiet(axion.generate_vhdl)
        self.assertTrue(ok)
        with open(os.path.join(self.out_dir, 'busmod_axion_reg.vhd')) as f:
            self.assertIn('t_axi_lite_m2s', f.read())


# =============================================================================
# APB-001 / APB-002 / APB-014 / AHB-001 / AHB-013: port lists and naming
# =============================================================================

APB3_PORTS = ['apb_pclk', 'apb_presetn', 'apb_paddr', 'apb_psel', 'apb_penable',
              'apb_pwrite', 'apb_pwdata', 'apb_prdata', 'apb_pready', 'apb_pslverr']
APB4_ONLY_PORTS = ['apb_pstrb', 'apb_pprot']
AHB_PORTS = ['ahb_hclk', 'ahb_hresetn', 'ahb_hsel', 'ahb_haddr', 'ahb_htrans',
             'ahb_hwrite', 'ahb_hsize', 'ahb_hburst', 'ahb_hprot', 'ahb_hwdata',
             'ahb_hready', 'ahb_hreadyout', 'ahb_hrdata', 'ahb_hresp']
AVALON_PORTS = ['avs_clk', 'avs_reset_n', 'avs_address', 'avs_read', 'avs_write',
                'avs_writedata', 'avs_byteenable', 'avs_readdata', 'avs_waitrequest',
                'avs_response']
WB_PORTS = ['wb_clk_i', 'wb_rst_i', 'wb_cyc_i', 'wb_stb_i', 'wb_we_i', 'wb_adr_i',
            'wb_dat_i', 'wb_sel_i', 'wb_dat_o', 'wb_ack_o', 'wb_err_o']
OBI_PORTS = ['obi_clk', 'obi_rst_n', 'obi_req', 'obi_gnt', 'obi_addr', 'obi_we', 'obi_be',
             'obi_wdata', 'obi_rvalid', 'obi_rdata', 'obi_err']


class TestBusPorts(BusTestBase):

    def _port_names(self, text):
        return set(re.findall(r'\b((?:apb|ahb|axi|avs|wb|obi)_\w+)\b', text))

    def test_apb_001_apb4_port_list(self):
        """APB-001: APB4 modules expose exactly the APB4 signal set and no AXI ports"""
        vhdl, sv, _ = self.generate(bus='apb4')
        for text in (self.vhdl_entity(vhdl), self.sv_module_header(sv)):
            self.assertEqual(self._port_names(text), set(APB3_PORTS + APB4_ONLY_PORTS))
        entity = self.vhdl_entity(vhdl)
        self.assertRegex(entity, r'apb_paddr\s*:\s*in\s+std_logic_vector\(31 downto 0\)')
        self.assertRegex(entity, r'apb_pstrb\s*:\s*in\s+std_logic_vector\(3 downto 0\)')
        self.assertRegex(entity, r'apb_pprot\s*:\s*in\s+std_logic_vector\(2 downto 0\)')
        self.assertRegex(entity, r'apb_prdata\s*:\s*out\s+std_logic_vector\(31 downto 0\)')
        self.assertRegex(entity, r'apb_pready\s*:\s*out\s+std_logic')
        self.assertRegex(entity, r'apb_pslverr\s*:\s*out\s+std_logic')

    def test_apb_002_apb3_port_list(self):
        """APB-002: APB3 modules have no PSTRB / PPROT ports"""
        vhdl, sv, _ = self.generate(bus='apb3')
        for text in (self.vhdl_entity(vhdl), self.sv_module_header(sv)):
            self.assertEqual(self._port_names(text), set(APB3_PORTS))
        self.assertNotIn('apb_pstrb', vhdl)
        self.assertNotIn('apb_pprot', sv)

    def test_apb_014_clock_reset_naming(self):
        """APB-014: all clocked logic uses apb_pclk / apb_presetn (also with CDC)"""
        for bus in ('apb3', 'apb4'):
            with self.subTest(bus=bus):
                vhdl, sv, _ = self.generate(bus=bus, cdc=True)
                self.assertIn('rising_edge(apb_pclk)', vhdl)
                self.assertIn("apb_presetn = '0'", vhdl)
                self.assertIn('posedge apb_pclk', sv)
                self.assertIn('module_clk', vhdl)

    def test_ahb_001_port_list(self):
        """AHB-001: AHB-Lite modules expose exactly the AHB-Lite slave signal set"""
        vhdl, sv, _ = self.generate(bus='ahblite')
        for text in (self.vhdl_entity(vhdl), self.sv_module_header(sv)):
            self.assertEqual(self._port_names(text), set(AHB_PORTS))
        entity = self.vhdl_entity(vhdl)
        self.assertRegex(entity, r'ahb_htrans\s*:\s*in\s+std_logic_vector\(1 downto 0\)')
        self.assertRegex(entity, r'ahb_hsize\s*:\s*in\s+std_logic_vector\(2 downto 0\)')
        self.assertRegex(entity, r'ahb_hready\s*:\s*in\s+std_logic')
        self.assertRegex(entity, r'ahb_hreadyout\s*:\s*out\s+std_logic')
        self.assertRegex(entity, r'ahb_hresp\s*:\s*out\s+std_logic;')

    def test_ahb_013_clock_reset_naming(self):
        """AHB-013: all clocked logic uses ahb_hclk / ahb_hresetn (also with CDC)"""
        vhdl, sv, _ = self.generate(bus='ahblite', cdc=True)
        self.assertIn('rising_edge(ahb_hclk)', vhdl)
        self.assertIn("ahb_hresetn = '0'", vhdl)
        self.assertIn('posedge ahb_hclk', sv)


    def test_avalon_001_port_list(self):
        """AVALON-001: Avalon-MM modules expose exactly the Avalon-MM slave signal set"""
        vhdl, sv, _ = self.generate(bus='avalonmm')
        for text in (self.vhdl_entity(vhdl), self.sv_module_header(sv)):
            self.assertEqual(self._port_names(text), set(AVALON_PORTS))
        entity = self.vhdl_entity(vhdl)
        self.assertRegex(entity, r'avs_address\s*:\s*in\s+std_logic_vector\(31 downto 0\)')
        self.assertRegex(entity, r'avs_byteenable\s*:\s*in\s+std_logic_vector\(3 downto 0\)')
        self.assertRegex(entity, r'avs_waitrequest\s*:\s*out\s+std_logic')
        self.assertRegex(entity, r'avs_response\s*:\s*out\s+std_logic_vector\(1 downto 0\)')

    def test_avalon_008_clock_reset_naming(self):
        """AVALON-008: all clocked logic uses avs_clk / avs_reset_n (also with CDC)"""
        vhdl, sv, _ = self.generate(bus='avalonmm', cdc=True)
        self.assertIn('rising_edge(avs_clk)', vhdl)
        self.assertIn("avs_reset_n = '0'", vhdl)
        self.assertIn('posedge avs_clk', sv)
        self.assertIn('negedge avs_reset_n', sv)

    def test_wb_001_classic_port_list(self):
        """WB-001: Wishbone classic modules expose exactly the B4 classic slave signal set"""
        vhdl, sv, _ = self.generate(bus='wishbone')
        for text in (self.vhdl_entity(vhdl), self.sv_module_header(sv)):
            self.assertEqual(self._port_names(text), set(WB_PORTS))
        entity = self.vhdl_entity(vhdl)
        self.assertRegex(entity, r'wb_adr_i\s*:\s*in\s+std_logic_vector\(31 downto 0\)')
        self.assertRegex(entity, r'wb_sel_i\s*:\s*in\s+std_logic_vector\(3 downto 0\)')
        self.assertNotIn('wb_stall_o', vhdl + sv)

    def test_wb_002_pipelined_port_list(self):
        """WB-002: Wishbone pipelined modules add WB_STALL_O to the classic signal set"""
        vhdl, sv, _ = self.generate(bus='wishbonepipelined')
        for text in (self.vhdl_entity(vhdl), self.sv_module_header(sv)):
            self.assertEqual(self._port_names(text), set(WB_PORTS + ['wb_stall_o']))

    def test_wb_009_clock_reset_naming(self):
        """WB-009: clocked by wb_clk_i, reset by the active-high wb_rst_i (also with CDC)"""
        for bus in ('wishbone', 'wishbonepipelined'):
            with self.subTest(bus=bus):
                vhdl, sv, _ = self.generate(bus=bus, cdc=True)
                self.assertIn('rising_edge(wb_clk_i)', vhdl)
                self.assertIn('wb_rst_n <= not wb_rst_i;', vhdl)
                self.assertIn("wb_rst_n = '0'", vhdl)
                self.assertIn('posedge wb_clk_i', sv)
                self.assertIn('assign wb_rst_n = ~wb_rst_i;', sv)

    def test_obi_001_port_list(self):
        """OBI-001: OBI modules expose exactly the OBI 1.x subordinate signal set"""
        vhdl, sv, _ = self.generate(bus='obi')
        for text in (self.vhdl_entity(vhdl), self.sv_module_header(sv)):
            self.assertEqual(self._port_names(text), set(OBI_PORTS))
        entity = self.vhdl_entity(vhdl)
        self.assertRegex(entity, r'obi_gnt\s*:\s*out\s+std_logic')
        self.assertRegex(entity, r'obi_be\s*:\s*in\s+std_logic_vector\(3 downto 0\)')

    def test_obi_008_clock_reset_naming(self):
        """OBI-008: all clocked logic uses obi_clk / obi_rst_n (also with CDC)"""
        vhdl, sv, _ = self.generate(bus='obi', cdc=True)
        self.assertIn('rising_edge(obi_clk)', vhdl)
        self.assertIn("obi_rst_n = '0'", vhdl)
        self.assertIn('posedge obi_clk', sv)


# =============================================================================
# BUS-006 / 007 / 008 / 022 / 023: generation
# =============================================================================

class TestBusGeneration(BusTestBase):

    def test_bus_006_axi_output_unchanged_by_explicit_default(self):
        """BUS-006: explicit bus=axi4lite produces exactly the default (pre-feature) output"""
        for cdc in (False, True):
            with self.subTest(cdc=cdc):
                v_def, s_def, _ = self.generate(bus=None, cdc=cdc)
                v_axi, s_axi, _ = self.generate(bus='axi4lite', cdc=cdc)
                self.assertEqual(self.strip_timestamps(v_def), self.strip_timestamps(v_axi))
                self.assertEqual(self.strip_timestamps(s_def), self.strip_timestamps(s_axi))

    def test_bus_006_axi_output_has_no_frontend_artifacts(self):
        """BUS-006: AXI4-Lite output keeps its interface and gains no bus-frontend symbols"""
        vhdl, sv, _ = self.generate(bus=None, cdc=True)
        for text in (vhdl, sv):
            for symbol in ('bus_addr', 'bus_wr_pulse', 'bus_rd_pulse', 'ADDR_DECODE_WIDTH',
                           'bus_wmask', 'apb_', 'ahb_'):
                self.assertNotIn(symbol, text)
        entity = self.vhdl_entity(vhdl)
        for port in ('axi_aclk', 'axi_aresetn', 'axi_awaddr', 'axi_awvalid', 'axi_awready',
                     'axi_wdata', 'axi_wstrb', 'axi_wvalid', 'axi_wready', 'axi_bresp',
                     'axi_bvalid', 'axi_bready', 'axi_araddr', 'axi_arvalid', 'axi_arready',
                     'axi_rdata', 'axi_rresp', 'axi_rvalid', 'axi_rready'):
            self.assertIn(port, entity)
        self.assertIn('type axi_state_type is (IDLE, WR_WAIT_ADDR, WR_WAIT_DATA, '
                      'WR_DO_WRITE, WR_RESP, RD_ADDR, RD_DATA);', vhdl)
        self.assertIn('axi_state_t state, next_state;', sv)
        self.assertNotIn('ADDR_DECODE_WIDTH', entity)

    def _register_ports(self, vhdl):
        """Entity ports that do not belong to the bus interface."""
        entity = self.vhdl_entity(vhdl)
        ports = re.findall(r'^\s*(\w+)\s*:\s*(in|out)\s+([^;\n]+?);?\s*(?:--.*)?$', entity, re.M)
        return [(n, d, t.strip()) for (n, d, t) in ports
                if not n.startswith(BUS_PORT_PREFIXES)]

    def test_bus_007_register_ports_bus_independent(self):
        """BUS-007: register, strobe and module clock ports are identical for every bus"""
        for cdc in (False, True):
            ref_vhdl, ref_sv, _ = self.generate(bus=None, cdc=cdc)
            ref_ports = self._register_ports(ref_vhdl)
            self.assertTrue(ref_ports)
            ref_sv_ports = [line.strip() for line in self.sv_module_header(ref_sv).split('\n')
                            if re.search(r'\b(input|output)\b', line) and 'axi_' not in line]
            for bus in NON_AXI_BUSES:
                with self.subTest(bus=bus, cdc=cdc):
                    vhdl, sv, _ = self.generate(bus=bus, cdc=cdc)
                    self.assertEqual(self._register_ports(vhdl), ref_ports)
                    sv_ports = [line.strip() for line in self.sv_module_header(sv).split('\n')
                                if re.search(r'\b(input|output)\b', line)
                                and not any(p in line for p in BUS_PORT_PREFIXES)]
                    self.assertEqual(sv_ports, ref_sv_ports)

    def test_bus_008_per_module_independence(self):
        """BUS-008: modules with different buses are generated side by side"""
        axion = self.analyze(self.yaml_src(name='m_axi', bus=None),
                             self.yaml_src(name='m_apb', bus='apb4'),
                             self.yaml_src(name='m_ahb', bus='ahblite'))
        self.assertTrue(_quiet(axion.generate_vhdl)[0])
        self.assertTrue(_quiet(axion.generate_systemverilog)[0])
        expect = {'m_axi': 'axi_awaddr', 'm_apb': 'apb_paddr', 'm_ahb': 'ahb_haddr'}
        for name, marker in expect.items():
            for ext in ('vhd', 'sv'):
                with open(os.path.join(self.out_dir, f'{name}_axion_reg.{ext}')) as f:
                    text = f.read()
                for other in expect.values():
                    if other == marker:
                        self.assertIn(other, text)
                    else:
                        self.assertNotIn(other, text)

    def test_bus_022_addr_decode_width_generic(self):
        """BUS-022: non-AXI modules have an ADDR_DECODE_WIDTH generic/parameter defaulting to 32"""
        for bus in NON_AXI_BUSES:
            with self.subTest(bus=bus):
                vhdl, sv, _ = self.generate(bus=bus)
                self.assertRegex(self.vhdl_entity(vhdl), r'ADDR_DECODE_WIDTH\s*:\s*natural\s*:=\s*32')
                self.assertRegex(self.vhdl_entity(vhdl),
                                 r'BASE_ADDR\s*:\s*std_logic_vector\(31 downto 0\)\s*:=\s*x"00002000"')
                self.assertRegex(self.sv_module_header(sv), r'parameter int ADDR_DECODE_WIDTH = 32')
                self.assertIn("BUS_BASE_ADDR = 32'h00002000", sv)

    def test_bus_023_no_axi_identifiers_in_non_axi_output(self):
        """BUS-023: non-AXI output contains no AXI identifiers and no AXI wording"""
        for bus in NON_AXI_BUSES:
            for cdc in (False, True):
                with self.subTest(bus=bus, cdc=cdc):
                    vhdl, sv, _ = self.generate(bus=bus, cdc=cdc)
                    for text in (vhdl, sv):
                        self.assertNotRegex(text, r'\baxi_\w+')
                        self.assertNotIn('AXI', text)

    def test_bus_023_user_descriptions_are_not_reworded(self):
        """BUS-023: 'AXI' inside a user register description is preserved verbatim"""
        path = self.write_src('descmod.yaml', (
            'module: descmod\nbase_addr: "0x0000"\nconfig:\n  bus: apb4\n'
            'registers:\n  - name: ctrl\n    access: RW\n'
            '    description: "Mirrors the AXI error counter"\n'))
        axion = self.analyze(path)
        self.assertTrue(_quiet(axion.generate_vhdl)[0])
        with open(os.path.join(self.out_dir, 'descmod_axion_reg.vhd')) as f:
            self.assertIn('Mirrors the AXI error counter', f.read())


# =============================================================================
# BUS-009 / 010 / 011: other outputs
# =============================================================================

class TestBusOutputs(BusTestBase):

    def _gen_all(self, bus, cdc=True):
        out_dir = os.path.join(self.tmp, f'all_{bus or "default"}')
        axion = self.analyze(self.yaml_src(bus=bus, cdc=cdc), out_dir=out_dir)
        for gen in (axion.generate_vhdl, axion.generate_systemverilog, axion.generate_c_header,
                    axion.generate_yaml, axion.generate_json, axion.generate_toml,
                    axion.generate_xml, axion.generate_xdc):
            _quiet(gen)
        _quiet(axion.generate_documentation, 'md')
        return out_dir, axion

    def _read(self, out_dir, filename):
        with open(os.path.join(out_dir, filename)) as f:
            return self.strip_timestamps(f.read())

    def test_bus_009_c_header_and_addresses_bus_independent(self):
        """BUS-009: C header and register addresses do not depend on the bus"""
        ref_dir, ref_axion = self._gen_all(None)
        ref_header = self._read(ref_dir, 'busmod_regs.h')
        ref_addrs = [(r['signal_name'], r['address_int']) for r in self.module(ref_axion)['registers']]
        for bus in NON_AXI_BUSES:
            with self.subTest(bus=bus):
                out_dir, axion = self._gen_all(bus)
                self.assertEqual(self._read(out_dir, 'busmod_regs.h'), ref_header)
                addrs = [(r['signal_name'], r['address_int']) for r in self.module(axion)['registers']]
                self.assertEqual(addrs, ref_addrs)

    def test_bus_009_export_round_trip(self):
        """BUS-009: YAML/JSON/TOML exports carry the bus and re-import to the same bus"""
        for bus in NON_AXI_BUSES:
            out_dir, _ = self._gen_all(bus)
            for filename in ('busmod_regs.yaml', 'busmod_regs.json', 'busmod_regs.toml'):
                with self.subTest(bus=bus, file=filename):
                    reimport = self.analyze(os.path.join(out_dir, filename),
                                            out_dir=os.path.join(self.tmp, 'reimport'))
                    self.assertEqual(self.module(reimport)['bus'], bus)

    def test_bus_009_default_bus_not_exported(self):
        """BUS-009: exports of AXI4-Lite modules stay free of a 'bus' key"""
        out_dir, _ = self._gen_all(None)
        for filename in ('busmod_regs.yaml', 'busmod_regs.json', 'busmod_regs.toml'):
            with self.subTest(file=filename):
                self.assertNotIn('bus', self._read(out_dir, filename).lower().replace('busmod', ''))

    def test_bus_010_headers_and_docs_name_the_bus(self):
        """BUS-010: HDL file headers and the Markdown register map name the selected bus"""
        names = {None: 'AXI4-Lite', 'apb3': 'APB3', 'apb4': 'APB4', 'ahblite': 'AHB-Lite'}
        for bus, display in names.items():
            with self.subTest(bus=bus):
                out_dir, _ = self._gen_all(bus)
                self.assertIn(f'**Bus Interface:** {display}', self._read(out_dir, 'register_map.md'))
                self.assertIn(f'// Description: {display} Register Interface for busmod',
                              self._read(out_dir, 'busmod_axion_reg.sv'))
                if bus is not None:
                    self.assertIn(f'-- Description: {display} Register Interface Module',
                                  self._read(out_dir, 'busmod_axion_reg.vhd'))
                    self.assertIn(f'-- {display} Interface', self._read(out_dir, 'busmod_axion_reg.vhd'))

    def test_bus_011_xdc_constraints_bus_independent(self):
        """BUS-011: XDC constraints target the same cells for every bus; only wording differs"""
        ref_dir, _ = self._gen_all(None)
        ref_cmds = [line for line in self._read(ref_dir, 'busmod_axion_reg.xdc').split('\n')
                    if line.strip() and not line.lstrip().startswith('#')]
        self.assertTrue(any(line.startswith('set_false_path') or line.startswith('set_max_delay')
                            for line in ref_cmds))
        for bus in NON_AXI_BUSES:
            with self.subTest(bus=bus):
                out_dir, _ = self._gen_all(bus)
                xdc = self._read(out_dir, 'busmod_axion_reg.xdc')
                cmds = [line for line in xdc.split('\n') if line.strip() and not line.lstrip().startswith('#')]
                self.assertEqual(cmds, ref_cmds)
                self.assertNotIn('axi_aclk', xdc)
                self.assertNotIn('AXI', xdc)
                self.assertIn(bus_interfaces.BUS_INFO[bus]['clk'], xdc)

    def test_bus_011_xdc_cells_exist_in_generated_vhdl(self):
        """BUS-011: every register cell named in the XDC exists as a signal in the VHDL"""
        for bus in NON_AXI_BUSES:
            with self.subTest(bus=bus):
                out_dir, _ = self._gen_all(bus)
                xdc = self._read(out_dir, 'busmod_axion_reg.xdc')
                vhdl = self._read(out_dir, 'busmod_axion_reg.vhd')
                cells = set(re.findall(r'NAME =~ \*/(\w+?)_reg(?:\\\[\*\\\])?[ )"]', xdc))
                self.assertTrue(cells)
                for cell in cells:
                    self.assertRegex(vhdl, rf'signal {cell}\b', f"XDC cell {cell} not in VHDL")


# =============================================================================
# BUS-024: generated HDL compiles
# =============================================================================

class TestBusCompile(BusTestBase):

    DUTS = ['sensor_controller.vhd', 'subregister_test.vhd', 'spi_controller.vhd',
            'mixed_width_controller.vhd', 'cdc_packed_controller.vhd']

    def _generate_duts(self, bus):
        out_dir = os.path.join(self.tmp, f'compile_{bus}')
        axion = self.analyze(*[os.path.join(VHDL_DIR, d) for d in self.DUTS], out_dir=out_dir)
        axion.set_bus(bus)
        self.assertTrue(_quiet(axion.generate_vhdl)[0])
        self.assertTrue(_quiet(axion.generate_systemverilog)[0])
        return out_dir

    @unittest.skipUnless(shutil.which('ghdl'), "ghdl not installed")
    def test_bus_024_vhdl_analyzes_with_ghdl(self):
        """BUS-024: generated VHDL of every bus analyzes cleanly with GHDL (--std=08)"""
        for bus in NON_AXI_BUSES:
            out_dir = self._generate_duts(bus)
            work = os.path.join(out_dir, 'work')
            os.makedirs(work)
            for dut in self.DUTS:
                with self.subTest(bus=bus, dut=dut):
                    path = os.path.join(out_dir, dut.replace('.vhd', '_axion_reg.vhd'))
                    proc = subprocess.run(
                        ['ghdl', '-a', '--std=08', f'--workdir={work}', path],
                        capture_output=True, text=True, timeout=120)
                    self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)

    @unittest.skipUnless(shutil.which('verilator'), "verilator not installed")
    def test_bus_024_sv_lints_with_verilator(self):
        """BUS-024: generated SystemVerilog of every bus passes Verilator lint (-Wall)"""
        for bus in NON_AXI_BUSES:
            out_dir = self._generate_duts(bus)
            for dut in self.DUTS:
                with self.subTest(bus=bus, dut=dut):
                    path = os.path.join(out_dir, dut.replace('.vhd', '_axion_reg.sv'))
                    proc = subprocess.run(
                        ['verilator', '--lint-only', '-Wall', '-Wno-DECLFILENAME',
                         '-Wno-UNUSEDPARAM', '-Wno-UNUSEDSIGNAL', path],
                        capture_output=True, text=True, timeout=120)
                    self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
                    self.assertNotIn('%Warning', proc.stderr)


if __name__ == '__main__':
    unittest.main()
