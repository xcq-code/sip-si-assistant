"""BGA 扇出密度评估与试扇出。

不假设"规则栅格"：FCCSP / LPDDR5 这类封装的行列会错位，硬套网格会误判。
改用几何量：
  pitch  = 一球到最近邻球的距离（取中位数，稳健）
  depth  = 球心到"所有球心凸包"的距离，除以 pitch 就是第几环
  supply = 周长能提供的通道数（每 pitch 一个）
  demand = 该环上需要出线的信号球数

试扇出：为每个需要打孔的球，在 0.6~0.95 pitch 的极坐标环上找"能塞下过孔
且不与任何焊盘/过孔/走线打架"的空位；找不到就判定这一球必须走盘中孔。
"""
import json
import math

PWR_KEY = ("GND", "VSS", "VCC", "VDD", "PWR", "3V3", "1V8", "0V9", "1V2",
           "1V1", "0V8", "2V5", "VBAT", "VBUS", "VREF")


def load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def _nn_pitch(pts, cell=0.5):
    """最近邻距离中位数。用网格分桶避免 O(n^2)。"""
    buckets = {}
    for i, p in enumerate(pts):
        buckets.setdefault((int(p["x"] / cell), int(p["y"] / cell)), []).append(i)
    best = []
    for i, p in enumerate(pts):
        cx, cy = int(p["x"] / cell), int(p["y"] / cell)
        m = None
        for dx in (-2, -1, 0, 1, 2):
            for dy in (-2, -1, 0, 1, 2):
                for j in buckets.get((cx + dx, cy + dy), ()):
                    if j == i:
                        continue
                    d = math.hypot(p["x"] - pts[j]["x"], p["y"] - pts[j]["y"])
                    if m is None or d < m:
                        m = d
        if m:
            best.append(m)
    best.sort()
    return best[len(best) // 2] if best else 0.0


def _hull(pts):
    ps = sorted(set((round(p["x"], 4), round(p["y"], 4)) for p in pts))
    if len(ps) < 3:
        return ps

    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])

    lo = []
    for p in ps:
        while len(lo) >= 2 and cross(lo[-2], lo[-1], p) <= 0:
            lo.pop()
        lo.append(p)
    up = []
    for p in reversed(ps):
        while len(up) >= 2 and cross(up[-2], up[-1], p) <= 0:
            up.pop()
        up.append(p)
    return lo[:-1] + up[:-1]


def _seg_dist(x, y, x1, y1, x2, y2):
    dx, dy = x2 - x1, y2 - y1
    L = dx * dx + dy * dy
    if L <= 1e-12:
        return math.hypot(x - x1, y - y1)
    u = max(0.0, min(1.0, ((x - x1) * dx + (y - y1) * dy) / L))
    return math.hypot(x - (x1 + u * dx), y - (y1 + u * dy))


def _hull_dist(x, y, hull):
    best = 1e9
    for a, b in zip(hull, hull[1:] + hull[:1]):
        d = _seg_dist(x, y, a[0], a[1], b[0], b[1])
        if d < best:
            best = d
    return best


def analyze(part, unit_scale=0.0254, clear=0.10, via_d=0.30):
    pts = []
    for p in part["pads"]:
        if p.get("x") is None or p.get("y") is None:
            continue
        if p.get("layer") not in (1, None):
            continue
        d = (p.get("pw") or 0) * unit_scale
        pts.append({"x": p["x"] * unit_scale, "y": p["y"] * unit_scale,
                    "net": (p.get("net") or "").split("@")[0],
                    "num": p.get("num") or "", "d": d})
    if len(pts) < 16:
        return {"ok": False, "why": "引脚太少，不是 BGA"}
    pitch = _nn_pitch(pts)
    if pitch <= 0.20:
        return {"ok": False, "why": f"球间距 {pitch:.2f}mm 不像 BGA"}
    hull = _hull(pts)
    for p in pts:
        p["ring"] = int(_hull_dist(p["x"], p["y"], hull) / pitch + 0.35)

    pl = sorted(x["d"] for x in pts if x["d"] > 0)
    pad_d = pl[len(pl) // 2] if pl else 0.45 * pitch

    def is_pwr(net):
        n = (net or "").upper()
        return any(k in n for k in PWR_KEY)

    sig = [p for p in pts if not is_pwr(p["net"])]
    per_pitch = 0
    pop = {}
    for p in pts:
        pop[p["ring"]] = pop.get(p["ring"], 0) + 1
    rings = max(p["ring"] for p in pts)

    # 周长近似：凸包边长，每 pitch 一个通道
    per = sum(math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip(hull, hull[1:] + hull[:1]))
    per_pitch = max(1, int(per / pitch + 0.5))

    ring_sig = {}
    for p in sig:
        ring_sig[p["ring"]] = ring_sig.get(p["ring"], 0) + 1

    inner = sum(v for k, v in pop.items() if k >= 2) / max(1, len(pts))
    if inner < 0.10:
        return {"ok": False, "why": f"只有外圈有球（{inner*100:.0f}% 在内圈），是 QFN/连接器这类周边封装"}

    xs = [p["x"] for p in pts]
    ys = [p["y"] for p in pts]
    w, h = max(xs) - min(xs), max(ys) - min(ys)

    return {
        "ok": True, "n": len(pts), "pitch": pitch, "hull": hull,
        "w": w, "h": h, "area": w * h,
        "density": len(pts) / (w * h) * 100, "pad_d": pad_d,
        "rings": rings, "pop": pop,
        "signals": len(sig), "ring_sig": ring_sig,
        "perimeter": per, "supply": per_pitch,
        "demand1": ring_sig.get(1, 0),
        "ratio1": ring_sig.get(1, 0) / per_pitch if per_pitch else 0,
        "via_d": via_d, "clear": clear, "pts": pts,
    }


def try_fanout(a, part, extra_vias=(), tracks=(), via_d=0.30, clear=0.10, max_ring=1):
    """为 ring<=max_ring 的信号球找可落孔位置。"""
    pitch = a["pitch"]
    pad_d = a["pad_d"]
    others = [(p["x"], p["y"], p["d"] or pad_d) for p in a["pts"]]
    others += [(v["x"], v["y"], v.get("d") or via_d) for v in extra_vias]

    def clear_at(x, y):
        m = 1e9
        for ox, oy, od in others:
            d = math.hypot(x - ox, y - oy) - od / 2
            if d < m:
                m = d
        for t in tracks:
            d = _seg_dist(x, y, t["x1"], t["y1"], t["x2"], t["y2"]) - (t.get("w") or 0.1) / 2
            if d < m:
                m = d
        return m

    placed, fail = [], []
    for p in sorted(a["pts"], key=lambda q: q["ring"]):
        if p["ring"] > max_ring or p["net"] == "" or _is_pwr(p["net"]):
            continue
        best = None
        for ri in (0.55, 0.65, 0.75, 0.85):
            r = ri * pitch
            for k in range(24):
                th = k * math.pi / 12
                x, y = p["x"] + r * math.cos(th), p["y"] + r * math.sin(th)
                c = clear_at(x, y)
                if c >= via_d / 2 + clear and (best is None or c > best[2]):
                    best = (x, y, c)
            if best:
                break
        if best:
            placed.append({"ball": p["num"], "net": p["net"], "ring": p["ring"],
                           "bx": p["x"], "by": p["y"], "vx": best[0], "vy": best[1],
                           "clear": best[2]})
            others.append((best[0], best[1], via_d))
        else:
            fail.append({"ball": p["num"], "net": p["net"], "ring": p["ring"],
                         "x": p["x"], "y": p["y"]})
    return placed, fail


def _is_pwr(net):
    n = (net or "").upper()
    return any(k in n for k in PWR_KEY)


def board_geom(board_json):
    """整板几何（load_board 出来已是 mm），供冲突检查。"""
    vias = [{"x": v["x"], "y": v["y"], "d": v.get("d") or 0, "net": v.get("net")}
            for v in board_json.get("vias", [])]
    tracks = [{"x1": t["x1"], "y1": t["y1"], "x2": t["x2"], "y2": t["y2"],
               "w": t.get("w") or 0, "layer": t.get("layer"), "net": t.get("net")}
              for t in board_json.get("tracks", [])]
    return vias, tracks
