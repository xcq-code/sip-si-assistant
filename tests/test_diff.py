import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sip import diff as D, jlc  # noqa: E402


def test_stripline_100ohm():
    """JLC 4 层、L2 带状线、0.15/0.2 → 应在 100Ω 附近（Cohn 基准 115.5 是无限厚介质，实板更低）。"""
    st = jlc.get("JLC04161H-7628")
    r = D.solve(st, 1, "diff_stripline", 0.15, 0.2, levels=(2, 3))
    assert 95.0 < r.z_diff < 115.0, r.z_diff
    assert r.z_odd < r.z_even, (r.z_odd, r.z_even)
    assert r.eeff_odd <= r.eeff_even + 1e-3, (r.eeff_odd, r.eeff_even)
    assert len(r.levels) == 2 and r.delta_pct < 5.0


def test_gap_monotonic():
    """线距越大耦合越弱 → Zdiff 越大。"""
    st = jlc.get("JLC04161H-7628")
    a = D.solve(st, 1, "diff_stripline", 0.15, 0.15, levels=(2, 3))
    b = D.solve(st, 1, "diff_stripline", 0.15, 0.40, levels=(2, 3))
    assert b.z_diff > a.z_diff + 3.0, (a.z_diff, b.z_diff)


def _pair(w=0.12, gap=0.2, layer=1):
    tr = []
    for net, x in (("CLK_P", 0.0), ("CLK_N", w + gap)):
        tr.append({"net": net, "layer": layer, "w": w,
                   "x1": x, "y1": 0.0, "x2": x, "y2": 20.0})
    return {"tracks": tr, "vias": [], "stackup": jlc.get("JLC04161H-7628"),
            "pos": {1: 0, 15: 1, 16: 2, 2: 3}}


def test_from_board_pair_and_geometry():
    b = _pair()
    r = D.from_board(b, "CLK_P", levels=(2, 3))
    assert r.pair == ("CLK_P", "CLK_N")
    assert abs(r.gap - 0.2) < 1e-6 and abs(r.w - 0.12) < 1e-6
    assert r.layer == 1


def test_from_board_needs_pair():
    b = _pair()
    b["tracks"] = [t for t in b["tracks"] if t["net"] != "CLK_N"]
    try:
        D.from_board(b, "CLK_P", levels=(2, 3))
    except ValueError as e:
        assert "配对" in str(e)
    else:
        raise AssertionError("缺对端应当报错")


def test_design_width_for_target():
    """固定线距反解线宽：复核值应贴近目标，且比原 0.15 更宽（100Ω 需要更宽的线）。"""
    st = jlc.get("JLC04161H-7628")
    d = D.design(st, 1, "diff_stripline", 100.0, gap=0.2,
                 levels=(2, 3), verify=(3, 4), iters=6)
    assert d["w"] > 0.15, d["w"]
    assert abs(d["err_pct"]) < 3.0, d


def test_design_gap_for_target():
    """固定线宽反解线距：105→100Ω 要收紧间距，所以反解值应小于 0.2。"""
    st = jlc.get("JLC04161H-7628")
    d = D.design(st, 1, "diff_stripline", 100.0, w=0.15,
                 levels=(2, 3), verify=(3, 4), iters=6)
    assert d["gap"] < 0.2, d["gap"]
    assert abs(d["err_pct"]) < 3.0, d


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
