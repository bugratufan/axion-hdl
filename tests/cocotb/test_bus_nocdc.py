"""
Cocotb tests for the non-AXI bus frontends (APB, AHB-Lite, Avalon-MM, Wishbone,
OBI) on a module without
CDC: packed registers (subregisters), a 64-bit register, default values, a
non-zero base address and strobes that live in the bus clock domain.

DUT: subregister_test_axion_reg (BASE_ADDR = 0x100, CDC disabled), generated
for the bus selected by $AXION_BUS, in VHDL (GHDL) or SystemVerilog (Verilator).

Register map (offsets from BASE_ADDR):
  0x00 version_reg   RO  32 bit
  0x04 control       RW  packed: ctrl_enable[0]=1, ctrl_mode[2:1]=2,
                              ctrl_prescaler[10:3]=10, ctrl_reserved[30:11]=0
  0x08 status        RO  packed: stat_busy[0], stat_error[1], stat_count[15:8]
                              (R_STROBE)
  0x0C config_reg    RW  32 bit, default 0xDEADBEEF (W_STROBE)
  0x10 irq_enable    RW  1 bit
  0x20 irq_enable_64 RW  64 bit, two words (R_STROBE, W_STROBE)
"""

import cocotb
from cocotb.triggers import FallingEdge

from bus_drivers import BUS, create_driver, sig_int, start_clock

IS_AHB = BUS == 'ahblite'

BASE = 0x100
REG_VERSION = BASE + 0x00
REG_CONTROL = BASE + 0x04
REG_STATUS = BASE + 0x08
REG_CONFIG = BASE + 0x0C
REG_IRQ_ENABLE = BASE + 0x10
REG_IRQ64_LO = BASE + 0x20
REG_IRQ64_HI = BASE + 0x24

CONTROL_DEFAULT = 1 | (2 << 1) | (10 << 3)
CONFIG_DEFAULT = 0xDEADBEEF


async def setup(dut):
    drv = create_driver(dut)
    start_clock(drv.clk, 10)
    dut.version_reg.value = 0
    dut.status_stat_busy.value = 0
    dut.status_stat_error.value = 0
    dut.status_stat_count.value = 0
    await drv.reset()
    return drv


async def record_strobe(dut, drv, strobe_name, cycles, sample=None):
    """
    Sample `strobe_name` in every bus clock cycle. Returns the list of
    sampled `sample` port values (or True) for the cycles in which it is high.
    """
    strobe = getattr(dut, strobe_name)
    hits = []
    for _ in range(cycles):
        await FallingEdge(drv.clk)
        if sig_int(strobe) == 1:
            hits.append(sig_int(getattr(dut, sample)) if sample else True)
    return hits


async def run_ops(drv, ops):
    """Back-to-back sequence on any bus. ops: ('w', addr, data) / ('r', addr)."""
    if IS_AHB:
        return await drv.run([
            {'kind': op[0], 'addr': op[1], 'data': op[2] if len(op) > 2 else 0}
            for op in ops])
    return await drv.run(ops)


@cocotb.test()
async def test_nocdc_reset_defaults(dut):
    """BUS-013 / DEF: registers and packed fields come out of reset with their defaults"""
    drv = await setup(dut)
    data, err = await drv.read(REG_CONFIG)
    assert not err and data == CONFIG_DEFAULT, f"config_reg default 0x{data:08X}"
    data, err = await drv.read(REG_CONTROL)
    assert not err and data == CONTROL_DEFAULT, f"control default 0x{data:08X}"
    assert sig_int(dut.config_reg) == CONFIG_DEFAULT
    assert sig_int(dut.control_ctrl_enable) == 1
    assert sig_int(dut.control_ctrl_mode) == 2
    assert sig_int(dut.control_ctrl_prescaler) == 10
    assert sig_int(dut.control_ctrl_reserved) == 0
    drv.check()


@cocotb.test()
async def test_nocdc_base_address(dut):
    """BUS-014 / AXION-007: registers answer at BASE_ADDR + offset only"""
    drv = await setup(dut)
    data, err = await drv.read(REG_CONFIG)
    assert not err and data == CONFIG_DEFAULT
    # The bare offset (base address missing) is a foreign address
    data, err = await drv.read(REG_CONFIG - BASE)
    assert err and data == 0, "offset without base address must not select the register"
    assert await drv.write(REG_CONFIG - BASE, 0x0) == drv.expect_write_err(True)
    data, err = await drv.read(REG_CONFIG)
    assert not err and data == CONFIG_DEFAULT
    drv.check()


@cocotb.test()
async def test_nocdc_packed_fields(dut):
    """BUS-013 / SUB: packed RW fields drive their ports, packed RO fields are read back"""
    drv = await setup(dut)
    value = 0 | (1 << 1) | (0xA5 << 3) | (0x12345 << 11)
    assert not await drv.write(REG_CONTROL, value)
    await drv.idle(2)
    assert sig_int(dut.control_ctrl_enable) == 0
    assert sig_int(dut.control_ctrl_mode) == 1
    assert sig_int(dut.control_ctrl_prescaler) == 0xA5
    assert sig_int(dut.control_ctrl_reserved) == 0x12345
    data, err = await drv.read(REG_CONTROL)
    assert not err and data == value, f"control readback 0x{data:08X}"

    dut.status_stat_busy.value = 1
    dut.status_stat_error.value = 0
    dut.status_stat_count.value = 0x5C
    await drv.idle(2)
    data, err = await drv.read(REG_STATUS)
    assert not err and data == (1 | (0x5C << 8)), f"status read 0x{data:08X}"
    assert await drv.write(REG_STATUS, 0xFFFFFFFF) == drv.expect_write_err(True), \
        "write to RO packed register must fail"
    drv.check()


@cocotb.test()
async def test_nocdc_wide_and_narrow_registers(dut):
    """BUS-013 / AXION-025: 64-bit register spans two words; 1-bit register keeps bit 0"""
    drv = await setup(dut)
    assert not await drv.write(REG_IRQ64_LO, 0x89ABCDEF)
    assert not await drv.write(REG_IRQ64_HI, 0x01234567)
    await drv.idle(2)
    assert sig_int(dut.irq_enable_64) == 0x0123456789ABCDEF
    lo, err_lo = await drv.read(REG_IRQ64_LO)
    hi, err_hi = await drv.read(REG_IRQ64_HI)
    assert not err_lo and not err_hi and (hi, lo) == (0x01234567, 0x89ABCDEF)

    assert not await drv.write(REG_IRQ_ENABLE, 0xFFFFFFFF)
    await drv.idle(2)
    assert sig_int(dut.irq_enable) == 1
    # Only bit 0 is compared: the VHDL core stores and reads back the unused
    # upper bits of a narrow register while the SystemVerilog core returns
    # zeros there. That core difference predates the bus frontends and is
    # independent of the bus.
    data, err = await drv.read(REG_IRQ_ENABLE)
    assert not err and (data & 1) == 1, f"1-bit register read 0x{data:08X}"
    assert not await drv.write(REG_IRQ_ENABLE, 0xFFFFFFFE)
    data, _ = await drv.read(REG_IRQ_ENABLE)
    assert (data & 1) == 0
    await drv.idle(2)
    assert sig_int(dut.irq_enable) == 0
    drv.check()


@cocotb.test()
async def test_nocdc_write_strobe_coincides_with_data(dut):
    """BUS-017: W_STROBE is high for one cycle, in which the port shows the written value"""
    drv = await setup(dut)
    for value in (0x00000000, 0xFFFFFFFF, 0x13572468):
        rec = cocotb.start_soon(
            record_strobe(dut, drv, 'config_reg_wr_strobe', 12, sample='config_reg'))
        assert not await drv.write(REG_CONFIG, value)
        hits = await rec
        assert hits == [value], \
            f"config_reg at W_STROBE: {[hex(h) for h in hits]}, expected [0x{value:08X}]"
    # Rejected and foreign writes do not strobe
    rec = cocotb.start_soon(record_strobe(dut, drv, 'config_reg_wr_strobe', 16))
    await drv.write(REG_VERSION, 0x1)
    await drv.write(REG_IRQ_ENABLE, 0x1)
    assert await rec == []
    drv.check()


@cocotb.test()
async def test_nocdc_strobes_in_back_to_back_traffic(dut):
    """BUS-016/018: every transfer of a back-to-back sequence strobes its own register"""
    drv = await setup(dut)
    config_values = [0x1111, 0x2222, 0x3333, 0x4444]
    ops = [
        ('w', REG_CONFIG, config_values[0]),
        ('w', REG_IRQ64_LO, 0xA),
        ('w', REG_IRQ_ENABLE, 1),              # no strobe on this register
        ('w', REG_CONFIG, config_values[1]),
        ('w', REG_CONFIG, config_values[2]),
        ('r', REG_IRQ64_LO),
        ('w', REG_IRQ64_LO, 0xB),
        ('r', REG_STATUS),
        ('w', REG_IRQ64_LO, 0xC),
        ('w', REG_CONFIG, config_values[3]),
        ('r', REG_IRQ64_LO),
        ('r', REG_CONFIG),
    ]
    window = 4 * len(ops) + 10
    rec_cfg = cocotb.start_soon(
        record_strobe(dut, drv, 'config_reg_wr_strobe', window, sample='config_reg'))
    rec_irq_w = cocotb.start_soon(record_strobe(dut, drv, 'irq_enable_64_wr_strobe', window))
    rec_irq_r = cocotb.start_soon(record_strobe(dut, drv, 'irq_enable_64_rd_strobe', window))
    rec_stat_r = cocotb.start_soon(record_strobe(dut, drv, 'status_rd_strobe', window))
    results = await run_ops(drv, ops)
    assert not any(err for _, err in results), f"unexpected errors: {results}"
    assert results[-1][0] == config_values[3]
    assert results[5][0] == 0xA and results[10][0] == 0xC

    cfg_hits = await rec_cfg
    assert cfg_hits == config_values, \
        f"config_reg W_STROBE samples {[hex(h) for h in cfg_hits]}, expected {[hex(v) for v in config_values]}"
    assert len(await rec_irq_w) == 3, "irq_enable_64 W_STROBE count"
    assert len(await rec_irq_r) == 2, "irq_enable_64 R_STROBE count"
    assert len(await rec_stat_r) == 1, "status R_STROBE count"
    drv.check()


@cocotb.test()
async def test_nocdc_read_strobe(dut):
    """BUS-018: R_STROBE pulses one cycle per successful read, never otherwise"""
    drv = await setup(dut)
    rec = cocotb.start_soon(record_strobe(dut, drv, 'status_rd_strobe', 40))
    await drv.read(REG_STATUS)
    await drv.read(REG_CONFIG)
    await drv.write(REG_STATUS, 0x1)           # rejected write
    await drv.read(REG_STATUS)
    await drv.read(BASE + 0x80)                # unmapped
    assert len(await rec) == 2, "status_rd_strobe must pulse once per status read"
    drv.check()
