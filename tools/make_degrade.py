"""造一块"真实退化"的板，用来演示 baseline --compare。

做法：读 out/p_rk3566.json，把 PCIE20_RXN 的 50 段走线绕自身质心放大 1.45×，
其余网络、叠层、过孔全部不动。长度 60.94mm → 约 88.37mm，眼高随之下降。
"""
import json
import pathlib

SRC = pathlib.Path("out/p_rk3566.json")
DST = pathlib.Path("out/degrade/p_rk3566.json")
NET = "PCIE20_RXN"
SCALE = 1.45

d = json.loads(SRC.read_text(encoding="utf-8"))
segs = [t for t in d["tracks"] if t.get("net") == NET]
assert segs, f"没有找到 {NET}"

xs = [p for t in segs for p in (t["x1"], t["x2"])]
ys = [p for t in segs for p in (t["y1"], t["y2"])]
cx, cy = sum(xs) / len(xs), sum(ys) / len(ys)

for t in segs:
    for k in ("x1", "x2"):
        t[k] = cx + (t[k] - cx) * SCALE
    for k in ("y1", "y2"):
        t[k] = cy + (t[k] - cy) * SCALE

DST.parent.mkdir(parents=True, exist_ok=True)
DST.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")

length = sum(((t["x2"] - t["x1"]) ** 2 + (t["y2"] - t["y1"]) ** 2) ** 0.5
             for t in segs) * 0.0254
print(f"{NET}: {len(segs)} 段，{length:.2f}mm → {DST}")
