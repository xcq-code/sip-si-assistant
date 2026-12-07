"""为"换层无回流地孔"生成缝合孔位置（闭环的"改"这一步）。

输入：板级几何 JSON；输出：可直接交给 eda/apply_stitch.js 的孔位清单（单位 mil）。
选点不是随便偏一点：8 个方向 × 4 个半径里挑第一个不压走线、不压过孔、不出板的位置。
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sip import board as bmod  # noqa: E402

GND = {"GND", "AGND", "DGND", "PGND", "0"}
MIL = 1 / 0.0254
CLEAR = 0.20          # 额外间隙 mm


def seg_dist(px, py, t):
    ax, ay, bx, by = t["x1"], t["y1"], t["x2"], t["y2"]
    dx, dy = bx - ax, by - ay
    L2 = dx * dx + dy * dy
    if L2 < 1e-12:
        return math.hypot(px - ax, py - ay)
    u = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / L2))
    return math.hypot(px - (ax + u * dx), py - (ay + u * dy))


def free(board, x, y, d, skip_via):
    bbox_x = [p for t in board["tracks"] for p in (t["x1"], t["x2"])]
    bbox_y = [p for t in board["tracks"] for p in (t["y1"], t["y2"])]
    if not (min(bbox_x) <= x <= max(bbox_x) and min(bbox_y) <= y <= max(bbox_y)):
        return False
    for v in board["vias"]:
        if v is skip_via:
            continue
        if math.hypot(v["x"] - x, v["y"] - y) < d / 2 + v["d"] / 2 + CLEAR:
            return False
    for t in board["tracks"]:
        if seg_dist(x, y, t) < d / 2 + t["w"] / 2 + CLEAR:
            return False
    return True


def plan(board, radius: float = 5.0, hole: float = 0.30, dia: float = 0.60):
    gnd_vias = [v for v in board["vias"] if v["net"].upper() in GND]
    todo = []
    for v in board["vias"]:
        if v["net"].upper() in GND:
            continue
        near = min((math.hypot(g["x"] - v["x"], g["y"] - v["y"]) for g in gnd_vias), default=None)
        if near is not None and near <= radius:
            continue
        todo.append(v)

    out = []
    for v in todo:
        spot = None
        for r in (0.8, 1.2, 1.6, 2.2, 3.0, 4.0):
            for k in range(8):
                a = math.radians(45 * k)
                x, y = v["x"] + r * math.cos(a), v["y"] + r * math.sin(a)
                if free(board, x, y, dia, v):
                    spot = (x, y, r)
                    break
            if spot:
                break
        if spot is None:
            continue
        x, y, r = spot
        out.append({
            "net": "GND", "x": x, "y": y, "hole": hole, "d": dia,
            "near_net": v["net"], "near_x": v["x"], "near_y": v["y"], "offset": r,
            "mil": {"x": round(x * MIL, 3), "y": round(y * MIL, 3),
                    "hole": round(hole * MIL, 2), "d": round(dia * MIL, 2)},
        })
    return out, len(todo)


def main(src: str, out: str) -> int:
    board = bmod.load_board(src)
    spots, todo = plan(board)
    Path(out).write_text(json.dumps({
        "source": src, "unit": "mil",
        "vias": [{**{"net": s["net"]}, **s["mil"]} for s in spots],
        "detail": spots,
    }, ensure_ascii=False, indent=1), encoding="utf-8")

    print(f"缺回流地孔的过孔 {todo} 个，找到可用落点 {len(spots)} 个")
    for s in spots:
        print(f"  {s['near_net']:6s} ({s['near_x']:.1f},{s['near_y']:.1f}) → GND "
              f"({s['x']:.1f},{s['y']:.1f})  偏 {s['offset']:.1f}mm")
    print(f"写：{out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1], sys.argv[2]))
