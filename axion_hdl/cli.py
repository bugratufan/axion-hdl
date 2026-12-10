#!/usr/bin/env python3
"""
Axion-HDL Command Line Interface

This module provides the command-line interface for the Axion HDL tool.
It allows users to generate AXI4-Lite register interfaces from VHDL files
with @axion annotations.

Usage Examples:
    # Generate all outputs from a single source directory
    $ axion-hdl -s ./src -o ./output --all
    
    # Generate only VHDL and C headers from multiple source directories
    $ axion-hdl -s ./rtl -s ./ip -o ./generated --vhdl --c-header
    
    # Generate documentation in HTML format
    $ axion-hdl -s ./hdl -o ./out --doc --doc-format html

Exit Codes:
    0 - Success
    1 - Error (invalid arguments, analysis failure, or generation failure)

For more information, visit: https://axion-hdl.readthedocs.io
"""

import argparse
import sys
import os
import json

import atexit

_YELLOW = "\033[33m"
_RED    = "\033[31m"
_BOLD   = "\033[1m"
_RESET  = "\033[0m"

_diagnostics = []  # collected (level, message) tuples

class _ColorStream:
    """Wraps a stream, colorizes Warning/Error lines, and collects them for end-of-run summary."""
    def __init__(self, stream):
        self._s = stream
        self._tty = hasattr(stream, 'isatty') and stream.isatty()

    def write(self, text):
        stripped = text.strip()
        if stripped:
            if 'Warning:' in text or '⚠️' in text:
                _diagnostics.append(('warning', stripped))
                if self._tty:
                    text = _YELLOW + text + _RESET
            elif 'Error:' in text:
                _diagnostics.append(('error', stripped))
                if self._tty:
                    text = _RED + text + _RESET
        self._s.write(text)

    def flush(self):
        self._s.flush()

    def __getattr__(self, name):
        return getattr(self._s, name)


def _print_diagnostic_summary():
    if not _diagnostics:
        return
    stream = sys.__stdout__
    tty = hasattr(stream, 'isatty') and stream.isatty()

    def _c(color, text):
        return (color + text + _RESET) if tty else text

    warnings = [m for lvl, m in _diagnostics if lvl == 'warning']
    errors   = [m for lvl, m in _diagnostics if lvl == 'error']

    stream.write("\n" + "=" * 70 + "\n")
    stream.write(_c(_BOLD, "DIAGNOSTIC SUMMARY — please review before using generated files\n"))
    stream.write("=" * 70 + "\n")
    if errors:
        stream.write(_c(_RED, f"  {len(errors)} error(s):\n"))
        for msg in errors:
            stream.write(_c(_RED, f"    • {msg}\n"))
    if warnings:
        stream.write(_c(_YELLOW, f"  {len(warnings)} warning(s):\n"))
        for msg in warnings:
            stream.write(_c(_YELLOW, f"    • {msg}\n"))
    stream.write("=" * 70 + "\n")
    stream.flush()

from axion_hdl import AxionHDL, __version__


def main():
    """
    Main entry point for the Axion-HDL CLI.
    
    Parses command-line arguments, initializes the AxionHDL instance,
    performs analysis on VHDL source files, and generates requested outputs.
    
    Returns:
        None (exits with appropriate exit code)
    """
    sys.stdout = _ColorStream(sys.stdout)
    sys.stderr = _ColorStream(sys.stderr)
    atexit.register(_print_diagnostic_summary)

    # Print banner
    print(f"Axion-HDL v{__version__}")
    print("Automated Register Interface Generator for AXI4-Lite, APB, AHB-Lite, Avalon-MM, Wishbone and OBI")
    print("Developed by bugratufan")
    print("-" * 50)

    parser = argparse.ArgumentParser(
        prog='axion-hdl',
        description='Axion-HDL: Automated register interface generator for VHDL and SystemVerilog (AXI4-Lite, APB, AHB-Lite, Avalon-MM, Wishbone, OBI)',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  axion-hdl -s ./src -o ./output
  axion-hdl -s ./rtl -s ./ip -o ./generated --all
  axion-hdl -s ./hdl -o ./out --vhdl --c-header
  axion-hdl -s ./design --doc-format html

For more information, visit: https://axion-hdl.readthedocs.io
        """
    )
    
    parser.add_argument(
        '-v', '--version',
        action='version',
        version=f'%(prog)s {__version__}'
    )
    
    parser.add_argument(
        '-s', '--source',
        action='append',
        dest='sources',
        metavar='PATH',
        default=[],
        help='Source file (.vhd, .vhdl, .sv, .svh, .xml, .yaml, .yml, .json, .toml) or directory. '
             'File type is auto-detected by extension. '
             'Can be specified multiple times.'
    )
    
    parser.add_argument(
        '-x', '--xml-source',
        action='append',
        dest='xml_sources',
        metavar='PATH',
        default=[],
        help='(Deprecated: use -s instead) XML source file or directory. '
             'Can be specified multiple times.'
    )
    
    parser.add_argument(
        '-o', '--output',
        dest='output_dir',
        metavar='DIR',
        default='./axion_output',
        help='Output directory for generated files (default: ./axion_output)'
    )
    
    parser.add_argument(
        '--server-mode',
        action='store_true',
        dest='server_mode',
        help='Run in server mode without a persistent output directory. Files will be generated to a temporary location and offered as ZIP download in GUI.'
    )
    
    parser.add_argument(
        '-e', '--exclude',
        action='append',
        dest='excludes',
        metavar='PATTERN',
        default=[],
        help='Exclude files or directories matching pattern. '
             'Can be file names, directory names, or glob patterns. '
             'Can be specified multiple times. '
             'Examples: -e "error_cases" -e "*_tb.vhd"'
    )

    parser.add_argument(
        '-c', '--config',
        dest='config_file',
        metavar='FILE',
        help='Load configuration (sources, excludes) from JSON file'
    )
    
    # Generation options
    gen_group = parser.add_argument_group('Generation Options')
    
    gen_group.add_argument(
        '--all',
        action='store_true',
        help='Generate all outputs: VHDL, documentation, XML, YAML, JSON, and C headers'
    )
    
    gen_group.add_argument(
        '--vhdl',
        action='store_true',
        help='Generate VHDL register interface modules (*_axion_reg.vhd)'
    )

    gen_group.add_argument(
        '--systemverilog', '--sv',
        action='store_true',
        help='Generate SystemVerilog register interface modules (*_axion_reg.sv)'
    )

    gen_group.add_argument(
        '--xdc',
        action='store_true',
        help='Generate Xilinx XDC timing constraint files (*_axion_reg.xdc) '
             'with instance-independent false-path constraints for the '
             'module-side register signals'
    )

    gen_group.add_argument(
        '--doc',
        action='store_true',
        help='Generate register map documentation'
    )
    
    gen_group.add_argument(
        '--doc-format',
        choices=['md', 'html', 'pdf'],
        default='html',
        metavar='FORMAT',
        help='Documentation format: html (default), md, or pdf'
    )
    
    gen_group.add_argument(
        '--xml',
        action='store_true',
        help='Generate XML register map description (IP-XACT compatible)'
    )
    
    gen_group.add_argument(
        '--c-header',
        action='store_true',
        help='Generate C header files with register definitions'
    )
    
    gen_group.add_argument(
        '--yaml',
        action='store_true',
        help='Generate YAML register map description'
    )
    
    gen_group.add_argument(
        '--json',
        action='store_true',
        help='Generate JSON register map description'
    )

    gen_group.add_argument(
        '--python', '--py',
        action='store_true',
        dest='python',
        help='Generate Python register model files (*_regs.py) for golden model use'
    )

    gen_group.add_argument(
        '--use-axion-types',
        dest='use_axion_types',
        action='store_true',
        default=False,
        help='Generate typed AXI4-Lite ports (t_axi_lite_m2s/t_axi_lite_s2m from axion_common_pkg) '
             'instead of flat individual signals. Overrides per-module use_axion_types config.'
    )

    gen_group.add_argument(
        '--bus',
        dest='bus',
        metavar='TYPE',
        default=None,
        help='Bus protocol of the generated register interfaces: axi4lite (default), '
             'apb3, apb4, ahblite, avalonmm, wishbone, wishbonepipelined or obi. Overrides the per-module bus setting '
             '(config "bus" key / @axion_def BUS=...).'
    )

    gen_group.add_argument(
        '--gui',
        action='store_true',
        help='Launch interactive GUI editor for visualizing and modifying registers'
    )

    gen_group.add_argument(
        '--hier',
        dest='hier_file',
        metavar='FILE',
        default=None,
        help='Hierarchy file for centralized base address assignment and multi-instance generation '
             '(YAML, TOML, JSON, or XML). Overrides base_addr defined in individual module files. '
             'Also generates address_map.html with a full instance overview, plus '
             'combined address_map.h, address_map_pkg.vhd, and address_map_pkg.sv address maps.'
    )

    gen_group.add_argument(
        '--rule-check',
        nargs='?',
        const='rule_check_report.json',
        default=None,
        metavar='REPORT_FILE',
        help='Run validation rules. Optional: specify output report file (default: rule_check_report.json)'
    )

    gen_group.add_argument(
        '--port',
        type=int,
        default=5000,
        help='Port number for GUI server (default: 5000)'
    )
    
    gen_group.add_argument(
        '--debug',
        action='store_true',
        help='Run GUI in debug mode (enables hot-reloading)'
    )
    
    # Show help when called with no arguments and no fallback config exists
    if len(sys.argv) == 1 and not os.path.exists(".axion_conf"):
        parser.print_help()
        sys.exit(0)

    # Parse arguments
    args = parser.parse_args()

    # Check for default config file if not specified
    if not args.config_file and os.path.exists(".axion_conf"):
        print("Using configuration from .axion_conf")
        args.config_file = ".axion_conf"

    # Load configuration from file if specified
    if args.config_file:
        try:
            with open(args.config_file, 'r') as f:
                config = json.load(f)
                
                # Merge sources
                config_sources = []
                config_sources.extend(config.get('src_dirs', []))
                config_sources.extend(config.get('src_files', []))
                config_sources.extend(config.get('xml_src_dirs', []))
                config_sources.extend(config.get('xml_src_files', []))
                config_sources.extend(config.get('yaml_src_dirs', []))
                config_sources.extend(config.get('yaml_src_files', []))
                config_sources.extend(config.get('json_src_dirs', []))
                config_sources.extend(config.get('json_src_files', []))
                config_sources.extend(config.get('toml_src_dirs', []))
                config_sources.extend(config.get('toml_src_files', []))
                
                # Append to args.sources (CLI flags take precedence? No, we merge)
                # Actually, adding them to list effectively merges them.
                if args.sources is None: args.sources = []
                args.sources.extend(config_sources)
                
                # Merge excludes
                if args.excludes is None: args.excludes = []
                args.excludes.extend(config.get('exclude_patterns', []))
                
                # Output dir (CLI flag takes precedence if not default)
                if 'output_dir' in config and args.output_dir == './axion_output':
                    args.output_dir = config['output_dir']
                    
        except Exception as e:
            print(f"Error loading config file: {e}", file=sys.stderr)
            sys.exit(1)
    
    # Validate at least one source is provided
    if not args.sources and not args.xml_sources:
        print("No sources specified. Defaulting to current directory (.).")
        args.sources = ["."]
    
    # Validate all sources exist (files or directories)
    for src in args.sources:
        if not os.path.exists(src):
            print(f"Error: Source path does not exist: {src}", file=sys.stderr)
            sys.exit(1)
    
    # Validate XML sources exist (deprecated, but still supported)
    for src in args.xml_sources:
        if not os.path.exists(src):
            print(f"Error: XML source path does not exist: {src}", file=sys.stderr)
            sys.exit(1)
    
    # If no specific generation option is provided, default to --all (unless --gui or --rule-check is present)
    if not any([args.all, args.vhdl, args.systemverilog, args.xdc, args.doc, args.xml,
                args.yaml, args.json, args.c_header,
                getattr(args, 'python', False), args.gui, args.rule_check]):
        args.all = True
    
    # Validate --server-mode requires --gui
    # Note: server_mode defaults to False if not present (handled by argparse)
    if hasattr(args, 'server_mode') and args.server_mode and not args.gui:
        print("Error: --server-mode can only be used with --gui mode.", file=sys.stderr)
        print("Without GUI, files must be written to disk. Use -o DIR to specify output directory.", file=sys.stderr)
        sys.exit(1)
    
    # Initialize Axion-HDL
    # Handle --server-mode: set output_dir to None to trigger temp+ZIP mode
    effective_output_dir = None if (hasattr(args, 'server_mode') and args.server_mode) else args.output_dir
    axion = AxionHDL(output_dir=effective_output_dir)
    
    # Add sources using unified add_source() method
    for src in args.sources:
        axion.add_source(src)
    
    # Add XML sources (deprecated path, still supported)
    for src in args.xml_sources:
        axion.add_xml_src(src)
    
    # Add exclusion patterns
    if args.excludes:
        axion.exclude(*args.excludes)
    
    # Load the hierarchy before the analysis: the base addresses written in the
    # sources are only placeholders then, so the analysis must not report
    # overlaps between them (the overlap check runs on the instance addresses).
    if args.hier_file:
        if not os.path.exists(args.hier_file):
            print(f"Error: Hierarchy file not found: {args.hier_file}", file=sys.stderr)
            sys.exit(1)
        try:
            axion.load_hierarchy(args.hier_file)
        except ImportError as e:
            print(
                f"Error: Failed to load hierarchy file due to a missing dependency: {e}",
                file=sys.stderr
            )
            sys.exit(1)
        except (ValueError, FileNotFoundError) as e:
            print(f"Error: {e}", file=sys.stderr)
            sys.exit(1)

    # Analyze files
    # For GUI mode, tolerate analysis errors - GUI will display them gracefully
    analysis_error = None
    try:
        if not axion.analyze():
            if not args.gui:
                print("Error: Analysis failed. No modules found.", 
                      file=sys.stderr)
                sys.exit(1)
    except Exception as e:
        if args.gui:
            # Store error for GUI to display, but don't exit
            analysis_error = str(e)
            print(f"Warning: Analysis error (will be shown in GUI): {e}")
        else:
            print(f"Error: {e}", file=sys.stderr)
            sys.exit(1)
    
    # Apply global --bus override to all modules
    if getattr(args, 'bus', None):
        try:
            axion.set_bus(args.bus)
        except ValueError as e:
            print(f"Error: {e}", file=sys.stderr)
            sys.exit(1)

    # Apply global --use-axion-types override to all modules
    if getattr(args, 'use_axion_types', False):
        for module in axion.analyzed_modules:
            module['use_axion_types'] = True

    # Apply hierarchy if provided (must happen after analyze, before generation)
    if args.hier_file:
        try:
            axion.apply_hierarchy()
        except (ValueError, RuntimeError) as e:
            print(f"Error: {e}", file=sys.stderr)
            sys.exit(1)

    # Check if any modules were found (skip for GUI mode with errors)
    if not axion.analyzed_modules and not args.gui:
        print("Warning: No modules found. Check source files for errors.",
              file=sys.stderr)
        # sources that could not be used (for example an invalid module name) are an error
        sys.exit(1 if getattr(axion, 'parse_errors', None) else 0)
    
    # Launch GUI if requested
    if args.gui:
        try:
            from axion_hdl import gui
            gui.start_gui(axion, port=args.port, debug_mode=args.debug)
            sys.exit(0)
        except ImportError as e:
            print(f"Error launching GUI: {e}", file=sys.stderr)
            sys.exit(1)

    # Run rule checking if requested
    if args.rule_check is not None:
        print("Running Rule Checks...")
        passed = axion.run_rules(report_file=args.rule_check)
        if not passed:
            print("Rule Check failed with errors.", file=sys.stderr)
            sys.exit(1)
        # If not generating anything else, exit success
        if not any([args.all, args.vhdl, args.systemverilog, args.xdc, args.doc, args.xml,
                    args.yaml, args.json, args.c_header]):
             sys.exit(0)
            
    # Generate outputs based on user selection
    success = True
    
    if args.all:
        # Generate all output types: VHDL, SystemVerilog, docs, XML, YAML, JSON, and C headers
        success = axion.generate_all(doc_format=args.doc_format)
    else:
        # Generate only selected output types
        if args.vhdl:
            success &= axion.generate_vhdl()
        if args.systemverilog:
            success &= axion.generate_systemverilog()
        if args.xdc:
            # XDC constraints are backend-specific (VHDL and SystemVerilog
            # name the first CDC synchronizer stage differently - see
            # XDCGenerator). Generate one XDC set per backend the user
            # actually requested output for; if neither --vhdl nor
            # --systemverilog was given, default to VHDL for backward
            # compatibility with existing --xdc-only invocations.
            xdc_backends = []
            if args.vhdl:
                xdc_backends.append('vhdl')
            if args.systemverilog:
                xdc_backends.append('systemverilog')
            if not xdc_backends:
                xdc_backends.append('vhdl')
            for xdc_backend in xdc_backends:
                success &= axion.generate_xdc(backend=xdc_backend)
        if args.doc:
            success &= axion.generate_documentation(format=args.doc_format)
        if args.xml:
            success &= axion.generate_xml()
        if args.yaml:
            success &= axion.generate_yaml()
        if args.json:
            success &= axion.generate_json()
        if args.c_header:
            success &= axion.generate_c_header()
        if getattr(args, 'python', False):
            result = axion.generate_python()
            success &= bool(result)

    # Generate address map HTML and combined address-map files when hierarchy is active
    if args.hier_file:
        axion.generate_address_map_html()
        axion.generate_address_map_files()

    # Report final status
    if success:
        print(f"\nGeneration completed successfully!")
        print(f"Output directory: {os.path.abspath(args.output_dir)}")
        sys.exit(0)
    else:
        print("Error: Generation failed.", file=sys.stderr)
        sys.exit(1)


if __name__ == '__main__':
    main()
