"""
Axion HDL XDC Constraint Generator Module

This module generates Xilinx Design Constraints (XDC) files for the
generated AXI4-Lite register interface modules (*_axion_reg).

XDC files are only generated for CDC-enabled modules (CDC_EN). Axion-HDL
always synchronizes CDC-enabled register signals and strobes through its
own internally-generated synchronizer chain, so the exact internal
crossing point (the first synchronizer stage) is known and can be
false-pathed precisely:

- RO registers/fields: the module-side input port drives the first
  synchronizer stage in the axi_aclk domain ->
  `set_false_path -to <first stage>`. There is no `-from` side: the source
  is integrator logic outside the module, and the module's own port pins
  are neither preserved by synthesis nor valid timing startpoints.
- RW/WO registers/fields: the AXI-domain storage register `<name>_reg`
  drives the first synchronizer stage in the module_clk domain ->
  `set_false_path -from <name>_reg -to <first stage>`.
- Read/write strobes: the axi_aclk-domain toggle register `<name>_rd/wr_toggle`
  drives the first stage of its own synchronizer chain in the module_clk
  domain -> same pattern, targeting the toggle crossing only. The
  regenerated single-cycle pulse on the actual `<name>_rd/wr_strobe` port
  is a normal, fully-synchronized module_clk-domain signal and needs no
  exception.

Only the first synchronizer stage is targeted: subsequent stages
(stage0 -> stage1 -> ... ) are same-clock-domain register-to-register
hops that standard timing analysis already checks correctly, so no
exception is needed (or wanted) for them.

VHDLGenerator and SystemVerilogGenerator both name the first synchronizer
stage the same way: discrete signals `<name>_sync0`, `<name>_sync1`, ...
The backends differ only for registers wider than 32 bits, which VHDL
splits into 32-bit chunks (`<name>_reg<i>` -> `<name><i>_sync0`) while
SystemVerilog keeps full-width vectors - see _register_signals(). The
`backend` constructor parameter selects that naming and the output file
suffix, so `--vhdl --systemverilog --xdc` runs produce two distinct files
instead of one overwriting the other.

Constraints name the flip-flops Vivado infers, not the HDL signals: signal
`<sig>` becomes cell `<sig>_reg` (scalar) or `<sig>_reg[<bit>]` (vector).

CDC-disabled modules have no internal synchronizer to scope a false path
to - the register signals are single-clock-domain internally, and any
crossing would happen entirely outside axion_reg, in logic Axion-HDL
cannot see. Generating a blanket false path there would be unscoped and
unsafe (it would silently exempt real same-clock-domain timing paths in
the user's downstream logic), so no XDC file is produced for these
modules.

The constraints are instance-independent: instead of hard-coding an
instance path (which is chosen by the user, not by Axion-HDL), cells are
located through their module reference name:

    get_cells -hierarchical -filter {REF_NAME == <module>_axion_reg ||
                                     ORIG_REF_NAME == <module>_axion_reg}

This matches every instance of the module anywhere in the design
hierarchy, regardless of the instance names chosen by the integrator.
Vivado keeps ORIG_REF_NAME intact even when synthesis renames or uniquifies
the module, so the constraints survive hierarchy rebuilding.

The flip-flops inside those instances are then selected through their
PARENT property - see _generate_cell_lookup() for why `-of_objects` and
Tcl loops cannot be used for this in an XDC file.
"""

import os

from axion_hdl import bus_interfaces
from axion_hdl.generator import VHDLGenerator


class XDCGenerator:
    """Generates Xilinx XDC timing constraint files for CDC-enabled register modules."""

    def __init__(self, output_dir, backend='vhdl'):
        """
        Initialize XDC generator.

        Args:
            output_dir: Directory where generated .xdc files are written
            backend: Which HDL backend the constraints are generated for -
                     'vhdl' (default) or 'systemverilog'. Selects the
                     signal names of registers wider than 32 bits (see
                     _register_signals()) and the output file suffix (see
                     generate_xdc()), so generating XDC for both backends
                     in the same output directory produces two distinct
                     files instead of one overwriting the other.
        """
        self.output_dir = output_dir
        self._bus_info = bus_interfaces.BUS_INFO[bus_interfaces.DEFAULT_BUS]
        if backend not in ('vhdl', 'systemverilog'):
            raise ValueError(
                f"XDCGenerator: unknown backend {backend!r}, expected "
                f"'vhdl' or 'systemverilog'")
        self.backend = backend

    def generate_xdc(self, module_data):
        """
        Generate the XDC constraint file for a single module.

        Only CDC-enabled modules produce a file - see module docstring for
        why CDC-disabled modules are skipped.

        Args:
            module_data: Parsed module dictionary (same structure consumed
                         by VHDLGenerator/SystemVerilogGenerator)

        Returns:
            Path of the generated .xdc file, or None if the module has CDC
            disabled (no file is written).

        Note on file naming: the VHDL backend (the original/default XDC
        target) keeps the plain `<module>_axion_reg.xdc` name for backward
        compatibility with existing projects and tests. The SystemVerilog
        backend writes `<module>_axion_reg_sv.xdc` instead, so generating
        XDC for both backends in the same output directory (e.g. a
        `--vhdl --systemverilog --xdc` run) produces two distinct files
        rather than the second silently overwriting the first.
        """
        if not module_data.get('cdc_enabled'):
            return None

        module_name = module_data['name']
        entity_name = f"{module_name}_axion_reg"
        file_suffix = '_sv' if self.backend == 'systemverilog' else ''
        # Constraints target cell names, which are the same for every bus;
        # only the wording of the comments depends on the bus protocol.
        self._bus_info = bus_interfaces.BUS_INFO[bus_interfaces.get_bus(module_data)]

        lines = self._generate_header(module_data, entity_name)
        lines.extend(self._generate_cell_lookup(entity_name))
        lines.extend(self._generate_register_constraints(module_data))
        lines.extend(self._generate_packed_register_constraints(module_data))
        lines.extend(self._generate_strobe_constraints(module_data))

        output_path = os.path.join(self.output_dir, f"{entity_name}{file_suffix}.xdc")
        with open(output_path, 'w') as f:
            f.write('\n'.join(lines) + '\n')

        return output_path

    # ------------------------------------------------------------------
    # Section generators
    # ------------------------------------------------------------------

    def _generate_header(self, module_data, entity_name):
        """Generate the file header with usage notes."""
        from axion_hdl import __version__

        backend_label = 'SystemVerilog' if self.backend == 'systemverilog' else 'VHDL'
        return [
            "#" * 78,
            f"# {entity_name}.xdc",
            f"# Timing constraints for the {entity_name} {self._bus_info['display']} register interface",
            f"# Target HDL backend: {backend_label}",
            "#",
            f"# Generated by Axion-HDL v{__version__}",
            "#",
            "# This file is INSTANCE-INDEPENDENT: cells are located via their module",
            "# reference name (REF_NAME / ORIG_REF_NAME), so the constraints apply to",
            "# every instance of the module anywhere in the design hierarchy, no",
            "# matter which instance names the integrator chose.",
            "#",
            "# Every exception below is scoped to a single CDC crossing hop, ending at",
            "# the first stage of Axion-HDL's own synchronizer chain. Nothing",
            "# downstream of the synchronized output ports/strobes is touched, so",
            "# normal same-clock-domain timing analysis still applies to all",
            "# consuming logic.",
            "#",
            "# Usage:",
            "#   Add this file to the Vivado project as a normal constraint file",
            "#   (add_files / read_xdc). It must be processed together with (or",
            "#   after) the constraints that create the design clocks.",
            "#",
            "# Note: if the module is not (yet) instantiated in the design, or the",
            "# hierarchy was fully flattened by synthesis, Vivado reports critical",
            "# warnings for these constraints because there is no instance to match.",
            "# They disappear once the module is instantiated with its hierarchy kept.",
            "#" * 78,
            "",
        ]

    def _generate_cell_lookup(self, entity_name):
        """
        Generate the instance-independent cell lookup and the scope
        expression every constraint below is restricted to.

        `get_cells -of_objects` does not accept cells (Vivado 17-679), and
        XDC files cannot loop over $axion_cells (foreach/if/string are
        rejected with Designutils 20-1307). The leaf cells of every
        instance are therefore selected through their PARENT property:
        `join` turns the instance collection into

            <inst_a> || PARENT == <inst_b> || PARENT == <inst_c>

        which each constraint prefixes with `PARENT == ` inside its
        `get_cells -hierarchical -filter` expression.
        """
        return [
            "# Locate every instance of the register module (instance-name agnostic).",
            "# ORIG_REF_NAME keeps matching when synthesis renames/uniquifies the module.",
            f"set axion_cells [get_cells -hierarchical -filter {{REF_NAME == {entity_name} || ORIG_REF_NAME == {entity_name}}}]",
            "",
            "# Scope: only leaf cells whose parent is one of the instances above.",
            "set axion_scope [join $axion_cells { || PARENT == }]",
            "",
        ]

    def _generate_register_constraints(self, module_data):
        """Generate false-path constraints for standalone (non-packed) registers."""
        lines = []
        for reg in module_data.get('registers', []):
            if reg.get('is_packed'):
                continue
            storage, stage0 = self._register_signals(reg)
            if reg['access_mode'] == 'RO':
                lines.extend(self._cdc_crossing_constraint(
                    name=reg['signal_name'],
                    to_signals=stage0,
                    access_mode='RO',
                    description=reg.get('description', '')))
            else:
                lines.extend(self._cdc_crossing_constraint(
                    name=reg['signal_name'],
                    from_signals=storage,
                    to_signals=stage0,
                    access_mode=reg['access_mode'],
                    description=reg.get('description', '')))
        return lines

    def _generate_packed_register_constraints(self, module_data):
        """Generate false-path constraints for packed register fields."""
        lines = []
        for packed_reg in module_data.get('packed_registers', []):
            writable_fields = [f for f in packed_reg.get('fields', [])
                                if f['access_mode'] in ('RW', 'WO')]
            ro_fields = [f for f in packed_reg.get('fields', [])
                         if f['access_mode'] == 'RO']

            for field in ro_fields:
                sig_name = f"{packed_reg['reg_name']}_{field['name']}"
                lines.extend(self._cdc_crossing_constraint(
                    name=sig_name,
                    to_signals=[f"{sig_name}_sync0"],
                    access_mode='RO',
                    description=field.get('description', '')))

            # All writable fields of a packed register share one storage
            # word (<reg_name>_reg) and one synchronizer chain - one
            # constraint per packed register, not per field.
            if writable_fields:
                field_names = ', '.join(f['name'] for f in writable_fields)
                storage = f"{packed_reg['reg_name']}_reg"
                lines.extend(self._cdc_crossing_constraint(
                    name=storage,
                    from_signals=[storage],
                    to_signals=[f"{storage}_sync0"],
                    access_mode='RW/WO',
                    description=f"packed storage for fields: {field_names}"))
        return lines

    def _generate_strobe_constraints(self, module_data):
        """
        Generate false-path constraints for the toggle-synchronizer CDC of
        read/write strobes (see module docstring). Only the toggle
        register's crossing into its first sync stage is constrained; the
        regenerated pulse on the actual strobe port is a normal
        module_clk-domain signal and needs no exception.
        """
        lines = []
        for reg in module_data.get('registers', []):
            if reg.get('is_packed'):
                continue
            if reg.get('read_strobe'):
                lines.extend(self._toggle_crossing_constraint(reg['signal_name'], 'rd'))
            if reg.get('write_strobe'):
                lines.extend(self._toggle_crossing_constraint(reg['signal_name'], 'wr'))
        for pr in module_data.get('packed_registers', []):
            if pr.get('read_strobe'):
                lines.extend(self._toggle_crossing_constraint(pr['reg_name'], 'rd'))
            if pr.get('write_strobe'):
                lines.extend(self._toggle_crossing_constraint(pr['reg_name'], 'wr'))
        return lines

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _register_signals(self, reg):
        """
        Return (storage signals, first-sync-stage signals) of a standalone
        register, as declared by the HDL generator for this backend.

        VHDLGenerator splits registers wider than 32 bits into 32-bit
        chunks: storage `<name>_reg0`, `<name>_reg1`, ... and first sync
        stage `<name>0_sync0`, `<name>1_sync0`, ... (see generator.py).
        SystemVerilogGenerator keeps one full-width vector for both, like
        every register of 32 bits or less.
        """
        name = reg['signal_name']
        num_chunks = 1
        if self.backend == 'vhdl':
            num_chunks = VHDLGenerator._get_num_regs(reg.get('signal_type', ''))
        if num_chunks > 1:
            return ([f"{name}_reg{i}" for i in range(num_chunks)],
                    [f"{name}{i}_sync0" for i in range(num_chunks)])
        return [f"{name}_reg"], [f"{name}_sync0"]

    def _cells_expr(self, signals):
        """
        Build a `get_cells` expression matching the flip-flops Vivado
        infers for the given HDL signals, inside the register module
        instances only (see _generate_cell_lookup()).

        Vivado names the flip-flop of signal `<sig>` `<sig>_reg` (scalar)
        or `<sig>_reg[<bit>]` (vector) - both forms are matched exactly.
        Square brackets are literal in a Vivado filter pattern (there are
        no character classes); they are backslash-escaped here only because
        the filter is a double-quoted Tcl string (needed to substitute
        $axion_scope), where a bare `[...]` would be a command substitution.
        """
        alternatives = " || ".join(
            f"NAME =~ */{sig}_reg || NAME =~ */{sig}_reg\\[*\\]" for sig in signals)
        return (f'[get_cells -hierarchical -filter '
                f'"(PARENT == $axion_scope) && ({alternatives})"]')

    def _cdc_crossing_constraint(self, name, to_signals, access_mode,
                                  description="", from_signals=None):
        """
        Build a false-path constraint scoped to one CDC crossing hop,
        ending at the first synchronizer stage.

        - to_signals: HDL signals of the first synchronizer stage. Always
          internal registers, matched via get_cells.
        - from_signals: HDL signals of the source-domain register (RW/WO
          storage). Omitted for RO registers/fields, whose source is the
          integrator's own logic outside the register module: there is no
          name to match, and the module's port pins are not usable either
          (synthesis renames or removes hierarchical pins, and a
          hierarchical pin is not a valid timing startpoint). Every path
          ending at the first synchronizer stage is the crossing by
          construction, so `-to` alone scopes the exception to that hop.
        """
        if access_mode == 'RO':
            comment_dir = f"module -> {self._bus_info['short']}, {self._bus_info['clk']}-domain sync stage 0"
        else:
            comment_dir = f"{self._bus_info['short']} -> module, module_clk-domain sync stage 0"

        desc = f" - {description}" if description else ""
        lines = [f"# {name} ({access_mode}, {comment_dir}){desc}"]

        from_arg = f"-from {self._cells_expr(from_signals)} " if from_signals else ""
        lines.append(f"set_false_path {from_arg}-to {self._cells_expr(to_signals)}")
        lines.append("")
        return lines

    def _toggle_crossing_constraint(self, name, direction):
        """
        Build a false-path constraint for a strobe's toggle-synchronizer
        crossing: from `<name>_<direction>_toggle` (source domain) to the
        first stage of its synchronizer chain (destination domain).
        """
        base = f"{name}_{direction}_toggle"
        kind = 'read strobe' if direction == 'rd' else 'write strobe'
        return [
            f"# {name} {kind} toggle CDC ({self._bus_info['clk']} -> module_clk)",
            f"set_false_path -from {self._cells_expr([base])} "
            f"-to {self._cells_expr([f'{base}_sync0'])}",
            "",
        ]
