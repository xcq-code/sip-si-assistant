"""差分阻抗：奇模 + 偶模两次场解，带网格收敛判定。

单端工具只给一条线的阻抗；差分对要的是 Zdiff = 2·Z0_odd，而 Z0_odd 取决于
两根线之间的耦合。这里把同一个截面解两次：

  奇模（电壁）：对称面 φ=0，两根线电位相反 → C_odd  = C11 − C12
  偶模（磁壁）：对称面 ∂φ/∂n=0，两根线同电位 → C_even = C11 + C12

于是 Z0_odd、Z0_even、Zdiff、Zcomm 都能从电荷积分里拿到，不需要额外假设。
网格从粗到细跑两级，用两级之差当收敛判据——差得多就说明还没算住，不硬给数。
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

from . import engine, fdm
from .core import C0, Dielectric, Section

__all__ = ["DiffResult", "solve", "from_board", "section_pair"]


@dataclass
class DiffResult:
    z_diff: float
    z_comm: float
    z_odd: float
    z_even: float
    eeff_odd: float
    eeff_even: float
    levels: list = field(default_factory=list)   # [(refine, z_diff), ...]
    delta_pct: float = 0.0                       # 最细两级之差（相对）
    converged: bool = False
    ms: float = 0.0
    nodes: int = 0
    sec: Section | None = None

    def as_dict(self) -> dict:
        return {
            "z_diff": self.z_diff, "z_comm": self.z_comm,
            "z_odd": self.z_odd, "z_even": self.z_even,
            "eeff_odd": self.eeff_odd, "eeff_even": self.eeff_even,
            "levels": self.levels, "delta_pct": self.delta_pct,
            "converged": self.converged, "ms": self.ms, "nodes": self.nodes,
        }


def section_pair(st, idx: int, kind: str, w: float, gap: float, planes=None):
    """返回 (奇模截面, 偶模截面)。"""
    odd = engine.make_section(st, idx, kind, w, gap, planes)
    even = engine.make_section(st, idx, kind, w, gap, planes)
    odd.wall = "odd"
    even.wall = "even"
    return odd, even


def _one_level(odd: Section, even: Section, refine: int):
    ro = fdm.solve_section(odd, refine=refine)
    re = fdm.solve_section(even, refine=refine)
    z_diff = ro["z0"]                       # solve_section 对 diff 已乘 2
    return {
        "refine": refine,
        "z_diff": z_diff,
        "z_odd": z_diff / 2.0,
        "z_even": re["z0"],
        "z_comm": re["z0"] / 2.0,
        "eeff_odd": ro["eeff"],
        "eeff_even": re["eeff"],
        "ms": ro["ms"] + re["ms"],
        "nodes": max(ro["nodes"], re["nodes"]),
    }


# ------------------------------------------------------------------ 反解（设计）
def design(st, idx: int, kind: str, z_target: float, gap: float | None = None,
           w: float | None = None, w_lo: float = 0.075, w_hi: float = 0.60,
           gap_lo: float = 0.075, gap_hi: float = 0.50,
           levels=(3, 4), verify=(4, 5, 6), iters: int = 10) -> dict:
    """给目标 Zdiff，反解线宽（固定线距）或线距（固定线宽）。

    粗网格上做二分（每步一次场解），最后用细网格复核——和 `find` 对单端做的是同一件事：
    先解出几何，再把几何拿回场里验一遍，不是查表插值。
    """
    if gap is None and w is None:
        gap = 0.20
    if w is None:
        if gap is None or gap <= 0:
            raise ValueError("反解线宽需要 gap > 0")
        lo, hi = w_lo, w_hi
        for _ in range(iters):
            mid = 0.5 * (lo + hi)
            if solve(st, idx, kind, mid, gap, levels=levels).z_diff > z_target:
                lo = mid          # 线宽越大阻抗越低
            else:
                hi = mid
        w = 0.5 * (lo + hi)
    else:
        if gap is not None:
            raise ValueError("w 与 gap 只给一个")
        lo, hi = gap_lo, gap_hi
        for _ in range(iters):
            mid = 0.5 * (lo + hi)
            if solve(st, idx, kind, w, mid, levels=levels).z_diff < z_target:
                lo = mid          # 线距越大阻抗越高
            else:
                hi = mid
        gap = 0.5 * (lo + hi)

    r = solve(st, idx, kind, w, gap, levels=verify)
    return {
        "w": w, "gap": gap, "z_target": z_target,
        "z_achieved": r.z_diff, "err_pct": (r.z_diff - z_target) / z_target * 100.0,
        "result": r,
    }


def solve(st, idx: int, kind: str, w: float, gap: float, planes=None,
          levels=(4, 5, 6), tol: float = 0.015) -> DiffResult:
    """多级网格求差分阻抗。

    取中级网格的中位数作结果、最粗最细的极差当不确定度：
    非均匀网格在“细线 + 厚介质”下会随网格奇偶有 ~1% 的摆动，
    与其假装小数点后两位，不如把摆动量直接报出来。
    """
    if gap <= 0:
        raise ValueError("差分求解需要线距 gap > 0")
    odd, even = section_pair(st, idx, kind, w, gap, planes)
    rows = [_one_level(odd, even, r) for r in levels]
    vals = sorted(r["z_diff"] for r in rows)
    mid = vals[len(vals) // 2]
    spread = (vals[-1] - vals[0]) / max(abs(mid), 1e-9) * 100.0
    best = min(rows, key=lambda r: abs(r["z_diff"] - mid))
    out = DiffResult(
        z_diff=mid, z_comm=best["z_comm"],
        z_odd=mid / 2.0, z_even=best["z_even"],
        eeff_odd=best["eeff_odd"], eeff_even=best["eeff_even"],
        levels=[(r["refine"], round(r["z_diff"], 2)) for r in rows],
        delta_pct=spread, converged=spread <= tol * 100.0,
        ms=sum(r["ms"] for r in rows), nodes=max(r["nodes"] for r in rows),
        sec=odd,
    )
    return out


# ------------------------------------------------------------------ 从板上取几何
def _seg_dist(a, b) -> float:
    """两条线段的最近距离（mm）。"""
    def pt_seg(px, py, x1, y1, x2, y2):
        dx, dy = x2 - x1, y2 - y1
        L2 = dx * dx + dy * dy
        if L2 <= 1e-12:
            return math.hypot(px - x1, py - y1)
        t = max(0.0, min(1.0, ((px - x1) * dx + (py - y1) * dy) / L2))
        return math.hypot(px - (x1 + t * dx), py - (y1 + t * dy))

    d = min(pt_seg(a["x1"], a["y1"], b["x1"], b["y1"], b["x2"], b["y2"]),
            pt_seg(a["x2"], a["y2"], b["x1"], b["y1"], b["x2"], b["y2"]),
            pt_seg(b["x1"], b["y1"], a["x1"], a["y1"], a["x2"], a["y2"]),
            pt_seg(b["x2"], b["y2"], a["x1"], a["y1"], a["x2"], a["y2"]))
    # 端点投影只覆盖“端点到段”，两段真正相交时上面四式中最小为 0，够用
    return d


def pair_geometry(board: dict, net: str) -> dict:
    """只从板上取差分对的几何，不求解——反解时用它省掉一次多余场解。"""
    from .core import diff_key

    d = diff_key(net)
    if d is None:
        raise ValueError(f"{net} 不像差分网络的一半（结尾不是 P/N/M/+/-）")
    base, side = d
    by_net = {}
    for t in board["tracks"]:
        by_net.setdefault(t["net"], []).append(t)
    partner = None
    for cand in by_net:
        cd = diff_key(cand)
        if cd and cd[0] == base and cd[1] != side:
            partner = cand
            break
    if partner is None:
        raise ValueError(f"{net} 没有找到配对的另一端")

    a, b = by_net[net], by_net[partner]
    common = sorted({t["layer"] for t in a} & {t["layer"] for t in b})
    if not common:
        raise ValueError(f"{net} 与 {partner} 没有同层走线，无法取线距")
    layer = max(common, key=lambda L: sum(1 for t in a if t["layer"] == L))
    sa = [t for t in a if t["layer"] == layer]
    sb = [t for t in b if t["layer"] == layer]
    widths = sorted(t["w"] for t in sa + sb)
    w = widths[len(widths) // 2]
    center = min(_seg_dist(p, q) for p in sa for q in sb)
    gap = max(center - w, 0.01)

    st = board["stackup"]
    pos = board.get("pos") or {L: i for i, L in enumerate(range(1, st.n_layers + 1))}
    idx = pos.get(layer, layer - 1)
    kind = "diff_microstrip" if idx in (0, st.n_layers - 1) else "diff_stripline"
    return {"pair": (net, partner), "layer": layer, "w": w, "gap": gap,
            "idx": idx, "kind": kind, "st": st}


def from_board(board: dict, net: str, levels=(4, 5, 6), tol: float = 0.015):
    """给一个差分半边的网络名，从板几何里找出对、线距、线宽，再求解。"""
    g = pair_geometry(board, net)
    r = solve(g["st"], g["idx"], g["kind"], g["w"], g["gap"], planes=None,
              levels=levels, tol=tol)
    r.pair = g["pair"]  # type: ignore[attr-defined]
    r.layer = g["layer"]  # type: ignore[attr-defined]
    r.w = g["w"]        # type: ignore[attr-defined]
    r.gap = g["gap"]    # type: ignore[attr-defined]
    return r
