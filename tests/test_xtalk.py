"""构造用例：串扰检测——找平行段 + 奇偶模求解 + NEXT 标度。"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from sip import board as bmod, jlc, xtalk  # noqa: E402

M = 1 / 0.0254
STACK = {
    "unit": "mil",
    "totalThickness": 1.60 / 0.0254,
    "layers": [
        {"layerId": 1, "layerName": "Top Layer", "layerType": "TOP", "kind": "copper",
         "thickness": 0.0406 / 0.0254, "permittivity": 0, "zIndex": 1000},
        {"layerId": 361, "layerName": "Dielectric1", "layerType": "SUBSTRATE", "kind": "dielectric",
         "material": "FR4", "thickness": 0.2104 / 0.0254, "permittivity": 4.4, "zIndex": 1001},
        {"layerId": 15, "layerName": "Inner1", "layerType": "SIGNAL", "kind": "copper",
         "thickness": 0.0152 / 0.0254, "permittivity": 0, "zIndex": 2000},
        {"layerId": 362, "layerName": "Dielectric2", "layerType": "SUBSTRATE", "kind": "dielectric",
         "material": "FR4", "thickness": 1.065 / 0.0254, "permittivity": 4.6, "zIndex": 2001},
        {"layerId": 16, "layerName": "Inner2", "layerType": "SIGNAL", "kind": "copper",
         "thickness": 0.0152 / 0.0254, "permittivity": 0, "zIndex": 3000},
        {"layerId": 363, "layerName": "Dielectric3", "layerType": "SUBSTRATE", "kind": "dielectric",
         "material": "FR4", "thickness": 0.2104 / 0.0254, "permittivity": 4.4, "zIndex": 3001},
        {"layerId": 2, "layerName": "Bottom Layer", "layerType": "BOTTOM", "kind": "copper",
         "thickness": 0.0406 / 0.0254, "permittivity": 0, "zIndex": 9000},
    ],
}

# A 与 B 平行、间距 0.2mm、长 40mm；C 离得远（不该成对）；D/E 是差分对（应排除）；
# F 与 A 同坐标但不同层（应排除）
TRACKS = [
    {"net": "A", "layer": 1, "x1": 0, "y1": 0, "x2": 40, "y2": 0, "w": 0.2},
    {"net": "B", "layer": 1, "x1": 0, "y1": 0.4, "x2": 40, "y2": 0.4, "w": 0.2},
    {"net": "C", "layer": 1, "x1": 0, "y1": 5.0, "x2": 40, "y2": 5.0, "w": 0.2},
    {"net": "D_P", "layer": 1, "x1": 0, "y1": 10, "x2": 40, "y2": 10, "w": 0.2},
    {"net": "D_N", "layer": 1, "x1": 0, "y1": 10.3, "x2": 40, "y2": 10.3, "w": 0.2},
    {"net": "F", "layer": 15, "x1": 0, "y1": 0, "x2": 40, "y2": 0, "w": 0.2},
]
raw = {
    "pcb": "SYNTH-XT", "unit": "mil", "stackup": STACK,
    "tracks": [{**t, "x1": t["x1"] * M, "y1": t["y1"] * M, "x2": t["x2"] * M,
                "y2": t["y2"] * M, "w": t["w"] * M} for t in TRACKS],
    "vias": [],
}
path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixture_xt.json")
import json  # noqa: E402
with open(path, "w", encoding="utf-8") as f:
    json.dump(raw, f)

b = bmod.load_board(path)

# 1) 几何：应找到 A-B；差分对与跨层在汇总阶段被排除
runs = xtalk.find_runs(b)
pairs = {(r["a"], r["b"]) for r in runs}
print("几何找到的对：", pairs)
assert ("A", "B") in pairs, "没找到 A-B"
assert not any("F" in p for p in pairs), "跨层被误判"

groups = xtalk.group_runs(runs, b)
gp = {(g["a"], g["b"]) for g in groups}
print("汇总后的对：", gp)
assert not any("D_P" in p or "D_N" in p for p in gp), "差分对被误当成串扰"

gap = next(r["gap"] for r in runs if (r["a"], r["b"]) == ("A", "B"))
print(f"A-B 间距 {gap:.3f}mm（应为 0.2）")
assert abs(gap - 0.2) < 0.02

# 2) 物理：奇偶模应分开，NEXT 在合理区间
st = [s for s in jlc.by_layers(4, 1.6) if s.n_layers == 4][0]
c = xtalk.couple(st, 0, 0.2, 0.2)
print(f"k={c['k']*100:.1f}%  Zodd={c['z_odd']:.1f}  Zeven={c['z_even']:.1f}")
assert c["z_even"] > c["z_odd"], "偶模阻抗应高于奇模"
assert 0.03 < c["k"] < 0.45, "耦合系数不合物理"

# 3) 标度：短线应明显弱于长线
long_run = {"a": "A", "b": "B", "layer": 1, "gap": 0.2, "len": 40.0, "x": 20, "y": 0, "w": 0.2}
short_run = dict(long_run, len=4.0)
pos = {"1": 0}
cache = {}
long_db = xtalk.estimate(st, {"1": 0}, long_run, 250e-12, cache)["next_db"]
short_db = xtalk.estimate(st, {"1": 0}, short_run, 250e-12, cache)["next_db"]
print(f"40mm: {long_db:.1f}dB   4mm: {short_db:.1f}dB")
assert short_db < long_db - 10, "短线没比长线弱 10dB 以上，标度有问题"

# 4) 端到端：应出一条串扰
f, s = xtalk.check_xtalk(b, top=5)
print("端到端：", s)
assert any(x["type"] == "平行走线串扰" for x in f), "端到端没报出串扰"

# 5) 偶模对 Cohn 解析解（对称带状线，均匀介质，闭式可对拍）
import math  # noqa: E402
from sip import engine  # noqa: E402
from sip.core import K, Kp, Dielectric  # noqa: E402
from sip.fdm import solve_section  # noqa: E402

sym = jlc.Stackup("SYM", 1.1, [0.035, 0.035, 0.035],
                  [[Dielectric(0.5, 4.4, "a")], [Dielectric(0.5, 4.4, "b")]])
worst = 0.0
for w, gap in ((0.15, 0.15), (0.2, 0.2), (0.3, 0.5)):
    sec = engine.make_section(sym, 1, "diff_stripline", w, gap)
    b_tot = sec.h_below() + sec.trace.t + sec.h_above()
    er = engine.er_series(sec.below + sec.above)
    ke = math.tanh(math.pi * w / (2 * b_tot)) * math.tanh(math.pi * (w + gap) / (2 * b_tot))
    z_ref = (30 * math.pi / math.sqrt(er)) * Kp(ke) / K(ke)
    sec.wall = "even"
    z_fdm = solve_section(sec, refine=1, tol=1e-8)["z0"]
    err = abs(z_fdm - z_ref) / z_ref * 100
    worst = max(worst, err)
    print(f"偶模 w={w} s={gap}: FDM {z_fdm:.1f} vs Cohn {z_ref:.1f}  {err:.1f}%")
assert worst < 10, f"偶模与解析解偏差 {worst:.1f}% 过大"

print("OK")
