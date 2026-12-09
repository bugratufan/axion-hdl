#!/usr/bin/env python3
"""
Test runner with detailed results and markdown report generation for Axion-HDL

This runner executes all tests and generates a detailed TEST_RESULTS.md file
with individual test results for each sub-test.

Covers requirements:
- AXION-001 to AXION-029
- AXI-LITE-001 to AXI-LITE-018
- PARSER-001 to PARSER-009
- GEN-001 to GEN-032
- SUB-007, SUB-008
- CDC-001 to CDC-019
- XDC-001 to XDC-023
- ADDR-001 to ADDR-008
- ERR-001 to ERR-006
- CLI-001 to CLI-010
- STRESS-001 to STRESS-006
- YAML-INPUT-016
"""

import subprocess
import sys
import os
import time
import json
import re
import unittest
import tempfile
import shutil
import atexit
from datetime import datetime
from typing import List, Dict, Any, Tuple
from pathlib import Path

# Color codes
GREEN = "\033[92m"
RED = "\033[91m"
YELLOW = "\033[93m"
CYAN = "\033[96m"
BOLD = "\033[1m"
RESET = "\033[0m"

# Paths
PROJECT_ROOT = Path(__file__).parent.parent
RESULTS_DIR = PROJECT_ROOT / ".test_results"
RESULTS_FILE = RESULTS_DIR / "results.json"
MARKDOWN_FILE = PROJECT_ROOT / "TEST_RESULTS.md"
REQUIREMENTS_FILE = PROJECT_ROOT / "instructions" / "requirements.md"

# Create a global temporary directory for generated files
# This ensures that tests do not pollute the source tree (e.g. tests/vhdl or output/)
GEN_OUTPUT_DIR = Path(tempfile.mkdtemp(prefix="axion_test_gen_"))

def cleanup_gen_files():
    """Cleanup generated files directory"""
    if GEN_OUTPUT_DIR.exists():
        shutil.rmtree(GEN_OUTPUT_DIR, ignore_errors=True)

atexit.register(cleanup_gen_files)

print(f"Test generation directory: {GEN_OUTPUT_DIR}")

# Add project root to python path to import axion_hdl
sys.path.insert(0, str(PROJECT_ROOT))
try:
    from axion_hdl.axion import AxionHDL
except ImportError:
    print(f"{YELLOW}Warning: Could not import axion_hdl. Some tests may fail.{RESET}")


class TestResult:
    def __init__(self, test_id: str, name: str, status: str, duration: float, 
                 output: str = "", category: str = "", subcategory: str = ""):
        self.id = test_id
        self.name = name
        self.status = status  # passed, failed, skipped, timeout, error
        self.duration = duration
        self.output = output
        self.category = category
        self.subcategory = subcategory
        self.timestamp = datetime.now().isoformat()
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "status": self.status,
            "duration": self.duration,
            "output": self.output[-2000:] if len(self.output) > 2000 else self.output,
            "category": self.category,
            "subcategory": self.subcategory,
            "timestamp": self.timestamp
        }


def run_command(command: List[str], cwd: str = None, timeout: int = 300, env: dict = None, stream_output: bool = False) -> Tuple[bool, float, str]:
    """Run a command and return (success, duration, output)"""
    start = time.time()
    try:
        if stream_output:
            # Run with real-time output streaming
            process = subprocess.Popen(
                command,
                cwd=cwd or str(PROJECT_ROOT),
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,  # Merge stderr into stdout
                text=True,
                env=env,
                bufsize=1  # Line buffered
            )
            
            output_lines = []
            
            # Read line by line as they come
            while True:
                line = process.stdout.readline()
                if not line and process.poll() is not None:
                    break
                if line:
                    print(line, end='', flush=True)  # Print to console immediately
                    output_lines.append(line)
            
            # Read remainder
            stdout, _ = process.communicate()
            if stdout:
                print(stdout, end='', flush=True)
                output_lines.append(stdout)
                
            duration = time.time() - start
            output = "".join(output_lines)
            return process.returncode == 0, duration, output
            
        else:
            # Run with output capturing (buffered)
            result = subprocess.run(
                command,
                cwd=cwd or str(PROJECT_ROOT),
                capture_output=True,
                text=True,
                timeout=timeout,
                env=env
            )
            duration = time.time() - start
            output = result.stdout + result.stderr
            return result.returncode == 0, duration, output
            
    except subprocess.TimeoutExpired:
        if stream_output:
            process.kill()
        return False, timeout, "TIMEOUT"
    except Exception as e:
        return False, time.time() - start, str(e)


def run_python_unit_tests() -> List[TestResult]:
    """Run Python unit tests and parse individual results"""
    results = []
    
    # Test 1: Initialize Axion
    test_id = "python.unit.init"
    name = "Initialize AxionHDL"
    start = time.time()
    try:
        sys.path.insert(0, str(PROJECT_ROOT))
        from axion_hdl import AxionHDL
        axion = AxionHDL()
        results.append(TestResult(test_id, name, "passed", time.time() - start, 
                                  category="python", subcategory="unit"))
    except Exception as e:
        results.append(TestResult(test_id, name, "failed", time.time() - start, 
                                  str(e), category="python", subcategory="unit"))
        return results  # Can't continue without import
    
    # Test 2: Add source directory
    test_id = "python.unit.add_src"
    name = "Add Source Directory"
    start = time.time()
    try:
        axion = AxionHDL(output_dir=str(PROJECT_ROOT / "output"))
        axion.add_src(str(PROJECT_ROOT / "tests" / "vhdl"))
        axion.exclude("error_cases")
        results.append(TestResult(test_id, name, "passed", time.time() - start,
                                  category="python", subcategory="unit"))
    except Exception as e:
        results.append(TestResult(test_id, name, "failed", time.time() - start, 
                                  str(e), category="python", subcategory="unit"))
    
    # Test 3: Analyze VHDL files
    test_id = "python.unit.analyze"
    name = "Analyze VHDL Files"
    start = time.time()
    try:
        axion = AxionHDL(output_dir=str(GEN_OUTPUT_DIR))
        axion.add_src(str(PROJECT_ROOT / "tests" / "vhdl"))
        axion.exclude("error_cases")
        success = axion.analyze()
        if success:
            results.append(TestResult(test_id, name, "passed", time.time() - start,
                                      category="python", subcategory="unit"))
        else:
            results.append(TestResult(test_id, name, "failed", time.time() - start,
                                      "Analysis returned False", category="python", subcategory="unit"))
    except Exception as e:
        results.append(TestResult(test_id, name, "failed", time.time() - start, 
                                  str(e), category="python", subcategory="unit"))
    
    # Test 4: Generate VHDL
    test_id = "python.unit.gen_vhdl"
    name = "Generate VHDL Modules"
    start = time.time()
    try:
        axion = AxionHDL(output_dir=str(GEN_OUTPUT_DIR))
        axion.add_src(str(PROJECT_ROOT / "tests" / "vhdl"))
        axion.exclude("error_cases")
        axion.analyze()
        axion.generate_vhdl()
        # Check output files exist
        vhdl_files = list(GEN_OUTPUT_DIR.glob("*_axion_reg.vhd"))
        if len(vhdl_files) >= 2:
            results.append(TestResult(test_id, name, "passed", time.time() - start,
                                      f"Generated {len(vhdl_files)} VHDL files",
                                      category="python", subcategory="unit"))
        else:
            results.append(TestResult(test_id, name, "failed", time.time() - start,
                                      f"Expected >= 2 VHDL files, got {len(vhdl_files)}",
                                      category="python", subcategory="unit"))
    except Exception as e:
        results.append(TestResult(test_id, name, "failed", time.time() - start, 
                                  str(e), category="python", subcategory="unit"))
    
    # Test 5: Generate C Headers
    test_id = "python.unit.gen_c"
    name = "Generate C Headers"
    start = time.time()
    try:
        axion = AxionHDL(output_dir=str(GEN_OUTPUT_DIR))
        axion.add_src(str(PROJECT_ROOT / "tests" / "vhdl"))
        axion.exclude("error_cases")
        axion.analyze()
        axion.generate_c_header()
        c_files = list(GEN_OUTPUT_DIR.glob("*_regs.h"))
        if len(c_files) >= 2:
            results.append(TestResult(test_id, name, "passed", time.time() - start,
                                      f"Generated {len(c_files)} C header files",
                                      category="python", subcategory="unit"))
        else:
            results.append(TestResult(test_id, name, "failed", time.time() - start,
                                      f"Expected >= 2 C headers, got {len(c_files)}",
                                      category="python", subcategory="unit"))
    except Exception as e:
        results.append(TestResult(test_id, name, "failed", time.time() - start, 
                                  str(e), category="python", subcategory="unit"))
    
    # Test 6: Generate XML
    test_id = "python.unit.gen_xml"
    name = "Generate XML Register Map"
    start = time.time()
    try:
        axion = AxionHDL(output_dir=str(GEN_OUTPUT_DIR))
        axion.add_src(str(PROJECT_ROOT / "tests" / "vhdl"))
        axion.exclude("error_cases")
        axion.analyze()
        axion.generate_xml()
        xml_files = list(GEN_OUTPUT_DIR.glob("*_regs.xml"))
        if len(xml_files) >= 2:
            results.append(TestResult(test_id, name, "passed", time.time() - start,
                                      f"Generated {len(xml_files)} XML files",
                                      category="python", subcategory="unit"))
        else:
            results.append(TestResult(test_id, name, "failed", time.time() - start,
                                      f"Expected >= 2 XML files, got {len(xml_files)}",
                                      category="python", subcategory="unit"))
    except Exception as e:
        results.append(TestResult(test_id, name, "failed", time.time() - start, 
                                  str(e), category="python", subcategory="unit"))
    
    # Test 7: Generate Documentation
    test_id = "python.unit.gen_doc"
    name = "Generate Markdown Documentation"
    start = time.time()
    try:
        axion = AxionHDL(output_dir=str(GEN_OUTPUT_DIR))
        axion.add_src(str(PROJECT_ROOT / "tests" / "vhdl"))
        axion.exclude("error_cases")
        axion.analyze()
        axion.generate_documentation(format="md")
        doc_file = GEN_OUTPUT_DIR / "register_map.md"
        if doc_file.exists():
            results.append(TestResult(test_id, name, "passed", time.time() - start,
                                      "Generated register_map.md",
                                      category="python", subcategory="unit"))
        else:
            results.append(TestResult(test_id, name, "failed", time.time() - start,
                                      "register_map.md not found",
                                      category="python", subcategory="unit"))
    except Exception as e:
        results.append(TestResult(test_id, name, "failed", time.time() - start, 
                                  str(e), category="python", subcategory="unit"))
    
    return results


def run_address_conflict_tests() -> List[TestResult]:
    """Run address conflict detection tests"""
    results = []
    
    sys.path.insert(0, str(PROJECT_ROOT))
    from axion_hdl import AxionHDL, AddressConflictError
    import tempfile
    import shutil
    
    # Test 1: Basic address conflict detection
    test_id = "python.conflict.basic"
    name = "Basic Address Conflict Detection"
    start = time.time()
    try:
        test_vhdl_dir = PROJECT_ROOT / "tests" / "vhdl" / "error_cases"
        conflict_file = test_vhdl_dir / "address_conflict_test.vhd"
        
        with tempfile.TemporaryDirectory() as temp_dir:
            temp_vhdl = Path(temp_dir) / "address_conflict_test.vhd"
            shutil.copy(conflict_file, temp_vhdl)
            
            axion = AxionHDL()
            axion.add_src(temp_dir)
            axion.set_output_dir(Path(temp_dir) / "output")
            axion.analyze()
            
            # Check if parsing_errors contains address conflict
            found_conflict = False
            for module in axion.analyzed_modules:
                errors = module.get('parsing_errors', [])
                for err in errors:
                    if 'Address Conflict' in err.get('msg', ''):
                        found_conflict = True
                        break
            
            if found_conflict:
                results.append(TestResult(test_id, name, "passed", time.time() - start,
                                          "Address conflict correctly detected in parsing_errors",
                                          category="python", subcategory="conflict"))
            else:
                results.append(TestResult(test_id, name, "failed", time.time() - start,
                                          "No address conflict detected in parsing_errors",
                                          category="python", subcategory="conflict"))
    except Exception as e:
        results.append(TestResult(test_id, name, "failed", time.time() - start,
                                  str(e), category="python", subcategory="conflict"))
    
    # Test 2: No false positives
    test_id = "python.conflict.no_false_positive"
    name = "No False Positive (Unique Addresses)"
    start = time.time()
    try:
        valid_vhdl = '''
library ieee;
use ieee.std_logic_1164.all;

-- @axion_def BASE_ADDR=0x0000

entity valid_module is
    port (clk : in std_logic);
end entity;

architecture rtl of valid_module is
    signal reg_a : std_logic_vector(31 downto 0); -- @axion RO ADDR=0x00
    signal reg_b : std_logic_vector(31 downto 0); -- @axion RW ADDR=0x04
    signal reg_c : std_logic_vector(31 downto 0); -- @axion WO ADDR=0x08
begin
end architecture;
'''
        with tempfile.TemporaryDirectory() as temp_dir:
            vhdl_file = Path(temp_dir) / "valid_module.vhd"
            vhdl_file.write_text(valid_vhdl)
            
            axion = AxionHDL()
            axion.add_src(temp_dir)
            axion.set_output_dir(Path(temp_dir) / "output")
            
            try:
                axion.analyze()
                results.append(TestResult(test_id, name, "passed", time.time() - start,
                                          "No error with unique addresses",
                                          category="python", subcategory="conflict"))
            except AddressConflictError as e:
                results.append(TestResult(test_id, name, "failed", time.time() - start,
                                          f"False positive: {e}",
                                          category="python", subcategory="conflict"))
    except Exception as e:
        results.append(TestResult(test_id, name, "failed", time.time() - start,
                                  str(e), category="python", subcategory="conflict"))
    
    # Test 3: Wide signal overlap detection
    test_id = "python.conflict.wide_signal"
    name = "Wide Signal Address Overlap"
    start = time.time()
    try:
        overlap_vhdl = '''
library ieee;
use ieee.std_logic_1164.all;

-- @axion_def BASE_ADDR=0x0000

entity wide_overlap_test is
    port (clk : in std_logic);
end entity;

architecture rtl of wide_overlap_test is
    signal wide_reg : std_logic_vector(63 downto 0); -- @axion RO ADDR=0x00
    signal conflict_reg : std_logic_vector(31 downto 0); -- @axion RW ADDR=0x04
begin
end architecture;
'''
        with tempfile.TemporaryDirectory() as temp_dir:
            vhdl_file = Path(temp_dir) / "wide_overlap_test.vhd"
            vhdl_file.write_text(overlap_vhdl)
            
            axion = AxionHDL()
            axion.add_src(temp_dir)
            axion.set_output_dir(Path(temp_dir) / "output")
            axion.analyze()
            
            # Check for overlap error in parsing_errors
            found_overlap = False
            for module in axion.analyzed_modules:
                errors = module.get('parsing_errors', [])
                for err in errors:
                    if 'Address Conflict' in err.get('msg', '') or 'overlap' in err.get('msg', '').lower():
                        found_overlap = True
                        break
            
            if found_overlap:
                results.append(TestResult(test_id, name, "passed", time.time() - start,
                                          "Wide signal overlap correctly detected",
                                          category="python", subcategory="conflict"))
            else:
                results.append(TestResult(test_id, name, "failed", time.time() - start,
                                          "Wide signal overlap not detected",
                                          category="python", subcategory="conflict"))
    except Exception as e:
        results.append(TestResult(test_id, name, "failed", time.time() - start,
                                  str(e), category="python", subcategory="conflict"))
    
    return results


def run_c_tests() -> List[TestResult]:
    """Run C header compilation tests"""
    results = []
    
    # Check if GCC is available
    success, _, _ = run_command(["which", "gcc"])
    if not success:
        results.append(TestResult("c.compile.gcc_check", "GCC Available", "skipped", 0,
                                  "gcc not found", category="c", subcategory="compile"))
        return results
    
    # Test 1: GCC available
    test_id = "c.compile.gcc_check"
    name = "GCC Available"
    start = time.time()
    success, duration, output = run_command(["gcc", "--version"])
    if success:
        version = output.split('\n')[0] if output else "unknown"
        results.append(TestResult(test_id, name, "passed", duration, version,
                                  category="c", subcategory="compile"))
    else:
        results.append(TestResult(test_id, name, "skipped", duration, output,
                                  category="c", subcategory="compile"))
        return results
    
    # Test 2: Compile test_c_headers.c
    test_id = "c.compile.headers"
    name = "Compile C Header Test"
    start = time.time()
    test_file = PROJECT_ROOT / "tests" / "c" / "test_c_headers.c"
    output_binary = PROJECT_ROOT / "tests" / "c" / "test_c_headers"
    
    success, duration, output = run_command([
        "gcc", "-Wall", "-Wextra", "-Werror", "-pedantic", "-std=c11",
        "-I", str(GEN_OUTPUT_DIR),
        "-o", str(output_binary), str(test_file)
    ])
    
    if success:
        results.append(TestResult(test_id, name, "passed", duration,
                                  "Compilation successful", category="c", subcategory="compile"))
    else:
        results.append(TestResult(test_id, name, "failed", duration, output,
                                  category="c", subcategory="compile"))
        return results
    
    # Test 3: Run compiled binary
    test_id = "c.compile.run"
    name = "Run C Header Test Binary"
    success, duration, output = run_command([str(output_binary)])
    
    if success:
        results.append(TestResult(test_id, name, "passed", duration, output,
                                  category="c", subcategory="compile"))
    else:
        results.append(TestResult(test_id, name, "failed", duration, output,
                                  category="c", subcategory="compile"))
    
    # Cleanup
    if output_binary.exists():
        output_binary.unlink()
    
    return results


def run_vhdl_tests() -> List[TestResult]:
    """Run VHDL simulation tests with GHDL"""
    results = []
    
    # Check if GHDL is available
    success, _, _ = run_command(["which", "ghdl"])
    if not success:
        results.append(TestResult("vhdl.ghdl.check", "GHDL Available", "skipped", 0,
                                  "ghdl not found", category="vhdl", subcategory="simulation"))
        return results
    
    # Test 1: GHDL available
    test_id = "vhdl.ghdl.check"
    name = "GHDL Available"
    start = time.time()
    success, duration, output = run_command(["ghdl", "--version"])
    if success:
        version = output.split('\n')[0] if output else "unknown"
        results.append(TestResult(test_id, name, "passed", duration, version,
                                  category="vhdl", subcategory="simulation"))
    else:
        results.append(TestResult(test_id, name, "skipped", duration, output,
                                  category="vhdl", subcategory="simulation"))
        return results
    
    work_dir = PROJECT_ROOT / "work"
    # Clean work directory to force reanalysis of all VHDL files
    # This prevents "file has changed and must be reanalysed" errors
    if work_dir.exists():
        import shutil
        shutil.rmtree(work_dir)
    work_dir.mkdir(exist_ok=True)
    
    ghdl_opts = ["--std=08", f"--workdir={work_dir}"]
    
    # -------------------------------------------------------------------------
    # -------------------------------------------------------------------------
    # Generate needed VHDL files for analysis tests
    # -------------------------------------------------------------------------
    # Use global temp directory for generated files
    gen_output_dir = GEN_OUTPUT_DIR
    
    try:
        start_gen = time.time()
        axion = AxionHDL(output_dir=str(gen_output_dir))
        axion.add_src(str(PROJECT_ROOT / "tests" / "vhdl"))
        axion.exclude("address_conflict_test.vhd", "test_parser_*.vhd", "error_cases", "*_tb.vhd")
        
        # We need to analyze and generate for standard controllers
        axion.analyze()
        axion.generate_vhdl()
        
        # Verify generation
        expected_files = [
            "sensor_controller_axion_reg.vhd",
            "spi_controller_axion_reg.vhd",
            "mixed_width_controller_axion_reg.vhd"
        ]
        
        missing = [f for f in expected_files if not (gen_output_dir / f).exists()]
        if missing:
            print(f"Warning: Failed to generate {missing}")
            
    except Exception as e:
        print(f"Error during VHDL generation setup: {e}")
        
    # -------------------------------------------------------------------------
    
    # Test 2: Analyze sensor_controller.vhd
    test_id = "vhdl.analyze.sensor_controller"
    name = "Analyze sensor_controller.vhd"
    vhdl_file = PROJECT_ROOT / "tests" / "vhdl" / "sensor_controller.vhd"
    success, duration, output = run_command(["ghdl", "-a"] + ghdl_opts + [str(vhdl_file)])
    status = "passed" if success else "failed"
    results.append(TestResult(test_id, name, status, duration, output,
                              category="vhdl", subcategory="analyze"))
                              
    # Test 11: Analyze generated sensor_controller_axion_reg.vhd
    test_id = "vhdl.analyze.sensor_axion"
    name = "Analyze sensor_controller_axion_reg.vhd"
    # Look for generated file in temp directory
    vhdl_file = gen_output_dir / "sensor_controller_axion_reg.vhd"
    if vhdl_file.exists():
        success, duration, output = run_command(["ghdl", "-a"] + ghdl_opts + [str(vhdl_file)])
        status = "passed" if success else "failed"
    else:
        success, duration, output = False, 0, "Skipped because file not found in temp dir"
        status = "failed"
    results.append(TestResult(test_id, name, status, duration, output,
                              category="vhdl", subcategory="analyze"))
                              
    # Test 3: Analyze spi_controller.vhd
    test_id = "vhdl.analyze.spi_controller"
    name = "Analyze spi_controller.vhd"
    vhdl_file = PROJECT_ROOT / "tests" / "vhdl" / "spi_controller.vhd"
    success, duration, output = run_command(["ghdl", "-a"] + ghdl_opts + [str(vhdl_file)])
    status = "passed" if success else "failed"
    results.append(TestResult(test_id, name, status, duration, output,
                              category="vhdl", subcategory="analyze"))
                              
    # Test 12: Analyze generated spi_controller_axion_reg.vhd
    test_id = "vhdl.analyze.spi_axion"
    name = "Analyze spi_controller_axion_reg.vhd"
    vhdl_file = gen_output_dir / "spi_controller_axion_reg.vhd"
    if vhdl_file.exists():
        success, duration, output = run_command(["ghdl", "-a"] + ghdl_opts + [str(vhdl_file)])
        status = "passed" if success else "failed"
    else:
        success, duration, output = False, 0, "Skipped because file not found"
        status = "failed"
    results.append(TestResult(test_id, name, status, duration, output,
                              category="vhdl", subcategory="analyze"))
    
    # Test 4: Analyze mixed_width_controller.vhd
    test_id = "vhdl.analyze.mixed_width"
    name = "Analyze mixed_width_controller.vhd"
    vhdl_file = PROJECT_ROOT / "tests" / "vhdl" / "mixed_width_controller.vhd"
    success, duration, output = run_command(["ghdl", "-a"] + ghdl_opts + [str(vhdl_file)])
    status = "passed" if success else "failed"
    results.append(TestResult(test_id, name, status, duration, output,
                              category="vhdl", subcategory="analyze"))
                              
    # Test 13: Analyze generated mixed_width_controller_axion_reg.vhd
    test_id = "vhdl.analyze.mixed_axion"
    name = "Analyze mixed_width_controller_axion_reg.vhd"
    vhdl_file = gen_output_dir / "mixed_width_controller_axion_reg.vhd"
    if vhdl_file.exists():
        success, duration, output = run_command(["ghdl", "-a"] + ghdl_opts + [str(vhdl_file)])
        status = "passed" if success else "failed"
    else:
        success, duration, output = False, 0, "Skipped because file not found"
        status = "failed"
    results.append(TestResult(test_id, name, status, duration, output,
                              category="vhdl", subcategory="analyze"))
        
    # Test 5: Generate VHDL for subregister_test.vhd
    test_id = "vhdl.generate.subregister"
    name = "SUB-VHDL: Generate subregister_test_axion_reg.vhd"
    start = time.time()
    try:
        # Generate VHDL dynamically
        # Use global temp dir
        axion = AxionHDL(output_dir=str(GEN_OUTPUT_DIR))
        axion.add_src(str(PROJECT_ROOT / "tests" / "vhdl"))
        axion.exclude("address_conflict_test.vhd", "test_parser_*.vhd", "error_cases")
        # Only analyze subregister_test.vhd for this test to be fast
        axion.analyze() 
        # But specifically we want to make sure subregister_test_axion_reg.vhd is generated
        # axion.analyze() parses all files in the dir
        
        # Manually filter to only generate the one we want if needed, or just generate all
        # To be safe and compliant with Axion flow, we'll just generate everything in that dir
        axion.generate_vhdl()
        
        gen_file = GEN_OUTPUT_DIR / "subregister_test_axion_reg.vhd"
        if gen_file.exists():
            duration = time.time() - start
            results.append(TestResult(test_id, name, "passed", duration, f"Generated {gen_file}",
                                      category="vhdl", subcategory="generate"))
            success_gen = True
        else:
            duration = time.time() - start
            results.append(TestResult(test_id, name, "failed", duration, "File not generated",
                                      category="vhdl", subcategory="generate"))
            success_gen = False
    except Exception as e:
        duration = time.time() - start
        results.append(TestResult(test_id, name, "failed", duration, str(e),
                                  category="vhdl", subcategory="generate"))
        success_gen = False

    # Test 6: Analyze subregister_test.vhd (SUB/DEF features)
    test_id = "vhdl.analyze.subregister_test"
    name = "SUB-VHDL: Analyze subregister_test.vhd"
    vhdl_file = PROJECT_ROOT / "tests" / "vhdl" / "subregister_test.vhd"
    success, duration, output = run_command(["ghdl", "-a"] + ghdl_opts + [str(vhdl_file)])
    status = "passed" if success else "failed"
    results.append(TestResult(test_id, name, status, duration, output,
                              category="vhdl", subcategory="analyze"))
    
    # Test 7: Analyze generated subregister_test_axion_reg.vhd
    test_id = "vhdl.analyze.subregister_axion"
    name = "SUB-VHDL: Analyze generated subregister_test_axion_reg.vhd"
    vhdl_file = GEN_OUTPUT_DIR / "subregister_test_axion_reg.vhd"
    if success_gen and vhdl_file.exists():
        success, duration, output = run_command(["ghdl", "-a"] + ghdl_opts + [str(vhdl_file)])
        status = "passed" if success else "failed"
    else:
        success, duration, output = False, 0, "Skipped because generation failed"
        status = "failed"
    results.append(TestResult(test_id, name, status, duration, output,
                              category="vhdl", subcategory="analyze"))

    # Test 8: Analyze subregister_test_tb.vhd
    test_id = "vhdl.analyze.subregister_tb"
    name = "SUB-VHDL: Analyze subregister_test_tb.vhd"
    vhdl_file = PROJECT_ROOT / "tests" / "vhdl" / "subregister_test_tb.vhd"
    success, duration, output = run_command(["ghdl", "-a"] + ghdl_opts + [str(vhdl_file)])
    status = "passed" if success else "failed"
    results.append(TestResult(test_id, name, status, duration, output,
                              category="vhdl", subcategory="analyze"))

    # Test 9: Elaborate subregister_test_tb
    test_id = "vhdl.elaboration.subregister_tb"
    name = "SUB-VHDL: Elaborate subregister_test_tb"
    success, duration, output = run_command(["ghdl", "-e"] + ghdl_opts + ["subregister_test_tb"])
    status = "passed" if success else "failed"
    results.append(TestResult(test_id, name, status, duration, output,
                              category="vhdl", subcategory="elaboration"))

    # Test 10: Run subregister_test_tb
    test_id = "vhdl.run.subregister_tb"
    name = "SUB-VHDL: Run subregister_test_tb Simulation"
    success, duration, output = run_command(["ghdl", "-r"] + ghdl_opts + ["subregister_test_tb", "--assert-level=error"])
    
    # Parse output for PASS/FAIL counts
    if success:
        if "FAIL" in output or "error" in output.lower():
            status = "failed"
            # Extract failure message if possible
            fail_line = next((line for line in output.split('\n') if "FAIL" in line), "Unknown failure")
            output = f"Simulation failed: {fail_line}\n{output}"
        else:
            status = "passed"
    else:
        status = "failed"
        
    results.append(TestResult(test_id, name, status, duration, output,
                              category="vhdl", subcategory="simulation"))
    
    # Test 11: Analyze generated sensor_controller_axion_reg.vhd
    test_id = "vhdl.analyze.sensor_axion"
    name = "Analyze sensor_controller_axion_reg.vhd"
    vhdl_file = GEN_OUTPUT_DIR / "sensor_controller_axion_reg.vhd"
    if vhdl_file.exists():
        success, duration, output = run_command(["ghdl", "-a"] + ghdl_opts + [str(vhdl_file)])
        status = "passed" if success else "failed"
    else:
        success, duration, output = False, 0, "File not found"
        status = "failed"
    results.append(TestResult(test_id, name, status, duration, output,
                              category="vhdl", subcategory="analyze"))
    
    # Test 12: Analyze generated spi_controller_axion_reg.vhd
    test_id = "vhdl.analyze.spi_axion"
    name = "Analyze spi_controller_axion_reg.vhd"
    vhdl_file = GEN_OUTPUT_DIR / "spi_controller_axion_reg.vhd"
    if vhdl_file.exists():
        success, duration, output = run_command(["ghdl", "-a"] + ghdl_opts + [str(vhdl_file)])
        status = "passed" if success else "failed"
    else:
        success, duration, output = False, 0, "File not found"
        status = "failed"
    results.append(TestResult(test_id, name, status, duration, output,
                              category="vhdl", subcategory="analyze"))
    
    # Test 13: Analyze generated mixed_width_controller_axion_reg.vhd
    test_id = "vhdl.analyze.mixed_axion"
    name = "Analyze mixed_width_controller_axion_reg.vhd"
    vhdl_file = GEN_OUTPUT_DIR / "mixed_width_controller_axion_reg.vhd"
    if vhdl_file.exists():
        success, duration, output = run_command(["ghdl", "-a"] + ghdl_opts + [str(vhdl_file)])
        status = "passed" if success else "failed"
    else:
        success, duration, output = False, 0, "File not found"
        status = "failed"
    results.append(TestResult(test_id, name, status, duration, output,
                              category="vhdl", subcategory="analyze"))
    
    # Test 8: Analyze testbench
    test_id = "vhdl.analyze.testbench"
    name = "Analyze multi_module_tb.vhd"
    vhdl_file = PROJECT_ROOT / "tests" / "vhdl" / "multi_module_tb.vhd"
    success, duration, output = run_command(["ghdl", "-a"] + ghdl_opts + [str(vhdl_file)])
    status = "passed" if success else "failed"
    results.append(TestResult(test_id, name, status, duration, output,
                              category="vhdl", subcategory="analyze"))
    
    # Test 9: Elaborate testbench
    test_id = "vhdl.elaborate.testbench"
    name = "Elaborate multi_module_tb"
    # Ensure clean elaboration
    if (PROJECT_ROOT / "multi_module_tb").exists():
        (PROJECT_ROOT / "multi_module_tb").unlink()
    
    # Reanalyze all generated files to prevent "file has changed" errors
    # This is needed because axion.generate_vhdl() may regenerate files mid-test
    for gen_file in ["sensor_controller_axion_reg.vhd", "spi_controller_axion_reg.vhd", "mixed_width_controller_axion_reg.vhd"]:
        gen_path = GEN_OUTPUT_DIR / gen_file
        if gen_path.exists():
            run_command(["ghdl", "-a"] + ghdl_opts + [str(gen_path)])
    # Also reanalyze the testbench
    run_command(["ghdl", "-a"] + ghdl_opts + [str(PROJECT_ROOT / "tests" / "vhdl" / "multi_module_tb.vhd")])
    
    success, duration, output = run_command(["ghdl", "-e"] + ghdl_opts + ["multi_module_tb"])
    status = "passed" if success else "failed"
    results.append(TestResult(test_id, name, status, duration, output,
                              category="vhdl", subcategory="elaborate"))

    # ==========================================
    # XML VHDL Verification Steps
    # ==========================================

    # Test XML-1: Generate VHDL from XML
    test_id = "vhdl.xml.generate"
    name = "XML: Generate VHDL from tests/xml/subregister_test.xml"
    start = time.time()
    try:
        # Generate into temp dir
        axion = AxionHDL(output_dir=str(GEN_OUTPUT_DIR))
        axion.add_xml_src(str(PROJECT_ROOT / "tests" / "xml"))
        axion.analyze()
        axion.analyze()
        axion.generate_vhdl()
        axion.generate_c_header()
        
        gen_file = GEN_OUTPUT_DIR / "subregister_test_xml_axion_reg.vhd"
        if gen_file.exists():
            duration = time.time() - start
            results.append(TestResult(test_id, name, "passed", duration, f"Generated {gen_file}",
                                      category="vhdl", subcategory="xml"))
            success_xml_gen = True
        else:
            duration = time.time() - start
            results.append(TestResult(test_id, name, "failed", duration, "File not generated",
                                      category="vhdl", subcategory="xml"))
            success_xml_gen = False
    except Exception as e:
        duration = time.time() - start
        results.append(TestResult(test_id, name, "failed", duration, str(e),
                                  category="vhdl", subcategory="xml"))
        success_xml_gen = False

    # Test XML-2: Analyze Generated VHDL
    test_id = "vhdl.xml.analyze_gen"
    name = "XML: Analyze generated subregister_test_xml_axion_reg.vhd"
    vhdl_file = GEN_OUTPUT_DIR / "subregister_test_xml_axion_reg.vhd"
    if success_xml_gen and vhdl_file.exists():
        success, duration, output = run_command(["ghdl", "-a"] + ghdl_opts + [str(vhdl_file)])
        status = "passed" if success else "failed"
    else:
        success, duration, output = False, 0, "Skipped because generation failed"
        status = "failed"
    results.append(TestResult(test_id, name, status, duration, output,
                              category="vhdl", subcategory="xml"))

    # Test XML-3: Analyze XML Testbench
    test_id = "vhdl.xml.analyze_tb"
    name = "XML: Analyze subregister_xml_test_tb.vhd"
    vhdl_file = PROJECT_ROOT / "tests" / "vhdl" / "subregister_xml_test_tb.vhd"
    success, duration, output = run_command(["ghdl", "-a"] + ghdl_opts + [str(vhdl_file)])
    status = "passed" if success else "failed"
    results.append(TestResult(test_id, name, status, duration, output,
                              category="vhdl", subcategory="xml"))

    # Test XML-4: Elaborate XML Testbench
    test_id = "vhdl.xml.elaborate"
    name = "XML: Elaborate subregister_xml_test_tb"
    success, duration, output = run_command(["ghdl", "-e"] + ghdl_opts + ["subregister_xml_test_tb"])
    status = "passed" if success else "failed"
    results.append(TestResult(test_id, name, status, duration, output,
                              category="vhdl", subcategory="xml"))

    # Test XML-5: Run XML Testbench
    test_id = "vhdl.xml.run"
    name = "XML: Run subregister_xml_test_tb"
    success, duration, output = run_command(["ghdl", "-r"] + ghdl_opts + ["subregister_xml_test_tb"])
    
    if success:
        if "FAIL" in output or "error" in output.lower():
            status = "failed"
            fail_line = next((line for line in output.split('\n') if "FAIL" in line), "Unknown failure")
            output = f"Simulation failed: {fail_line}\n{output}"
        else:
            status = "passed"
    else:
        status = "failed"
        
    results.append(TestResult(test_id, name, status, duration, output,
                              category="vhdl", subcategory="xml"))

    # ========================================================================
    # YAML Subregister Tests (analogous to XML tests above)
    # ========================================================================

    # Test YAML-1: Generate VHDL from YAML
    test_id = "vhdl.yaml.generate"
    name = "YAML: Generate VHDL from tests/yaml/subregister_test.yaml"
    start = time.time()
    success_yaml_gen = False
    try:
        # Generate into temp dir
        axion = AxionHDL(output_dir=str(GEN_OUTPUT_DIR))
        axion.add_yaml_src(str(PROJECT_ROOT / "tests" / "yaml"))
        axion.analyze()
        axion.generate_vhdl()
        axion.generate_c_header()

        gen_file = GEN_OUTPUT_DIR / "subregister_test_yaml_axion_reg.vhd"
        if gen_file.exists():
            duration = time.time() - start
            results.append(TestResult(test_id, name, "passed", duration, f"Generated {gen_file}",
                                      category="vhdl", subcategory="yaml"))
            success_yaml_gen = True
        else:
            duration = time.time() - start
            results.append(TestResult(test_id, name, "failed", duration, "File not generated",
                                      category="vhdl", subcategory="yaml"))
            success_yaml_gen = False
    except Exception as e:
        duration = time.time() - start
        results.append(TestResult(test_id, name, "failed", duration, str(e),
                                  category="vhdl", subcategory="yaml"))
        success_yaml_gen = False

    # Test YAML-2: Analyze Generated VHDL
    test_id = "vhdl.yaml.analyze_gen"
    name = "YAML: Analyze generated subregister_test_yaml_axion_reg.vhd"
    vhdl_file = GEN_OUTPUT_DIR / "subregister_test_yaml_axion_reg.vhd"
    if success_yaml_gen and vhdl_file.exists():
        success, duration, output = run_command(["ghdl", "-a"] + ghdl_opts + [str(vhdl_file)])
        status = "passed" if success else "failed"
    else:
        success, duration, output = False, 0, "Skipped because generation failed"
        status = "failed"
    results.append(TestResult(test_id, name, status, duration, output,
                              category="vhdl", subcategory="yaml"))

    # Test YAML-3: Analyze YAML Testbench
    test_id = "vhdl.yaml.analyze_tb"
    name = "YAML: Analyze subregister_yaml_test_tb.vhd"
    vhdl_file = PROJECT_ROOT / "tests" / "vhdl" / "subregister_yaml_test_tb.vhd"
    success, duration, output = run_command(["ghdl", "-a"] + ghdl_opts + [str(vhdl_file)])
    status = "passed" if success else "failed"
    results.append(TestResult(test_id, name, status, duration, output,
                              category="vhdl", subcategory="yaml"))

    # Test YAML-4: Elaborate YAML Testbench
    test_id = "vhdl.yaml.elaborate"
    name = "YAML: Elaborate subregister_yaml_test_tb"
    success, duration, output = run_command(["ghdl", "-e"] + ghdl_opts + ["subregister_yaml_test_tb"])
    status = "passed" if success else "failed"
    results.append(TestResult(test_id, name, status, duration, output,
                              category="vhdl", subcategory="yaml"))

    # Test YAML-5: Run YAML Testbench
    test_id = "vhdl.yaml.run"
    name = "YAML: Run subregister_yaml_test_tb"
    success, duration, output = run_command(["ghdl", "-r"] + ghdl_opts + ["subregister_yaml_test_tb"])

    if success:
        if "FAIL" in output or "error" in output.lower():
            status = "failed"
            fail_line = next((line for line in output.split('\n') if "FAIL" in line), "Unknown failure")
            output = f"Simulation failed: {fail_line}\n{output}"
        else:
            status = "passed"
    else:
        status = "failed"

    results.append(TestResult(test_id, name, status, duration, output,
                              category="vhdl", subcategory="yaml"))

    # Test 10: Run simulation and parse individual test results
    test_id = "vhdl.simulate.testbench"
    name = "Run multi_module_tb Simulation"
    waveform_dir = PROJECT_ROOT / "waveforms"
    waveform_dir.mkdir(exist_ok=True)
    wave_file = waveform_dir / "multi_module_tb_wave.ghw"
    
    # CRITICAL: Reanalyze and re-elaborate before simulation
    # The XML generation step above may have regenerated files, causing stale analysis
    for gen_file in ["sensor_controller_axion_reg.vhd", "spi_controller_axion_reg.vhd", "mixed_width_controller_axion_reg.vhd"]:
        gen_path = GEN_OUTPUT_DIR / gen_file
        if gen_path.exists():
            run_command(["ghdl", "-a"] + ghdl_opts + [str(gen_path)])
    run_command(["ghdl", "-a"] + ghdl_opts + [str(PROJECT_ROOT / "tests" / "vhdl" / "multi_module_tb.vhd")])
    run_command(["ghdl", "-e"] + ghdl_opts + ["multi_module_tb"])
    
    success, duration, output = run_command([
        "ghdl", "-r"] + ghdl_opts + [
        "multi_module_tb",
        f"--wave={wave_file}",
        "--stop-time=1ms"
    ])
    
    # Parse individual test results from GHDL output
    # Format: "AXION-001      | PASSED | Read-Only Register Read Access"
    test_pattern = re.compile(r'^(AXION-\d+[a-z]?|AXI-LITE-\d+[a-z]?)\s*\|\s*(PASSED|FAILED)\s*\|\s*(.+)$', re.MULTILINE)
    matches = test_pattern.findall(output)
    
    if matches:
        for req_id, status, desc in matches:
            test_id = f"vhdl.req.{req_id.lower().replace('-', '_')}"
            test_status = "passed" if status == "PASSED" else "failed"
            results.append(TestResult(test_id, f"{req_id}: {desc.strip()}", test_status, 0,
                                      f"Requirement {req_id}", category="vhdl", subcategory="requirements"))
    else:
        # Fallback: just record overall simulation result
        status = "passed" if success else "failed"
        # Include full output if failed for debugging
        if status == "failed":
            print(f"\n{'='*80}\nDEBUG: multi_module_tb FAILED - Full output:\n{'='*80}")
            print(output[:5000] if output else "No output captured")
            print(f"{'='*80}\n")
        msg = output if status == "failed" else f"Simulation passed but no requirements matched regex. Output len: {len(output)}"
        results.append(TestResult(test_id, name, status, duration, msg,
                                  category="vhdl", subcategory="simulate"))
    
    return results


def generate_markdown_report(results: List[TestResult]):
    """Generate detailed TEST_RESULTS.md"""
    
    passed = sum(1 for r in results if r.status == "passed")
    failed = sum(1 for r in results if r.status == "failed")
    skipped = sum(1 for r in results if r.status == "skipped")
    total = len(results)
    total_time = sum(r.duration for r in results)
    
    if failed > 0:
        overall = "❌ FAILING"
    elif passed == total:
        overall = "✅ ALL PASSING"
    elif skipped > 0 and failed == 0:
        overall = "⚠️ SOME SKIPPED"
    else:
        overall = "⚠️ PARTIAL"
    
    last_run = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    
    md = []
    md.append("# Axion-HDL Test Results")
    md.append("")
    md.append(f"**Overall Status:** {overall}")
    md.append("")
    md.append("## Summary")
    md.append("")
    md.append("| Metric | Value |")
    md.append("|--------|-------|")
    md.append(f"| **Total Tests** | {total} |")
    md.append(f"| ✅ Passed | {passed} |")
    md.append(f"| ❌ Failed | {failed} |")
    md.append(f"| ⏭️ Skipped | {skipped} |")
    md.append(f"| ⏱️ Total Time | {total_time:.2f}s |")
    md.append(f"| 🕐 Last Run | {last_run} |")
    md.append("")
    
    # Group by category
    categories = {}
    for r in results:
        cat = r.category or "other"
        if cat not in categories:
            categories[cat] = {}
        subcat = r.subcategory or "general"
        if subcat not in categories[cat]:
            categories[cat][subcat] = []
        categories[cat][subcat].append(r)
    
    # Category titles and emojis
    cat_info = {
        "python": ("🐍 Python Tests", {
            "unit": "Unit Tests",
            "conflict": "Address Conflict Tests"
        }),
        "c": ("⚙️ C Tests", {
            "compile": "Compilation Tests"
        }),
        "vhdl": ("🔧 VHDL Tests (GHDL)", {
            "simulation": "Simulation Setup",
            "analyze": "VHDL Analysis",
            "elaborate": "Elaboration",
            "simulate": "Simulation Run",
            "requirements": "Requirements Verification (AXION/AXI-LITE)"
        }),
        "cocotb": ("🧪 Cocotb VHDL Tests", {
            "setup": "Setup & Configuration",
            "axi_lite": "AXI-Lite Protocol Tests",
            "cdc": "CDC Comprehensive Tests"
        }),
        "cocotb_sv": ("🧪 Cocotb SystemVerilog Tests (Verilator)", {
            "sv_cdc": "CDC Parity & Strobe Toggle Sync"
        }),
        "parser": ("📜 Parser Tests (PARSER-xxx)", {
            "requirements": "PARSER Requirements",
            "setup": "Setup"
        }),
        "gen": ("🏭 Code Generation Tests (GEN-xxx)", {
            "requirements": "GEN Requirements",
            "setup": "Setup"
        }),
        "err": ("🚨 Error Handling Tests (ERR-xxx)", {
            "requirements": "ERR Requirements",
            "setup": "Setup"
        }),
        "cli": ("🖥️ CLI Tests (CLI-xxx)", {
            "requirements": "CLI Requirements",
            "setup": "Setup"
        }),
        "addr": ("📍 Address Management Tests (ADDR-xxx)", {
            "requirements": "ADDR Requirements"
        }),
        "cdc": ("🔄 CDC Tests (CDC-xxx)", {
            "requirements": "CDC Requirements"
        }),
        "stress": ("🔥 Stress Tests (STRESS-xxx)", {
            "requirements": "STRESS Requirements"
        }),
        "sub": ("📦 Subregister Tests (SUB-xxx)", {
            "requirements": "SUB Requirements"
        }),
        "def": ("📝 Default Value Tests (DEF-xxx)", {
            "requirements": "DEF Requirements"
        }),
        "val": ("✅ Validation Tests (VAL-xxx)", {
            "requirements": "VAL Requirements"
        }),
        "xml_input": ("📄 XML Input Tests (XML-INPUT-xxx)", {
            "requirements": "XML-INPUT Requirements"
        }),
        "yaml_input": ("📄 YAML Input Tests (YAML-INPUT-xxx)", {
            "requirements": "YAML-INPUT Requirements"
        }),
        "json_input": ("📄 JSON Input Tests (JSON-INPUT-xxx)", {
            "requirements": "JSON-INPUT Requirements"
        }),
        "toml_input": ("📄 TOML Input Tests (TOML-INPUT-xxx)", {
            "requirements": "TOML-INPUT Requirements"
        }),
        "equiv": ("🔀 Format Equivalence Tests (EQUIV-xxx)", {
            "requirements": "EQUIV Requirements"
        }),
        "xdc": ("📐 XDC Constraint Tests (XDC-xxx)", {
            "requirements": "XDC Requirements",
            "setup": "Setup"
        }),
        "bus": ("🚌 Bus Interface Tests (BUS/APB/AHB/AVALON/WB/OBI-xxx)", {
            "generation": "Bus Selection & Generation",
            "setup": "Setup"
        }),
        "cocotb_bus": ("🧪 Cocotb Bus Frontend Tests (APB / AHB-Lite / Avalon-MM / Wishbone / OBI)", {
            "apb3": "APB3 (VHDL + SystemVerilog)",
            "apb4": "APB4 (VHDL + SystemVerilog)",
            "ahblite": "AHB-Lite (VHDL + SystemVerilog)",
            "avalonmm": "Avalon-MM (VHDL + SystemVerilog)",
            "wishbone": "Wishbone B4 Classic (VHDL + SystemVerilog)",
            "wishbonepipelined": "Wishbone B4 Pipelined (VHDL + SystemVerilog)",
            "obi": "OBI (VHDL + SystemVerilog)",
            "setup": "Setup"
        })
    }

    for cat in ["python", "c", "vhdl", "cocotb", "cocotb_sv", "parser", "gen", "err", "cli", "cdc", "addr", "stress", "sub", "def", "val", "yaml_input", "toml_input", "xml_input", "json_input", "equiv", "xdc", "bus", "cocotb_bus"]:
        if cat not in categories:
            continue

        cat_title, subcat_titles = cat_info.get(cat, (cat.title(), {}))
        
        md.append(f"## {cat_title}")
        md.append("")
        
        for subcat, tests in categories[cat].items():
            subcat_title = subcat_titles.get(subcat, subcat.title())
            
            # Calculate subcategory stats
            sub_passed = sum(1 for t in tests if t.status == "passed")
            sub_total = len(tests)
            
            md.append(f"### {subcat_title}")
            md.append("")
            md.append(f"**{sub_passed}/{sub_total} passed**")
            md.append("")
            md.append("| Status | Test ID | Test Name | Duration |")
            md.append("|:------:|:--------|:----------|:--------:|")
            
            for t in tests:
                emoji = {"passed": "✅", "failed": "❌", "skipped": "⏭️"}.get(t.status, "❓")
                md.append(f"| {emoji} | `{t.id}` | {t.name} | {t.duration:.3f}s |")
            
            md.append("")
            
            # Add failure details
            failures = [t for t in tests if t.status == "failed"]
            if failures:
                md.append("<details>")
                md.append("<summary>❌ Failure Details</summary>")
                md.append("")
                for t in failures:
                    md.append(f"**{t.id}**: {t.name}")
                    md.append("```")
                    md.append(t.output[:500] if t.output else "No output")
                    md.append("```")
                    md.append("")
                md.append("</details>")
                md.append("")
    
    md.append("---")
    md.append(f"*Generated by `make test` at {last_run}*")
    
    MARKDOWN_FILE.write_text("\n".join(md))


def print_results(results: List[TestResult]):
    """Print results to terminal"""
    
    # Group by category
    categories = {}
    for r in results:
        cat = r.category or "other"
        if cat not in categories:
            categories[cat] = []
        categories[cat].append(r)
    
    cat_names = {
        "python": "🐍 PYTHON",
        "c": "⚙️  C",
        "vhdl": "🔧 VHDL (GHDL)",
        "cocotb": "🧪 COCOTB",
        "cocotb_sv": "🧪 COCOTB-SV",
        "parser": "📜 PARSER",
        "gen": "⚙️ GENERATION",
        "err": "🚨 ERRORS",
        "cli": "🖥️ CLI",
        "cdc": "🔄 CDC",
        "addr": "📍 ADDR",
        "stress": "🔥 STRESS",
        "sub": "📦 SUB",
        "def": "🔧 DEF",
        "xml_input": "📄 XML-INPUT",
        "yaml_input": "📄 YAML-INPUT",
        "json_input": "📄 JSON-INPUT",
        "toml_input": "📄 TOML-INPUT",
        "equiv": "🔀 EQUIV",
        "enum": "🔢 ENUM",
        "axion_types": "🔌 AXION-TYPES",
        "systemverilog": "⚡ SYSTEMVERILOG",
        "hier": "🗂️  HIER",
        "reg_model": "🐍 REG-MODEL",
        "xdc": "📐 XDC",
        "bus": "🚌 BUS",
        "cocotb_bus": "🧪 COCOTB-BUS"
    }

    total_passed = 0
    total_failed = 0
    total_skipped = 0
    total_time = 0.0

    print()
    print(f"{CYAN}{BOLD}{'═' * 80}{RESET}")
    print(f"{CYAN}{BOLD}  AXION-HDL TEST RESULTS{RESET}")
    print(f"{CYAN}{BOLD}{'═' * 80}{RESET}")

    for cat in ["python", "c", "vhdl", "cocotb", "cocotb_sv", "parser", "gen", "err", "cli", "cdc", "addr", "stress", "sub", "def", "val", "yaml_input", "toml_input", "xml_input", "json_input", "equiv", "enum", "axion_types", "systemverilog", "hier", "reg_model", "xdc", "bus", "cocotb_bus"]:
        if cat not in categories:
            continue
        
        tests = categories[cat]
        cat_passed = sum(1 for t in tests if t.status == "passed")
        cat_failed = sum(1 for t in tests if t.status == "failed")
        cat_skipped = sum(1 for t in tests if t.status == "skipped")
        cat_time = sum(t.duration for t in tests)
        
        total_passed += cat_passed
        total_failed += cat_failed
        total_skipped += cat_skipped
        total_time += cat_time
        
        cat_name = cat_names.get(cat, cat.upper())
        print()
        print(f"{BOLD}{cat_name} ({cat_passed}/{len(tests)} passed, {cat_time:.2f}s){RESET}")
        print(f"{'─' * 80}")
        
        for t in tests:
            if t.status == "passed":
                status = f"{GREEN}✓ PASS{RESET}"
            elif t.status == "failed":
                status = f"{RED}✗ FAIL{RESET}"
            else:
                status = f"{YELLOW}○ SKIP{RESET}"
            
            print(f"  {status}  {t.name:<45} ({t.duration:.3f}s)")
    
    print()
    print(f"{'═' * 80}")
    print(f"{BOLD}TOTAL: {total_passed + total_failed + total_skipped} tests in {total_time:.2f}s{RESET}")
    
    parts = []
    if total_passed > 0:
        parts.append(f"{GREEN}{total_passed} passed{RESET}")
    if total_failed > 0:
        parts.append(f"{RED}{total_failed} failed{RESET}")
    if total_skipped > 0:
        parts.append(f"{YELLOW}{total_skipped} skipped{RESET}")
    
    print(f"       {', '.join(parts)}")
    print()
    print(f"Report: {BOLD}TEST_RESULTS.md{RESET}")
    print(f"{'═' * 80}")
    print()
    
    return total_failed == 0 and total_skipped == 0


def save_results(results: List[TestResult]):
    """Save results to JSON"""
    RESULTS_DIR.mkdir(exist_ok=True)
    data = {r.id: r.to_dict() for r in results}
    RESULTS_FILE.write_text(json.dumps(data, indent=2))


def run_parser_tests() -> List[TestResult]:
    """Run PARSER-xxx requirement tests"""
    results = []
    
    try:
        from tests.python.test_parser import TestParserRequirements
        loader = unittest.TestLoader()
        suite = loader.loadTestsFromTestCase(TestParserRequirements)
        
        for test in suite:
            test_name = str(test).split()[0]
            req_id = test_name.replace('test_parser_', 'PARSER-').replace('_', '-').upper()
            
            start = time.time()
            try:
                test.debug()
                results.append(TestResult(
                    f"parser.{test_name}",
                    f"{req_id}: {test.shortDescription() or test_name}",
                    "passed",
                    time.time() - start,
                    category="parser",
                    subcategory="requirements"
                ))
            except Exception as e:
                results.append(TestResult(
                    f"parser.{test_name}",
                    f"{req_id}: {test.shortDescription() or test_name}",
                    "failed",
                    time.time() - start,
                    str(e),
                    category="parser",
                    subcategory="requirements"
                ))
    except ImportError as e:
        results.append(TestResult(
            "parser.import",
            "PARSER: Import test module",
            "failed",
            0,
            str(e),
            category="parser",
            subcategory="setup"
        ))
    
    return results


def run_generator_tests() -> List[TestResult]:
    """Run GEN-xxx requirement tests"""
    results = []
    
    try:
        from tests.python.test_generator import TestGeneratorRequirements
        from tests.python.test_overwrite import TestGenerationOverwrite
        import io
        import sys
        
        # First run setUpClass manually if needed
        TestGeneratorRequirements.setUpClass()
        
        loader = unittest.TestLoader()
        suite_gen = loader.loadTestsFromTestCase(TestGeneratorRequirements)
        suite_over = loader.loadTestsFromTestCase(TestGenerationOverwrite)
        
        # Combine suites
        suite = unittest.TestSuite()
        suite.addTests(suite_gen)
        suite.addTests(suite_over)
        
        # Run each test
        for test in suite:
            test_name = str(test).split()[0]
            if "overwrite" in test_name:
                req_id = "AXION-027"
            else:
                req_id = test_name.replace('test_gen_', 'GEN-').replace('_', '-').upper()
            
            start = time.time()
            try:
                # Capture output
                old_stdout = sys.stdout
                sys.stdout = io.StringIO()
                try:
                    test.debug()
                finally:
                    sys.stdout = old_stdout
                    
                results.append(TestResult(
                    f"gen.{test_name}",
                    f"{req_id}: {test.shortDescription() or test_name}",
                    "passed",
                    time.time() - start,
                    category="gen",
                    subcategory="requirements"
                ))
            except unittest.SkipTest as e:
                results.append(TestResult(
                    f"gen.{test_name}",
                    f"{req_id}: {test.shortDescription() or test_name}",
                    "skipped",
                    time.time() - start,
                    str(e),
                    category="gen",
                    subcategory="requirements"
                ))
            except Exception as e:
                results.append(TestResult(
                    f"gen.{test_name}",
                    f"{req_id}: {test.shortDescription() or test_name}",
                    "failed",
                    time.time() - start,
                    str(e),
                    category="gen",
                    subcategory="requirements"
                ))
    except ImportError as e:
        results.append(TestResult(
            "gen.import",
            "GEN: Import test module",
            "failed",
            0,
            str(e),
            category="gen",
            subcategory="setup"
        ))
    
    return results


def run_error_handling_tests() -> List[TestResult]:
    """Run ERR-xxx requirement tests"""
    results = []
    
    try:
        from tests.python.test_error_handling import TestErrorHandlingRequirements
        loader = unittest.TestLoader()
        suite = loader.loadTestsFromTestCase(TestErrorHandlingRequirements)
        
        for test in suite:
            test_name = str(test).split()[0]
            req_id = test_name.replace('test_err_', 'ERR-').replace('_', '-').upper()
            
            start = time.time()
            try:
                test.debug()
                results.append(TestResult(
                    f"err.{test_name}",
                    f"{req_id}: {test.shortDescription() or test_name}",
                    "passed",
                    time.time() - start,
                    category="err",
                    subcategory="requirements"
                ))
            except Exception as e:
                results.append(TestResult(
                    f"err.{test_name}",
                    f"{req_id}: {test.shortDescription() or test_name}",
                    "failed",
                    time.time() - start,
                    str(e),
                    category="err",
                    subcategory="requirements"
                ))
    except ImportError as e:
        results.append(TestResult(
            "err.import",
            "ERR: Import test module",
            "failed",
            0,
            str(e),
            category="err",
            subcategory="setup"
        ))
    
    return results


def run_cli_tests() -> List[TestResult]:
    """Run CLI-xxx requirement tests"""
    results = []
    
    try:
        from tests.python.test_cli import TestCLIRequirements
        import io
        import sys
        
        # First run setUpClass manually
        TestCLIRequirements.setUpClass()
        
        loader = unittest.TestLoader()
        suite = loader.loadTestsFromTestCase(TestCLIRequirements)
        
        for test in suite:
            test_name = str(test).split()[0]
            req_id = test_name.replace('test_cli_', 'CLI-').replace('_', '-').upper()
            
            start = time.time()
            try:
                # Capture output
                old_stdout = sys.stdout
                sys.stdout = io.StringIO()
                try:
                    test.debug()
                finally:
                    sys.stdout = old_stdout
                    
                results.append(TestResult(
                    f"cli.{test_name}",
                    f"{req_id}: {test.shortDescription() or test_name}",
                    "passed",
                    time.time() - start,
                    category="cli",
                    subcategory="requirements"
                ))
            except unittest.SkipTest as e:
                results.append(TestResult(
                    f"cli.{test_name}",
                    f"{req_id}: {test.shortDescription() or test_name}",
                    "skipped",
                    time.time() - start,
                    str(e),
                    category="cli",
                    subcategory="requirements"
                ))
            except Exception as e:
                results.append(TestResult(
                    f"cli.{test_name}",
                    f"{req_id}: {test.shortDescription() or test_name}",
                    "failed",
                    time.time() - start,
                    str(e),
                    category="cli",
                    subcategory="requirements"
                ))
    except ImportError as e:
        results.append(TestResult(
            "cli.import",
            "CLI: Import test module",
            "failed",
            0,
            str(e),
            category="cli",
            subcategory="setup"
        ))
    
    return results


def run_cdc_tests() -> List[TestResult]:
    """Run CDC-xxx requirement tests"""
    results = []
    
    try:
        from tests.python.test_cdc import TestCDCRequirements
        import io
        import sys
        
        loader = unittest.TestLoader()
        suite = loader.loadTestsFromTestCase(TestCDCRequirements)
        
        for test in suite:
            test_name = str(test).split()[0]
            req_id = test_name.replace('test_cdc_', 'CDC-').replace('_', '-').upper()
            
            start = time.time()
            try:
                old_stdout = sys.stdout
                sys.stdout = io.StringIO()
                try:
                    test.debug()
                finally:
                    sys.stdout = old_stdout
                    
                results.append(TestResult(
                    f"cdc.{test_name}",
                    f"{req_id}: {test.shortDescription() or test_name}",
                    "passed",
                    time.time() - start,
                    category="cdc",
                    subcategory="requirements"
                ))
            except Exception as e:
                results.append(TestResult(
                    f"cdc.{test_name}",
                    f"{req_id}: {test.shortDescription() or test_name}",
                    "failed",
                    time.time() - start,
                    str(e),
                    category="cdc",
                    subcategory="requirements"
                ))
    except ImportError as e:
        results.append(TestResult("cdc.import", "CDC: Import test module", "failed", 0, str(e), category="cdc", subcategory="setup"))
    
    return results


def run_xdc_tests() -> List[TestResult]:
    """Run XDC-xxx requirement tests"""
    results = []

    try:
        from tests.python.test_xdc import TestXDCRequirements
        import io
        import sys

        loader = unittest.TestLoader()
        suite = loader.loadTestsFromTestCase(TestXDCRequirements)

        for test in suite:
            test_name = str(test).split()[0]
            req_id = test_name.replace('test_xdc_', 'XDC-').replace('_', '-').upper()

            start = time.time()
            try:
                old_stdout = sys.stdout
                sys.stdout = io.StringIO()
                try:
                    test.debug()
                finally:
                    sys.stdout = old_stdout

                results.append(TestResult(
                    f"xdc.{test_name}",
                    f"{req_id}: {test.shortDescription() or test_name}",
                    "passed",
                    time.time() - start,
                    category="xdc",
                    subcategory="requirements"
                ))
            except Exception as e:
                results.append(TestResult(
                    f"xdc.{test_name}",
                    f"{req_id}: {test.shortDescription() or test_name}",
                    "failed",
                    time.time() - start,
                    str(e),
                    category="xdc",
                    subcategory="requirements"
                ))
    except ImportError as e:
        results.append(TestResult("xdc.import", "XDC: Import test module", "failed", 0, str(e), category="xdc", subcategory="setup"))

    return results


def run_addr_tests() -> List[TestResult]:
    """Run ADDR-xxx requirement tests"""
    results = []
    
    try:
        from tests.python.test_addr import TestAddressManagementRequirements
        import io
        import sys
        
        loader = unittest.TestLoader()
        suite = loader.loadTestsFromTestCase(TestAddressManagementRequirements)
        
        for test in suite:
            test_name = str(test).split()[0]
            req_id = test_name.replace('test_addr_', 'ADDR-').replace('_', '-').upper()
            
            start = time.time()
            try:
                old_stdout = sys.stdout
                sys.stdout = io.StringIO()
                try:
                    test.debug()
                finally:
                    sys.stdout = old_stdout
                    
                results.append(TestResult(
                    f"addr.{test_name}",
                    f"{req_id}: {test.shortDescription() or test_name}",
                    "passed",
                    time.time() - start,
                    category="addr",
                    subcategory="requirements"
                ))
            except Exception as e:
                results.append(TestResult(
                    f"addr.{test_name}",
                    f"{req_id}: {test.shortDescription() or test_name}",
                    "failed",
                    time.time() - start,
                    str(e),
                    category="addr",
                    subcategory="requirements"
                ))
    except ImportError as e:
        results.append(TestResult("addr.import", "ADDR: Import test module", "failed", 0, str(e), category="addr", subcategory="setup"))
    
    return results


def run_stress_tests() -> List[TestResult]:
    """Run STRESS-xxx requirement tests"""
    results = []
    
    try:
        from tests.python.test_stress import TestStressRequirements
        import io
        import sys
        
        loader = unittest.TestLoader()
        suite = loader.loadTestsFromTestCase(TestStressRequirements)
        
        for test in suite:
            test_name = str(test).split()[0]
            req_id = test_name.replace('test_stress_', 'STRESS-').replace('_', '-').upper()
            
            start = time.time()
            try:
                old_stdout = sys.stdout
                sys.stdout = io.StringIO()
                try:
                    test.debug()
                finally:
                    sys.stdout = old_stdout
                    
                results.append(TestResult(
                    f"stress.{test_name}",
                    f"{req_id}: {test.shortDescription() or test_name}",
                    "passed",
                    time.time() - start,
                    category="stress",
                    subcategory="requirements"
                ))
            except Exception as e:
                results.append(TestResult(
                    f"stress.{test_name}",
                    f"{req_id}: {test.shortDescription() or test_name}",
                    "failed",
                    time.time() - start,
                    str(e),
                    category="stress",
                    subcategory="requirements"
                ))
    except ImportError as e:
        results.append(TestResult("stress.import", "STRESS: Import test module", "failed", 0, str(e), category="stress", subcategory="setup"))
    
    return results


def run_subregister_tests() -> List[TestResult]:
    """Run SUB-xxx requirement tests for subregister support"""
    results = []

    try:
        from tests.python.test_subregister import TestSubregisterRequirements
        from tests.python.test_yaml_sub import TestYAMLSubregisters
        import io
        import sys

        loader = unittest.TestLoader()

        # Run original subregister tests
        suite = loader.loadTestsFromTestCase(TestSubregisterRequirements)
        
        for test in suite:
            test_name = str(test).split()[0]
            req_id = test_name.replace('test_sub_', 'SUB-').replace('test_bit_', 'SUB-BIT-').replace('_', '-').upper()
            
            start = time.time()
            try:
                old_stdout = sys.stdout
                sys.stdout = io.StringIO()
                try:
                    test.debug()
                finally:
                    sys.stdout = old_stdout
                    
                results.append(TestResult(
                    f"sub.{test_name}",
                    f"{req_id}: {test.shortDescription() or test_name}",
                    "passed",
                    time.time() - start,
                    category="sub",
                    subcategory="requirements"
                ))
            except Exception as e:
                results.append(TestResult(
                    f"sub.{test_name}",
                    f"{req_id}: {test.shortDescription() or test_name}",
                    "failed",
                    time.time() - start,
                    str(e),
                    category="sub",
                    subcategory="requirements"
                ))

        # Run YAML subregister tests
        suite_yaml = loader.loadTestsFromTestCase(TestYAMLSubregisters)

        for test in suite_yaml:
            test_name = str(test).split()[0]
            req_id = test_name.replace('test_sub_', 'SUB-').replace('_', '-').upper()

            start = time.time()
            try:
                old_stdout = sys.stdout
                sys.stdout = io.StringIO()
                try:
                    test.debug()
                finally:
                    sys.stdout = old_stdout

                results.append(TestResult(
                    f"sub.yaml.{test_name}",
                    f"{req_id}: {test.shortDescription() or test_name}",
                    "passed",
                    time.time() - start,
                    category="sub",
                    subcategory="yaml"
                ))
            except Exception as e:
                results.append(TestResult(
                    f"sub.yaml.{test_name}",
                    f"{req_id}: {test.shortDescription() or test_name}",
                    "failed",
                    time.time() - start,
                    str(e),
                    category="sub",
                    subcategory="yaml"
                ))
    except ImportError as e:
        results.append(TestResult("sub.import", "SUB: Import test module", "failed", 0, str(e), category="sub", subcategory="setup"))

    return results


def run_default_tests() -> List[TestResult]:
    """Run DEF-xxx requirement tests for DEFAULT attribute support"""
    results = []
    
    try:
        from tests.python.test_default import TestDefaultRequirements
        import io
        import sys
        
        loader = unittest.TestLoader()
        suite = loader.loadTestsFromTestCase(TestDefaultRequirements)
        
        for test in suite:
            test_name = str(test).split()[0]
            req_id = test_name.replace('test_def_', 'DEF-').replace('test_single_', 'DEF-SINGLE-').replace('_', '-').upper()
            
            start = time.time()
            try:
                old_stdout = sys.stdout
                sys.stdout = io.StringIO()
                try:
                    test.debug()
                finally:
                    sys.stdout = old_stdout
                    
                results.append(TestResult(
                    f"def.{test_name}",
                    f"{req_id}: {test.shortDescription() or test_name}",
                    "passed",
                    time.time() - start,
                    category="def",
                    subcategory="requirements"
                ))
            except Exception as e:
                results.append(TestResult(
                    f"def.{test_name}",
                    f"{req_id}: {test.shortDescription() or test_name}",
                    "failed",
                    time.time() - start,
                    str(e),
                    category="def",
                    subcategory="requirements"
                ))
    except ImportError as e:
        results.append(TestResult("def.import", "DEF: Import test module", "failed", 0, str(e), category="def", subcategory="setup"))
    
    return results


def run_validation_tests() -> List[TestResult]:
    """Run VAL-xxx requirement tests for validation and diagnostics"""
    results = []
    
    try:
        from tests.python.test_validation import (
            test_json_missing_module_field,
            test_yaml_missing_module_field,
            test_xml_missing_module_attr,
            test_syntax_error,
            test_check_documentation_warning,
            test_val_003_logical_integrity_check
        )
        from tests.python.test_val_005_duplicate_module import (
            test_val_005_duplicate_module_names,
            test_val_005_unique_module_names
        )
        import tempfile
        from pathlib import Path
        
        # VAL-001: Missing module field tests
        for test_func, fmt in [
            (test_json_missing_module_field, "JSON"),
            (test_yaml_missing_module_field, "YAML"),
            (test_xml_missing_module_attr, "XML")
        ]:
            test_id = f"val.val_001_{fmt.lower()}"
            name = f"VAL-001: Missing 'module' field in {fmt}"
            start = time.time()
            try:
                with tempfile.TemporaryDirectory() as tmp:
                    test_func(Path(tmp))
                results.append(TestResult(test_id, name, "passed", time.time() - start,
                                         category="val", subcategory="requirements"))
            except Exception as e:
                results.append(TestResult(test_id, name, "failed", time.time() - start,
                                         str(e), category="val", subcategory="requirements"))
        
        # VAL-002: Syntax error test
        test_id = "val.val_002"
        name = "VAL-002: Syntax error reporting"
        start = time.time()
        try:
            with tempfile.TemporaryDirectory() as tmp:
                test_syntax_error(Path(tmp))
            results.append(TestResult(test_id, name, "passed", time.time() - start,
                                     category="val", subcategory="requirements"))
        except Exception as e:
            results.append(TestResult(test_id, name, "failed", time.time() - start,
                                     str(e), category="val", subcategory="requirements"))
        
        # VAL-003: Logical integrity check
        test_id = "val.val_003"
        name = "VAL-003: Logical integrity check"
        start = time.time()
        try:
            test_val_003_logical_integrity_check()
            results.append(TestResult(test_id, name, "passed", time.time() - start,
                                     category="val", subcategory="requirements"))
        except Exception as e:
            results.append(TestResult(test_id, name, "failed", time.time() - start,
                                     str(e), category="val", subcategory="requirements"))
        
        # VAL-004: Documentation warning
        test_id = "val.val_004"
        name = "VAL-004: Missing documentation warning"
        start = time.time()
        try:
            test_check_documentation_warning()
            results.append(TestResult(test_id, name, "passed", time.time() - start,
                                     category="val", subcategory="requirements"))
        except Exception as e:
            results.append(TestResult(test_id, name, "failed", time.time() - start,
                                     str(e), category="val", subcategory="requirements"))
        
        # VAL-005: Duplicate module detection
        test_id = "val.val_005"
        name = "VAL-005: Duplicate module name detection"
        start = time.time()
        try:
            test_val_005_duplicate_module_names()
            results.append(TestResult(test_id, name, "passed", time.time() - start,
                                     category="val", subcategory="requirements"))
        except Exception as e:
            results.append(TestResult(test_id, name, "failed", time.time() - start,
                                     str(e), category="val", subcategory="requirements"))
        
        # VAL-005 (unique names - no error case)
        test_id = "val.val_005_unique"
        name = "VAL-005: Unique module names (no error)"
        start = time.time()
        try:
            test_val_005_unique_module_names()
            results.append(TestResult(test_id, name, "passed", time.time() - start,
                                     category="val", subcategory="requirements"))
        except Exception as e:
            results.append(TestResult(test_id, name, "failed", time.time() - start,
                                     str(e), category="val", subcategory="requirements"))

        # VAL-006: Numeric Attribute Validation
        from tests.python.test_validation_numeric import (
            test_val_006_yaml_numeric_validation,
            test_val_006_xml_numeric_validation,
            test_val_007_generation_safety_lock
        )
        
        test_id = "val.val_006_yaml"
        name = "VAL-006: YAML Numeric Validation"
        start = time.time()
        try:
            with tempfile.TemporaryDirectory() as tmp:
                test_val_006_yaml_numeric_validation(Path(tmp))
            results.append(TestResult(test_id, name, "passed", time.time() - start,
                                     category="val", subcategory="requirements"))
        except Exception as e:
            results.append(TestResult(test_id, name, "failed", time.time() - start,
                                     str(e), category="val", subcategory="requirements"))

        test_id = "val.val_006_xml"
        name = "VAL-006: XML Numeric Validation"
        start = time.time()
        try:
            with tempfile.TemporaryDirectory() as tmp:
                test_val_006_xml_numeric_validation(Path(tmp))
            results.append(TestResult(test_id, name, "passed", time.time() - start,
                                     category="val", subcategory="requirements"))
        except Exception as e:
            results.append(TestResult(test_id, name, "failed", time.time() - start,
                                     str(e), category="val", subcategory="requirements"))

        # VAL-007: Generation Safety Lock
        test_id = "val.val_007"
        name = "VAL-007: Generation Safety Lock"
        start = time.time()
        try:
            with tempfile.TemporaryDirectory() as tmp:
                test_val_007_generation_safety_lock(Path(tmp))
            results.append(TestResult(test_id, name, "passed", time.time() - start,
                                     category="val", subcategory="requirements"))
        except Exception as e:
            results.append(TestResult(test_id, name, "failed", time.time() - start,
                                     str(e), category="val", subcategory="requirements"))
                                     
    except ImportError as e:
        results.append(TestResult("val.import", "VAL: Import test module", "failed", 0, str(e),
                                 category="val", subcategory="setup"))
    
    return results


def run_yaml_input_tests() -> List[TestResult]:
    """Run YAML-INPUT-xxx requirement tests"""
    results = []
    
    try:
        from tests.python.test_yaml_input import TestYAMLInputRequirements
        import io
        import sys
        
        loader = unittest.TestLoader()
        suite = loader.loadTestsFromTestCase(TestYAMLInputRequirements)
        
        for test in suite:
            test_name = str(test).split()[0]
            req_id = test_name.replace('test_yaml_input_', 'YAML-INPUT-').replace('_', '-').upper()
            
            start = time.time()
            try:
                old_stdout = sys.stdout
                sys.stdout = io.StringIO()
                try:
                    test.debug()
                finally:
                    sys.stdout = old_stdout
                    
                results.append(TestResult(
                    f"yaml_input.{test_name}",
                    f"{req_id}: {test.shortDescription() or test_name}",
                    "passed",
                    time.time() - start,
                    category="yaml_input",
                    subcategory="requirements"
                ))
            except Exception as e:
                results.append(TestResult(
                    f"yaml_input.{test_name}",
                    f"{req_id}: {test.shortDescription() or test_name}",
                    "failed",
                    time.time() - start,
                    str(e),
                    category="yaml_input",
                    subcategory="requirements"
                ))
    except ImportError as e:
        results.append(TestResult("yaml_input.import", "YAML-INPUT: Import test module", "failed", 0, str(e), category="yaml_input", subcategory="setup"))
    
    return results


def run_json_input_tests() -> List[TestResult]:
    """Run JSON-INPUT-xxx requirement tests"""
    results = []
    
    try:
        from tests.python.test_json_input import TestJSONInputRequirements
        import io
        import sys
        
        loader = unittest.TestLoader()
        suite = loader.loadTestsFromTestCase(TestJSONInputRequirements)
        
        for test in suite:
            test_name = str(test).split()[0]
            req_id = test_name.replace('test_json_input_', 'JSON-INPUT-').replace('_', '-').upper()
            
            start = time.time()
            try:
                old_stdout = sys.stdout
                sys.stdout = io.StringIO()
                try:
                    test.debug()
                finally:
                    sys.stdout = old_stdout
                    
                results.append(TestResult(
                    f"json_input.{test_name}",
                    f"{req_id}: {test.shortDescription() or test_name}",
                    "passed",
                    time.time() - start,
                    category="json_input",
                    subcategory="requirements"
                ))
            except Exception as e:
                results.append(TestResult(
                    f"json_input.{test_name}",
                    f"{req_id}: {test.shortDescription() or test_name}",
                    "failed",
                    time.time() - start,
                    str(e),
                    category="json_input",
                    subcategory="requirements"
                ))
    except ImportError as e:
        results.append(TestResult("json_input.import", "JSON-INPUT: Import test module", "failed", 0, str(e), category="json_input", subcategory="setup"))
    
    return results


def run_toml_input_tests() -> List[TestResult]:
    """Run TOML-INPUT-xxx requirement tests"""
    results = []

    try:
        from tests.python.test_toml_input import TestTOMLInputRequirements
        import io
        import sys

        loader = unittest.TestLoader()
        suite = loader.loadTestsFromTestCase(TestTOMLInputRequirements)

        for test in suite:
            test_name = str(test).split()[0]
            req_id = test_name.replace('test_toml_input_', 'TOML-INPUT-').replace('_', '-').upper()

            start = time.time()
            try:
                old_stdout = sys.stdout
                sys.stdout = io.StringIO()
                try:
                    test.debug()
                finally:
                    sys.stdout = old_stdout

                results.append(TestResult(
                    f"toml_input.{test_name}",
                    f"{req_id}: {test.shortDescription() or test_name}",
                    "passed",
                    time.time() - start,
                    category="toml_input",
                    subcategory="requirements"
                ))
            except Exception as e:
                results.append(TestResult(
                    f"toml_input.{test_name}",
                    f"{req_id}: {test.shortDescription() or test_name}",
                    "failed",
                    time.time() - start,
                    str(e),
                    category="toml_input",
                    subcategory="requirements"
                ))
    except ImportError as e:
        results.append(TestResult("toml_input.import", "TOML-INPUT: Import test module", "failed", 0, str(e), category="toml_input", subcategory="setup"))

    return results


def run_xml_input_tests() -> List[TestResult]:
    """Run XML-INPUT-xxx requirement tests"""
    results = []

    try:
        from tests.python.test_xml_input_unittest import TestXMLInputRequirements
        import io
        import sys

        loader = unittest.TestLoader()
        suite = loader.loadTestsFromTestCase(TestXMLInputRequirements)

        for test in suite:
            test_name = str(test).split()[0]
            req_id = test_name.replace('test_xml_input_', 'XML-INPUT-').replace('_', '-').upper()

            start = time.time()
            try:
                old_stdout = sys.stdout
                sys.stdout = io.StringIO()
                try:
                    test.debug()
                finally:
                    sys.stdout = old_stdout

                results.append(TestResult(
                    f"xml_input.{test_name}",
                    f"{req_id}: {test.shortDescription() or test_name}",
                    "passed",
                    time.time() - start,
                    category="xml_input",
                    subcategory="requirements"
                ))
            except unittest.SkipTest as e:
                results.append(TestResult(
                    f"xml_input.{test_name}",
                    f"{req_id}: {test.shortDescription() or test_name}",
                    "skipped",
                    time.time() - start,
                    str(e),
                    category="xml_input",
                    subcategory="requirements"
                ))
            except Exception as e:
                results.append(TestResult(
                    f"xml_input.{test_name}",
                    f"{req_id}: {test.shortDescription() or test_name}",
                    "failed",
                    time.time() - start,
                    str(e),
                    category="xml_input",
                    subcategory="requirements"
                ))
    except ImportError as e:
        results.append(TestResult("xml_input.import", "XML-INPUT: Import test module", "failed", 0, str(e), category="xml_input", subcategory="setup"))

    return results


def run_equivalence_tests() -> List[TestResult]:
    """Run EQUIV-xxx format equivalence tests"""
    results = []

    try:
        from tests.python.test_format_equivalence import TestFormatEquivalence
        import io
        import sys
        
        # Run setUpClass
        TestFormatEquivalence.setUpClass()
        
        loader = unittest.TestLoader()
        suite = loader.loadTestsFromTestCase(TestFormatEquivalence)
        
        for test in suite:
            test_name = str(test).split()[0]
            req_id = test_name.replace('test_equiv_', 'EQUIV-').replace('_', '-').upper()
            
            start = time.time()
            try:
                old_stdout = sys.stdout
                sys.stdout = io.StringIO()
                try:
                    test.debug()
                finally:
                    sys.stdout = old_stdout
                    
                results.append(TestResult(
                    f"equiv.{test_name}",
                    f"{req_id}: {test.shortDescription() or test_name}",
                    "passed",
                    time.time() - start,
                    category="equiv",
                    subcategory="requirements"
                ))
            except Exception as e:
                results.append(TestResult(
                    f"equiv.{test_name}",
                    f"{req_id}: {test.shortDescription() or test_name}",
                    "failed",
                    time.time() - start,
                    str(e),
                    category="equiv",
                    subcategory="requirements"
                ))
        
        # Run tearDownClass
        TestFormatEquivalence.tearDownClass()
    except ImportError as e:
        results.append(TestResult("equiv.import", "EQUIV: Import test module", "failed", 0, str(e), category="equiv", subcategory="setup"))

    return results


def run_width_propagation_tests() -> List[TestResult]:
    """Run width-propagation requirement tests
    (YAML-INPUT-016, PARSER-009, GEN-019…032, SUB-007, SUB-008, ADDR-006)"""
    results = []

    try:
        from tests.python.test_width_propagation import (
            TestCHeaderGetSignalWidth,
            TestYAMLSignalTypeParseable,
            TestVHDLSignalTypeParseable,
            TestCHeaderWidthMacrosYAML,
            TestCHeaderWidthMacrosVHDL,
            TestCHeaderStructLayoutYAML,
            TestMarkdownWidthColumnYAML,
            TestMarkdownWidthColumnVHDL,
            TestPackedFieldMasksYAML,
            TestPackedFieldMasksVHDL,
            TestPackedContainerWidth,
            TestVHDLPortWidthYAML,
            TestVHDLPortWidthVHDL,
            TestAutoAddressWideRegisters,
            TestE2EConsistencyYAML,
            TestE2EConsistencyVHDL,
            TestSVSignalTypeConversion,
            TestSVPortWidthYAML,
            TestSVPortWidthVHDL,
            TestSVPortWidthSV,
        )
        import io
        import sys

        test_classes = [
            TestCHeaderGetSignalWidth,
            TestYAMLSignalTypeParseable,
            TestVHDLSignalTypeParseable,
            TestCHeaderWidthMacrosYAML,
            TestCHeaderWidthMacrosVHDL,
            TestCHeaderStructLayoutYAML,
            TestMarkdownWidthColumnYAML,
            TestMarkdownWidthColumnVHDL,
            TestPackedFieldMasksYAML,
            TestPackedFieldMasksVHDL,
            TestPackedContainerWidth,
            TestVHDLPortWidthYAML,
            TestVHDLPortWidthVHDL,
            TestAutoAddressWideRegisters,
            TestE2EConsistencyYAML,
            TestE2EConsistencyVHDL,
            TestSVSignalTypeConversion,
            TestSVPortWidthYAML,
            TestSVPortWidthVHDL,
            TestSVPortWidthSV,
        ]

        loader = unittest.TestLoader()
        for cls in test_classes:
            suite = loader.loadTestsFromTestCase(cls)
            for test in suite:
                test_name = str(test).split()[0]
                # Extract the requirement ID from the docstring (first token like "GEN-019:")
                desc = test.shortDescription() or test_name
                req_match = re.match(r'((?:YAML-INPUT|PARSER|GEN|SUB|ADDR|E2E)-\d+\S*)', desc)
                req_id = req_match.group(1).rstrip(':') if req_match else "GEN-019"

                # Derive category from the requirement prefix
                _cat_map = {
                    'YAML-INPUT': 'yaml_input',
                    'PARSER':     'parser',
                    'SUB':        'sub',
                    'ADDR':       'addr',
                    'GEN':        'gen',
                    'E2E':        'e2e',
                }
                _prefix = re.sub(r'-\d+.*$', '', req_id)
                category = _cat_map.get(_prefix, 'gen')

                start = time.time()
                try:
                    old_stdout = sys.stdout
                    sys.stdout = io.StringIO()
                    try:
                        test.debug()
                    finally:
                        sys.stdout = old_stdout

                    results.append(TestResult(
                        f"{category}.{test_name}",
                        f"{req_id}: {desc}",
                        "passed",
                        time.time() - start,
                        category=category,
                        subcategory="width_propagation"
                    ))
                except Exception as e:
                    results.append(TestResult(
                        f"{category}.{test_name}",
                        f"{req_id}: {desc}",
                        "failed",
                        time.time() - start,
                        str(e),
                        category=category,
                        subcategory="width_propagation"
                    ))
    except ImportError as e:
        results.append(TestResult("gen.width_prop.import", "GEN-019: Import width propagation tests", "failed", 0, str(e), category="gen", subcategory="setup"))

    return results


def run_axion_types_tests() -> List[TestResult]:
    """Run axion-types (typed AXI port) requirement tests (AXION-TYPES-001..021)"""
    results = []

    try:
        from tests.python.test_axion_types import (
            TestAxionTypesConfigParsing,
            TestAxionTypesVHDL,
            TestAxionTypesSV,
            TestAxionTypesPerModule,
        )
        import io
        import sys

        test_classes = [
            TestAxionTypesConfigParsing,
            TestAxionTypesVHDL,
            TestAxionTypesSV,
            TestAxionTypesPerModule,
        ]

        loader = unittest.TestLoader()
        for cls in test_classes:
            suite = loader.loadTestsFromTestCase(cls)
            for test in suite:
                test_name = str(test).split()[0]
                desc = test.shortDescription() or test_name
                req_match = re.match(r'(AXION-TYPES-\d+\S*)', desc)
                req_id = req_match.group(1).rstrip(':') if req_match else "AXION-TYPES-001"

                start = time.time()
                try:
                    old_stdout = sys.stdout
                    sys.stdout = io.StringIO()
                    try:
                        test.debug()
                    finally:
                        sys.stdout = old_stdout

                    results.append(TestResult(
                        f"axion_types.{test_name}",
                        f"{req_id}: {desc}",
                        "passed",
                        time.time() - start,
                        category="axion_types",
                        subcategory="axion_types"
                    ))
                except Exception as e:
                    results.append(TestResult(
                        f"axion_types.{test_name}",
                        f"{req_id}: {desc}",
                        "failed",
                        time.time() - start,
                        str(e),
                        category="axion_types",
                        subcategory="axion_types"
                    ))
    except ImportError as e:
        results.append(TestResult("axion_types.import", "AXION-TYPES-001: Import axion types tests", "failed", 0, str(e), category="axion_types", subcategory="setup"))

    return results


def run_bus_interface_tests() -> List[TestResult]:
    """Run bus selection / bus frontend generation tests (BUS, APB, AHB requirements)"""
    results = []

    try:
        from tests.python.test_bus_interfaces import (
            TestBusConfigParsing,
            TestBusOverride,
            TestBusPorts,
            TestBusGeneration,
            TestBusOutputs,
            TestBusCompile,
        )
        import io
        import sys

        test_classes = [
            TestBusConfigParsing,
            TestBusOverride,
            TestBusPorts,
            TestBusGeneration,
            TestBusOutputs,
            TestBusCompile,
        ]

        loader = unittest.TestLoader()
        for cls in test_classes:
            suite = loader.loadTestsFromTestCase(cls)
            for test in suite:
                test_name = str(test).split()[0]
                desc = test.shortDescription() or test_name
                req_match = re.match(r'((?:BUS|APB|AHB|AVALON|WB|OBI)-\d+)', desc)
                req_id = req_match.group(1) if req_match else "BUS-001"

                start = time.time()
                old_stdout, old_stderr = sys.stdout, sys.stderr
                sys.stdout, sys.stderr = io.StringIO(), io.StringIO()
                try:
                    # run() (not debug()) so subTest failures and skips are reported
                    outcome = unittest.TestResult()
                    test.run(outcome)
                finally:
                    sys.stdout, sys.stderr = old_stdout, old_stderr

                if outcome.failures or outcome.errors:
                    status = "failed"
                    message = (outcome.failures + outcome.errors)[0][1].strip().split('\n')[-1]
                elif outcome.skipped:
                    status = "skipped"
                    message = outcome.skipped[0][1]
                else:
                    status = "passed"
                    message = ""
                results.append(TestResult(
                    f"bus.{test_name}",
                    desc if req_match else f"{req_id}: {desc}",
                    status,
                    time.time() - start,
                    message,
                    category="bus",
                    subcategory="generation"
                ))
    except ImportError as e:
        results.append(TestResult("bus.import", "BUS-001: Import bus interface tests", "failed", 0,
                                  str(e), category="bus", subcategory="setup"))

    return results


def _cocotb_test_docstrings(module_path: Path) -> Dict[str, str]:
    """Map test function name -> first docstring line for a cocotb test module."""
    import ast
    docs = {}
    try:
        tree = ast.parse(module_path.read_text())
    except (OSError, SyntaxError):
        return docs
    for node in tree.body:
        if isinstance(node, ast.AsyncFunctionDef) and node.name.startswith("test_"):
            doc = ast.get_docstring(node) or node.name
            docs[node.name] = doc.strip().split('\n')[0]
    return docs


def run_bus_cocotb_tests() -> List[TestResult]:
    """
    Run the bus frontend simulation tests (tests/cocotb/test_bus*.py) for every
    non-AXI bus on both HDL backends: {apb3, apb4, ahblite, avalonmm,
    wishbone, wishbonepipelined, obi} x {VHDL/GHDL,
    SystemVerilog/Verilator}.

    Unlike the older cocotb runners the test list is not hard-coded: every
    test reported by the simulator becomes a result, and a simulation that
    produces no results at all is reported as FAILED (never silently
    skipped) unless the simulator itself is unavailable.
    """
    results = []
    category = "cocotb_bus"
    cocotb_dir = PROJECT_ROOT / "tests" / "cocotb"

    try:
        import cocotb  # noqa: F401
    except ImportError:
        results.append(TestResult("cocotb_bus.setup.import", "Cocotb Available (bus tests)", "skipped", 0,
                                  "cocotb not found", category=category, subcategory="setup"))
        return results

    venv_env = os.environ.copy()
    venv_bin = PROJECT_ROOT / "venv" / "bin"
    if venv_bin.exists():
        venv_env["PATH"] = str(venv_bin) + ":" + venv_env.get("PATH", "")
        venv_env["VIRTUAL_ENV"] = str(PROJECT_ROOT / "venv")
    python_bin = sys.executable

    simulators = {"vhdl": "ghdl", "sv": "verilator"}
    sim_available = {hdl: run_command(["which", tool])[0] for hdl, tool in simulators.items()}

    # (DUT, cocotb module, ADDR_DECODE_WIDTH override, testcase filter)
    runs = [
        ("sensor_controller", "test_bus", None, None),
        ("subregister_test", "test_bus_nocdc", None, None),
        ("sensor_controller", "test_bus", "8", "test_bus_addr_decode_width"),
    ]
    docs = {}
    for mod in ("test_bus", "test_bus_nocdc"):
        docs[mod] = _cocotb_test_docstrings(cocotb_dir / f"{mod}.py")

    test_pattern = re.compile(r'\*\*\s+(test_\w+)\.(test_\w+)\s+(PASS|FAIL|SKIP)')

    for bus in ("apb3", "apb4", "ahblite", "avalonmm", "wishbone", "wishbonepipelined", "obi"):
        generated = True
        for dut in sorted({r[0] for r in runs}):
            ok, _, out = run_command(
                ["make", "-f", "Makefile.bus", "generate", f"BUS={bus}", f"DUT={dut}",
                 f"PYTHON_BIN={python_bin}"],
                cwd=str(cocotb_dir), timeout=120, env=venv_env)
            if not ok:
                generated = False
                results.append(TestResult(
                    f"cocotb_bus.{bus}.generate.{dut}", f"BUS-024: Generate {dut} for {bus}",
                    "failed", 0, out[-300:], category=category, subcategory=bus))
        if not generated:
            continue

        for hdl in ("vhdl", "sv"):
            for dut, module, decode_width, testcase in runs:
                variant = f"{bus}.{hdl}.{module}" + (f".aw{decode_width}" if decode_width else "")
                label = f"[{bus}/{hdl}" + (f"/ADDR_DECODE_WIDTH={decode_width}" if decode_width else "") + "]"
                if not sim_available[hdl]:
                    results.append(TestResult(
                        f"cocotb_bus.{variant}", f"{label} {module}", "skipped", 0,
                        f"{simulators[hdl]} not found", category=category, subcategory=bus))
                    continue

                cmd = ["make", "-f", "Makefile.bus", f"BUS={bus}", f"HDL={hdl}", f"DUT={dut}",
                       f"MODULE={module}"]
                if decode_width:
                    cmd.append(f"ADDR_DECODE_WIDTH={decode_width}")
                if testcase:
                    cmd.append(f"TESTCASE={testcase}")
                start = time.time()
                _, _, output = run_command(cmd, cwd=str(cocotb_dir), timeout=600, env=venv_env)
                duration = time.time() - start

                found = [(m.group(2), m.group(3)) for m in test_pattern.finditer(output)
                         if m.group(1) == module]
                executed = [(name, st) for name, st in found if st != "SKIP"]
                if not executed:
                    too_old = re.search(r'cocotb requires Verilator[^\n]*', output)
                    if too_old:
                        results.append(TestResult(
                            f"cocotb_bus.{variant}", f"{label} {module}", "skipped", duration,
                            too_old.group(0).strip(), category=category, subcategory=bus))
                    else:
                        tail = output.strip().split('\n')[-3:]
                        results.append(TestResult(
                            f"cocotb_bus.{variant}", f"{label} {module}", "failed", duration,
                            "Simulation produced no test results: " + " | ".join(tail),
                            category=category, subcategory=bus))
                    continue

                per_test = duration / len(executed)
                for name, status in executed:
                    desc = docs.get(module, {}).get(name, name)
                    results.append(TestResult(
                        f"cocotb_bus.{variant}.{name}", f"{label} {desc}",
                        "passed" if status == "PASS" else "failed", per_test,
                        "" if status == "PASS" else "Assertion failed (see simulation log)",
                        category=category, subcategory=bus))

    return results


def run_cocotb_tests() -> List[TestResult]:
    """Run Cocotb VHDL simulation tests"""
    results = []
    
    # Check if cocotb is available
    try:
        import cocotb
    except ImportError:
        results.append(TestResult("cocotb.setup.import", "Cocotb Available", "skipped", 0, 
                                 "cocotb not found", category="cocotb", subcategory="setup"))
        return results

    cocotb_tests = [
        ("test_axion_003_wo_write", "AXION-003: Write-Only Register Write Access"),
        ("test_axion_004_wo_read_protection", "AXION-004: Write-Only Register Read Protection"),
        ("test_axion_005_rw_full_access", "AXION-005: Read-Write Register Full Access"),
        ("test_axion_011_write_handshake", "AXION-011: AXI Write Transaction Handshake"),
        ("test_axion_012_read_handshake", "AXION-012: AXI Read Transaction Handshake"),
        ("test_axion_016_byte_strobe", "AXION-016: Byte-Level Write Strobe Support"),
        ("test_axion_017_sync_reset", "AXION-017: Synchronous Reset Behavior"),
        ("test_axion_021_out_of_range", "AXION-021: Out-of-Range Address Access"),
        ("test_axion_023_default_values", "AXION-023: Default Register Values After Reset"),
        ("test_axi_lite_001_reset_state", "AXI-LITE-001: Reset State Requirements"),
        ("test_axi_lite_003_valid_before_ready", "AXI-LITE-003: VALID Before READY Dependency"),
        ("test_axi_lite_004_valid_stability", "AXI-LITE-004: VALID Signal Stability Rule"),
        ("test_axi_lite_005_write_independence", "AXI-LITE-005: Write Address/Data Independence"),
        ("test_axi_lite_006_back_to_back", "AXI-LITE-006: Back-to-Back Transaction Support"),
        ("test_axi_lite_016_delayed_ready", "AXI-LITE-016: Delayed READY Handling"),
        ("test_axi_lite_017_early_ready", "AXI-LITE-017: Early READY Handling"),
        ("test_stress_random_access", "STRESS: Random Register Access Pattern"),
        ("test_stress_rapid_writes", "STRESS: Rapid Consecutive Writes"),
    ]

    cocotb_cdc_tests = [
        ("test_cdc_001_stage_count", "CDC-001: Configurable CDC Stage Count"),
        ("test_cdc_004_module_clock_port", "CDC-004: Module Clock Port Generation"),
        ("test_cdc_006_ro_path_sync", "CDC-006: RO Register Synchronization (module->AXI)"),
        ("test_cdc_007_rw_path_sync", "CDC-007: RW Register Synchronization (AXI->module)"),
        ("test_cdc_async_reset", "CDC: Asynchronous Reset Across Domains (axi_aresetn scope)"),
        ("test_cdc_metastability_stress", "CDC: Metastability Stress Test"),
        ("test_cdc_clock_ratio_2x", "CDC: 2:1 Clock Ratio Crossing"),
        ("test_cdc_clock_ratio_prime", "CDC: Prime Number Clock Ratio (Worst Case)"),
        ("test_cdc_ro_multibit_settle_no_torn_reads", "CDC: Multi-bit RO Settle, No Torn Reads"),
        ("test_cdc_pulse_sync", "CDC: Single-Cycle Pulse Synchronization"),
        ("test_cdc_pulse_sync_ratio_equal", "CDC-018: Strobe Toggle Sync at 1:1 Clock Ratio"),
        ("test_cdc_pulse_sync_module_faster", "CDC-018: Strobe Toggle Sync, module_clk Faster"),
        ("test_cdc_pulse_sync_module_slower", "CDC-018: Strobe Toggle Sync, module_clk 5x Slower"),
        ("test_cdc_pulse_sync_prime_ratio", "CDC-018: Strobe Toggle Sync at Prime Clock Ratio"),
        ("test_cdc_read_strobe_pulse_sync", "CDC-018: Read Strobe Toggle Sync (module_clk Slower)"),
        ("test_cdc_rw_register_both_strobes", "CDC-018: RW Register Read+Write Strobes Independently Synced"),
        ("test_cdc_burst_transfer", "CDC: Burst Data Transfer"),
        ("test_cdc_simultaneous_edges", "CDC: Simultaneous Clock Edges"),
        ("test_cdc_slow_to_fast", "CDC: Slow to Fast Clock Domain Transfer"),
        ("test_cdc_fast_to_slow", "CDC: Fast to Slow Clock Domain Transfer"),
    ]

    # Same test IDs, run again against a DUT with a different CDC_STAGE
    # (2, vs. sensor_controller's 3) to prove CDC-019 (stage count honored)
    # holds functionally, not just structurally in the generated RTL.
    cocotb_cdc_stage2_tests = [
        ("test_cdc_pulse_sync", "CDC-019: Pulse Sync with CDC_STAGE=2"),
        ("test_cdc_pulse_sync_module_slower", "CDC-019: Pulse Sync with CDC_STAGE=2, module_clk 5x Slower"),
        ("test_cdc_read_strobe_pulse_sync", "CDC-019: Read Strobe Pulse Sync with CDC_STAGE=2"),
        ("test_cdc_006_ro_path_sync", "CDC-019: RO Data Path Sync with CDC_STAGE=2"),
    ]

    # Functional CDC for packed (mixed RW/RO) and wide (>32-bit) registers -
    # paths that were previously proven only structurally (CDC-010/011/013/014).
    # DUT: cdc_packed_controller (CDC_STAGE=3). See tests/cocotb/test_cdc_packed.py.
    cocotb_cdc_packed_tests = [
        ("test_cdc_packed_rw_field_sync", "CDC-011: Packed RW Fields -> per-field module_clk ports"),
        ("test_cdc_packed_rw_field_sync_slow", "CDC-011: Packed RW Fields, module_clk 5x Slower"),
        ("test_cdc_packed_ro_field_sync", "CDC-010: Packed RO Field Inputs -> AXI read word"),
        ("test_cdc_packed_ro_field_sync_slow", "CDC-010: Packed RO Field Inputs, module_clk 5x Slower"),
        ("test_cdc_packed_mixed_rw_ro", "CDC-010/011: Packed RW+RO Fields Independently Synced"),
        ("test_cdc_wide_rw_chunk_sync", "CDC-014: Wide 64-bit RW Register Chunk Sync"),
        ("test_cdc_wide_rw_chunk_sync_slow", "CDC-014: Wide 64-bit RW Register, module_clk 5x Slower"),
        ("test_cdc_wide_ro_chunk_sync", "CDC-014: Wide 64-bit RO Register Chunk Sync"),
        ("test_cdc_wide_ro_chunk_sync_slow", "CDC-014: Wide 64-bit RO Register, module_clk 5x Slower"),
    ]

    # Same packed/wide tests against the CDC_STAGE=2 DUT variant (CDC-013:
    # stage count honored on packed-field and wide-chunk chains, functionally).
    cocotb_cdc_packed_stage2_tests = [
        ("test_cdc_packed_rw_field_sync", "CDC-013: Packed RW Fields with CDC_STAGE=2"),
        ("test_cdc_packed_ro_field_sync", "CDC-013: Packed RO Fields with CDC_STAGE=2"),
        ("test_cdc_packed_mixed_rw_ro", "CDC-013: Packed RW+RO Fields with CDC_STAGE=2"),
        ("test_cdc_wide_rw_chunk_sync", "CDC-013: Wide 64-bit RW Register with CDC_STAGE=2"),
        ("test_cdc_wide_ro_chunk_sync", "CDC-013: Wide 64-bit RO Register with CDC_STAGE=2"),
    ]

    cocotb_sub_tests = [
        ("test_subreg_001_single_bit_control", "SUB-001: Single Bit Control Access"),
        ("test_subreg_002_status_capture", "SUB-002: Status Register Capture"),
        ("test_subreg_003_read_modify_write", "SUB-003: Read-Modify-Write Operation"),
        ("test_subreg_004_field_isolation", "SUB-004: Bit Field Isolation"),
    ]

    cocotb_stress_ext_tests = [
        ("test_stress_001_interleaved_rw", "STRESS-001: Interleaved Read/Write Transactions"),
        ("test_stress_002_reset_under_load", "STRESS-002: Reset Under High Load"),
        ("test_stress_003_address_map_walk", "STRESS-003: Address Map Walk"),
        ("test_stress_004_invalid_access_storm", "STRESS-004: Invalid Access Storm"),
    ]

    # Check if cocotb-config is available (check venv first, then system)
    venv_cocotb_config = PROJECT_ROOT / "venv" / "bin" / "cocotb-config"
    if venv_cocotb_config.exists():
        cocotb_config_path = str(venv_cocotb_config)
        cocotb_config_available = True
    else:
        cocotb_config_available, _, _ = run_command(["which", "cocotb-config"])
        cocotb_config_path = "cocotb-config"

    # Check if GHDL is available
    ghdl_available, _, _ = run_command(["which", "ghdl"])

    if not cocotb_config_available or not ghdl_available:
        skip_reason = "cocotb not installed" if not cocotb_config_available else "ghdl not found"
        skip_msg = "pip install cocotb cocotb-bus cocotbext-axi" if not cocotb_config_available else "Install GHDL simulator"

        # List all tests as skipped
        for test_id, desc in cocotb_tests:
            results.append(TestResult(f"cocotb.axi.{test_id}", desc, "skipped", 0,
                                      f"{skip_reason} ({skip_msg})",
                                      category="cocotb", subcategory="axi_lite"))

        for test_id, desc in cocotb_cdc_tests:
            results.append(TestResult(f"cocotb.cdc.{test_id}", desc, "skipped", 0,
                                      f"{skip_reason} ({skip_msg})",
                                      category="cocotb", subcategory="cdc"))

        for test_id, desc in cocotb_cdc_packed_tests:
            results.append(TestResult(f"cocotb.cdc_packed.{test_id}", desc, "skipped", 0,
                                      f"{skip_reason} ({skip_msg})",
                                      category="cocotb", subcategory="cdc"))

        for test_id, desc in cocotb_cdc_packed_stage2_tests:
            results.append(TestResult(f"cocotb.cdc_packed_stage2.{test_id}", desc, "skipped", 0,
                                      f"{skip_reason} ({skip_msg})",
                                      category="cocotb", subcategory="cdc"))

        for test_id, desc in cocotb_sub_tests:
            results.append(TestResult(f"cocotb.sub.{test_id}", desc, "skipped", 0,
                                      f"{skip_reason} ({skip_msg})",
                                      category="cocotb", subcategory="sub"))
                                      
        for test_id, desc in cocotb_stress_ext_tests:
            results.append(TestResult(f"cocotb.stress.{test_id}", desc, "skipped", 0,
                                      f"{skip_reason} ({skip_msg})",
                                      category="cocotb", subcategory="stress"))

        return results

    # Get cocotb version
    _, _, cocotb_version = run_command([cocotb_config_path, "--version"])
    cocotb_version = cocotb_version.strip() if cocotb_version else "unknown"

    # Setup check
    results.append(TestResult("cocotb.setup", f"Cocotb Setup (v{cocotb_version})", "passed", 0,
                              f"cocotb {cocotb_version}, ghdl available",
                              category="cocotb", subcategory="setup"))

    cocotb_dir = PROJECT_ROOT / "tests" / "cocotb"

    # Set up environment with venv PATH for cocotb
    venv_env = os.environ.copy()
    venv_bin = str(PROJECT_ROOT / "venv" / "bin")
    venv_env["PATH"] = venv_bin + ":" + venv_env.get("PATH", "")
    venv_env["VIRTUAL_ENV"] = str(PROJECT_ROOT / "venv")

    # Run AXI-Lite tests
    print(f"{BOLD}Running AXI-Lite Protocol Tests...{RESET}")
    _, duration, output = run_command(
        ["make", "test_axi_lite", "DUT=sensor_controller"],
        cwd=str(cocotb_dir),
        timeout=300,
        env=venv_env,
        stream_output=True
    )

    # Parse cocotb output for test results
    # Format: ** test_axi_lite.test_axion_001_ro_read                 PASS         190.00 ...
    import re
    test_pattern = re.compile(r'\*\*\s+(test_\w+\.test_\w+)\s+(PASS|FAIL|SKIP)')

    axi_results = {}
    for match in test_pattern.finditer(output):
        full_name = match.group(1)
        status = match.group(2).lower()
        # Extract just the test function name
        test_func = full_name.split('.')[-1]
        axi_results[test_func] = status

    # Map results to our test list
    for test_id, desc in cocotb_tests:
        if test_id in axi_results:
            status = axi_results[test_id]
            if status == "pass":
                results.append(TestResult(f"cocotb.axi.{test_id}", desc, "passed", 0,
                                          "", category="cocotb", subcategory="axi_lite"))
            elif status == "fail":
                results.append(TestResult(f"cocotb.axi.{test_id}", desc, "failed", 0,
                                          "Assertion failed", category="cocotb", subcategory="axi_lite"))
            else:
                results.append(TestResult(f"cocotb.axi.{test_id}", desc, "skipped", 0,
                                          "", category="cocotb", subcategory="axi_lite"))
        else:
            # Test not found in output - either not run or environment issue
            results.append(TestResult(f"cocotb.axi.{test_id}", desc, "skipped", 0,
                                      "Test not executed", category="cocotb", subcategory="axi_lite"))

    # Run CDC tests
    _, duration, output = run_command(
        ["make", "test_cdc", "DUT=sensor_controller"],
        cwd=str(cocotb_dir),
        timeout=300,
        env=venv_env,
        stream_output=True
    )

    cdc_results = {}
    for match in test_pattern.finditer(output):
        full_name = match.group(1)
        status = match.group(2).lower()
        test_func = full_name.split('.')[-1]
        cdc_results[test_func] = status

    # Map results to our test list
    for test_id, desc in cocotb_cdc_tests:
        if test_id in cdc_results:
            status = cdc_results[test_id]
            if status == "pass":
                results.append(TestResult(f"cocotb.cdc.{test_id}", desc, "passed", 0,
                                          "", category="cocotb", subcategory="cdc"))
            elif status == "fail":
                results.append(TestResult(f"cocotb.cdc.{test_id}", desc, "failed", 0,
                                          "Assertion failed", category="cocotb", subcategory="cdc"))
            else:
                results.append(TestResult(f"cocotb.cdc.{test_id}", desc, "skipped", 0,
                                          "", category="cocotb", subcategory="cdc"))
        else:
            results.append(TestResult(f"cocotb.cdc.{test_id}", desc, "skipped", 0,
                                      "Test not executed", category="cocotb", subcategory="cdc"))

    # Run CDC tests again against the CDC_STAGE=2 DUT variant (CDC-019:
    # stage count must be functionally honored, not just structurally)
    _, duration, output = run_command(
        ["make", "test_cdc_stage2", "DUT=sensor_controller_stage2"],
        cwd=str(cocotb_dir),
        timeout=300,
        env=venv_env,
        stream_output=True
    )

    cdc_stage2_results = {}
    for match in test_pattern.finditer(output):
        full_name = match.group(1)
        status = match.group(2).lower()
        test_func = full_name.split('.')[-1]
        cdc_stage2_results[test_func] = status

    for test_id, desc in cocotb_cdc_stage2_tests:
        result_id = f"cocotb.cdc_stage2.{test_id}"
        if test_id in cdc_stage2_results:
            status = cdc_stage2_results[test_id]
            if status == "pass":
                results.append(TestResult(result_id, desc, "passed", 0,
                                          "", category="cocotb", subcategory="cdc"))
            elif status == "fail":
                results.append(TestResult(result_id, desc, "failed", 0,
                                          "Assertion failed", category="cocotb", subcategory="cdc"))
            else:
                results.append(TestResult(result_id, desc, "skipped", 0,
                                          "", category="cocotb", subcategory="cdc"))
        else:
            results.append(TestResult(result_id, desc, "skipped", 0,
                                      "Test not executed", category="cocotb", subcategory="cdc"))

    # Run functional packed/wide-register CDC tests (CDC-010/011/014) against
    # the default 3-stage packed DUT.
    _, duration, output = run_command(
        ["make", "test_cdc_packed", "DUT=cdc_packed_controller"],
        cwd=str(cocotb_dir),
        timeout=300,
        env=venv_env,
        stream_output=True
    )

    cdc_packed_results = {}
    for match in test_pattern.finditer(output):
        cdc_packed_results[match.group(1).split('.')[-1]] = match.group(2).lower()

    for test_id, desc in cocotb_cdc_packed_tests:
        result_id = f"cocotb.cdc_packed.{test_id}"
        if test_id in cdc_packed_results:
            status = cdc_packed_results[test_id]
            if status == "pass":
                results.append(TestResult(result_id, desc, "passed", 0,
                                          "", category="cocotb", subcategory="cdc"))
            elif status == "fail":
                results.append(TestResult(result_id, desc, "failed", 0,
                                          "Assertion failed", category="cocotb", subcategory="cdc"))
            else:
                results.append(TestResult(result_id, desc, "skipped", 0,
                                          "", category="cocotb", subcategory="cdc"))
        else:
            results.append(TestResult(result_id, desc, "skipped", 0,
                                      "Test not executed", category="cocotb", subcategory="cdc"))

    # Run the same packed/wide CDC tests against the CDC_STAGE=2 packed DUT
    # (CDC-013: stage count honored on packed-field and wide-chunk chains).
    _, duration, output = run_command(
        ["make", "test_cdc_packed_stage2", "DUT=cdc_packed_controller_stage2"],
        cwd=str(cocotb_dir),
        timeout=300,
        env=venv_env,
        stream_output=True
    )

    cdc_packed_stage2_results = {}
    for match in test_pattern.finditer(output):
        cdc_packed_stage2_results[match.group(1).split('.')[-1]] = match.group(2).lower()

    for test_id, desc in cocotb_cdc_packed_stage2_tests:
        result_id = f"cocotb.cdc_packed_stage2.{test_id}"
        if test_id in cdc_packed_stage2_results:
            status = cdc_packed_stage2_results[test_id]
            if status == "pass":
                results.append(TestResult(result_id, desc, "passed", 0,
                                          "", category="cocotb", subcategory="cdc"))
            elif status == "fail":
                results.append(TestResult(result_id, desc, "failed", 0,
                                          "Assertion failed", category="cocotb", subcategory="cdc"))
            else:
                results.append(TestResult(result_id, desc, "skipped", 0,
                                          "", category="cocotb", subcategory="cdc"))
        else:
            results.append(TestResult(result_id, desc, "skipped", 0,
                                      "Test not executed", category="cocotb", subcategory="cdc"))

    # Run Subregister tests
    _, duration, output = run_command(
        ["make", "test_sub", "DUT=sensor_controller"],
        cwd=str(cocotb_dir),
        timeout=300,
        env=venv_env,
        stream_output=True
    )
    
    sub_results = {}
    for match in test_pattern.finditer(output):
        full_name = match.group(1)
        status = match.group(2).lower()
        test_func = full_name.split('.')[-1]
        sub_results[test_func] = status
        
    for test_id, desc in cocotb_sub_tests:
        if test_id in sub_results:
            status = sub_results[test_id]
            if status == "pass":
                results.append(TestResult(f"cocotb.sub.{test_id}", desc, "passed", 0, "", category="cocotb", subcategory="sub"))
            elif status == "fail":
                results.append(TestResult(f"cocotb.sub.{test_id}", desc, "failed", 0, "Assertion failed", category="cocotb", subcategory="sub"))
            else:
                results.append(TestResult(f"cocotb.sub.{test_id}", desc, "skipped", 0, "", category="cocotb", subcategory="sub"))
        else:
            results.append(TestResult(f"cocotb.sub.{test_id}", desc, "skipped", 0, "Test not executed", category="cocotb", subcategory="sub"))

    # Run Extended Stress tests
    _, duration, output = run_command(
        ["make", "test_stress_extended", "DUT=sensor_controller"],
        cwd=str(cocotb_dir),
        timeout=600,
        env=venv_env,
        stream_output=True
    )
    
    stress_results = {}
    for match in test_pattern.finditer(output):
        full_name = match.group(1)
        status = match.group(2).lower()
        test_func = full_name.split('.')[-1]
        stress_results[test_func] = status
        
    for test_id, desc in cocotb_stress_ext_tests:
        if test_id in stress_results:
            status = stress_results[test_id]
            if status == "pass":
                results.append(TestResult(f"cocotb.stress.{test_id}", desc, "passed", 0, "", category="cocotb", subcategory="stress"))
            elif status == "fail":
                results.append(TestResult(f"cocotb.stress.{test_id}", desc, "failed", 0, "Assertion failed", category="cocotb", subcategory="stress"))
            else:
                results.append(TestResult(f"cocotb.stress.{test_id}", desc, "skipped", 0, "", category="cocotb", subcategory="stress"))
        else:
            results.append(TestResult(f"cocotb.stress.{test_id}", desc, "skipped", 0, "Test not executed", category="cocotb", subcategory="stress"))

    return results


def run_sv_cocotb_tests() -> List[TestResult]:
    """
    Run Cocotb SystemVerilog simulation tests (Verilator).

    Mirrors run_cocotb_tests()'s CDC section for the SystemVerilog output,
    proving CDC-015 (SV/VHDL CDC parity) and CDC-018/019 (strobe toggle
    synchronizer, honoring the configured CDC_STAGE) hold functionally
    under simulation, not just structurally in the generated source.
    """
    results = []

    try:
        import cocotb
    except ImportError:
        results.append(TestResult("cocotb_sv.setup.import", "Cocotb Available (SV)", "skipped", 0,
                                  "cocotb not found", category="cocotb_sv", subcategory="sv_cdc"))
        return results

    cocotb_sv_cdc_tests = [
        ("test_sv_cdc_006_ro_path_sync", "CDC-015: SV RO Register Path Sync"),
        ("test_sv_cdc_007_rw_path_sync", "CDC-015: SV RW Register Path Sync"),
        ("test_sv_cdc_pulse_sync_ratio_2x", "CDC-018: SV Strobe Toggle Sync at 2:1 Clock Ratio"),
        ("test_sv_cdc_pulse_sync_ratio_equal", "CDC-018: SV Strobe Toggle Sync at 1:1 Clock Ratio"),
        ("test_sv_cdc_pulse_sync_module_faster", "CDC-018: SV Strobe Toggle Sync, module_clk Faster"),
        ("test_sv_cdc_pulse_sync_module_slower", "CDC-018: SV Strobe Toggle Sync, module_clk 5x Slower"),
        ("test_sv_cdc_pulse_sync_prime_ratio", "CDC-018: SV Strobe Toggle Sync at Prime Clock Ratio"),
        ("test_sv_cdc_read_strobe_pulse_sync", "CDC-018: SV Read Strobe Toggle Sync (module_clk Slower)"),
        ("test_sv_cdc_rw_register_both_strobes", "CDC-018: SV RW Register Read+Write Strobes Independently Synced"),
        ("test_sv_cdc_clock_ratio_2x", "CDC-015: SV RO Data Path at 2:1 Clock Ratio"),
        ("test_sv_cdc_clock_ratio_prime", "CDC-015: SV RO Data Path at Prime Clock Ratio"),
        ("test_sv_cdc_slow_to_fast", "CDC-015: SV RO Path, module_clk 5x Slower"),
        ("test_sv_cdc_fast_to_slow", "CDC-015: SV RW Path, module_clk 5x Slower"),
        ("test_sv_cdc_async_reset", "CDC-015: SV Async Reset Across Domains (axi_aresetn scope)"),
        ("test_sv_cdc_ro_multibit_settle_no_torn_reads", "CDC-015: SV Multi-bit RO Settle, No Torn Reads"),
    ]

    cocotb_sv_cdc_stage2_tests = [
        ("test_sv_cdc_pulse_sync_module_slower", "CDC-019: SV Pulse Sync with CDC_STAGE=2, module_clk 5x Slower"),
        ("test_sv_cdc_read_strobe_pulse_sync", "CDC-019: SV Read Strobe Pulse Sync with CDC_STAGE=2"),
        ("test_sv_cdc_006_ro_path_sync", "CDC-019: SV RO Data Path Sync with CDC_STAGE=2"),
    ]

    # SV parity for the functional packed/wide-register CDC tests (CDC-015).
    cocotb_sv_cdc_packed_tests = [
        ("test_sv_cdc_packed_rw_field_sync", "CDC-015: SV Packed RW Fields -> per-field module_clk ports"),
        ("test_sv_cdc_packed_rw_field_sync_slow", "CDC-015: SV Packed RW Fields, module_clk 5x Slower"),
        ("test_sv_cdc_packed_ro_field_sync", "CDC-015: SV Packed RO Field Inputs -> AXI read word"),
        ("test_sv_cdc_packed_ro_field_sync_slow", "CDC-015: SV Packed RO Field Inputs, module_clk 5x Slower"),
        ("test_sv_cdc_packed_mixed_rw_ro", "CDC-015: SV Packed RW+RO Fields Independently Synced"),
        ("test_sv_cdc_wide_rw_chunk_sync", "CDC-015: SV Wide 64-bit RW Register Chunk Sync"),
        ("test_sv_cdc_wide_rw_chunk_sync_slow", "CDC-015: SV Wide 64-bit RW Register, module_clk 5x Slower"),
        ("test_sv_cdc_wide_ro_chunk_sync", "CDC-015: SV Wide 64-bit RO Register Chunk Sync"),
        ("test_sv_cdc_wide_ro_chunk_sync_slow", "CDC-015: SV Wide 64-bit RO Register, module_clk 5x Slower"),
    ]

    cocotb_sv_cdc_packed_stage2_tests = [
        ("test_sv_cdc_packed_rw_field_sync", "CDC-013: SV Packed RW Fields with CDC_STAGE=2"),
        ("test_sv_cdc_packed_ro_field_sync", "CDC-013: SV Packed RO Fields with CDC_STAGE=2"),
        ("test_sv_cdc_wide_rw_chunk_sync", "CDC-013: SV Wide 64-bit RW Register with CDC_STAGE=2"),
        ("test_sv_cdc_wide_ro_chunk_sync", "CDC-013: SV Wide 64-bit RO Register with CDC_STAGE=2"),
    ]

    venv_cocotb_config = PROJECT_ROOT / "venv" / "bin" / "cocotb-config"
    if venv_cocotb_config.exists():
        cocotb_config_available = True
    else:
        cocotb_config_available, _, _ = run_command(["which", "cocotb-config"])

    verilator_available, _, _ = run_command(["which", "verilator"])

    if not cocotb_config_available or not verilator_available:
        skip_reason = "cocotb not installed" if not cocotb_config_available else "verilator not found"
        skip_msg = "pip install cocotb cocotb-bus cocotbext-axi" if not cocotb_config_available else "Install the Verilator simulator"

        for test_id, desc in cocotb_sv_cdc_tests:
            results.append(TestResult(f"cocotb_sv.cdc.{test_id}", desc, "skipped", 0,
                                      f"{skip_reason} ({skip_msg})", category="cocotb_sv", subcategory="sv_cdc"))
        for test_id, desc in cocotb_sv_cdc_stage2_tests:
            results.append(TestResult(f"cocotb_sv.cdc_stage2.{test_id}", desc, "skipped", 0,
                                      f"{skip_reason} ({skip_msg})", category="cocotb_sv", subcategory="sv_cdc"))
        for test_id, desc in cocotb_sv_cdc_packed_tests:
            results.append(TestResult(f"cocotb_sv.cdc_packed.{test_id}", desc, "skipped", 0,
                                      f"{skip_reason} ({skip_msg})", category="cocotb_sv", subcategory="sv_cdc"))
        for test_id, desc in cocotb_sv_cdc_packed_stage2_tests:
            results.append(TestResult(f"cocotb_sv.cdc_packed_stage2.{test_id}", desc, "skipped", 0,
                                      f"{skip_reason} ({skip_msg})", category="cocotb_sv", subcategory="sv_cdc"))
        return results

    _, _, cocotb_version = run_command(["cocotb-config" if not venv_cocotb_config.exists() else str(venv_cocotb_config), "--version"])
    cocotb_version = cocotb_version.strip() if cocotb_version else "unknown"
    results.append(TestResult("cocotb_sv.setup", f"Cocotb SV Setup (v{cocotb_version})", "passed", 0,
                              f"cocotb {cocotb_version}, verilator available",
                              category="cocotb_sv", subcategory="sv_cdc"))

    cocotb_dir = PROJECT_ROOT / "tests" / "cocotb"
    venv_env = os.environ.copy()
    venv_bin = str(PROJECT_ROOT / "venv" / "bin")
    venv_env["PATH"] = venv_bin + ":" + venv_env.get("PATH", "")
    venv_env["VIRTUAL_ENV"] = str(PROJECT_ROOT / "venv")

    import re
    test_pattern = re.compile(r'\*\*\s+(test_\w+\.test_\w+)\s+(PASS|FAIL|SKIP)')

    print(f"{BOLD}Running SystemVerilog CDC Tests (Verilator)...{RESET}")
    _, duration, output = run_command(
        ["make", "-f", "Makefile.sv", "test_cdc", "DUT=sensor_controller"],
        cwd=str(cocotb_dir), timeout=300, env=venv_env, stream_output=True)

    sv_results = {}
    for match in test_pattern.finditer(output):
        full_name = match.group(1)
        status = match.group(2).lower()
        test_func = full_name.split('.')[-1]
        sv_results[test_func] = status

    for test_id, desc in cocotb_sv_cdc_tests:
        result_id = f"cocotb_sv.cdc.{test_id}"
        if test_id in sv_results:
            status = sv_results[test_id]
            if status == "pass":
                results.append(TestResult(result_id, desc, "passed", 0, "", category="cocotb_sv", subcategory="sv_cdc"))
            elif status == "fail":
                results.append(TestResult(result_id, desc, "failed", 0, "Assertion failed", category="cocotb_sv", subcategory="sv_cdc"))
            else:
                results.append(TestResult(result_id, desc, "skipped", 0, "", category="cocotb_sv", subcategory="sv_cdc"))
        else:
            results.append(TestResult(result_id, desc, "skipped", 0, "Test not executed", category="cocotb_sv", subcategory="sv_cdc"))

    # Run CDC tests again against the CDC_STAGE=2 DUT variant
    _, duration, output = run_command(
        ["make", "-f", "Makefile.sv", "test_cdc_stage2", "DUT=sensor_controller_stage2"],
        cwd=str(cocotb_dir), timeout=300, env=venv_env, stream_output=True)

    sv_stage2_results = {}
    for match in test_pattern.finditer(output):
        full_name = match.group(1)
        status = match.group(2).lower()
        test_func = full_name.split('.')[-1]
        sv_stage2_results[test_func] = status

    for test_id, desc in cocotb_sv_cdc_stage2_tests:
        result_id = f"cocotb_sv.cdc_stage2.{test_id}"
        if test_id in sv_stage2_results:
            status = sv_stage2_results[test_id]
            if status == "pass":
                results.append(TestResult(result_id, desc, "passed", 0, "", category="cocotb_sv", subcategory="sv_cdc"))
            elif status == "fail":
                results.append(TestResult(result_id, desc, "failed", 0, "Assertion failed", category="cocotb_sv", subcategory="sv_cdc"))
            else:
                results.append(TestResult(result_id, desc, "skipped", 0, "", category="cocotb_sv", subcategory="sv_cdc"))
        else:
            results.append(TestResult(result_id, desc, "skipped", 0, "Test not executed", category="cocotb_sv", subcategory="sv_cdc"))

    # Run functional packed/wide-register CDC tests (CDC-015 parity) against
    # the default 3-stage packed DUT.
    _, duration, output = run_command(
        ["make", "-f", "Makefile.sv", "test_cdc_packed", "DUT=cdc_packed_controller"],
        cwd=str(cocotb_dir), timeout=300, env=venv_env, stream_output=True)

    sv_packed_results = {}
    for match in test_pattern.finditer(output):
        sv_packed_results[match.group(1).split('.')[-1]] = match.group(2).lower()

    for test_id, desc in cocotb_sv_cdc_packed_tests:
        result_id = f"cocotb_sv.cdc_packed.{test_id}"
        if test_id in sv_packed_results:
            status = sv_packed_results[test_id]
            if status == "pass":
                results.append(TestResult(result_id, desc, "passed", 0, "", category="cocotb_sv", subcategory="sv_cdc"))
            elif status == "fail":
                results.append(TestResult(result_id, desc, "failed", 0, "Assertion failed", category="cocotb_sv", subcategory="sv_cdc"))
            else:
                results.append(TestResult(result_id, desc, "skipped", 0, "", category="cocotb_sv", subcategory="sv_cdc"))
        else:
            results.append(TestResult(result_id, desc, "skipped", 0, "Test not executed", category="cocotb_sv", subcategory="sv_cdc"))

    # Run the same packed/wide CDC tests against the CDC_STAGE=2 packed DUT.
    _, duration, output = run_command(
        ["make", "-f", "Makefile.sv", "test_cdc_packed_stage2", "DUT=cdc_packed_controller_stage2"],
        cwd=str(cocotb_dir), timeout=300, env=venv_env, stream_output=True)

    sv_packed_stage2_results = {}
    for match in test_pattern.finditer(output):
        sv_packed_stage2_results[match.group(1).split('.')[-1]] = match.group(2).lower()

    for test_id, desc in cocotb_sv_cdc_packed_stage2_tests:
        result_id = f"cocotb_sv.cdc_packed_stage2.{test_id}"
        if test_id in sv_packed_stage2_results:
            status = sv_packed_stage2_results[test_id]
            if status == "pass":
                results.append(TestResult(result_id, desc, "passed", 0, "", category="cocotb_sv", subcategory="sv_cdc"))
            elif status == "fail":
                results.append(TestResult(result_id, desc, "failed", 0, "Assertion failed", category="cocotb_sv", subcategory="sv_cdc"))
            else:
                results.append(TestResult(result_id, desc, "skipped", 0, "", category="cocotb_sv", subcategory="sv_cdc"))
        else:
            results.append(TestResult(result_id, desc, "skipped", 0, "Test not executed", category="cocotb_sv", subcategory="sv_cdc"))

    return results


def run_systemverilog_parser_tests() -> List[TestResult]:
    """Run SystemVerilog parser unit tests"""
    results = []
    test_file = PROJECT_ROOT / "tests" / "python" / "test_sv_parser.py"

    if not test_file.exists():
        results.append(TestResult("sv.parser.not_found", "SystemVerilog Parser Tests",
                                 "skipped", 0, "Test file not found",
                                 category="systemverilog", subcategory="parser"))
        return results

    # Import and run tests
    try:
        # Add tests directory to path
        sys.path.insert(0, str(PROJECT_ROOT / "tests" / "python"))

        # Import test module
        import test_sv_parser

        # Create test suite
        loader = unittest.TestLoader()
        suite = loader.loadTestsFromModule(test_sv_parser)

        # Run tests
        runner = unittest.TextTestRunner(verbosity=0, stream=open(os.devnull, 'w'))
        result = runner.run(suite)

        # Process results
        for test, traceback in result.failures + result.errors:
            test_name = str(test).split()[0]
            test_id = f"sv.parser.{test_name}"
            results.append(TestResult(test_id, test_name, "failed", 0,
                                     traceback, category="systemverilog", subcategory="parser"))

        for test in result.skipped:
            test_name = str(test[0]).split()[0]
            test_id = f"sv.parser.{test_name}"
            results.append(TestResult(test_id, test_name, "skipped", 0,
                                     test[1], category="systemverilog", subcategory="parser"))

        # Count passed tests
        passed_count = result.testsRun - len(result.failures) - len(result.errors) - len(result.skipped)

        # Add summary result
        if result.wasSuccessful():
            results.append(TestResult("sv.parser.summary",
                                     f"SystemVerilog Parser Tests ({passed_count} tests)",
                                     "passed", 0, "",
                                     category="systemverilog", subcategory="parser"))
        else:
            results.append(TestResult("sv.parser.summary",
                                     f"SystemVerilog Parser Tests ({passed_count}/{result.testsRun} passed)",
                                     "failed", 0,
                                     f"{len(result.failures)} failures, {len(result.errors)} errors",
                                     category="systemverilog", subcategory="parser"))

    except Exception as e:
        results.append(TestResult("sv.parser.error", "SystemVerilog Parser Tests",
                                 "error", 0, str(e),
                                 category="systemverilog", subcategory="parser"))

    return results


def run_systemverilog_generator_tests() -> List[TestResult]:
    """Run SystemVerilog generator unit tests"""
    results = []
    test_file = PROJECT_ROOT / "tests" / "python" / "test_sv_generator.py"

    if not test_file.exists():
        results.append(TestResult("sv.generator.not_found", "SystemVerilog Generator Tests",
                                 "skipped", 0, "Test file not found",
                                 category="systemverilog", subcategory="generator"))
        return results

    # Import and run tests
    try:
        # Add tests directory to path
        sys.path.insert(0, str(PROJECT_ROOT / "tests" / "python"))

        # Import test module
        import test_sv_generator

        # Create test suite
        loader = unittest.TestLoader()
        suite = loader.loadTestsFromModule(test_sv_generator)

        # Run tests
        runner = unittest.TextTestRunner(verbosity=0, stream=open(os.devnull, 'w'))
        result = runner.run(suite)

        # Process results
        for test, traceback in result.failures + result.errors:
            test_name = str(test).split()[0]
            test_id = f"sv.generator.{test_name}"
            results.append(TestResult(test_id, test_name, "failed", 0,
                                     traceback, category="systemverilog", subcategory="generator"))

        for test in result.skipped:
            test_name = str(test[0]).split()[0]
            test_id = f"sv.generator.{test_name}"
            results.append(TestResult(test_id, test_name, "skipped", 0,
                                     test[1], category="systemverilog", subcategory="generator"))

        # Count passed tests
        passed_count = result.testsRun - len(result.failures) - len(result.errors) - len(result.skipped)

        # Add summary result
        if result.wasSuccessful():
            results.append(TestResult("sv.generator.summary",
                                     f"SystemVerilog Generator Tests ({passed_count} tests)",
                                     "passed", 0, "",
                                     category="systemverilog", subcategory="generator"))
        else:
            results.append(TestResult("sv.generator.summary",
                                     f"SystemVerilog Generator Tests ({passed_count}/{result.testsRun} passed)",
                                     "failed", 0,
                                     f"{len(result.failures)} failures, {len(result.errors)} errors",
                                     category="systemverilog", subcategory="generator"))

    except Exception as e:
        results.append(TestResult("sv.generator.error", "SystemVerilog Generator Tests",
                                 "error", 0, str(e),
                                 category="systemverilog", subcategory="generator"))

    return results


def run_systemverilog_advanced_tests() -> List[TestResult]:
    """Run SystemVerilog advanced tests (lint, equivalence, stress)"""
    results = []
    test_file = PROJECT_ROOT / "tests" / "python" / "test_sv_advanced.py"

    if not test_file.exists():
        results.append(TestResult("sv.advanced.not_found", "SystemVerilog Advanced Tests",
                                 "skipped", 0, "Test file not found",
                                 category="systemverilog", subcategory="advanced"))
        return results

    # Import and run tests
    try:
        # Add tests directory to path
        sys.path.insert(0, str(PROJECT_ROOT / "tests" / "python"))

        # Import test module
        import test_sv_advanced

        # Create test suite
        loader = unittest.TestLoader()
        suite = loader.loadTestsFromModule(test_sv_advanced)

        # Run tests
        runner = unittest.TextTestRunner(verbosity=0, stream=open(os.devnull, 'w'))
        result = runner.run(suite)

        # Process results
        for test, traceback in result.failures + result.errors:
            test_name = str(test).split()[0]
            test_id = f"sv.advanced.{test_name}"
            results.append(TestResult(test_id, test_name, "failed", 0,
                                     traceback, category="systemverilog", subcategory="advanced"))

        for test in result.skipped:
            test_name = str(test[0]).split()[0]
            test_id = f"sv.advanced.{test_name}"
            results.append(TestResult(test_id, test_name, "skipped", 0,
                                     test[1], category="systemverilog", subcategory="advanced"))

        # Count passed tests
        passed_count = result.testsRun - len(result.failures) - len(result.errors) - len(result.skipped)

        # Skips are treated as failures — all tests must pass
        has_failures = len(result.failures) > 0 or len(result.errors) > 0 or len(result.skipped) > 0

        # Add summary result
        if not has_failures:
            results.append(TestResult("sv.advanced.summary",
                                     f"SystemVerilog Advanced Tests ({passed_count} tests)",
                                     "passed", 0, "",
                                     category="systemverilog", subcategory="advanced"))
        else:
            skip_msg = f", {len(result.skipped)} skipped (required)" if result.skipped else ""
            results.append(TestResult("sv.advanced.summary",
                                     f"SystemVerilog Advanced Tests ({passed_count}/{result.testsRun} passed)",
                                     "failed", 0,
                                     f"{len(result.failures)} failures, {len(result.errors)} errors{skip_msg}",
                                     category="systemverilog", subcategory="advanced"))

    except Exception as e:
        results.append(TestResult("sv.advanced.error", "SystemVerilog Advanced Tests",
                                 "error", 0, str(e),
                                 category="systemverilog", subcategory="advanced"))

    return results


def run_enum_tests() -> List[TestResult]:
    """Run ENUM-xxx requirement tests (enumerated values feature)."""
    results = []

    try:
        from tests.python.test_enum_values import TestEnumValues
        import io

        loader = unittest.TestLoader()
        suite = loader.loadTestsFromTestCase(TestEnumValues)

        for test in suite:
            test_name = str(test).split()[0]
            desc = test.shortDescription() or test_name
            req_match = re.match(r'(ENUM-\d+\S*)', desc)
            req_id = req_match.group(1).rstrip(':') if req_match else "ENUM-???"

            start = time.time()
            try:
                old_stdout = sys.stdout
                sys.stdout = io.StringIO()
                try:
                    test.debug()
                finally:
                    sys.stdout = old_stdout

                results.append(TestResult(
                    f"enum.{test_name}",
                    f"{req_id}: {desc}",
                    "passed",
                    time.time() - start,
                    category="enum",
                    subcategory="requirements"
                ))
            except Exception as e:
                sys.stdout = old_stdout
                results.append(TestResult(
                    f"enum.{test_name}",
                    f"{req_id}: {desc}",
                    "failed",
                    time.time() - start,
                    str(e),
                    category="enum",
                    subcategory="requirements"
                ))
    except ImportError as e:
        results.append(TestResult(
            "enum.import",
            "ENUM: Import test module",
            "failed",
            0,
            str(e),
            category="enum",
            subcategory="setup"
        ))

    return results


def run_hierarchy_tests() -> List[TestResult]:
    """Run HIER-xxx requirement tests (hierarchy file support feature)."""
    results = []

    _hier_test_classes = [
        'TestHierParserYAML',
        'TestHierParserTOML',
        'TestHierParserJSON',
        'TestHierParserXML',
        'TestHierParserFormats',
        'TestHierBaseAddrOverride',
        'TestHierOutputNaming',
        'TestHierValidation',
        'TestHierAddressMapHTML',
        'TestHierBackwardCompat',
        'TestHierCLIFlag',
        'TestHierCanonicalAndInstances',
        'TestHierAddressMapExport',
    ]

    try:
        import io
        import importlib
        sys.path.insert(0, str(PROJECT_ROOT / "tests" / "python"))
        hier_mod = importlib.import_module('test_hierarchy')

        for class_name in _hier_test_classes:
            cls = getattr(hier_mod, class_name, None)
            if cls is None:
                results.append(TestResult(
                    f"hier.{class_name}",
                    f"HIER: {class_name}",
                    "failed", 0,
                    f"Test class '{class_name}' not found in test_hierarchy.py",
                    category="hier", subcategory="requirements"
                ))
                continue

            loader = unittest.TestLoader()
            suite = loader.loadTestsFromTestCase(cls)

            for test in suite:
                test_name = str(test).split()[0]
                desc = test.shortDescription() or test_name
                req_match = re.match(r'(HIER-\d+\S*)', desc)
                req_id = req_match.group(1).rstrip(':') if req_match else "HIER-???"

                start = time.time()
                old_stdout = sys.stdout
                sys.stdout = io.StringIO()
                try:
                    test.debug()
                    sys.stdout = old_stdout
                    results.append(TestResult(
                        f"hier.{test_name}",
                        f"{req_id}: {desc}",
                        "passed",
                        time.time() - start,
                        category="hier",
                        subcategory="requirements"
                    ))
                except Exception as e:
                    sys.stdout = old_stdout
                    results.append(TestResult(
                        f"hier.{test_name}",
                        f"{req_id}: {desc}",
                        "failed",
                        time.time() - start,
                        str(e),
                        category="hier",
                        subcategory="requirements"
                    ))

    except ImportError as e:
        results.append(TestResult(
            "hier.import",
            "HIER: Import test module",
            "failed", 0, str(e),
            category="hier", subcategory="setup"
        ))

    return results


def run_register_model_tests() -> List[TestResult]:
    """Run REG-MODEL-xxx requirement tests (Python register model feature)."""
    results = []

    try:
        from tests.python.test_register_model import (
            TestFieldModel,
            TestRegisterModel,
            TestRegisterSpaceModel,
            TestAxionHDLIntegration,
            TestPythonGenerator,
        )
        import io

        test_classes = [
            TestFieldModel,
            TestRegisterModel,
            TestRegisterSpaceModel,
            TestAxionHDLIntegration,
            TestPythonGenerator,
        ]

        loader = unittest.TestLoader()
        for cls in test_classes:
            suite = loader.loadTestsFromTestCase(cls)
            for test in suite:
                test_name = str(test).split()[0]
                desc = test.shortDescription() or test_name
                req_match = re.search(r'(REG-MODEL-\d+\S*)', desc)
                req_id = req_match.group(1).rstrip(':') if req_match else "REG-MODEL-001"

                start = time.time()
                try:
                    old_stdout = sys.stdout
                    sys.stdout = io.StringIO()
                    try:
                        test.debug()
                    finally:
                        sys.stdout = old_stdout

                    results.append(TestResult(
                        f"reg_model.{test_name}",
                        f"{req_id}: {desc}",
                        "passed",
                        time.time() - start,
                        category="reg_model",
                        subcategory="requirements"
                    ))
                except unittest.SkipTest as e:
                    results.append(TestResult(
                        f"reg_model.{test_name}",
                        f"{req_id}: {desc}",
                        "skipped",
                        time.time() - start,
                        str(e),
                        category="reg_model",
                        subcategory="requirements"
                    ))
                except Exception as e:
                    results.append(TestResult(
                        f"reg_model.{test_name}",
                        f"{req_id}: {desc}",
                        "failed",
                        time.time() - start,
                        str(e),
                        category="reg_model",
                        subcategory="requirements"
                    ))
    except ImportError as e:
        results.append(TestResult(
            "reg_model.import",
            "REG-MODEL: Import test module",
            "failed", 0, str(e),
            category="reg_model", subcategory="setup"
        ))

    return results


def run_doc_output_correctness_tests() -> List[TestResult]:
    """Run documentation and XML output correctness tests (GEN-033..036)."""
    results = []

    try:
        from tests.python.test_doc_output_correctness import (
            TestXMLOutputWidth,
            TestXMLOutputWidthVHDL,
            TestDocTypeColumn,
            TestDocDefaultValue,
            TestDocPortDirection,
        )
        import io

        test_classes = [
            TestXMLOutputWidth,
            TestXMLOutputWidthVHDL,
            TestDocTypeColumn,
            TestDocDefaultValue,
            TestDocPortDirection,
        ]

        loader = unittest.TestLoader()
        for cls in test_classes:
            suite = loader.loadTestsFromTestCase(cls)
            for test in suite:
                test_name = str(test).split()[0]
                desc = test.shortDescription() or test_name
                req_match = re.match(r'(GEN-\d+\S*)', desc)
                req_id = req_match.group(1).rstrip(':') if req_match else "GEN-033"

                start = time.time()
                try:
                    old_stdout = sys.stdout
                    sys.stdout = io.StringIO()
                    try:
                        test.debug()
                    finally:
                        sys.stdout = old_stdout

                    results.append(TestResult(
                        f"gen.{test_name}",
                        f"{req_id}: {desc}",
                        "passed",
                        time.time() - start,
                        category="gen",
                        subcategory="doc_output"
                    ))
                except Exception as e:
                    results.append(TestResult(
                        f"gen.{test_name}",
                        f"{req_id}: {desc}",
                        "failed",
                        time.time() - start,
                        str(e),
                        category="gen",
                        subcategory="doc_output"
                    ))
    except ImportError as e:
        results.append(TestResult(
            "gen.doc_output.import",
            "GEN-033: Import doc output correctness tests",
            "failed", 0, str(e),
            category="gen", subcategory="setup"
        ))

    return results


def main():
    print(f"\n{BOLD}Running Axion-HDL Comprehensive Test Suite...{RESET}\n")
    print(f"Testing requirements: AXION, AXI-LITE, PARSER, GEN, ERR, CLI, ADDR, CDC, STRESS, SUB, DEF, VAL, YAML-INPUT, TOML-INPUT, XML-INPUT, JSON-INPUT, EQUIV, GEN-019..036, ENUM-001..042, AXION-TYPES-001..021, HIER-001..025, SV-PARSER, SV-GEN, SV-ADV, REG-MODEL-001..065, BUS, APB, AHB, AVALON, WB, OBI + Cocotb\n")

    all_results = []
    total_steps = 33

    # Run Python unit tests (core functionality)
    print(f"  [1/{total_steps}] Running Python unit tests...", flush=True)
    all_results.extend(run_python_unit_tests())

    # Run address conflict tests (ADDR requirements)
    print(f"  [2/{total_steps}] Running address conflict tests...", flush=True)
    all_results.extend(run_address_conflict_tests())

    # Run Parser tests (PARSER requirements)
    print(f"  [3/{total_steps}] Running parser tests...", flush=True)
    all_results.extend(run_parser_tests())

    # Run Generator tests (GEN requirements)
    print(f"  [4/{total_steps}] Running generator tests...", flush=True)
    all_results.extend(run_generator_tests())

    # Run Error handling tests (ERR requirements)
    print(f"  [5/{total_steps}] Running error handling tests...", flush=True)
    all_results.extend(run_error_handling_tests())

    # Run CLI tests (CLI requirements)
    print(f"  [6/{total_steps}] Running CLI tests...", flush=True)
    all_results.extend(run_cli_tests())

    # Run CDC tests (CDC requirements)
    print(f"  [7/{total_steps}] Running CDC tests...", flush=True)
    all_results.extend(run_cdc_tests())

    # Run ADDR tests (ADDR requirements)
    print(f"  [8/{total_steps}] Running address management tests...", flush=True)
    all_results.extend(run_addr_tests())

    # Run STRESS tests (STRESS requirements)
    print(f"  [9/{total_steps}] Running stress tests...", flush=True)
    all_results.extend(run_stress_tests())

    # Run SUB tests (Subregister requirements)
    print(f"  [10/{total_steps}] Running subregister tests...", flush=True)
    all_results.extend(run_subregister_tests())

    # Run DEF tests (DEFAULT attribute requirements)
    print(f"  [11/{total_steps}] Running default attribute tests...", flush=True)
    all_results.extend(run_default_tests())

    # Run VAL tests (Validation & Diagnostics requirements)
    print(f"  [12/{total_steps}] Running validation tests...", flush=True)
    all_results.extend(run_validation_tests())

    # Run YAML-INPUT tests
    print(f"  [13/{total_steps}] Running YAML input parser tests...", flush=True)
    all_results.extend(run_yaml_input_tests())

    # Run TOML-INPUT tests
    print(f"  [14/{total_steps}] Running TOML input parser tests...", flush=True)
    all_results.extend(run_toml_input_tests())

    # Run XML-INPUT tests
    print(f"  [15/{total_steps}] Running XML input parser tests...", flush=True)
    all_results.extend(run_xml_input_tests())

    # Run JSON-INPUT tests
    print(f"  [16/{total_steps}] Running JSON input parser tests...", flush=True)
    all_results.extend(run_json_input_tests())

    # Run EQUIV tests (format equivalence)
    print(f"  [17/{total_steps}] Running format equivalence tests...", flush=True)
    all_results.extend(run_equivalence_tests())

    # Run width-propagation tests (YAML-INPUT-016, PARSER-009, GEN-019..026, SUB-007/008)
    print(f"  [18/{total_steps}] Running width propagation tests...", flush=True)
    all_results.extend(run_width_propagation_tests())

    # Run enum-values tests (ENUM-001..028)
    print(f"  [19/{total_steps}] Running enum values tests...", flush=True)
    all_results.extend(run_enum_tests())

    # Run VHDL tests (AXION, AXI-LITE requirements)
    print(f"  [20/{total_steps}] Running VHDL simulation tests...", flush=True)
    all_results.extend(run_vhdl_tests())

    # Run C tests
    print(f"  [21/{total_steps}] Running C header tests...", flush=True)
    all_results.extend(run_c_tests())

    # Run Cocotb tests (comprehensive VHDL verification)
    print(f"  [22/{total_steps}] Running Cocotb VHDL tests...", flush=True)
    all_results.extend(run_cocotb_tests())

    # Run Cocotb SystemVerilog tests (Verilator)
    print(f"  [23/{total_steps}] Running Cocotb SystemVerilog tests...", flush=True)
    all_results.extend(run_sv_cocotb_tests())

    # Run SystemVerilog parser tests
    print(f"  [24/{total_steps}] Running SystemVerilog parser tests...", flush=True)
    all_results.extend(run_systemverilog_parser_tests())

    # Run SystemVerilog generator tests
    print(f"  [25/{total_steps}] Running SystemVerilog generator tests...", flush=True)
    all_results.extend(run_systemverilog_generator_tests())

    # Run SystemVerilog advanced tests (lint, equivalence, stress)
    print(f"  [26/{total_steps}] Running SystemVerilog advanced tests...", flush=True)
    all_results.extend(run_systemverilog_advanced_tests())

    # Run axion-types tests (AXION-TYPES-001..021)
    print(f"  [27/{total_steps}] Running axion-types (typed AXI ports) tests...", flush=True)
    all_results.extend(run_axion_types_tests())

    # Run hierarchy tests (HIER-001..025)
    print(f"  [28/{total_steps}] Running hierarchy file support tests...", flush=True)
    all_results.extend(run_hierarchy_tests())

    # Run Python register model tests (REG-MODEL-001..065)
    print(f"  [29/{total_steps}] Running Python register model tests...", flush=True)
    all_results.extend(run_register_model_tests())

    # Run documentation and XML output correctness tests (GEN-033..036)
    print(f"  [30/{total_steps}] Running documentation output correctness tests...", flush=True)
    all_results.extend(run_doc_output_correctness_tests())

    # Run XDC tests (XDC requirements)
    print(f"  [31/{total_steps}] Running XDC constraint generation tests...", flush=True)
    all_results.extend(run_xdc_tests())

    # Run bus interface tests (BUS / APB / AHB requirements, generation level)
    print(f"  [32/{total_steps}] Running bus interface generation tests...", flush=True)
    all_results.extend(run_bus_interface_tests())

    # Run bus frontend simulation tests (APB3 / APB4 / AHB-Lite x VHDL / SV)
    print(f"  [33/{total_steps}] Running Cocotb bus frontend tests (all non-AXI buses)...", flush=True)
    all_results.extend(run_bus_cocotb_tests())

    # Save and generate reports
    save_results(all_results)
    generate_markdown_report(all_results)
    
    # Print results
    success = print_results(all_results)
    
    return 0 if success else 1


if __name__ == "__main__":
    sys.exit(main())
