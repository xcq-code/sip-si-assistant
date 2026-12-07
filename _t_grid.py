import math
import json
from sip import fanout as F

d = json.load(open("out/pads_rk3576.json", encoding="utf-8"))
p = d["bigParts"][0]
pts = [{"x": q["x"] * 0.0254, "y": q["y"] * 0.0254, "net": q["net"], "num": q["num"]}
       for q in p["pads"] if q.get("x") is not None]
xs = sorted(set(round(q["x"], 3) for q in pts))
ys = sorted(set(round(q["y"], 3) for q in pts))
print("nx", len(xs), "ny", len(ys))
print("dx", [round(b - a, 3) for a, b in zip(xs, xs[1:])][:12])
print("dy", [round(b - a, 3) for a, b in zip(ys, ys[1:])][:12])
print("pitch est", F._pitch([q["x"] for q in pts]), F._pitch([q["y"] for q in pts]))
