"""
Axion HDL - Automated Register Interface Generator for AXI4-Lite, APB, AHB-Lite,
Avalon-MM, Wishbone and OBI

This package provides automated generation of AXI4-Lite register interfaces
for VHDL modules, including address management, code generation, and documentation.

Main Features:
- Parse VHDL files with @axion annotations
- Generate AXI4-Lite register interface modules (*_axion_reg.vhd)
- Generate C header files with register definitions
- Generate XML register maps (IP-XACT compatible)
- Generate Markdown documentation

Usage:
    CLI:
        $ axion-hdl -s ./src -o ./output --all
    
    Python API:
        from axion_hdl import AxionHDL
        
        axion = AxionHDL(output_dir="./output")
        axion.add_src("./src")
        axion.analyze()
        axion.generate_all()

Author: Bugra Tufan
License: MIT
Repository: https://github.com/bugratufan/axion-hdl
"""

# Import core classes for convenient access
from .address_manager import AddressManager, AddressConflictError
from .vhdl_utils import VHDLUtils
from .systemverilog_utils import SystemVerilogUtils
from .annotation_parser import AnnotationParser
from .code_formatter import CodeFormatter
from .parser import VHDLParser
from .systemverilog_parser import SystemVerilogParser
from .xml_input_parser import XMLInputParser
from .generator import VHDLGenerator
from .systemverilog_generator import SystemVerilogGenerator
from .doc_generators import DocGenerator, CHeaderGenerator, XMLGenerator
from .axion import AxionHDL
from .bit_field_manager import BitFieldManager, BitOverlapError, BitField
from .register_model import RegisterSpaceModel, RegisterModel, FieldModel, ReadOnlyError, AddressError

# Package metadata
__version__ = "1.7.2"
__author__ = "Bugra Tufan"
__email__ = "bugratufan97@gmail.com"
__license__ = "MIT"

# Public API - classes exposed when using 'from axion_hdl import *'
__all__ = [
    'AxionHDL',                 # Main interface class
    'VHDLParser',               # VHDL file parser
    'SystemVerilogParser',      # SystemVerilog file parser
    'XMLInputParser',           # XML input parser
    'VHDLGenerator',            # VHDL code generator
    'SystemVerilogGenerator',   # SystemVerilog code generator
    'DocGenerator',             # Markdown documentation generator
    'CHeaderGenerator',         # C header generator
    'XMLGenerator',             # XML (IP-XACT) generator
    'AddressManager',           # Address allocation utilities
    'AddressConflictError',     # Address conflict exception
    'VHDLUtils',                # VHDL parsing utilities
    'SystemVerilogUtils',       # SystemVerilog parsing utilities
    'AnnotationParser',         # Annotation parsing utilities
    'CodeFormatter',            # VHDL code formatting
    'BitFieldManager',          # Bit field allocation for subregisters
    'BitOverlapError',          # Bit overlap exception
    'BitField',                 # Bit field data class
    'RegisterSpaceModel',       # Python register space model
    'RegisterModel',            # Python register model
    'FieldModel',               # Python bit field model
    'ReadOnlyError',            # Write-to-RO exception
    'AddressError',             # Unknown address exception
    '__version__',
    '__author__',
    '__email__',
    '__license__',
]
