import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sip import fanout as F  # noqa: E402


def _bga(n=10, pitch=0.8, pad=0.4, skip=None):
    pads = []
    for i in range(n):
        for j in range(n):
            if skip and skip(i, j):
                continue
            pads.append({"x": j * pitch + 10, "y": i * pitch + 10, "net": f"N{i}_{j}",
                         "num": f"{chr(65+i)}{j+1}", "layer": 1, "pw": pad,
                         "ph": pad})
    return {"designator": "U9", "footprint": "BGA-TEST", "pads": pads}


def test_pitch_and_rings():
    a = F.analyze(_bga(), unit_scale=1.0)
    assert a["ok"], a
    assert abs(a["pitch"] - 0.8) < 0.02, a["pitch"]
    assert a["n"] == 100
    assert a["rings"] == 4, a["rings"]           # 10x10 → 最内圈序号 4
    assert a["pop"][0] == 36, a["pop"]           # 外圈 4*10-4
    assert abs(a["pad_d"] - 0.4) < 0.01


def test_depopulated_center_is_still_bga():
    a = F.analyze(_bga(12, skip=lambda i, j: 4 <= i <= 7 and 4 <= j <= 7), unit_scale=1.0)
    assert a["ok"], a
    assert a["n"] == 144 - 16
    assert a["rings"] == 3                     # 中间挖空 → 最内圈只到第 3 环


def test_perimeter_package_is_rejected():
    pads = []
    for i in range(10):
        for j in (0, 9):
            pads.append({"x": j * 0.5, "y": i * 0.5, "net": f"P{i}{j}", "num": str(i),
                         "layer": 1, "pw": 12, "ph": 12})
    a = F.analyze({"designator": "U8", "footprint": "QFN", "pads": pads}, unit_scale=1.0)
    assert not a["ok"]


def test_fanout_fits_on_empty_board():
    part = _bga()
    a = F.analyze(part, unit_scale=1.0)
    pl, fa = F.try_fanout(a, part, via_d=0.3, clear=0.1)
    assert len(pl) > 20, (len(pl), len(fa))       # 36 个外圈信号球里大半能放出孔
    assert all(x["clear"] >= 0.1 for x in pl)
    # 孔不能压在别的球上
    for x in pl:
        for p in a["pts"]:
            d = ((x["vx"] - p["x"]) ** 2 + (x["vy"] - p["y"]) ** 2) ** 0.5
            assert d > 0.1, (x, p)


def test_fine_pitch_needs_smaller_via():
    """0.4mm pitch 上 0.3mm 孔放不下，0.2mm 激光孔可以——这是工具的结论，不是假设。"""
    part = _bga(14, pitch=0.4, pad=0.2)
    a = F.analyze(part, unit_scale=1.0)
    big, _ = F.try_fanout(a, part, via_d=0.30)
    small, _ = F.try_fanout(a, part, via_d=0.15)
    assert len(small) > len(big), (len(small), len(big))
    assert len(small) >= 20


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
