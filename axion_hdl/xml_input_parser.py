"""
XML Input Parser Module for Axion HDL

This module parses XML register definition files by first converting them to YAML format,
then using YAMLInputParser for processing. This provides a unified parsing pipeline.

Supports both:
1. Simple custom format: <register_map> with <register> elements
2. SPIRIT/IP-XACT format: <spirit:component> with <spirit:register> elements
"""

import os
import re
import xml.etree.ElementTree as ET
from typing import Dict, List, Optional, Set
from pathlib import Path

# Import from axion_hdl
from axion_hdl.address_manager import AddressManager
from axion_hdl.yaml_input_parser import YAMLInputParser


class XMLInputParser:
    """Parser for XML register definition files.
    
    Supports two XML formats:
    1. Simple custom format (recommended for new projects)
    2. SPIRIT/IP-XACT format (for compatibility with XMLGenerator output)
    
    Example simple format:
        <register_map module="my_module" base_addr="0x0000">
            <config cdc_en="true" cdc_stage="2"/>
            <register name="status" addr="0x00" access="RO" width="32"/>
        </register_map>
    """
    
    # SPIRIT namespace
    SPIRIT_NS = {'spirit': 'http://www.spiritconsortium.org/XMLSchema/SPIRIT/1.5'}
    AXION_EXT_NS = 'http://axion-hdl.org/extensions'
    
    def __init__(self):
        self.address_manager = AddressManager()
        self._exclude_patterns: Set[str] = set()
        self.errors = []
        
        try:
            self.yaml_parser = YAMLInputParser()
        except ImportError:
            raise ImportError("PyYAML is required for XML input support. Install with: pip install PyYAML")
    
    def add_exclude(self, pattern: str):
        """Add an exclusion pattern for files/directories."""
        self._exclude_patterns.add(pattern)
    
    def remove_exclude(self, pattern: str):
        """Remove an exclusion pattern."""
        self._exclude_patterns.discard(pattern)
    
    def clear_excludes(self):
        """Clear all exclusion patterns."""
        self._exclude_patterns.clear()
    
    def list_excludes(self) -> List[str]:
        """Return list of exclusion patterns."""
        return list(self._exclude_patterns)
    
    def _is_excluded(self, filepath: str) -> bool:
        """Check if a file path matches any exclusion pattern."""
        import fnmatch
        filename = os.path.basename(filepath)
        
        for pattern in self._exclude_patterns:
            if fnmatch.fnmatch(filename, pattern):
                return True
            if fnmatch.fnmatch(filepath, f"*/{pattern}/*"):
                return True
            if fnmatch.fnmatch(filepath, f"*/{pattern}"):
                return True
        return False
    
    def parse_file(self, filepath: str) -> Optional[Dict]:
        """
        Parse a single XML file by converting to YAML then using YAMLInputParser.
        
        Args:
            filepath: Path to the XML file
            
        Returns:
            Dictionary with module data or None if parsing fails
        """
        print(f"Parsing XML file: {filepath}")
        if not os.path.exists(filepath):
            msg = f"XML file not found: {filepath}"
            print(f"  Warning: {msg}")
            self.errors.append({'file': filepath, 'msg': msg})
            return None
        
        try:
            tree = ET.parse(filepath)
            root = tree.getroot()
            
            # Convert XML to YAML structure
            yaml_data = self._xml_to_yaml(root, filepath)
            if not yaml_data:
                return None
            
            # Use YAML parser for processing via public API
            result = self.yaml_parser.parse_data(yaml_data, filepath)
            
            # Merge errors from YAML parser
            if self.yaml_parser.errors:
                self.errors.extend(self.yaml_parser.errors)
                self.yaml_parser.errors.clear()
            
            return result
                
        except ET.ParseError as e:
            msg = f"Error parsing XML file {filepath}: {e}"
            print(f"  {msg}")
            self.errors.append({'file': filepath, 'msg': msg})
            return None
        except Exception as e:
            msg = f"Error processing XML file {filepath}: {e}"
            print(f"  {msg}")
            self.errors.append({'file': filepath, 'msg': msg})
            return None
    
    def _xml_to_yaml(self, root: ET.Element, filepath: str) -> Optional[Dict]:
        """Convert XML structure to YAML dictionary."""
        # Detect format and convert accordingly
        if root.tag.startswith('{http://www.spiritconsortium.org'):
            return self._spirit_to_yaml(root, filepath)
        elif root.tag == 'spirit:component' or 'spirit' in root.tag:
            return self._spirit_to_yaml(root, filepath)
        elif root.tag == 'register_map':
            return self._simple_xml_to_yaml(root, filepath)
        else:
            print(f"  Warning: Unknown XML format in {filepath}: {root.tag}")
            return None
    
    def _simple_xml_to_yaml(self, root: ET.Element, filepath: str) -> Optional[Dict]:
        """Convert simple custom XML format to YAML dictionary."""
        module_name = root.get('module')
        if not module_name:
            msg = f"Missing 'module' attribute in {filepath}"
            print(f"  Error: {msg}")
            self.errors.append({'file': filepath, 'msg': msg})
            return None
        
        base_addr_str = root.get('base_addr', '0x0000')
        
        # Parse config element
        config = {}
        config_elem = root.find('config')
        if config_elem is not None:
            config['cdc_en'] = config_elem.get('cdc_en', '').lower() == 'true'
            cdc_stage_str = config_elem.get('cdc_stage', '2')
            try:
                config['cdc_stage'] = int(cdc_stage_str)
            except ValueError:
                # Pass the raw string so YAMLInputParser can report the error
                config['cdc_stage'] = cdc_stage_str
            config['use_axion_types'] = config_elem.get('use_axion_types', '').lower() == 'true'
            config['bus'] = config_elem.get('bus')
        
        # Parse registers
        registers = []
        
        for reg_elem in root.findall('register'):
            reg_name = reg_elem.get('name')
            if not reg_name:
                continue
            
            reg_dict = {
                'name': reg_name,
                'access': reg_elem.get('access', reg_elem.get('mode', 'RW')),
                'description': reg_elem.get('description', '')
            }
            
            # Optional attributes
            if reg_elem.get('addr'):
                reg_dict['addr'] = reg_elem.get('addr')
            if reg_elem.get('width'):
                reg_dict['width'] = reg_elem.get('width')
            if reg_elem.get('reg_name'):
                reg_dict['reg_name'] = reg_elem.get('reg_name')
            if reg_elem.get('bit_offset'):
                reg_dict['bit_offset'] = reg_elem.get('bit_offset')
            if reg_elem.get('default'):
                reg_dict['default'] = reg_elem.get('default')
            if reg_elem.get('r_strobe', '').lower() == 'true':
                reg_dict['r_strobe'] = True
            if reg_elem.get('w_strobe', '').lower() == 'true':
                reg_dict['w_strobe'] = True
            
            if reg_elem.get('w_strobe', '').lower() == 'true':
                reg_dict['w_strobe'] = True
            
            # Parse nested fields (Issue #88 fix)
            fields = []
            for field_elem in reg_elem.findall('field'):
                f_name = field_elem.get('name')
                if not f_name:
                    continue

                f_dict = {
                    'name': f_name,
                    'bit_offset': field_elem.get('bit_offset'),
                    'width': field_elem.get('width', 1),
                    'access': field_elem.get('access', 'RW'),
                    'description': field_elem.get('description', '')
                }

                # Parse <enum_value value="..." name="..."/> children
                enum_vals = {}
                for ev_elem in field_elem.findall('enum_value'):
                    ev_val_str = ev_elem.get('value')
                    ev_name = ev_elem.get('name')
                    if ev_val_str is not None and ev_name:
                        try:
                            enum_vals[int(ev_val_str, 0)] = ev_name
                        except (ValueError, TypeError):
                            self.errors.append({
                                'file': filepath,
                                'msg': (f"Invalid enum_value '{ev_val_str}' for name '{ev_name}' "
                                        f"in field of register; expected an integer value")
                            })
                if enum_vals:
                    f_dict['enum_values'] = enum_vals

                fields.append(f_dict)

            # Handle flat register-level enum attribute
            flat_enum_attr = reg_elem.get('enum')
            if flat_enum_attr and not fields:
                from axion_hdl.annotation_parser import AnnotationParser
                _ap = AnnotationParser()
                reg_dict['enum_values'] = _ap.parse_enum_values(flat_enum_attr)

            if fields:
                reg_dict['fields'] = fields

            registers.append(reg_dict)
        
        return {
            'module': module_name,
            'base_addr': base_addr_str,
            'config': config,
            'registers': registers
        }
    
    def _spirit_to_yaml(self, root: ET.Element, filepath: str) -> Optional[Dict]:
        """Convert SPIRIT/IP-XACT XML format to YAML dictionary."""
        # Handle namespace
        ns = self.SPIRIT_NS
        
        # Try to find module name
        name_elem = root.find('.//spirit:name', ns)
        if name_elem is None:
            name_elem = root.find('.//name')
        
        module_name = name_elem.text if name_elem is not None else None
        if not module_name:
            print(f"  Error: Cannot find module name in SPIRIT format: {filepath}")
            return None
        
        # Find base address
        base_addr_elem = root.find('.//spirit:baseAddress', ns)
        if base_addr_elem is None:
            base_addr_elem = root.find('.//baseAddress')
        
        base_addr_str = '0x0000'
        if base_addr_elem is not None and base_addr_elem.text:
            base_addr_str = base_addr_elem.text

        # Axion settings written by XMLGenerator as a vendor extension:
        # <axion:config cdc_en=".." cdc_stage=".." bus=".."/>
        config = {}
        for elem in root.iter():
            if isinstance(elem.tag, str) and elem.tag in (
                    '{' + self.AXION_EXT_NS + '}config', 'axion:config'):
                if elem.get('cdc_en') is not None:
                    config['cdc_en'] = elem.get('cdc_en', '').lower() == 'true'
                if elem.get('cdc_stage') is not None:
                    try:
                        config['cdc_stage'] = int(elem.get('cdc_stage'))
                    except ValueError:
                        config['cdc_stage'] = elem.get('cdc_stage')
                if elem.get('use_axion_types') is not None:
                    config['use_axion_types'] = elem.get('use_axion_types', '').lower() == 'true'
                if elem.get('bus'):
                    config['bus'] = elem.get('bus')
                break

        # Parse registers
        registers = []
        reg_elems = root.findall('.//spirit:register', ns)
        if not reg_elems:
            reg_elems = root.findall('.//register')
        
        for reg_elem in reg_elems:
            reg_name_elem = reg_elem.find('spirit:name', ns)
            if reg_name_elem is None:
                reg_name_elem = reg_elem.find('name')
            
            if reg_name_elem is None or not reg_name_elem.text:
                continue
            
            reg_name = reg_name_elem.text
            
            # Get address offset
            offset_elem = reg_elem.find('spirit:addressOffset', ns)
            if offset_elem is None:
                offset_elem = reg_elem.find('addressOffset')
            
            reg_dict = {'name': reg_name}
            
            if offset_elem is not None and offset_elem.text:
                reg_dict['addr'] = offset_elem.text
            
            # Get access mode
            access_elem = reg_elem.find('spirit:access', ns)
            if access_elem is None:
                access_elem = reg_elem.find('access')
            
            if access_elem is not None and access_elem.text:
                access_map = {
                    'read-only': 'RO',
                    'write-only': 'WO',
                    'read-write': 'RW'
                }
                reg_dict['access'] = access_map.get(access_elem.text.lower(), 'RW')
            
            # Get size/width
            size_elem = reg_elem.find('spirit:size', ns)
            if size_elem is None:
                size_elem = reg_elem.find('size')
            
            if size_elem is not None and size_elem.text:
                reg_dict['width'] = size_elem.text
            
            # Get description
            desc_elem = reg_elem.find('spirit:description', ns)
            if desc_elem is None:
                desc_elem = reg_elem.find('description')
            
            if desc_elem is not None and desc_elem.text:
                reg_dict['description'] = desc_elem.text
            
            # Get strobe attributes (custom extension)
            if reg_elem.get('r_strobe', '').lower() == 'true':
                reg_dict['r_strobe'] = True
            if reg_elem.get('w_strobe', '').lower() == 'true':
                reg_dict['w_strobe'] = True
            
            # Reset value (spirit:reset/spirit:value)
            reset_value = None
            reset_elem = reg_elem.find('spirit:reset/spirit:value', ns)
            if reset_elem is None:
                reset_elem = reg_elem.find('reset/value')
            if reset_elem is not None and reset_elem.text and reset_elem.text.strip():
                try:
                    reset_value = int(reset_elem.text.strip(), 0)
                except ValueError:
                    self.errors.append({
                        'file': filepath,
                        'msg': (f"Invalid SPIRIT reset value '{reset_elem.text.strip()}' "
                                f"for register '{reg_name}'; expected an integer value")
                    })

            # Parse nested fields (spirit:field) - Issue #88 fix
            fields = []
            field_elems = reg_elem.findall('spirit:field', ns)
            if not field_elems:
                field_elems = reg_elem.findall('field')
            
            for field_elem in field_elems:
                # Name
                f_name_elem = field_elem.find('spirit:name', ns)
                if f_name_elem is None:
                    f_name_elem = field_elem.find('name')
                
                if f_name_elem is None or not f_name_elem.text:
                    continue
                
                f_dict = {'name': f_name_elem.text}
                
                # Bit Offset
                f_offset_elem = field_elem.find('spirit:bitOffset', ns)
                if f_offset_elem is None:
                    f_offset_elem = field_elem.find('bitOffset')
                if f_offset_elem is not None and f_offset_elem.text:
                    f_dict['bit_offset'] = f_offset_elem.text
                    
                # Width (bitWidth)
                f_width_elem = field_elem.find('spirit:bitWidth', ns)
                if f_width_elem is None:
                    f_width_elem = field_elem.find('bitWidth')
                if f_width_elem is not None and f_width_elem.text:
                    f_dict['width'] = f_width_elem.text
                else:
                    f_dict['width'] = 1
                    
                # Access
                f_access_elem = field_elem.find('spirit:access', ns)
                if f_access_elem is None:
                    f_access_elem = field_elem.find('access')
                if f_access_elem is not None and f_access_elem.text:
                   # Map spirit access to simplified access
                   amap = {'read-only': 'RO', 'write-only': 'WO', 'read-write': 'RW'}
                   f_dict['access'] = amap.get(f_access_elem.text.lower(), 'RW')
                else:
                    f_dict['access'] = 'RW'

                # Description
                f_desc_elem = field_elem.find('spirit:description', ns)
                if f_desc_elem is None:
                    f_desc_elem = field_elem.find('description')
                if f_desc_elem is not None and f_desc_elem.text:
                    f_dict['description'] = f_desc_elem.text

                # Parse spirit:enumeratedValues/spirit:enumeratedValue
                enum_vals = {}
                enum_vals_elem = field_elem.find('spirit:enumeratedValues', ns)
                if enum_vals_elem is None:
                    enum_vals_elem = field_elem.find('enumeratedValues')
                if enum_vals_elem is not None:
                    ev_elems = enum_vals_elem.findall('spirit:enumeratedValue', ns)
                    if not ev_elems:
                        ev_elems = enum_vals_elem.findall('enumeratedValue')
                    for ev_elem in ev_elems:
                        ev_name_elem = ev_elem.find('spirit:name', ns)
                        if ev_name_elem is None:
                            ev_name_elem = ev_elem.find('name')
                        ev_val_elem = ev_elem.find('spirit:value', ns)
                        if ev_val_elem is None:
                            ev_val_elem = ev_elem.find('value')
                        if ev_name_elem is not None and ev_val_elem is not None:
                            ev_name_text = (ev_name_elem.text or '').strip()
                            ev_val_text = (ev_val_elem.text or '').strip()
                            if ev_name_text and ev_val_text:
                                try:
                                    enum_vals[int(ev_val_text, 0)] = ev_name_text
                                except (ValueError, TypeError):
                                    self.errors.append({
                                        'file': filepath,
                                        'msg': (f"Invalid SPIRIT enum value '{ev_val_text}' "
                                                f"for name '{ev_name_text}'; expected an integer value")
                                    })
                if enum_vals:
                    f_dict['enum_values'] = enum_vals

                fields.append(f_dict)

            # A single field named <register>_data that covers the whole
            # register is how XMLGenerator writes a plain (unpacked)
            # register: read it back as one, not as a packed field.
            if len(fields) == 1 and self._is_whole_register_field(fields[0], reg_name, reg_dict.get('width')):
                if fields[0].get('enum_values'):
                    reg_dict['enum_values'] = fields[0]['enum_values']
                fields = []

            if fields:
                if reset_value:
                    for f_dict in fields:
                        try:
                            f_off = int(str(f_dict.get('bit_offset', 0)), 0)
                            f_w = int(str(f_dict.get('width', 1)), 0)
                        except ValueError:
                            continue
                        f_dict['default'] = (reset_value >> f_off) & ((1 << f_w) - 1)
                reg_dict['fields'] = fields
            elif reset_value is not None:
                reg_dict['default'] = reset_value

            registers.append(reg_dict)

        return {
            'module': module_name,
            'base_addr': base_addr_str,
            'config': config,
            'registers': registers
        }

    @staticmethod
    def _is_whole_register_field(field: Dict, reg_name: str, reg_width) -> bool:
        """True if the field spans the register from bit 0 and is the generator's '<reg>_data' field."""
        if field.get('name') != f"{reg_name}_data":
            return False
        try:
            offset = int(str(field.get('bit_offset', 0)), 0)
            width = int(str(field.get('width', 1)), 0)
            size = int(str(reg_width), 0) if reg_width is not None else width
        except ValueError:
            return False
        return offset == 0 and width == size
    
    def parse_xml_files(self, source_dirs: List[str]) -> List[Dict]:
        """
        Parse all XML files in source directories.
        
        Args:
            source_dirs: List of source directory paths
            
        Returns:
            List of parsed module dictionaries
        """
        modules = []
        
        for src_dir in source_dirs:
            if not os.path.isdir(src_dir):
                print(f"  Warning: XML source directory not found: {src_dir}")
                continue
            
            xml_files = self._find_xml_files(src_dir)
            
            for xml_file in xml_files:
                if self._is_excluded(xml_file):
                    print(f"  Skipping excluded: {xml_file}")
                    continue
                
                module = self.parse_file(xml_file)
                if module:
                    modules.append(module)
        
        return modules
    
    def _find_xml_files(self, directory: str) -> List[str]:
        """Find all XML files in directory (recursive)."""
        xml_files = []
        
        for root, dirs, files in os.walk(directory):
            for filename in files:
                if filename.lower().endswith('.xml'):
                    xml_files.append(os.path.join(root, filename))
        
        return sorted(xml_files)
