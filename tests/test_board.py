"""构造用例：故意埋 3 类缺陷，验证检查器能全部检出。"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from sip import board as bmod  # noqa: E402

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

M = 1 / 0.0254          # mm → mil
TRACKS = [
    # SIG1：正常 0.254mm，其中一段颈缩到 0.15mm
    {"net": "SIG1", "layer": 1, "x1": 0, "y1": 0, "x2": 20, "y2": 0, "w": 0.254},
    {"net": "SIG1", "layer": 1, "x1": 20, "y1": 0, "x2": 40, "y2": 0, "w": 0.254},
    {"net": "SIG1", "layer": 1, "x1": 40, "y1": 0, "x2": 50, "y2": 0, "w": 0.150},
    {"net": "SIG1", "layer": 1, "x1": 50, "y1": 0, "x2": 70, "y2": 0, "w": 0.254},
    # 差分对：CLK_P 100mm，CLK_N 80mm
    {"net": "CLK_P", "layer": 2, "x1": 0, "y1": 10, "x2": 100, "y2": 10, "w": 0.2},
    {"net": "CLK_N", "layer": 2, "x1": 0, "y1": 12, "x2": 80, "y2": 12, "w": 0.2},
]
VIAS = [
    {"net": "SIG2", "x": 10, "y": 10, "d": 0.6, "hole": 0.3},    # 5mm 内没有 GND 孔
    {"net": "GND", "x": 60, "y": 60, "d": 0.6, "hole": 0.3},
]
raw = {
    "pcb": "SYNTHETIC", "unit": "mil", "stackup": STACK,
    "tracks": [{**t, "x1": t["x1"] * M, "y1": t["y1"] * M, "x2": t["x2"] * M,
                "y2": t["y2"] * M, "w": t["w"] * M} for t in TRACKS],
    "vias": [{**v, "x": v["x"] * M, "y": v["y"] * M, "d": v["d"] * M, "hole": v["hole"] * M}
             for v in VIAS],
}

path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixture.json")
with open(path, "w", encoding="utf-8") as f:
    json.dump(raw, f)

b = bmod.load_board(path)
r = bmod.check_board(b, target_z=None, stitch_radius=5.0, refine=1)

kinds = sorted({f["type"] for f in r["findings"]})
print("检出：", kinds)
print("汇总：", bmod.summarize(r))
for f in r["findings"]:
    print(f"  [{bmod.SEV[f['sev']]}] {f['type']} — {f['detail']}")

expect = {"线宽突变", "差分对内失配", "换层无回流地孔"}
missing = expect - set(kinds)
print("缺失：", missing if missing else "无")
if not missing:
    print("ok board       三类问题全部检出、无缺失")
sys.exit(0 if not missing else 1)
