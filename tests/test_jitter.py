import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sip import ibis as IB  # noqa: E402
from sip import jitter as J  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
IBS = os.path.join(HERE, "test_drv.ibs")


def test_prbs7_period():
    a = J.prbs7(127)
    b = J.prbs7(254)
    assert len(a) == 127 and set(a.tolist()) <= {0, 1}
    assert (b[:127] == b[127:]).all()


def test_tj_monotonic():
    assert abs(J.tj_at_ber(0.1, 0.0, 0.5) - 0.1) < 1e-9
    a = J.tj_at_ber(0.1, 0.01, 1e-9)
    b = J.tj_at_ber(0.1, 0.01, 1e-12)
    assert b > a > 0.1


def test_ibis_load_and_package():
    m = IB.load(IBS, "PCIE_TX")
    assert m["model"] == "PCIE_TX"
    assert abs(m["C_comp"] - 1.2e-12) < 1e-18
    assert abs(m["tr_s"] - 0.8 * 0.9 / (0.8 / 0.06e-9)) < 1e-15
    assert abs(m["L_pkg"] - 1.8e-9) < 1e-15
    other = IB.load(IBS)
    assert other["model"] == "LPDDR5_DQ"          # 不指定就取第一个


def test_pole_filter_dc_and_rolloff():
    import numpy as np

    m = IB.load(IBS, "PCIE_TX")
    f = np.array([0.0, 1e9, 10e9])
    h = IB.pole_filter(f, m)
    assert abs(h[0] - 50.0 / (50.0 + 1.5)) < 1e-12   # R_pkg(typ) 的分压
    assert abs(h[1]) < abs(h[0]) and abs(h[2]) < abs(h[1])


def test_analyze_short_channel():
    seg = [{"z0": 50.0, "eeff": 4.0, "len": 0.1, "w": 150e-6, "t": 35e-6}]
    r = J.analyze(seg, 2.5, rj_ps=1.0, ber=1e-12)
    assert r["ok"]
    assert 0 < r["dj_pp_ui"] < 0.6
    assert r["tj_ui"] > r["dj_pp_ui"]
    assert 0 <= r["eye_width_ui"] <= 1
    assert len(r["bathtub"]) > 10


def test_rj_widens_tj():
    seg = [{"z0": 50.0, "eeff": 4.0, "len": 0.2, "w": 150e-6, "t": 35e-6}]
    a = J.analyze(seg, 5.0, rj_ps=0.5)
    b = J.analyze(seg, 5.0, rj_ps=3.0)
    assert b["tj_ui"] > a["tj_ui"]
    assert abs(a["dj_pp_ui"] - b["dj_pp_ui"]) < 0.02   # RJ 不改变 DJ（只叠尾）


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
