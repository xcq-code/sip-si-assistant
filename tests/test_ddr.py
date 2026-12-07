import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sip import ddr as D  # noqa: E402


def _board(lengths, vias=None, w=0.1):
    """lengths: {net: 长度mm}，拼成一条水平直线（每段 1mm），够算长度即可。"""
    tracks = []
    for net, ln in lengths.items():
        n = max(1, int(round(ln)))
        step = ln / n
        for i in range(n):
            tracks.append({"net": net, "layer": 1, "w": w,
                           "x1": i * step, "y1": 0.0, "x2": (i + 1) * step, "y2": 0.0})
    return {"tracks": tracks, "vias": vias or [], "stackup": None, "pos": {1: 0}}


def _lane(net_prefix, start, base, spread=0.0, rank="A"):
    suf = f"_{rank}" if rank else ""
    out = {}
    for i in range(8):
        out[f"{net_prefix}DQ{start+i}{suf}"] = base + (spread if i == 0 else 0.0)
    out[f"{net_prefix}RDQS{start//8}P{suf}"] = base
    out[f"{net_prefix}RDQS{start//8}N{suf}"] = base
    out[f"{net_prefix}A0{suf}"] = base - 1.0
    out[f"{net_prefix}CLKP{suf}"] = base
    return out


def test_parse_and_prefix():
    assert D.parse("DQ3_A") == ("dq", 3, None, "A")
    assert D.parse("RDQS1P_B") == ("dqs", 1, "P", "B")
    assert D.parse("WCK0N_A") == ("wck", 0, "N", "A")
    assert D.parse("CLKP_A")[0] == "ck"
    assert D.parse("A12_B")[0] == "addr"
    assert D.parse("GPIO2_A6") is None or D.parse("GPIO2_A6")[0] == "addr"
    nets = ["LPDDR5_DQ0_A", "LPDDR5_DQ1_A", "VDDQ_DDR_S0", "GPIO2_A6"]
    assert D.bus_prefixes(nets) == ["LPDDR5_"]


def test_equal_length_passes():
    b = _board(_lane("LPDDR5_", 0, 12.0))
    r = D.analyze(b, via_mm=0.0)
    assert r["found"] and len(r["groups"]) == 1, r
    g = r["groups"][0]
    assert g["ok"] and g["spread"] < 1e-6
    assert not [f for f in r["findings"] if f["type"] == "DQ 组内不等长"]


def test_dq_skew_flagged():
    b = _board(_lane("LPDDR5_", 0, 12.0, spread=3.0))
    r = D.analyze(b, via_mm=0.0)
    f = [x for x in r["findings"] if x["type"] == "DQ 组内不等长"]
    assert f and abs(r["groups"][0]["spread"] - 3.0) < 1e-6
    assert "12.00~15.00" in f[0]["detail"]


def test_dqs_to_dq_mismatch():
    nets = _lane("LPDDR5_", 0, 12.0)
    nets["LPDDR5_RDQS0P_A"] = 9.0
    nets["LPDDR5_RDQS0N_A"] = 9.0
    r = D.analyze(_board(nets), via_mm=0.0)
    assert any(x["type"] == "DQS 与 DQ 不匹配" for x in r["findings"])


def test_ck_vs_addr():
    nets = {f"X_DQ{i}_A": 10.0 for i in range(8)}
    nets["X_DQ8_A"] = 10.0
    nets["X_RDQS0P_A"] = 10.0
    nets["X_RDQS0N_A"] = 10.0
    nets["X_CLKP_A"] = 20.0
    nets["X_A0_A"] = 10.0
    r = D.analyze(_board(nets), via_mm=0.0)
    assert r["ck"]["delta"] == 10.0 and not r["ck"]["ok"]
    assert any(x["type"] == "CK 与地址/命令不匹配" for x in r["findings"])


def test_gpio_not_counted():
    nets = _lane("LPDDR5_", 0, 12.0)
    nets["GPIO2_A6"] = 40.0
    nets["VDDQ_DDR_S0"] = 40.0
    r = D.analyze(_board(nets), via_mm=0.0)
    assert r["nets"] == len(nets) - 2


def test_via_length_added():
    nets = _lane("LPDDR5_", 0, 12.0)
    r0 = D.analyze(_board(nets, vias=[{"net": "LPDDR5_DQ0_A", "x": 0, "y": 0, "d": 0.3, "hole": 0.2}]), via_mm=0.0)
    r1 = D.analyze(_board(nets, vias=[{"net": "LPDDR5_DQ0_A", "x": 0, "y": 0, "d": 0.3, "hole": 0.2}]), via_mm=1.5)
    assert abs(r1["groups"][0]["max"] - r0["groups"][0]["max"] - 1.5) < 1e-9


def test_compensation_exact():
    b = _board(_lane("LPDDR5_", 0, 12.0, spread=3.0))
    r = D.analyze(b, via_mm=0.0)
    comp = r["compensation"]
    assert comp and all(c["delta_mm"] > 0 for c in comp[:7])
    c = comp[0]
    # 每个 U 弯补 2A，n 个刚好补上，不留余量
    assert abs(c["bends"] * 2 * c["amp_mm"] - c["delta_mm"]) < 1e-9
    assert 2 <= c["bends"] <= 6 and c["amp_mm"] > 0
    assert c["pitch_mm"] > c["amp_mm"]


def test_topology_multidrop():
    segs = []
    segs.append({"x1": 0, "y1": 0, "x2": 10, "y2": 0})
    segs.append({"x1": 10, "y1": 0, "x2": 10, "y2": 4})
    segs.append({"x1": 10, "y1": 0, "x2": 10, "y2": -4})
    t = D._topology(segs)
    assert t["branches"] == 1 and t["endpoints"] == 3
    assert "T 型" in t["kind"] or "菊花链" in t["kind"]


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
