import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sip import jlc, via as V  # noqa: E402


def _board(layers_by_net, thick_stack="JLC04161H-7628"):
    """构造只有轨道和过孔的板；层号沿用 EDA 的 layer_id。"""
    st = jlc.get(thick_stack)
    pos = {1: 0}
    lid = [1]
    for i in range(1, st.n_layers):
        lid.append(15 + i - 1 if i < st.n_layers - 1 else 2)
    # 与真实导出一致：1=顶，2=底，其余 15.. 依次内层
    pos = {}
    for i, l in enumerate(lid):
        pos[l] = i
    tracks = [{"net": n, "layer": l, "x1": 0, "y1": 0, "x2": 1, "y2": 0, "w": 0.1}
              for n, ls in layers_by_net.items() for l in ls]
    vias = [{"net": n, "x": 0, "y": 0, "d": 0.3, "hole": 0.2} for n in layers_by_net]
    return {"tracks": tracks, "vias": vias, "stackup": st, "pos": pos}


def test_layer_z_monotonic():
    st = jlc.get("JLC04161H-7628")
    zs = [V.layer_z(st, i) for i in range(st.n_layers)]
    assert zs[0] > 0 and all(b > a for a, b in zip(zs, zs[1:])), zs
    assert abs(V.total_mm(st) - st.total_calc()) < 1e-6


def test_resonance_formula():
    # 10mm 残桩、εr 4 → c/(4·L·2) = 3.75GHz
    f = V.resonant_ghz(10.0, 4.0)
    assert abs(f - 3.748) < 0.01, f
    assert V.resonant_ghz(0.0, 4.0) == float("inf")


def test_cap_scales_with_stub():
    c1 = V.antipad_cap_pf(1.0, 0.3, 0.25, 4.3)
    c2 = V.antipad_cap_pf(2.0, 0.3, 0.25, 4.3)
    assert c1 > 0 and abs(c1 / c2 - 2.0) < 1e-6
    assert V.antipad_cap_pf(0.0, 0.3, 0.25, 4.3) == 0.0


def test_through_stub_and_warning():
    b = _board({"A": [1, 2]})          # 顶到底，残桩≈0
    r = V.analyze(b, rate_gbps=10.0)
    assert r["rows"][0]["stub"] < 0.05, r["rows"][0]
    assert not r["findings"]

    b2 = _board({"B": [17, 18]}, thick_stack="JLC06161H-7628")   # 6 层板内层，按通孔算有大残桩
    r2 = V.analyze(b2, rate_gbps=50.0)
    assert r2["rows"][0]["stub"] > 0.3
    assert r2["findings"], r2


def test_backdrill_plan():
    b = _board({"B": [17, 18]}, thick_stack="JLC06161H-7628")
    r = V.analyze(b, rate_gbps=50.0, target_stub=0.25)
    row = r["rows"][0]
    bd = row["backdrill"]
    assert bd and bd["residual_mm"] == 0.25
    assert abs(bd["depth_mm"] - (row["stub"] - 0.25)) < 1e-9
    assert bd["side"] in ("top", "bottom")

    b2 = _board({"A": [1, 2]})
    r2 = V.analyze(b2, rate_gbps=10.0, target_stub=0.25)
    assert r2["rows"][0]["backdrill"] is None


def test_single_layer_skipped():
    b = _board({"C": [1]})
    r = V.analyze(b, rate_gbps=5.0)
    assert r["n_nets"] == 0 and r["skipped"] >= 1


def test_auto_nets_excluded():
    b = _board({"$5N1": [1, 16], "D0": [1, 16]})
    assert V.analyze(b, rate_gbps=5.0)["n_nets"] == 1
    assert V.analyze(b, rate_gbps=5.0, include_auto=True)["n_nets"] == 2


def test_stub_override():
    b = _board({"D": [1, 16]})
    r = V.analyze(b, rate_gbps=25.0, stub_override=12.0)
    assert abs(r["rows"][0]["stub"] - 12.0) < 1e-9
    assert r["findings"]


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
