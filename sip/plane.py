"""参考面连续性检查：信号跨过地平面开槽时定位到具体走线段。

输入是 export_geometry.js 导出的 fills（真实铜区多边形）与 tracks。
判定不用场求解：把走线中心线按 0.1mm 采样，逐点判断是否落在参考层铜区内。
若一段走线出现「有铜 → 无铜 → 有铜」，说明回流的直线路径被开槽切断，
回流被迫绕行，形成大环路。

适用范围与边界：
- 只认相邻铜层上的铜区作为参考面；同层铜区不算。
- 铜区取自填充/铺铜的多边形源，不含工艺间隙（clearance），
  因此报出的是「拓扑断裂」，不是「间距不足」。
"""
from __future__ import annotations

import math

STEP_MM = 0.1


# ---------------------------------------------------------------- 多边形
def parse_polygon(src, k: float = 1.0):
    """把 EDA 的多边形源数组转成顶点列表（mm）。支持矩形与路径。"""
    if not isinstance(src, (list, tuple)) or not src:
        return None
    kind = str(src[0]).upper()
    if kind == "R" and len(src) >= 5:
        x, y, w, h = (float(v) for v in src[1:5])
        rot = float(src[5]) if len(src) > 5 and isinstance(src[5], (int, float)) else 0.0
        pts = [(x, y), (x + w, y), (x + w, y + h), (x, y + h)]
        if rot:
            cx, cy = x + w / 2.0, y + h / 2.0
            a = math.radians(rot)
            ca, sa = math.cos(a), math.sin(a)
            pts = [(cx + (px - cx) * ca - (py - cy) * sa,
                    cy + (px - cx) * sa + (py - cy) * ca) for px, py in pts]
        return [(px * k, py * k) for px, py in pts]
    if kind == "CIRCLE" and len(src) >= 4:
        cx, cy, r = (float(v) for v in src[1:4])
        n = 24
        return [(cx * k + r * k * math.cos(2 * math.pi * i / n),
                 cy * k + r * k * math.sin(2 * math.pi * i / n)) for i in range(n)]
    # 路径：把嵌套的数字摊平，按 (x, y) 成对取
    flat = []

    def walk(v):
        if isinstance(v, (int, float)):
            flat.append(float(v))
        elif isinstance(v, (list, tuple)):
            for q in v:
                walk(q)

    walk(src[1:] if kind in {"P", "PATH", "POLY", "POLYGON"} else src)
    if len(flat) < 6:
        return None
    return [(flat[i] * k, flat[i + 1] * k) for i in range(0, len(flat) - 1, 2)]


def point_in_poly(px: float, py: float, verts) -> bool:
    """射线法；边界视为内部。"""
    inside = False
    n = len(verts)
    for i in range(n):
        x1, y1 = verts[i]
        x2, y2 = verts[(i + 1) % n]
        # 落在边上
        cross = (x2 - x1) * (py - y1) - (y2 - y1) * (px - x1)
        if abs(cross) < 1e-9 and min(x1, x2) - 1e-9 <= px <= max(x1, x2) + 1e-9 \
                and min(y1, y2) - 1e-9 <= py <= max(y1, y2) + 1e-9:
            return True
        if (y1 > py) != (y2 > py):
            xin = x1 + (py - y1) * (x2 - x1) / (y2 - y1)
            if px < xin:
                inside = not inside
    return inside


def covered(px: float, py: float, polys) -> bool:
    return any(point_in_poly(px, py, p) for p in polys)


class CopperMask:
    """把参考层铜区栅格化，判定从 O(多边形) 降到 O(1)。

    真实板动辄上万段走线，逐点跑射线法会慢到不可用。
    这里用扫描线填充，一次把铜区烧进网格，之后只查表。
    """

    def __init__(self, polys, cell: float = 0.15, max_cells: int = 1_200_000):
        xs = [x for p in polys for x, _ in p]
        ys = [y for p in polys for _, y in p]
        self.x0, self.x1 = (min(xs), max(xs)) if xs else (0.0, 0.0)
        self.y0, self.y1 = (min(ys), max(ys)) if ys else (0.0, 0.0)
        w = max(self.x1 - self.x0, 1e-6)
        h = max(self.y1 - self.y0, 1e-6)
        # 控制总格数，避免大板把内存吃穿
        while (w / cell + 1) * (h / cell + 1) > max_cells:
            cell *= 1.5
        self.cell = cell
        self.nx = int(w / cell) + 1
        self.ny = int(h / cell) + 1
        self.grid = bytearray(self.nx * self.ny)

        for poly in polys:
            self._fill(poly)

    def _fill(self, poly):
        n = len(poly)
        if n < 3:
            return
        ys = [p[1] for p in poly]
        j0 = max(0, int((min(ys) - self.y0) / self.cell))
        j1 = min(self.ny - 1, int((max(ys) - self.y0) / self.cell) + 1)
        for j in range(j0, j1 + 1):
            y = self.y0 + (j + 0.5) * self.cell
            xs = []
            for i in range(n):
                x1, y1 = poly[i]
                x2, y2 = poly[(i + 1) % n]
                if (y1 > y) != (y2 > y):
                    xs.append(x1 + (y - y1) * (x2 - x1) / (y2 - y1))
            if len(xs) < 2:
                continue
            xs.sort()
            base = j * self.nx
            for k in range(0, len(xs) - 1, 2):
                a = int((xs[k] - self.x0) / self.cell)
                b = int((xs[k + 1] - self.x0) / self.cell)
                a = max(0, min(self.nx - 1, a))
                b = max(0, min(self.nx - 1, b))
                for i in range(a, b + 1):
                    self.grid[base + i] = 1

    def covered(self, x: float, y: float) -> bool:
        if not (self.x0 <= x <= self.x1 and self.y0 <= y <= self.y1):
            return False
        i = int((x - self.x0) / self.cell)
        j = int((y - self.y0) / self.cell)
        if 0 <= i < self.nx and 0 <= j < self.ny:
            return bool(self.grid[j * self.nx + i])
        return False


# ---------------------------------------------------------------- 参考层
def reference_layer(order, track_layer: int, plane_layers):
    """按叠层顺序取最近的、有铜区的层（层号可能是 1/15/16/2）。"""
    if not plane_layers:
        return None
    idx = {L: i for i, L in enumerate(order or [])}

    def p(L):
        return idx.get(L, L)

    cands = [L for L in plane_layers if L != track_layer]
    return min(cands, key=lambda L: abs(p(L) - p(track_layer))) if cands else None


def _sample(x1, y1, x2, y2, step=STEP_MM):
    length = math.hypot(x2 - x1, y2 - y1)
    n = max(2, int(length / step) + 1)
    return [(x1 + (x2 - x1) * i / (n - 1), y1 + (y2 - y1) * i / (n - 1)) for i in range(n)], length


# ---------------------------------------------------------------- 主检查
def check_split(board, polys_by_layer, gap_warn_mm: float = 2.0, min_gap_mm: float = 1.0):
    """返回 (findings, stats)。findings 里每条都能落到坐标。

    min_gap_mm 用来排除过孔反焊盘、焊盘间隙这类 0.5mm 级的工艺空隙：
    它们会在铜面上打出小孔，但不是“分割”，回流绕过它们代价很小。
    """
    findings = []
    stack = board["stackup"]
    order = board.get("layer_order") or list(range(1, stack.n_layers + 1))
    plane_layers = [L for L, ps in polys_by_layer.items() if ps]
    idx = {L: i for i, L in enumerate(order)}

    def pos(L):
        return idx.get(L, L)

    # 层间介质厚度（用来判断槽宽是否足以破坏回流）
    def dielectric_to(layer: int, ref: int) -> float:
        lo, hi = sorted((pos(layer), pos(ref)))
        try:
            return sum(d.t for i in range(lo, hi) for d in stack.gaps[i]) or 1.5
        except IndexError:
            return 1.5

    crossed = 0
    unsupported = 0
    masks = {L: CopperMask(ps) for L, ps in polys_by_layer.items() if ps}
    for t in board["tracks"]:
        if not t["net"]:
            continue
        ref = reference_layer(order, t["layer"], plane_layers)
        if ref is None or ref not in masks:
            continue
        mask = masks[ref]
        pts, length = _sample(t["x1"], t["y1"], t["x2"], t["y2"])
        flags = [mask.covered(x, y) for x, y in pts]
        if not any(flags):
            unsupported += 1
            continue
        if all(flags):
            continue

        # 找内部空洞：两端有铜、中间无铜
        i = 0
        n = len(flags)
        while i < n:
            if flags[i]:
                i += 1
                continue
            j = i
            while j < n and not flags[j]:
                j += 1
            if i > 0 and j < n:                     # 两端都有铜 => 跨越
                run = pts[j - 1][0] - pts[i][0], pts[j - 1][1] - pts[i][1]
                gap_len = math.hypot(*run)
                if gap_len < min_gap_mm:            # 反焊盘级的小孔，不算分割
                    i = j
                    continue
                mx = (pts[i][0] + pts[j - 1][0]) / 2
                my = (pts[i][1] + pts[j - 1][1]) / 2
                h = dielectric_to(t["layer"], ref)
                sev = "high" if gap_len > max(gap_warn_mm, 2 * h) else "mid"
                crossed += 1
                findings.append({
                    "type": "跨分割回流断裂", "sev": sev,
                    "detail": f"net {t['net']} 在 L{pos(t['layer'])+1} 跨过 L{pos(ref)+1} "
                              f"参考面上的开槽，无铜段长 {gap_len:.2f}mm（介质厚 {h:.2f}mm），"
                              f"回流被迫绕行",
                    "where": f"({mx:.1f},{my:.1f}) mm，线段 ({t['x1']:.1f},{t['y1']:.1f})"
                             f"→({t['x2']:.1f},{t['y2']:.1f})",
                    "fix": "把信号改到开槽同侧走线，或在槽上架桥/改层，让回流始终有连续铜面",
                })
            i = j

    # 完全没有参考铜的走线：单独汇总，避免淹没真正的跨分割
    if unsupported:
        findings.append({
            "type": "参考面缺失", "sev": "low",
            "detail": f"{unsupported} 段走线的相邻层没有铜区（未铺铜或铺铜未覆盖），"
                      f"回流路径无从谈起",
            "where": "见统计",
            "fix": "给参考层铺地；若为有意的不铺铜区，需确认该处没有高速/大电流走线",
        })

    return findings, {"crossed": crossed, "unsupported": unsupported,
                      "plane_layers": sorted(plane_layers)}
