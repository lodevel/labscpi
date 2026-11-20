"""Autoscale centres the signal on every model: the offset is the voltage at the centre of the
screen, and each model's own offset is read and written its way. The simulated scope computes the
screen centre from the raw offset the way each instrument's manual defines it, independently of
the driver: Rigol (analog, math, :CALCulate:<mode>:VOFFset) centre = -raw; Keysight, Generic and
R&S analog centre = +raw; R&S math :POSition (divisions) centre = -position x scale. VMAX/VMIN
read the signal when it is within centre +- 4 div, else no value (9.91E37)."""
from __future__ import annotations

import re

import pytest

from labscpi.oscilloscope import Oscilloscope
from labscpi.oscilloscope.mocks import MockResourceManager, MockScopeResource

IDNS = {
    "Generic": "ACME,SCOPE9,1,1",
    "KeysightScope": "KEYSIGHT TECHNOLOGIES,DSO-X 3034T,MY1,07.20",
    "KeysightSingleMath": "KEYSIGHT TECHNOLOGIES,DSO-X 2024A,MY1,02.50",
    "RigolScope": "RIGOL TECHNOLOGIES,MSO5074,MS5A1,00.01.03",
    "RigolScope(DHO)": "RIGOL TECHNOLOGIES,DHO4204,DHO1,00.01.03",
    "RigolDS1000Z": "RIGOL TECHNOLOGIES,DS1054Z,DS1ZA1,00.04.04",
    "RigolMSO2k4k": "RIGOL TECHNOLOGIES,DS2072A,DS2D1,00.03.05",
    "RohdeSchwarzScope": "Rohde&Schwarz,RTB2004,1333.1005k04/101234,02.300",
}
SIGNAL = {False: (0.2, 1.2), True: (-0.5, 0.3)}       # analog CH1, math 1: (vmin, vmax), volts
VMAX_T = ("VMAX", "UPEAKVALUE")
VMIN_T = ("VMIN", "LPEAKVALUE")


class Sim(MockScopeResource):
    def __init__(self, idn):
        super().__init__(idn)
        self.sent = []
        self.st = {}
        self.places = {}
        self.rigol = "RIGOL" in idn
        self.rs = "Rohde" in idn

    def _hdr(self, cmd):
        return cmd.split(" ", 1)[0].upper()

    def write(self, cmd):
        self.sent.append(cmd)
        parts = cmd.split(" ", 1)
        if len(parts) == 2:
            hdr, val = parts[0].upper(), parts[1]
            if hdr.endswith(("SCAL", "SCALE", "VSCALE")):
                val = str(min(10.0, max(1e-3, float(val))))     # the scope's scale range
            self.st[hdr] = val
            m = re.fullmatch(r":MEASUREMENT(\d):(MAIN|SOURCE)", hdr)
            if m:
                self.places.setdefault(m.group(1), {})[m.group(2)] = val.upper()
            if hdr == ":CALCULATE:MODE":
                self.st[":CALCULATE:MODE"] = val

    def _centre_vdiv(self, math):
        offs = [(h, float(v)) for h, v in self.st.items()
                if (h.endswith(("OFFS", "OFFSET", "VOFFSET", "POSITION"))) and (("MATH" in h or "FUNC" in h
                    or "CALCULATE" in h) == math)]
        scal = [float(v) for h, v in self.st.items()
                if h.endswith(("SCAL", "SCALE", "VSCALE")) and (("MATH" in h or "FUNC" in h
                    or "CALCULATE" in h) == math)]
        vdiv = scal[-1] if scal else 1.0
        raw = offs[-1][1] if offs else 0.0
        hdr = offs[-1][0] if offs else ""
        if self.rigol:
            c = -raw
        elif self.rs and hdr.endswith("POSITION"):
            c = -raw * vdiv
        else:
            c = raw
        return c, vdiv

    def _reading(self, kind, src):
        math = any(t in src for t in ("MATH", "FUNC", "MA"))
        lo, hi = SIGNAL[math]
        c, vdiv = self._centre_vdiv(math)
        if lo < c - 4 * vdiv or hi > c + 4 * vdiv:
            return "9.91E37\n"
        return f"{hi if kind in VMAX_T else lo}\n"

    def query(self, cmd):
        u = cmd.strip().upper()
        if u == "*IDN?":
            return self.idn + "\n"
        self.sent.append(cmd + "  ->")
        m = re.fullmatch(r":MEAS:ITEM\? (\w+),(\w+)", u) or re.fullmatch(r":MEASURE:(\w+)\? (\w+)", u)
        if m:
            return self._reading(m.group(1), m.group(2))
        m = re.fullmatch(r":MEASUREMENT(\d):RESULT\?", u)
        if m:
            p = self.places.get(m.group(1), {})
            return self._reading(p.get("MAIN", ""), p.get("SOURCE", ""))
        if u in ("*OPC?",):
            return "1\n"
        if u.startswith("SYST:ERR?"):
            return '0,"No error"\n'
        if u == ":CALCULATE:MODE?":
            return self.st.get(":CALCULATE:MODE", "SUB") + "\n"
        if "ACQ" in u and "STAT" in u:
            return "COMPlete\n"
        if u == ":TER?":
            return "+1\n"
        if u == ":TRIG:STAT?":
            return "AUTO\n"
        if u.endswith("SWE?") or u.endswith(":A:MODE?"):
            return "NORM\n"
        if u.endswith("STAT?") or u.endswith("STATE?") or u.endswith("DISP?"):
            return "1\n"
        if u.endswith("?") and u[:-1] in self.st:
            return self.st[u[:-1]] + "\n"
        if u.endswith(("SCAL?", "SCALE?")):
            return "1.0\n"
        return "0\n"



@pytest.mark.parametrize("math", [False, True], ids=["analog", "math"])
@pytest.mark.parametrize("model", list(IDNS))
def test_autoscale_centres_the_signal(model, math, monkeypatch):
    monkeypatch.setattr("time.sleep", lambda s: None)
    sim = Sim(IDNS[model])
    osc = Oscilloscope("MOCK::1", rm=MockResourceManager(sim), check_errors=False, wait_opc=True, retries=0)
    osc.connect()
    osc.initialize()
    osc.autoscale_channel(1, math=math)
    centre, vdiv = sim._centre_vdiv(math)
    lo, hi = SIGNAL[math]
    assert lo >= centre - 4 * vdiv and hi <= centre + 4 * vdiv            # visible
    assert abs(centre - (lo + hi) / 2) < 0.05                             # centred
