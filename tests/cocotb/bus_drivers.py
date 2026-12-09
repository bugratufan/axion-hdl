"""
Bus-agnostic cocotb drivers and protocol monitors for Axion-HDL register modules.

Every driver offers the same register-level API so one test body can run
against any bus (BUS-013):

    drv = create_driver(dut)          # bus selected by $AXION_BUS
    await drv.reset()
    err = await drv.write(addr, data, strb=0xF)
    data, err = await drv.read(addr)

Timing convention (simulator independent, works for GHDL and Verilator):
bus inputs are only changed on the FALLING clock edge and bus outputs are
sampled on the falling edge too, i.e. in the middle of the cycle whose rising
edge will consume them. All generated bus outputs depend only on registers, so
a mid-cycle sample is exactly what a synchronous master would see.

Each driver owns a passive protocol monitor that checks the bus invariants on
every cycle of every test (APB-010, AHB-009, ...). A violation is recorded and
raised by `drv.check()`; tests call it at the end.
"""

import os

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import FallingEdge, Timer

BUS = os.environ.get('AXION_BUS', 'apb4').lower()

HTRANS_IDLE, HTRANS_BUSY, HTRANS_NONSEQ, HTRANS_SEQ = 0, 1, 2, 3


def start_clock(signal, period_ns):
    """Start a clock; compatible with cocotb 1.9 (`units`) and 2.x (`unit`)."""
    try:
        clk = Clock(signal, period_ns, unit="ns")
    except TypeError:
        clk = Clock(signal, period_ns, units="ns")
    cocotb.start_soon(clk.start())


def timer_ns(value):
    try:
        return Timer(value, unit="ns")
    except TypeError:
        return Timer(value, units="ns")


def sig_int(signal):
    """Integer value of a signal; raises if it carries X/U/Z."""
    return int(signal.value)


class _DriverBase:
    """Common reset / bookkeeping for all bus drivers."""

    clk_name = None
    rst_name = None
    rst_active = 0          # level of the reset input that resets the DUT
    idle_inputs = {}
    # False for buses without an error response on writes (Avalon-MM without
    # writeresponsevalid): invalid writes are still ignored, but not reported.
    write_errors = True

    def __init__(self, dut):
        self.dut = dut
        self.clk = getattr(dut, self.clk_name)
        self.rst = getattr(dut, self.rst_name)
        self.violations = []
        self.last_waits = 0
        self._monitor_started = False

    def _idle(self):
        for name, value in self.idle_inputs.items():
            if hasattr(self.dut, name):
                getattr(self.dut, name).value = value

    async def reset(self, cycles=5):
        """Apply reset; returns on a falling edge with the bus idle."""
        self.rst.value = self.rst_active
        self._idle()
        for _ in range(cycles):
            await FallingEdge(self.clk)
        self.rst.value = 1 - self.rst_active
        await FallingEdge(self.clk)
        if not self._monitor_started:
            self._monitor_started = True
            cocotb.start_soon(self._monitor())

    async def idle(self, cycles=1):
        for _ in range(cycles):
            await FallingEdge(self.clk)

    async def _monitor_sample_point(self):
        """
        Monitors look at the bus shortly after the falling edge, once the
        driver's updates for the coming rising edge are in place, so they
        judge exactly the values that edge will sample.
        """
        await FallingEdge(self.clk)
        await timer_ns(2)

    def _violation(self, msg):
        self.violations.append(msg)
        self.dut._log.error(f"PROTOCOL VIOLATION: {msg}")

    def in_reset(self):
        return sig_int(self.rst) == self.rst_active

    def expect_write_err(self, expected):
        """Write error a test should expect, given what this bus can report."""
        return bool(expected) and self.write_errors

    def check(self):
        """Raise if the passive protocol monitor saw any violation."""
        assert not self.violations, f"Protocol violations: {self.violations}"

    async def _monitor(self):
        raise NotImplementedError


class ApbDriver(_DriverBase):
    """APB3 / APB4 master."""

    clk_name = 'apb_pclk'
    rst_name = 'apb_presetn'
    idle_inputs = {
        'apb_paddr': 0, 'apb_psel': 0, 'apb_penable': 0, 'apb_pwrite': 0,
        'apb_pwdata': 0, 'apb_pstrb': 0, 'apb_pprot': 0,
    }

    def __init__(self, dut):
        super().__init__(dut)
        self.has_strb = hasattr(dut, 'apb_pstrb')
        self.supports_strobes = self.has_strb

    async def _xfer(self, addr, write, data=0, strb=0xF, prot=0, back_to_back=False,
                    align=True):
        """
        One APB transfer. Returns (rdata, pslverr, wait_states).

        align: wait for a falling clock edge first (needed whenever the caller
               is not already on one). back_to_back: keep PSEL asserted at the
               end so the next transfer can start without an idle cycle.
        """
        dut = self.dut
        if align:
            await FallingEdge(self.clk)
        # Setup phase (driven at a falling edge)
        dut.apb_paddr.value = addr
        dut.apb_pwrite.value = 1 if write else 0
        dut.apb_psel.value = 1
        dut.apb_penable.value = 0
        dut.apb_pwdata.value = data if write else 0
        if self.has_strb:
            dut.apb_pstrb.value = strb if write else 0
            dut.apb_pprot.value = prot
        await FallingEdge(self.clk)
        # Access phase: PENABLE high, sample PREADY mid-cycle of each access cycle
        dut.apb_penable.value = 1
        waits = 0
        while True:
            # Let the registered outputs of this cycle settle before sampling
            await timer_ns(1)
            if sig_int(dut.apb_pready) == 1:
                rdata = sig_int(dut.apb_prdata) if not write else 0
                err = sig_int(dut.apb_pslverr)
                break
            waits += 1
            assert waits < 64, "APB transfer timed out waiting for PREADY"
            await FallingEdge(self.clk)
        await FallingEdge(self.clk)
        if not back_to_back:
            dut.apb_psel.value = 0
            dut.apb_penable.value = 0
            dut.apb_pwrite.value = 0
        self.last_waits = waits
        return rdata, bool(err), waits

    async def write(self, addr, data, strb=0xF, prot=0, back_to_back=False, align=True):
        _, err, _ = await self._xfer(addr, True, data, strb, prot, back_to_back, align)
        return err

    async def read(self, addr, prot=0, back_to_back=False, align=True):
        rdata, err, _ = await self._xfer(addr, False, prot=prot,
                                         back_to_back=back_to_back, align=align)
        return rdata, err

    async def run(self, ops):
        """Back-to-back sequence. ops: ('w', addr, data[, strb]) / ('r', addr)."""
        results = []
        for i, op in enumerate(ops):
            last = (i == len(ops) - 1)
            first = (i == 0)
            if op[0] == 'w':
                strb = op[3] if len(op) > 3 else 0xF
                err = await self.write(op[1], op[2], strb=strb,
                                       back_to_back=not last, align=first)
                results.append((None, err))
            else:
                results.append(await self.read(op[1], back_to_back=not last, align=first))
        return results

    async def _monitor(self):
        dut = self.dut
        while True:
            await self._monitor_sample_point()
            if self.in_reset():
                continue
            psel = sig_int(dut.apb_psel)
            penable = sig_int(dut.apb_penable)
            pready = sig_int(dut.apb_pready)
            pslverr = sig_int(dut.apb_pslverr)
            # APB-010: PSLVERR only together with PSEL, PENABLE and PREADY
            if pslverr and not (psel and penable and pready):
                self._violation(
                    f"PSLVERR high outside a completing access phase "
                    f"(psel={psel} penable={penable} pready={pready})")
            # APB-007: no response without a selected transfer
            if pready and not psel:
                self._violation("PREADY high while PSEL is low")


class AhbLiteDriver(_DriverBase):
    """
    AHB-Lite master with real address/data phase pipelining.

    `run(ops)` executes a list of operations back-to-back; each op is a dict:

        {'kind': 'w', 'addr': a, 'data': d, 'size': 2}   write (size: 0/1/2)
        {'kind': 'r', 'addr': a, 'size': 2}              read
        {'kind': 'idle'} / {'kind': 'busy'}              IDLE / BUSY cycle
                                                         (may carry 'addr'/'write')
        {'kind': 'nosel', 'addr': a, 'data': d}          NONSEQ write with HSEL low
        {'kind': 'ghost', 'addr': a, 'data': d}          NONSEQ write while HREADY
                                                         is forced low (another
                                                         slave stalling the bus)
    Optional keys: 'trans' (HTRANS override), 'burst' (HBURST).

    It returns one (rdata, error) tuple per 'w'/'r' op, in order.
    The DUT's HREADY input is looped back from its own HREADYOUT, as in a
    single-slave system.
    """

    clk_name = 'ahb_hclk'
    rst_name = 'ahb_hresetn'
    supports_strobes = True
    idle_inputs = {
        'ahb_hsel': 0, 'ahb_haddr': 0, 'ahb_htrans': 0, 'ahb_hwrite': 0,
        'ahb_hsize': 2, 'ahb_hburst': 0, 'ahb_hprot': 0, 'ahb_hwdata': 0,
        'ahb_hready': 1,
    }

    def __init__(self, dut):
        super().__init__(dut)
        self.cancel_on_error = True
        self.total_cycles = 0

    def _drive_idle_addr(self):
        dut = self.dut
        dut.ahb_hsel.value = 1
        dut.ahb_htrans.value = HTRANS_IDLE
        dut.ahb_hwrite.value = 0
        dut.ahb_haddr.value = 0
        dut.ahb_hsize.value = 2

    def _drive_addr(self, op):
        dut = self.dut
        kind = op['kind']
        dut.ahb_hsel.value = 0 if kind == 'nosel' else 1
        if kind in ('idle', 'busy'):
            default_trans = HTRANS_IDLE if kind == 'idle' else HTRANS_BUSY
        else:
            default_trans = HTRANS_NONSEQ
        dut.ahb_htrans.value = op.get('trans', default_trans)
        dut.ahb_hwrite.value = 1 if (kind in ('w', 'nosel', 'ghost') or op.get('write')) else 0
        dut.ahb_haddr.value = op.get('addr', 0)
        dut.ahb_hsize.value = op.get('size', 2)
        dut.ahb_hburst.value = op.get('burst', 0)

    @staticmethod
    def _lane_data(op):
        """HWDATA with the value placed on the active byte lanes."""
        size = op.get('size', 2)
        if size == 2:
            return op['data'] & 0xFFFFFFFF
        shift = (op['addr'] & 0x3) * 8
        mask = 0xFF if size == 0 else 0xFFFF
        return ((op['data'] & mask) << shift) & 0xFFFFFFFF

    async def run(self, ops):
        dut = self.dut
        await FallingEdge(self.clk)
        queue = list(ops)
        results = []
        addr_op = None      # op currently presented in the address phase
        data_op = None      # op currently in its data phase
        cycles = 0
        while queue or addr_op is not None or data_op is not None:
            # --- mid-cycle sample: describes the current cycle's data phase
            rdy = sig_int(dut.ahb_hreadyout)
            resp = sig_int(dut.ahb_hresp)
            rdata = sig_int(dut.ahb_hrdata) if (data_op and data_op['kind'] == 'r' and rdy) else 0
            hready = rdy
            accepted = None
            if rdy:
                if data_op is not None:
                    results.append((rdata, bool(resp)))
                if addr_op is None and queue:
                    addr_op = queue.pop(0)
                if addr_op is not None:
                    self._drive_addr(addr_op)
                    if addr_op['kind'] == 'ghost':
                        hready = 0          # address must be ignored by the DUT
                    elif addr_op['kind'] in ('w', 'r') and \
                            addr_op.get('trans', HTRANS_NONSEQ) in (HTRANS_NONSEQ, HTRANS_SEQ):
                        accepted = addr_op
                    addr_op = None
                else:
                    self._drive_idle_addr()
            else:
                # Wait state. On the first ERROR cycle a master may cancel the
                # following transfer by driving IDLE.
                if resp and self.cancel_on_error:
                    self._drive_idle_addr()
                elif addr_op is None and queue and queue[0]['kind'] in ('w', 'r'):
                    addr_op = queue.pop(0)
                    self._drive_addr(addr_op)
                elif addr_op is not None:
                    self._drive_addr(addr_op)
            dut.ahb_hready.value = hready
            await FallingEdge(self.clk)
            cycles += 1
            assert cycles < 10000, "AHB sequence timed out"
            if rdy:
                data_op = accepted
                dut.ahb_hwdata.value = self._lane_data(data_op) if (data_op and data_op['kind'] == 'w') else 0
        self._drive_idle_addr()
        dut.ahb_hsel.value = 0
        dut.ahb_hready.value = 1
        self.total_cycles = cycles
        return results

    async def write(self, addr, data, strb=0xF, size=None):
        """Word write, or byte/halfword writes derived from a strobe mask."""
        if size is not None:
            res = await self.run([{'kind': 'w', 'addr': addr, 'data': data, 'size': size}])
            return res[0][1]
        if strb == 0xF:
            res = await self.run([{'kind': 'w', 'addr': addr, 'data': data, 'size': 2}])
            return res[0][1]
        # Partial strobes: one byte transfer per selected lane
        ops = []
        for lane in range(4):
            if strb & (1 << lane):
                ops.append({'kind': 'w', 'addr': (addr & ~0x3) + lane,
                            'data': (data >> (8 * lane)) & 0xFF, 'size': 0})
        res = await self.run(ops)
        return any(r[1] for r in res)

    async def read(self, addr, size=2):
        res = await self.run([{'kind': 'r', 'addr': addr, 'size': size}])
        return res[0]

    async def _monitor(self):
        dut = self.dut
        prev_first_error = False
        while True:
            await self._monitor_sample_point()
            if self.in_reset():
                prev_first_error = False
                continue
            rdy = sig_int(dut.ahb_hreadyout)
            resp = sig_int(dut.ahb_hresp)
            # AHB-009: ERROR is a two-cycle response: (HRESP=1, HREADYOUT=0)
            # must be followed by (HRESP=1, HREADYOUT=1), and HRESP may only
            # be high with HREADYOUT high as that second cycle.
            if prev_first_error and not (resp and rdy):
                self._violation(
                    f"second ERROR cycle expected HRESP=1/HREADYOUT=1, got "
                    f"hresp={resp} hreadyout={rdy}")
            if resp and rdy and not prev_first_error:
                self._violation("HRESP=ERROR with HREADYOUT high without a preceding wait cycle")
            prev_first_error = bool(resp and not rdy)


class _RespDriverBase(_DriverBase):
    """
    Common master for the request/response buses (Avalon-MM, Wishbone, OBI).

    `run(ops)` takes ('w', addr, data[, strb]) / ('r', addr) tuples and
    returns one (rdata, error) tuple per op, issuing them back to back.
    """

    supports_strobes = True

    async def write(self, addr, data, strb=0xF):
        return (await self.run([('w', addr, data, strb)]))[0][1]

    async def read(self, addr):
        return (await self.run([('r', addr)]))[0]


class AvalonDriver(_RespDriverBase):
    """Avalon-MM host: holds read/write until waitrequest is low."""

    clk_name = 'avs_clk'
    rst_name = 'avs_reset_n'
    write_errors = False
    idle_inputs = {
        'avs_address': 0, 'avs_read': 0, 'avs_write': 0, 'avs_writedata': 0,
        'avs_byteenable': 0,
    }

    async def run(self, ops):
        dut = self.dut
        await FallingEdge(self.clk)
        results = []
        self.last_waits = 0
        for op in ops:
            write = op[0] == 'w'
            dut.avs_address.value = op[1]
            dut.avs_write.value = 1 if write else 0
            dut.avs_read.value = 0 if write else 1
            dut.avs_writedata.value = op[2] if write else 0
            dut.avs_byteenable.value = (op[3] if len(op) > 3 else 0xF) if write else 0xF
            waits = 0
            while True:
                await timer_ns(1)
                if sig_int(dut.avs_waitrequest) == 0:
                    rdata = 0 if write else sig_int(dut.avs_readdata)
                    err = (not write) and sig_int(dut.avs_response) != 0
                    break
                waits += 1
                assert waits < 64, "Avalon transfer timed out (waitrequest stuck high)"
                await FallingEdge(self.clk)
            self.last_waits = max(self.last_waits, waits)
            results.append((rdata, bool(err)))
            await FallingEdge(self.clk)
        self._idle()
        return results

    async def _monitor(self):
        dut = self.dut
        waits = 0
        while True:
            await self._monitor_sample_point()
            if self.in_reset():
                waits = 0
                continue
            read = sig_int(dut.avs_read)
            write = sig_int(dut.avs_write)
            wait = sig_int(dut.avs_waitrequest)
            resp = sig_int(dut.avs_response)
            # AVALON-005: a response other than OKAY only completes a read
            if resp != 0 and not (read and not wait):
                self._violation(f"response={resp} outside a completing read")
            # AVALON-003: exactly one wait state per transfer
            if (read or write) and wait:
                waits += 1
                if waits > 1:
                    self._violation("waitrequest held for more than one cycle")
            else:
                waits = 0


class WishboneDriver(_RespDriverBase):
    """Wishbone B4 classic master: CYC/STB held until ACK or ERR."""

    clk_name = 'wb_clk_i'
    rst_name = 'wb_rst_i'
    rst_active = 1
    idle_inputs = {
        'wb_cyc_i': 0, 'wb_stb_i': 0, 'wb_we_i': 0, 'wb_adr_i': 0, 'wb_dat_i': 0,
        'wb_sel_i': 0,
    }

    async def run(self, ops):
        dut = self.dut
        await FallingEdge(self.clk)
        results = []
        for op in ops:
            write = op[0] == 'w'
            dut.wb_cyc_i.value = 1
            dut.wb_stb_i.value = 1
            dut.wb_we_i.value = 1 if write else 0
            dut.wb_adr_i.value = op[1]
            dut.wb_dat_i.value = op[2] if write else 0
            dut.wb_sel_i.value = (op[3] if len(op) > 3 else 0xF) if write else 0xF
            waits = 0
            while True:
                await timer_ns(1)
                ack, err = sig_int(dut.wb_ack_o), sig_int(dut.wb_err_o)
                if ack or err:
                    rdata = 0 if write else sig_int(dut.wb_dat_o)
                    break
                waits += 1
                assert waits < 64, "Wishbone transfer timed out"
                await FallingEdge(self.clk)
            self.last_waits = waits
            results.append((rdata if ack else 0, bool(err)))
            await FallingEdge(self.clk)
        self._idle()
        return results

    async def _monitor(self):
        dut = self.dut
        while True:
            await self._monitor_sample_point()
            if self.in_reset():
                continue
            cyc, stb = sig_int(dut.wb_cyc_i), sig_int(dut.wb_stb_i)
            ack, err = sig_int(dut.wb_ack_o), sig_int(dut.wb_err_o)
            # WB-004: ACK and ERR are never asserted together
            if ack and err:
                self._violation("ACK_O and ERR_O high together")
            # WB-005: (classic) a termination only answers an active CYC/STB
            if (ack or err) and not (cyc and stb):
                self._violation(f"termination without CYC/STB (cyc={cyc} stb={stb})")


class _PipelinedDriverBase(_RespDriverBase):
    """
    Master for buses with a request handshake and a later response
    (Wishbone pipelined, OBI). Requests are issued every cycle the slave
    accepts them; responses are matched to requests in order.
    """

    def _drive_req(self, op):
        raise NotImplementedError

    def _drive_no_req(self):
        raise NotImplementedError

    def _accepted(self):
        """Mid-cycle: the request driven in this cycle is accepted at the next edge."""
        raise NotImplementedError

    def _response(self):
        """Mid-cycle: None, or (rdata, err) of the oldest outstanding request."""
        raise NotImplementedError

    async def run(self, ops, gaps=None):
        """gaps: optional iterable of idle cycles to insert before each op."""
        await FallingEdge(self.clk)
        queue = list(ops)
        gaps = list(gaps) if gaps is not None else [0] * len(queue)
        outstanding = []
        results = []
        cycles = 0
        self.max_outstanding = 0
        while queue or outstanding:
            # drive this cycle's request (if any)
            current = None
            if queue and gaps and gaps[0] > 0:
                gaps[0] -= 1
                self._drive_no_req()
            elif queue:
                current = queue[0]
                self._drive_req(current)
            else:
                self._drive_no_req()
            await timer_ns(1)
            resp = self._response()
            if resp is not None:
                if not outstanding:
                    self._violation("response without an outstanding request")
                else:
                    op = outstanding.pop(0)
                    rdata, err = resp
                    results.append((0 if op[0] == 'w' or err else rdata, bool(err)))
            if current is not None and self._accepted():
                outstanding.append(queue.pop(0))
                if gaps:
                    gaps.pop(0)
            self.max_outstanding = max(self.max_outstanding, len(outstanding))
            await FallingEdge(self.clk)
            cycles += 1
            assert cycles < 10000, "pipelined sequence timed out"
        self._idle()
        self.total_cycles = cycles
        return results


class WishbonePipelinedDriver(_PipelinedDriverBase):
    """Wishbone B4 pipelined master: STB for one cycle per request unless STALL."""

    clk_name = 'wb_clk_i'
    rst_name = 'wb_rst_i'
    rst_active = 1
    idle_inputs = WishboneDriver.idle_inputs

    def _drive_req(self, op):
        dut = self.dut
        write = op[0] == 'w'
        dut.wb_cyc_i.value = 1
        dut.wb_stb_i.value = 1
        dut.wb_we_i.value = 1 if write else 0
        dut.wb_adr_i.value = op[1]
        dut.wb_dat_i.value = op[2] if write else 0
        dut.wb_sel_i.value = (op[3] if len(op) > 3 else 0xF) if write else 0xF

    def _drive_no_req(self):
        # CYC stays high while responses are outstanding (set by _drive_req)
        self.dut.wb_stb_i.value = 0
        self.dut.wb_we_i.value = 0

    def _accepted(self):
        return sig_int(self.dut.wb_stall_o) == 0

    def _response(self):
        dut = self.dut
        ack, err = sig_int(dut.wb_ack_o), sig_int(dut.wb_err_o)
        if ack or err:
            return sig_int(dut.wb_dat_o), err
        return None

    async def _monitor(self):
        dut = self.dut
        while True:
            await self._monitor_sample_point()
            if self.in_reset():
                continue
            cyc = sig_int(dut.wb_cyc_i)
            ack, err = sig_int(dut.wb_ack_o), sig_int(dut.wb_err_o)
            if ack and err:
                self._violation("ACK_O and ERR_O high together")
            # WB-010: terminations only inside a bus cycle
            if (ack or err) and not cyc:
                self._violation("termination while CYC_I is low")


class ObiDriver(_PipelinedDriverBase):
    """OBI 1.x manager: req until gnt, responses via rvalid in order."""

    clk_name = 'obi_clk'
    rst_name = 'obi_rst_n'
    idle_inputs = {'obi_req': 0, 'obi_addr': 0, 'obi_we': 0, 'obi_be': 0, 'obi_wdata': 0}

    def _drive_req(self, op):
        dut = self.dut
        write = op[0] == 'w'
        dut.obi_req.value = 1
        dut.obi_we.value = 1 if write else 0
        dut.obi_addr.value = op[1]
        dut.obi_wdata.value = op[2] if write else 0
        dut.obi_be.value = (op[3] if len(op) > 3 else 0xF) if write else 0xF

    def _drive_no_req(self):
        self.dut.obi_req.value = 0

    def _accepted(self):
        return sig_int(self.dut.obi_gnt) == 1

    def _response(self):
        dut = self.dut
        if sig_int(dut.obi_rvalid):
            return sig_int(dut.obi_rdata), sig_int(dut.obi_err)
        return None

    async def _monitor(self):
        dut = self.dut
        while True:
            await self._monitor_sample_point()
            if self.in_reset():
                continue
            # OBI-004: err is only meaningful (and only driven) with rvalid
            if sig_int(dut.obi_err) and not sig_int(dut.obi_rvalid):
                self._violation("err high without rvalid")


def create_driver(dut):
    """Driver for the bus the DUT was generated with ($AXION_BUS)."""
    if BUS in ('apb3', 'apb4'):
        return ApbDriver(dut)
    if BUS == 'ahblite':
        return AhbLiteDriver(dut)
    if BUS == 'avalonmm':
        return AvalonDriver(dut)
    if BUS == 'wishbone':
        return WishboneDriver(dut)
    if BUS == 'wishbonepipelined':
        return WishbonePipelinedDriver(dut)
    if BUS == 'obi':
        return ObiDriver(dut)
    raise RuntimeError(f"No cocotb driver for bus '{BUS}'")
