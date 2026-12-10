"""
Cocotb tests for the non-AXI bus frontends of Axion-HDL
(APB3 / APB4 / AHB-Lite / Avalon-MM / Wishbone B4 classic and pipelined / OBI).

DUT: sensor_controller_axion_reg (CDC enabled, 3 stages), generated for the
bus selected by $AXION_BUS, in VHDL (GHDL) or SystemVerilog (Verilator).

Three groups of tests:

  test_bus_*   bus-agnostic register semantics, run on every bus through the
               common driver API (BUS-013 .. BUS-022)
  test_apb_*   APB protocol rules (APB-003 .. APB-016), skipped on other buses
  test_ahb_*   AHB-Lite protocol rules (AHB-002 .. AHB-014), skipped on others
  test_avalon_*, test_wb_*, test_obi_*
               Avalon-MM, Wishbone and OBI protocol rules, skipped on others

A passive protocol monitor (see bus_drivers.py) runs during every test and its
verdict is checked at the end of each test via `drv.check()`.

Register map (offsets, BASE_ADDR = 0):
  0x00 status_reg RO            0x04 temperature_reg RO (R_STROBE)
  0x08 pressure_reg RO (R_STROBE)   0x0C humidity_reg RO
  0x10 error_count_reg RO       0x14 control_reg WO (W_STROBE)
  0x18 threshold_high_reg WO    0x1C threshold_low_reg WO
  0x20 config_reg RW            0x24 calibration_reg RW (R_STROBE, W_STROBE)
  0x28 mode_reg RW              0x2C debug_reg RW
  0x30 timestamp_reg RO         0x34 interrupt_status_reg RW (R/W_STROBE)
"""

import os
import random

import cocotb
from cocotb.triggers import FallingEdge, RisingEdge
from cocotb.utils import get_sim_time

from bus_drivers import (
    BUS, HTRANS_SEQ, create_driver, sig_int, start_clock, timer_ns,
)

IS_APB = BUS in ('apb3', 'apb4')
IS_AVALON = BUS == 'avalonmm'
IS_WB = BUS in ('wishbone', 'wishbonepipelined')
IS_WB_CLASSIC = BUS == 'wishbone'
IS_WB_PIPE = BUS == 'wishbonepipelined'
IS_OBI = BUS == 'obi'
IS_PIPELINED = BUS in ('wishbonepipelined', 'obi')
IS_APB4 = BUS == 'apb4'
IS_AHB = BUS == 'ahblite'
ADDR_DECODE_WIDTH = os.environ.get('AXION_ADDR_DECODE_WIDTH', '')

REG_STATUS = 0x00
REG_TEMPERATURE = 0x04
REG_PRESSURE = 0x08
REG_HUMIDITY = 0x0C
REG_ERROR_COUNT = 0x10
REG_CONTROL = 0x14
REG_THRESHOLD_HIGH = 0x18
REG_THRESHOLD_LOW = 0x1C
REG_CONFIG = 0x20
REG_CALIBRATION = 0x24
REG_MODE = 0x28
REG_DEBUG = 0x2C
REG_TIMESTAMP = 0x30
REG_INTERRUPT_STATUS = 0x34
REG_UNMAPPED = 0x100

RO_PORTS = {
    REG_STATUS: 'status_reg', REG_TEMPERATURE: 'temperature_reg',
    REG_PRESSURE: 'pressure_reg', REG_HUMIDITY: 'humidity_reg',
    REG_ERROR_COUNT: 'error_count_reg', REG_TIMESTAMP: 'timestamp_reg',
}
RW_PORTS = {
    REG_CONFIG: 'config_reg', REG_CALIBRATION: 'calibration_reg',
    REG_MODE: 'mode_reg', REG_DEBUG: 'debug_reg',
    REG_INTERRUPT_STATUS: 'interrupt_status_reg',
}
WO_PORTS = {
    REG_CONTROL: 'control_reg', REG_THRESHOLD_HIGH: 'threshold_high_reg',
    REG_THRESHOLD_LOW: 'threshold_low_reg',
}

CDC_SETTLE_CYCLES = 8   # > CDC_STAGE + margin, in the destination clock


async def setup(dut, bus_period_ns=10, mod_period_ns=17):
    """Start clocks, drive all inputs, reset. Returns the bus driver."""
    drv = create_driver(dut)
    start_clock(drv.clk, bus_period_ns)
    start_clock(dut.module_clk, mod_period_ns)
    for port in RO_PORTS.values():
        getattr(dut, port).value = 0
    await drv.reset()
    await settle(dut, drv)
    return drv


async def settle(dut, drv, cycles=CDC_SETTLE_CYCLES):
    """Wait until values have crossed the synchronizers in both directions."""
    for _ in range(cycles):
        await RisingEdge(dut.module_clk)
    for _ in range(cycles):
        await FallingEdge(drv.clk)


async def count_pulses(dut, signal_name, window_mod_cycles, sample=None):
    """
    Count module_clk cycles in which `signal_name` is high during a window.
    If `sample` is given, also record int(dut.<sample>) in each such cycle.
    """
    sig = getattr(dut, signal_name)
    high_cycles = 0
    sampled = []
    for _ in range(window_mod_cycles):
        await FallingEdge(dut.module_clk)
        if sig_int(sig) == 1:
            high_cycles += 1
            if sample:
                sampled.append(sig_int(getattr(dut, sample)))
    return high_cycles, sampled


# =============================================================================
# Bus-agnostic register semantics
# =============================================================================

@cocotb.test()
async def test_bus_reset_defaults(dut):
    """BUS-013 / AXION-023: after reset every RW register reads its default (0)"""
    drv = await setup(dut)
    for addr in RW_PORTS:
        data, err = await drv.read(addr)
        assert not err, f"read 0x{addr:02X} returned an error"
        assert data == 0, f"reset value of 0x{addr:02X} = 0x{data:08X}"
    for port in list(RW_PORTS.values()) + list(WO_PORTS.values()):
        assert sig_int(getattr(dut, port)) == 0, f"{port} not 0 after reset"
    drv.check()


@cocotb.test()
async def test_bus_ro_read_and_write_protect(dut):
    """BUS-013 / AXION-001/002: RO registers return the port value; writes are rejected"""
    drv = await setup(dut)
    for i, (addr, port) in enumerate(RO_PORTS.items()):
        getattr(dut, port).value = 0xA5000000 + (i << 8) + addr
    await settle(dut, drv)
    for i, (addr, port) in enumerate(RO_PORTS.items()):
        expected = 0xA5000000 + (i << 8) + addr
        data, err = await drv.read(addr)
        assert not err and data == expected, \
            f"{port}: read 0x{data:08X} err={err}, expected 0x{expected:08X}"
        err = await drv.write(addr, 0xFFFFFFFF)
        assert err == drv.expect_write_err(True), f"write to RO register {port} must return an error"
        data, err = await drv.read(addr)
        assert not err and data == expected, f"{port} changed by a rejected write"
    drv.check()


@cocotb.test()
async def test_bus_rw_write_read(dut):
    """BUS-013 / AXION-005/006: RW registers are writable, readable and drive their port"""
    drv = await setup(dut)
    values = {addr: 0x11110000 * (i + 1) + addr for i, addr in enumerate(RW_PORTS)}
    for addr, value in values.items():
        assert not await drv.write(addr, value), f"write 0x{addr:02X} failed"
    for addr, value in values.items():
        data, err = await drv.read(addr)
        assert not err and data == value, \
            f"0x{addr:02X}: read 0x{data:08X} err={err}, expected 0x{value:08X}"
    await settle(dut, drv)
    for addr, port in RW_PORTS.items():
        assert sig_int(getattr(dut, port)) == values[addr], f"{port} port mismatch"
    drv.check()


@cocotb.test()
async def test_bus_wo_write_and_read_protect(dut):
    """BUS-013 / AXION-003/004: WO registers drive their port; reads are rejected"""
    drv = await setup(dut)
    for i, (addr, port) in enumerate(WO_PORTS.items()):
        value = 0xC0DE0000 + i
        assert not await drv.write(addr, value), f"write {port} failed"
        data, err = await drv.read(addr)
        assert err, f"read of WO register {port} must return an error"
        assert data == 0, f"read of WO register {port} leaked 0x{data:08X}"
    await settle(dut, drv)
    for i, port in enumerate(WO_PORTS.values()):
        assert sig_int(getattr(dut, port)) == 0xC0DE0000 + i, f"{port} port mismatch"
    drv.check()


@cocotb.test()
async def test_bus_invalid_address(dut):
    """BUS-014 / AXION-021: unmapped addresses return an error and have no side effect"""
    drv = await setup(dut)
    assert not await drv.write(REG_CONFIG, 0x12345678)
    for addr in (REG_UNMAPPED, 0x38, 0x3C, 0xFFC):
        assert await drv.write(addr, 0xDEADBEEF) == drv.expect_write_err(True), \
            f"write 0x{addr:X} must fail"
        data, err = await drv.read(addr)
        assert err, f"read 0x{addr:X} must fail"
        assert data == 0, f"failed read 0x{addr:X} returned data 0x{data:08X}"
    data, err = await drv.read(REG_CONFIG)
    assert not err and data == 0x12345678, "valid register disturbed by invalid accesses"
    # A valid transfer directly after an error must work
    assert not await drv.write(REG_MODE, 0xCAFE)
    data, err = await drv.read(REG_MODE)
    assert not err and data == 0xCAFE
    drv.check()


@cocotb.test()
async def test_bus_byte_strobes(dut):
    """BUS-015 / AXION-016: only the selected byte lanes of a register are written"""
    drv = await setup(dut)
    if not drv.supports_strobes:
        # APB3 has no PSTRB: every write updates the full word (APB-012)
        assert not await drv.write(REG_CONFIG, 0xFFFFFFFF)
        assert not await drv.write(REG_CONFIG, 0x00000012)
        data, _ = await drv.read(REG_CONFIG)
        assert data == 0x00000012, f"APB3 write must update all bytes, got 0x{data:08X}"
        drv.check()
        return
    cases = [
        (0x1, 0x000000AA, 0x112233AA),
        (0x2, 0x0000BB00, 0x1122BB44),
        (0x4, 0x00CC0000, 0x11CC3344),
        (0x8, 0xDD000000, 0xDD223344),
        (0x5, 0xA1B2C3D4, 0x11B233D4),
        (0xA, 0xA1B2C3D4, 0xA122C344),
    ]
    for strb, wdata, expected in cases:
        assert not await drv.write(REG_CONFIG, 0x11223344)
        assert not await drv.write(REG_CONFIG, wdata, strb=strb)
        data, err = await drv.read(REG_CONFIG)
        assert not err and data == expected, \
            f"strb={strb:04b}: got 0x{data:08X}, expected 0x{expected:08X}"
    drv.check()


@cocotb.test()
async def test_bus_write_strobe_single_pulse(dut):
    """BUS-016 / AXION-014: W_STROBE pulses exactly one module_clk cycle per write"""
    drv = await setup(dut)
    counter = cocotb.start_soon(count_pulses(dut, 'control_reg_wr_strobe', 60))
    assert not await drv.write(REG_CONTROL, 0x1)
    high, _ = await counter
    assert high == 1, f"expected one control_reg_wr_strobe cycle, saw {high}"
    # Writes to other registers and rejected writes must not pulse it
    counter = cocotb.start_soon(count_pulses(dut, 'control_reg_wr_strobe', 60))
    assert not await drv.write(REG_CONFIG, 0x2)
    assert await drv.write(REG_UNMAPPED, 0x3) == drv.expect_write_err(True)
    high, _ = await counter
    assert high == 0, f"control_reg_wr_strobe pulsed {high} times without a write to it"
    drv.check()


async def _check_strobe_data_alignment(dut, bus_period_ns, mod_period_ns):
    drv = await setup(dut, bus_period_ns=bus_period_ns, mod_period_ns=mod_period_ns)
    window = int(40 * max(bus_period_ns, mod_period_ns) / mod_period_ns) + 20
    for value in (0xDEADBEEF, 0x00000001, 0xFFFFFFFF, 0x5A5AA5A5):
        counter = cocotb.start_soon(
            count_pulses(dut, 'control_reg_wr_strobe', window, sample='control_reg'))
        assert not await drv.write(REG_CONTROL, value)
        high, sampled = await counter
        assert high == 1, f"expected one W_STROBE cycle, saw {high}"
        assert sampled == [value], \
            f"control_reg at W_STROBE = {[hex(s) for s in sampled]}, expected 0x{value:08X}"
    drv.check()


@cocotb.test()
async def test_bus_write_strobe_data_valid_slow_module_clk(dut):
    """BUS-017: the written value is on the port when W_STROBE pulses (module_clk slower)"""
    await _check_strobe_data_alignment(dut, bus_period_ns=10, mod_period_ns=37)


@cocotb.test()
async def test_bus_write_strobe_data_valid_fast_module_clk(dut):
    """BUS-017: the written value is on the port when W_STROBE pulses (module_clk faster)"""
    await _check_strobe_data_alignment(dut, bus_period_ns=40, mod_period_ns=7)


@cocotb.test()
async def test_bus_read_strobe_single_pulse(dut):
    """BUS-018 / AXION-013: R_STROBE pulses exactly once per successful read"""
    drv = await setup(dut)
    counter = cocotb.start_soon(count_pulses(dut, 'temperature_reg_rd_strobe', 60))
    _, err = await drv.read(REG_TEMPERATURE)
    assert not err
    high, _ = await counter
    assert high == 1, f"expected one temperature_reg_rd_strobe cycle, saw {high}"
    # Reads of other registers, writes and failed reads must not pulse it
    counter = cocotb.start_soon(count_pulses(dut, 'temperature_reg_rd_strobe', 60))
    await drv.read(REG_PRESSURE)
    await drv.write(REG_TEMPERATURE, 0x1)      # rejected write to an RO register
    await drv.read(REG_UNMAPPED)
    high, _ = await counter
    assert high == 0, f"temperature_reg_rd_strobe pulsed {high} times without a read of it"
    # Three reads -> three pulses
    counter = cocotb.start_soon(count_pulses(dut, 'calibration_reg_rd_strobe', 120))
    for _ in range(3):
        await drv.read(REG_CALIBRATION)
        await settle(dut, drv, cycles=6)
    high, _ = await counter
    assert high == 3, f"expected three calibration_reg_rd_strobe cycles, saw {high}"
    drv.check()


@cocotb.test()
async def test_bus_random_back_to_back(dut):
    """BUS-019 / AXION-022: randomized back-to-back traffic matches a reference model"""
    drv = await setup(dut)
    rng = random.Random(0xA710)
    model = {addr: 0 for addr in RW_PORTS}
    writable = list(RW_PORTS) + list(WO_PORTS)
    readable = list(RW_PORTS)
    invalid = [REG_UNMAPPED, 0x38, 0x200]

    plan = []       # (kind, addr, data, expect_err, expect_data)
    for _ in range(300):
        r = rng.random()
        if r < 0.45:
            addr, data = rng.choice(writable), rng.getrandbits(32)
            if addr in model:
                model[addr] = data
            plan.append(('w', addr, data, False, None))
        elif r < 0.85:
            addr = rng.choice(readable)
            plan.append(('r', addr, 0, False, model[addr]))
        elif r < 0.93:
            plan.append(('w', rng.choice(invalid), rng.getrandbits(32), drv.expect_write_err(True), None))
        else:
            plan.append(('r', rng.choice(invalid), 0, True, 0))

    if IS_AHB:
        ops = [{'kind': k, 'addr': a, 'data': d} for (k, a, d, _, _) in plan]
        results = await drv.run(ops)
    else:
        ops = [('w', a, d) if k == 'w' else ('r', a) for (k, a, d, _, _) in plan]
        results = await drv.run(ops)

    assert len(results) == len(plan)
    for i, ((kind, addr, _, exp_err, exp_data), (rdata, err)) in enumerate(zip(plan, results)):
        assert err == exp_err, f"op {i} {kind} 0x{addr:X}: err={err}, expected {exp_err}"
        if kind == 'r':
            assert rdata == exp_data, \
                f"op {i} read 0x{addr:X}: 0x{rdata:08X}, expected 0x{exp_data:08X}"
    await settle(dut, drv)
    for addr, port in RW_PORTS.items():
        assert sig_int(getattr(dut, port)) == model[addr], f"{port} final value mismatch"
    drv.check()


@cocotb.test()
async def test_bus_reset_mid_operation(dut):
    """BUS-020 / AXION-017: reset restores defaults and the bus works again afterwards"""
    drv = await setup(dut)
    for addr in RW_PORTS:
        assert not await drv.write(addr, 0xFFFFFFFF)
    await drv.reset()
    await settle(dut, drv)
    for addr, port in RW_PORTS.items():
        data, err = await drv.read(addr)
        assert not err and data == 0, f"{port} not reset (0x{data:08X})"
        assert sig_int(getattr(dut, port)) == 0, f"{port} port not reset"
    assert not await drv.write(REG_CONFIG, 0x600DF00D)
    data, err = await drv.read(REG_CONFIG)
    assert not err and data == 0x600DF00D
    drv.check()


@cocotb.test()
async def test_bus_ro_cdc_coherent_after_settle(dut):
    """BUS-021 / CDC: RO values cross into the bus domain and stay stable"""
    drv = await setup(dut, bus_period_ns=10, mod_period_ns=23)
    for value in (0x00000000, 0xFFFFFFFF, 0x12345678, 0x80000001):
        dut.status_reg.value = value
        await settle(dut, drv)
        for _ in range(3):
            data, err = await drv.read(REG_STATUS)
            assert not err and data == value, f"status_reg read 0x{data:08X}, expected 0x{value:08X}"
    drv.check()


@cocotb.test()
async def test_bus_addr_decode_width(dut):
    """BUS-022: ADDR_DECODE_WIDTH selects how many address bits are decoded"""
    drv = await setup(dut)
    high_garbage = 0xABCD0000
    assert not await drv.write(REG_CONFIG, 0x0BADCAFE)
    if ADDR_DECODE_WIDTH:
        width = int(ADDR_DECODE_WIDTH)
        assert width < 16
        # Bits above the decode width are ignored (interconnect selects the slave)
        data, err = await drv.read(high_garbage | REG_CONFIG)
        assert not err and data == 0x0BADCAFE, \
            f"upper address bits must be ignored with ADDR_DECODE_WIDTH={width}"
        assert not await drv.write(high_garbage | REG_MODE, 0x77)
        data, err = await drv.read(REG_MODE)
        assert not err and data == 0x77
        # Bits inside the decode width still select the register
        _, err = await drv.read((1 << (width - 1)) | REG_CONFIG)
        assert err, "address bits below ADDR_DECODE_WIDTH must still be decoded"
    else:
        # Default (32): the full address is compared against BASE_ADDR + offset
        data, err = await drv.read(high_garbage | REG_CONFIG)
        assert err and data == 0, "full-address decode must reject a foreign base address"
        assert await drv.write(high_garbage | REG_CONFIG, 0x1) == drv.expect_write_err(True)
        data, err = await drv.read(REG_CONFIG)
        assert not err and data == 0x0BADCAFE
    drv.check()


# =============================================================================
# APB protocol
# =============================================================================

@cocotb.test(skip=not IS_APB)
async def test_apb_003_reset_state(dut):
    """APB-003: PREADY and PSLVERR are low during and after reset; no write occurs"""
    drv = create_driver(dut)
    start_clock(drv.clk, 10)
    start_clock(dut.module_clk, 17)
    for port in RO_PORTS.values():
        getattr(dut, port).value = 0
    drv.rst.value = 0
    drv._idle()
    for _ in range(3):
        await FallingEdge(drv.clk)
    # A transfer attempted during reset must be ignored
    dut.apb_paddr.value = REG_CONFIG
    dut.apb_pwdata.value = 0xFFFFFFFF
    dut.apb_pwrite.value = 1
    dut.apb_psel.value = 1
    for i in range(4):
        dut.apb_penable.value = 1 if i else 0
        await FallingEdge(drv.clk)
        assert sig_int(dut.apb_pready) == 0, "PREADY high during reset"
        assert sig_int(dut.apb_pslverr) == 0, "PSLVERR high during reset"
    await drv.reset()
    assert sig_int(dut.apb_pready) == 0 and sig_int(dut.apb_pslverr) == 0
    data, err = await drv.read(REG_CONFIG)
    assert not err and data == 0, "register written while in reset"
    drv.check()


@cocotb.test(skip=not IS_APB)
async def test_apb_006_zero_wait_states(dut):
    """APB-004/005/006: read and write transfers complete with zero wait states"""
    drv = await setup(dut)
    for addr in (REG_CONFIG, REG_CONTROL, REG_UNMAPPED):
        await drv.write(addr, 0x55AA55AA)
        assert drv.last_waits == 0, f"write 0x{addr:X} took {drv.last_waits} wait states"
        await drv.read(addr)
        assert drv.last_waits == 0, f"read 0x{addr:X} took {drv.last_waits} wait states"
    drv.check()


@cocotb.test(skip=not IS_APB)
async def test_apb_007_no_action_without_psel(dut):
    """APB-007: bus activity with PSEL low causes no write, strobe or response"""
    drv = await setup(dut)
    assert not await drv.write(REG_CONFIG, 0x13579BDF)
    counter = cocotb.start_soon(count_pulses(dut, 'control_reg_wr_strobe', 60))
    for i in range(12):
        dut.apb_psel.value = 0
        dut.apb_paddr.value = REG_CONFIG if i % 2 else REG_CONTROL
        dut.apb_pwrite.value = 1
        dut.apb_penable.value = i % 2
        dut.apb_pwdata.value = 0xFFFFFFFF
        if IS_APB4:
            dut.apb_pstrb.value = 0xF
        await FallingEdge(drv.clk)
        assert sig_int(dut.apb_pready) == 0, "PREADY asserted without PSEL"
    drv._idle()
    high, _ = await counter
    assert high == 0, "W_STROBE pulsed without PSEL"
    data, err = await drv.read(REG_CONFIG)
    assert not err and data == 0x13579BDF, "register written without PSEL"
    drv.check()


@cocotb.test(skip=not IS_APB)
async def test_apb_008_pslverr(dut):
    """APB-008/009/010: PSLVERR for invalid address / access violation, only when qualified"""
    drv = await setup(dut)
    assert await drv.write(REG_UNMAPPED, 1), "write to unmapped address must set PSLVERR"
    _, err = await drv.read(REG_UNMAPPED)
    assert err, "read of unmapped address must set PSLVERR"
    assert await drv.write(REG_STATUS, 1), "write to RO register must set PSLVERR"
    _, err = await drv.read(REG_CONTROL)
    assert err, "read of WO register must set PSLVERR"
    # PSLVERR must be low again once the transfer is over (monitor checks every cycle)
    for _ in range(4):
        await FallingEdge(drv.clk)
        assert sig_int(dut.apb_pslverr) == 0
    assert not await drv.write(REG_CONFIG, 2), "valid write flagged as error"
    drv.check()


@cocotb.test(skip=not IS_APB)
async def test_apb_013_back_to_back(dut):
    """APB-013: consecutive transfers without idle cycles (PSEL held high)"""
    drv = await setup(dut)
    ops = []
    for i, addr in enumerate(RW_PORTS):
        ops.append(('w', addr, 0x1000 + i))
    for addr in RW_PORTS:
        ops.append(('r', addr))
    start = get_sim_time('ns')
    results = await drv.run(ops)
    for i, addr in enumerate(RW_PORTS):
        rdata, err = results[len(RW_PORTS) + i]
        assert not err and rdata == 0x1000 + i, f"0x{addr:X}: 0x{rdata:08X}"
    elapsed = get_sim_time('ns') - start
    # 2 cycles (setup + access) per transfer at 10 ns
    assert elapsed <= len(ops) * 2 * 10 + 10, f"back-to-back sequence took {elapsed} ns"
    drv.check()


@cocotb.test(skip=not IS_APB4)
async def test_apb_015_pprot_ignored(dut):
    """APB-015: PPROT has no influence on the transfer"""
    drv = await setup(dut)
    for prot in range(8):
        assert not await drv.write(REG_DEBUG, 0x900 + prot, prot=prot)
        data, err = await drv.read(REG_DEBUG, prot=(7 - prot))
        assert not err and data == 0x900 + prot, f"PPROT={prot} changed behaviour"
    drv.check()


@cocotb.test(skip=not IS_APB4)
async def test_apb_011_pstrb_zero_is_noop(dut):
    """APB-011: a write with PSTRB = 0 completes without changing the register"""
    drv = await setup(dut)
    assert not await drv.write(REG_CONFIG, 0x89ABCDEF)
    assert not await drv.write(REG_CONFIG, 0x00000000, strb=0x0)
    data, err = await drv.read(REG_CONFIG)
    assert not err and data == 0x89ABCDEF
    drv.check()


# =============================================================================
# AHB-Lite protocol
# =============================================================================

@cocotb.test(skip=not IS_AHB)
async def test_ahb_002_reset_state(dut):
    """AHB-002: HREADYOUT is high and HRESP is OKAY during and after reset"""
    drv = create_driver(dut)
    start_clock(drv.clk, 10)
    start_clock(dut.module_clk, 17)
    for port in RO_PORTS.values():
        getattr(dut, port).value = 0
    drv.rst.value = 0
    drv._idle()
    for _ in range(4):
        await FallingEdge(drv.clk)
        assert sig_int(dut.ahb_hreadyout) == 1, "HREADYOUT low during reset"
        assert sig_int(dut.ahb_hresp) == 0, "HRESP high during reset"
    await drv.reset()
    for _ in range(4):
        await FallingEdge(drv.clk)
        assert sig_int(dut.ahb_hreadyout) == 1 and sig_int(dut.ahb_hresp) == 0
    drv.check()


@cocotb.test(skip=not IS_AHB)
async def test_ahb_004_idle_busy_ignored(dut):
    """AHB-004: IDLE and BUSY transfers get OKAY with zero wait states and do nothing"""
    drv = await setup(dut)
    assert not await drv.write(REG_CONFIG, 0x0F0F0F0F)
    ops = [
        {'kind': 'idle', 'addr': REG_CONFIG, 'write': True},
        {'kind': 'busy', 'addr': REG_CONFIG, 'write': True},
        {'kind': 'idle', 'addr': REG_UNMAPPED, 'write': True},
        {'kind': 'busy', 'addr': REG_UNMAPPED},
    ]
    results = await drv.run(ops)
    assert results == [], "IDLE/BUSY must not produce transfer results"
    assert drv.total_cycles == len(ops), "IDLE/BUSY transfers must not insert wait states"
    data, err = await drv.read(REG_CONFIG)
    assert not err and data == 0x0F0F0F0F, "IDLE/BUSY transfer modified a register"
    drv.check()


@cocotb.test(skip=not IS_AHB)
async def test_ahb_006_pipelined_transfers(dut):
    """AHB-003/005/006: address and data phases of consecutive transfers overlap correctly"""
    drv = await setup(dut)
    ops = []
    for i, addr in enumerate(RW_PORTS):
        ops.append({'kind': 'w', 'addr': addr, 'data': 0xA0000000 + i})
    for addr in RW_PORTS:
        ops.append({'kind': 'r', 'addr': addr})
    results = await drv.run(ops)
    n = len(RW_PORTS)
    for i, addr in enumerate(RW_PORTS):
        assert results[i] == (0, False), f"write {i} result {results[i]}"
        rdata, err = results[n + i]
        assert not err and rdata == 0xA0000000 + i, \
            f"0x{addr:X}: 0x{rdata:08X}, expected 0x{0xA0000000 + i:08X}"
    # One cycle per transfer plus the final data phase; at most one stretch
    # cycle is allowed where the first read directly follows the last write.
    assert drv.total_cycles <= len(ops) + 2, f"pipelined sequence took {drv.total_cycles} cycles"
    drv.check()


@cocotb.test(skip=not IS_AHB)
async def test_ahb_007_read_after_write(dut):
    """AHB-007: a read directly following a write to the same register returns the new value"""
    drv = await setup(dut)
    rng = random.Random(7)
    ops, expected = [], []
    for _ in range(40):
        addr = rng.choice(list(RW_PORTS))
        value = rng.getrandbits(32)
        ops.append({'kind': 'w', 'addr': addr, 'data': value})
        ops.append({'kind': 'r', 'addr': addr})
        expected.append(value)
    results = await drv.run(ops)
    for i, value in enumerate(expected):
        rdata, err = results[2 * i + 1]
        assert not err and rdata == value, \
            f"pair {i}: read 0x{rdata:08X} directly after writing 0x{value:08X}"
    drv.check()


@cocotb.test(skip=not IS_AHB)
async def test_ahb_008_hsize_byte_lanes(dut):
    """AHB-008: HSIZE and HADDR[1:0] select the written byte lanes (little-endian)"""
    drv = await setup(dut)
    assert not await drv.write(REG_DEBUG, 0x00000000)
    assert not await drv.write(REG_DEBUG + 0, 0x11, size=0)
    assert not await drv.write(REG_DEBUG + 1, 0x22, size=0)
    assert not await drv.write(REG_DEBUG + 2, 0x33, size=0)
    assert not await drv.write(REG_DEBUG + 3, 0x44, size=0)
    data, _ = await drv.read(REG_DEBUG)
    assert data == 0x44332211, f"byte writes: 0x{data:08X}"
    assert not await drv.write(REG_DEBUG + 0, 0xBBAA, size=1)
    data, _ = await drv.read(REG_DEBUG)
    assert data == 0x4433BBAA, f"low halfword write: 0x{data:08X}"
    assert not await drv.write(REG_DEBUG + 2, 0xDDCC, size=1)
    data, _ = await drv.read(REG_DEBUG)
    assert data == 0xDDCCBBAA, f"high halfword write: 0x{data:08X}"
    # Byte/halfword reads return the full word; the master picks its lanes
    data, err = await drv.read(REG_DEBUG + 1, size=0)
    assert not err and data == 0xDDCCBBAA
    # Neighbouring registers are untouched
    data, _ = await drv.read(REG_MODE)
    assert data == 0
    drv.check()


@cocotb.test(skip=not IS_AHB)
async def test_ahb_009_error_response(dut):
    """AHB-009/010: invalid accesses get the two-cycle ERROR response without side effects"""
    drv = await setup(dut)
    assert not await drv.write(REG_CONFIG, 0x76543210)
    for cancel in (True, False):
        drv.cancel_on_error = cancel
        ops = [
            {'kind': 'w', 'addr': REG_UNMAPPED, 'data': 0xFFFFFFFF},   # error
            {'kind': 'w', 'addr': REG_MODE, 'data': 0xAB + int(cancel)},
            {'kind': 'r', 'addr': REG_CONTROL},                       # WO read: error
            {'kind': 'r', 'addr': REG_MODE},
            {'kind': 'w', 'addr': REG_STATUS, 'data': 0x1},            # RO write: error
            {'kind': 'r', 'addr': REG_CONFIG},
        ]
        results = await drv.run(ops)
        errs = [r[1] for r in results]
        assert errs == [True, False, True, False, True, False], f"cancel={cancel}: {errs}"
        assert results[2][0] == 0, "failed read returned data"
        assert results[3][0] == 0xAB + int(cancel), f"cancel={cancel}: transfer after error lost"
        assert results[5][0] == 0x76543210, "register disturbed by rejected transfers"
    drv.check()


@cocotb.test(skip=not IS_AHB)
async def test_ahb_011_incr_burst(dut):
    """AHB-011: burst beats (NONSEQ + SEQ) are handled as individual transfers"""
    drv = await setup(dut)
    addrs = [REG_CONFIG, REG_CALIBRATION, REG_MODE, REG_DEBUG]   # consecutive words
    ops = []
    for i, addr in enumerate(addrs):
        op = {'kind': 'w', 'addr': addr, 'data': 0xB0 + i, 'burst': 1}
        if i:
            op['trans'] = HTRANS_SEQ
        ops.append(op)
    for i, addr in enumerate(addrs):
        op = {'kind': 'r', 'addr': addr, 'burst': 1}
        if i:
            op['trans'] = HTRANS_SEQ
        ops.append(op)
    results = await drv.run(ops)
    for i in range(len(addrs)):
        rdata, err = results[len(addrs) + i]
        assert not err and rdata == 0xB0 + i, f"beat {i}: 0x{rdata:08X}"
    drv.check()


@cocotb.test(skip=not IS_AHB)
async def test_ahb_012_hsel_hready_qualification(dut):
    """AHB-012: address phases with HSEL low or HREADY low are ignored"""
    drv = await setup(dut)
    assert not await drv.write(REG_CONFIG, 0x01020304)
    counter = cocotb.start_soon(count_pulses(dut, 'control_reg_wr_strobe', 80))
    ops = [
        {'kind': 'nosel', 'addr': REG_CONFIG, 'data': 0xFFFFFFFF},
        {'kind': 'idle'},
        {'kind': 'ghost', 'addr': REG_CONFIG, 'data': 0xEEEEEEEE},
        {'kind': 'idle'},
        {'kind': 'nosel', 'addr': REG_CONTROL, 'data': 0xDDDDDDDD},
        {'kind': 'ghost', 'addr': REG_CONTROL, 'data': 0xCCCCCCCC},
        {'kind': 'idle'},
    ]
    results = await drv.run(ops)
    assert results == []
    high, _ = await counter
    assert high == 0, "W_STROBE pulsed for an unqualified address phase"
    data, err = await drv.read(REG_CONFIG)
    assert not err and data == 0x01020304, "unqualified address phase wrote a register"
    drv.check()


# =============================================================================
# Request / response buses: shared helpers
# =============================================================================

async def _hold_reset_with_request(dut, drv, drive_request, check_quiet, cycles=4):
    """Hold reset while a write request to REG_CONFIG is on the bus."""
    start_clock(drv.clk, 10)
    start_clock(dut.module_clk, 17)
    for port in RO_PORTS.values():
        getattr(dut, port).value = 0
    drv.rst.value = drv.rst_active
    drv._idle()
    await FallingEdge(drv.clk)
    drive_request()
    for _ in range(cycles):
        await FallingEdge(drv.clk)
        check_quiet()
    await drv.reset()
    data, err = await drv.read(REG_CONFIG)
    assert not err and data == 0, "register written while in reset"


async def _sim_cycles_of(drv, coro):
    t0 = get_sim_time('ns')
    result = await coro
    return result, round((get_sim_time('ns') - t0) / 10)


def _random_plan(rng, count, with_invalid=True):
    model = {addr: 0 for addr in RW_PORTS}
    plan, expect = [], []
    for _ in range(count):
        r = rng.random()
        if r < 0.45:
            addr, data = rng.choice(list(RW_PORTS) + list(WO_PORTS)), rng.getrandbits(32)
            if addr in model:
                model[addr] = data
            plan.append(('w', addr, data))
            expect.append((0, False))
        elif r < 0.9 or not with_invalid:
            addr = rng.choice(list(RW_PORTS))
            plan.append(('r', addr))
            expect.append((model[addr], False))
        else:
            plan.append(('r', REG_UNMAPPED))
            expect.append((0, True))
    return plan, expect, model


# =============================================================================
# Avalon-MM
# =============================================================================

@cocotb.test(skip=not IS_AVALON)
async def test_avalon_002_reset_state(dut):
    """AVALON-002: a request during reset writes nothing; idle after reset: waitrequest low, response OKAY"""
    drv = create_driver(dut)

    def request():
        dut.avs_address.value = REG_CONFIG
        dut.avs_writedata.value = 0xFFFFFFFF
        dut.avs_byteenable.value = 0xF
        dut.avs_write.value = 1

    def quiet():
        assert sig_int(dut.avs_response) == 0, "response driven during reset"

    await _hold_reset_with_request(dut, drv, request, quiet)
    await timer_ns(1)
    assert sig_int(dut.avs_waitrequest) == 0, "waitrequest high on an idle bus"
    assert sig_int(dut.avs_response) == 0
    drv.check()


@cocotb.test(skip=not IS_AVALON)
async def test_avalon_003_one_wait_state(dut):
    """AVALON-003: every transfer (read, write, failed read) has exactly one wait state"""
    drv = await setup(dut)
    for op in (('w', REG_CONFIG, 0x1234), ('r', REG_CONFIG), ('r', REG_UNMAPPED),
               ('w', REG_UNMAPPED, 1), ('r', REG_STATUS)):
        await drv.run([op])
        assert drv.last_waits == 1, f"{op}: {drv.last_waits} wait states"
    drv.check()


@cocotb.test(skip=not IS_AVALON)
async def test_avalon_004_back_to_back(dut):
    """AVALON-004: back-to-back transfers without idle cycles take two cycles each"""
    drv = await setup(dut)
    rng = random.Random(0xA7A1)
    plan, expect, _ = _random_plan(rng, 40)
    results, cycles = await _sim_cycles_of(drv, drv.run(plan))
    assert results == expect
    assert cycles <= 2 * len(plan) + 2, f"{len(plan)} transfers took {cycles} cycles"
    drv.check()


@cocotb.test(skip=not IS_AVALON)
async def test_avalon_005_read_error_response(dut):
    """AVALON-005: invalid reads return SLVERROR with zero data; invalid writes are ignored"""
    drv = await setup(dut)
    assert not await drv.write(REG_CONFIG, 0x55AA55AA)
    counter = cocotb.start_soon(count_pulses(dut, 'control_reg_wr_strobe', 40))
    for addr in (REG_UNMAPPED, REG_CONTROL):          # unmapped, write-only
        data, err = await drv.read(addr)
        assert err and data == 0, f"read 0x{addr:X}: data 0x{data:08X} err={err}"
    for addr in (REG_UNMAPPED, REG_STATUS):           # unmapped, read-only
        assert await drv.write(addr, 0xFFFFFFFF) is False
    high, _ = await counter
    assert high == 0
    data, err = await drv.read(REG_CONFIG)
    assert not err and data == 0x55AA55AA, "invalid write changed a register"
    drv.check()


@cocotb.test(skip=not IS_AVALON)
async def test_avalon_006_byteenable_zero_is_noop(dut):
    """AVALON-006: a write with byteenable = 0 completes without changing the register"""
    drv = await setup(dut)
    assert not await drv.write(REG_CONFIG, 0x0BADF00D)
    assert not await drv.write(REG_CONFIG, 0xFFFFFFFF, strb=0)
    data, err = await drv.read(REG_CONFIG)
    assert not err and data == 0x0BADF00D
    drv.check()


@cocotb.test(skip=not IS_AVALON)
async def test_avalon_007_no_action_without_request(dut):
    """AVALON-007: address/data activity with read and write low causes no access"""
    drv = await setup(dut)
    assert not await drv.write(REG_CONFIG, 0x11111111)
    counter = cocotb.start_soon(count_pulses(dut, 'control_reg_wr_strobe', 40))
    for i in range(8):
        await FallingEdge(drv.clk)
        dut.avs_address.value = REG_CONTROL if i % 2 else REG_CONFIG
        dut.avs_writedata.value = 0xFFFFFFFF
        dut.avs_byteenable.value = 0xF
        await timer_ns(1)
        assert sig_int(dut.avs_waitrequest) == 0
    drv._idle()
    high, _ = await counter
    assert high == 0
    data, _ = await drv.read(REG_CONFIG)
    assert data == 0x11111111
    drv.check()


# =============================================================================
# Wishbone B4 (classic and pipelined)
# =============================================================================

@cocotb.test(skip=not IS_WB)
async def test_wb_003_reset_state(dut):
    """WB-003: a request while wb_rst_i is high is ignored; no ACK or ERR during reset"""
    drv = create_driver(dut)

    def request():
        dut.wb_cyc_i.value = 1
        dut.wb_stb_i.value = 1
        dut.wb_we_i.value = 1
        dut.wb_adr_i.value = REG_CONFIG
        dut.wb_dat_i.value = 0xFFFFFFFF
        dut.wb_sel_i.value = 0xF

    def quiet():
        assert sig_int(dut.wb_ack_o) == 0 and sig_int(dut.wb_err_o) == 0, "termination during reset"

    await _hold_reset_with_request(dut, drv, request, quiet)
    drv.check()


@cocotb.test(skip=not IS_WB)
async def test_wb_004_err_response(dut):
    """WB-004: invalid accesses end with ERR_O (never ACK_O) and have no side effect"""
    drv = await setup(dut)
    assert not await drv.write(REG_CONFIG, 0xC0FFEE)
    for op in (('r', REG_UNMAPPED), ('r', REG_CONTROL), ('w', REG_UNMAPPED, 1), ('w', REG_STATUS, 1)):
        (rdata, err), = await drv.run([op])
        assert err and rdata == 0, f"{op}: err={err} data=0x{rdata:08X}"
    data, err = await drv.read(REG_CONFIG)
    assert not err and data == 0xC0FFEE
    drv.check()


@cocotb.test(skip=not IS_WB)
async def test_wb_005_no_action_without_cyc_and_stb(dut):
    """WB-005: STB without CYC, or CYC without STB, starts no transfer"""
    drv = await setup(dut)
    assert not await drv.write(REG_CONFIG, 0x22222222)
    counter = cocotb.start_soon(count_pulses(dut, 'control_reg_wr_strobe', 40))
    for cyc, stb in ((0, 1), (1, 0)):
        await FallingEdge(drv.clk)
        dut.wb_cyc_i.value = cyc
        dut.wb_stb_i.value = stb
        dut.wb_we_i.value = 1
        dut.wb_adr_i.value = REG_CONTROL
        dut.wb_dat_i.value = 0xFFFFFFFF
        dut.wb_sel_i.value = 0xF
        for _ in range(4):
            await timer_ns(1)
            assert sig_int(dut.wb_ack_o) == 0 and sig_int(dut.wb_err_o) == 0
            await FallingEdge(drv.clk)
        drv._idle()
    high, _ = await counter
    assert high == 0
    data, _ = await drv.read(REG_CONFIG)
    assert data == 0x22222222
    drv.check()


@cocotb.test(skip=not IS_WB_CLASSIC)
async def test_wb_006_single_cycle_ack(dut):
    """WB-006: (classic) every transfer is terminated in the cycle after the request"""
    drv = await setup(dut)
    for op in (('w', REG_CONFIG, 7), ('r', REG_CONFIG), ('r', REG_UNMAPPED)):
        await drv.run([op])
        assert drv.last_waits == 1, f"{op}: {drv.last_waits} wait cycles"
    drv.check()


@cocotb.test(skip=not IS_WB_CLASSIC)
async def test_wb_007_classic_back_to_back(dut):
    """WB-007: (classic) transfers with CYC/STB held high between them complete correctly"""
    drv = await setup(dut)
    plan, expect, _ = _random_plan(random.Random(0xB0B), 40)
    results, cycles = await _sim_cycles_of(drv, drv.run(plan))
    assert results == expect
    assert cycles <= 2 * len(plan) + 2
    drv.check()


@cocotb.test(skip=not IS_WB)
async def test_wb_008_sel_zero_is_noop(dut):
    """WB-008: a write with SEL_I = 0 is acknowledged without changing the register"""
    drv = await setup(dut)
    assert not await drv.write(REG_CONFIG, 0x0BADF00D)
    assert not await drv.write(REG_CONFIG, 0xFFFFFFFF, strb=0)
    data, err = await drv.read(REG_CONFIG)
    assert not err and data == 0x0BADF00D
    drv.check()


# =============================================================================
# Pipelined buses: Wishbone B4 pipelined and OBI
# =============================================================================

@cocotb.test(skip=not IS_PIPELINED)
async def test_pipelined_one_request_per_cycle(dut):
    """WB-010 / OBI-003: a new request is accepted every cycle; responses follow one cycle later, in order"""
    drv = await setup(dut)
    plan, expect, model = _random_plan(random.Random(0x0B1), 60)
    results = await drv.run(plan)
    assert results == expect
    assert drv.total_cycles == len(plan) + 1, \
        f"{len(plan)} pipelined transfers took {drv.total_cycles} cycles"
    await settle(dut, drv)
    for addr, port in RW_PORTS.items():
        assert sig_int(getattr(dut, port)) == model[addr]
    drv.check()


@cocotb.test(skip=not IS_PIPELINED)
async def test_pipelined_read_after_write(dut):
    """WB-011 / OBI-005: a read issued in the cycle after a write to the same register returns the new value"""
    drv = await setup(dut)
    ops = []
    for i, addr in enumerate(RW_PORTS):
        ops += [('w', addr, 0xA0 + i), ('r', addr), ('w', addr, 0xB0 + i, 0x1), ('r', addr)]
    results = await drv.run(ops)
    for i, addr in enumerate(RW_PORTS):
        assert results[4 * i + 1] == (0xA0 + i, False)
        assert results[4 * i + 3] == (0xB0 + i, False)
    drv.check()


@cocotb.test(skip=not IS_PIPELINED)
async def test_pipelined_random_gaps(dut):
    """WB-010 / OBI-003: random idle cycles between requests do not change the results"""
    drv = await setup(dut)
    rng = random.Random(0x6A95)
    plan, expect, _ = _random_plan(rng, 120)
    gaps = [rng.choice((0, 0, 0, 1, 2, 3)) for _ in plan]
    results = await drv.run(plan, gaps=gaps)
    assert results == expect
    drv.check()


@cocotb.test(skip=not IS_WB_PIPE)
async def test_wb_012_stall_never_asserted(dut):
    """WB-012: (pipelined) STALL_O stays low, also under back-to-back traffic"""
    drv = await setup(dut)

    async def watch():
        for _ in range(120):
            await FallingEdge(drv.clk)
            await timer_ns(1)
            assert sig_int(dut.wb_stall_o) == 0, "STALL_O asserted"

    w = cocotb.start_soon(watch())
    plan, expect, _ = _random_plan(random.Random(7), 80)
    assert await drv.run(plan) == expect
    await w
    drv.check()


# =============================================================================
# OBI
# =============================================================================

@cocotb.test(skip=not IS_OBI)
async def test_obi_002_reset_state(dut):
    """OBI-002: a request during reset gets no response and writes nothing; gnt is high after reset"""
    drv = create_driver(dut)

    def request():
        dut.obi_req.value = 1
        dut.obi_we.value = 1
        dut.obi_addr.value = REG_CONFIG
        dut.obi_wdata.value = 0xFFFFFFFF
        dut.obi_be.value = 0xF

    def quiet():
        assert sig_int(dut.obi_rvalid) == 0, "rvalid during reset"

    await _hold_reset_with_request(dut, drv, request, quiet)
    await timer_ns(1)
    assert sig_int(dut.obi_gnt) == 1
    drv.check()


@cocotb.test(skip=not IS_OBI)
async def test_obi_004_write_response(dut):
    """OBI-004: writes get a response too: err low for valid writes, high for invalid ones"""
    drv = await setup(dut)
    results = await drv.run([('w', REG_CONFIG, 1), ('w', REG_UNMAPPED, 2), ('w', REG_STATUS, 3),
                             ('w', REG_CONTROL, 4)])
    assert [err for _, err in results] == [False, True, True, False]
    data, _ = await drv.read(REG_CONFIG)
    assert data == 1
    drv.check()


@cocotb.test(skip=not IS_OBI)
async def test_obi_006_no_response_without_req(dut):
    """OBI-006: activity on the other inputs while req is low causes no response and no access"""
    drv = await setup(dut)
    assert not await drv.write(REG_CONFIG, 0x33333333)
    for i in range(8):
        await FallingEdge(drv.clk)
        dut.obi_req.value = 0
        dut.obi_we.value = 1
        dut.obi_addr.value = REG_CONFIG if i % 2 else REG_CONTROL
        dut.obi_wdata.value = 0xFFFFFFFF
        dut.obi_be.value = 0xF
        await timer_ns(1)
        assert sig_int(dut.obi_rvalid) == 0
    drv._idle()
    data, _ = await drv.read(REG_CONFIG)
    assert data == 0x33333333
    drv.check()


@cocotb.test(skip=not IS_OBI)
async def test_obi_007_be_zero_is_noop(dut):
    """OBI-007: a write with be = 0 completes without changing the register"""
    drv = await setup(dut)
    assert not await drv.write(REG_CONFIG, 0x0BADF00D)
    assert not await drv.write(REG_CONFIG, 0xFFFFFFFF, strb=0)
    data, err = await drv.read(REG_CONFIG)
    assert not err and data == 0x0BADF00D
    drv.check()
