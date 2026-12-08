"""求解、反解、敏感度与叠层规划。所有阻抗以场求解为准，闭式解用于初值与互校。"""
from __future__ import annotations

import math

from . import jlc
from .core import (Dielectric, Section, Trace, coupled_microstrip, coupled_stripline,
                   microstrip, offset_stripline, stripline)
from .fdm import solve_section

MIN_W = 0.09          # 嘉立创最小线宽 3.5mil
MAX_W = 0.60
MIN_GAP = 0.09


# ---------------------------------------------------------------- 基础
def er_series(layers: list[Dielectric]) -> float:
    t = sum(d.t for d in layers)
    if t <= 0:
        return 1.0
    return t / sum(d.t / d.er for d in layers)


def _resolve_media(kind: str, above, below, up, dn):
    """把参考平面关系翻译成 Section 的 below/above（microstrip 需参考在下）。"""
    if kind in ("microstrip", "diff_microstrip"):
        if dn is not None:
            return list(below), []
        if up is not None:
            return list(above), []          # 参考在上 → 镜像后等价
        raise ValueError("该层上下都没有参考平面")
    return list(below), list(above)


def make_section(st: jlc.Stackup, idx: int, kind: str, w: float,
                 gap: float = 0.0, planes: list[int] | None = None) -> Section:
    # 未指定参考面时，视为“所有铜层都是参考面”，由最近邻决定上下介质
    planes = planes or list(range(1, st.n_layers + 1))
    above, below, up, dn = st.refs(idx, planes)
    b, a = _resolve_media(kind, above, below, up, dn)
    if kind.endswith("stripline") and (a is None or not a):
        raise ValueError(f"L{idx+1} 只有一个参考平面，做不了带状线")
    sec = Section(
        kind=kind,
        trace=Trace(w=w, t=st.copper[idx]),
        below=b, above=a, gap=gap,
        name=f"{st.name}/{st.layer_name(idx)}",
    )
    if st.is_outer(idx):
        sec.taper = jlc.TAPER
    return sec


def analytic(sec: Section) -> float:
    w = max(sec.trace.w - sec.taper / 2.0, 1e-3)
    if sec.kind == "microstrip":
        return microstrip(w, sec.h_below(), er_series(sec.below), sec.trace.t)[0]
    if sec.kind == "stripline":
        # 偏移带状线口径：两条对称线电容并联；两侧介质等厚时自动退化为居中公式
        return offset_stripline(w, sec.h_below(), sec.h_above(),
                                er_series(sec.below + sec.above), sec.trace.t)
    if sec.kind == "diff_microstrip":
        return coupled_microstrip(w, sec.gap, sec.h_below(), er_series(sec.below), sec.trace.t)[0]
    if sec.kind == "diff_stripline":
        b = sec.h_below() + sec.trace.t + sec.h_above()
        return coupled_stripline(w, sec.gap, b, er_series(sec.below + sec.above))[0]
    raise ValueError(sec.kind)


def solve(st, idx, kind, w, gap=0.0, refine=1, with_analytic=True, planes=None,
          use_cache: bool = True) -> dict:
    sec = make_section(st, idx, kind, w, gap, planes)
    r = solve_section(sec, refine=refine, use_cache=use_cache)
    out = {
        "stackup": st.name, "layer": idx + 1, "kind": kind,
        "w": w, "gap": gap, "z0": r["z0"], "eeff": r["eeff"],
        "ms": r["ms"], "nodes": r["nodes"],
    }
    if r.get("cached"):
        out["cached"] = True
    if with_analytic:
        a = analytic(sec)
        out["analytic"] = a
        d = (r["z0"] - a) / a * 100.0
        if sec.kind.endswith("stripline") and abs(d) > 8.0:
            # 极端偏移 / 极端宽厚比时闭式解会失真，这时不给"互校"数字，只说明原因
            out["delta_pct"] = None
            out["delta_note"] = f"解析与场解相差 {d:.1f}%（超 8% 互校口径），以场解值为准"
        else:
            out["delta_pct"] = d
    return out


def _symmetry(sec):
    """带状线的上下介质厚比；微带或一侧无介质时返回 None。"""
    if not sec.kind.endswith("stripline"):
        return None
    ha, hb = sec.h_above(), sec.h_below()
    if ha <= 1e-9 or hb <= 1e-9:
        return None
    return max(ha, hb) / min(ha, hb)


# ---------------------------------------------------------------- 反解
def width_analytic(st, idx, kind, target, gap=0.0, planes=None):
    def f(w):
        return analytic(make_section(st, idx, kind, w, gap, planes)) - target

    lo, hi = 0.03, 2.00
    if f(lo) < 0 or f(hi) > 0:
        return None
    for _ in range(70):
        mid = 0.5 * (lo + hi)
        if f(mid) > 0:
            lo = mid
        else:
            hi = mid
    return 0.5 * (lo + hi)


def width_fdm(st, idx, kind, target, gap=0.0, planes=None, refine=1, iters=8):
    w = width_analytic(st, idx, kind, target, gap, planes)
    if w is None:
        w = 0.25
    best = solve(st, idx, kind, w, gap, refine=refine, with_analytic=False, planes=planes)
    for _ in range(iters):
        z = best["z0"]
        if abs((z - target) / target) < 0.0015:
            break
        dw = max(0.02 * w, 0.01)
        w2 = min(w + dw, MAX_W)
        r2 = solve(st, idx, kind, w2, gap, refine=refine, with_analytic=False, planes=planes)
        slope = (r2["z0"] - z) / (w2 - w)
        if abs(slope) < 1e-6:
            break
        w = max(0.05, min(MAX_W, w - (z - target) / slope))
        best = solve(st, idx, kind, w, gap, refine=refine, with_analytic=False, planes=planes)
    return w, best


def window_fdm(st, idx, kind, target, gap=0.0, planes=None, tol=0.10,
               w0=None, z0=None, refine=1):
    """±tol 阻抗对应的线宽区间（用场求解割线修正，与最终线宽同一口径）。"""
    if w0 is None:
        w0, r = width_fdm(st, idx, kind, target, gap, planes, refine)
        z0 = r["z0"]
    edges = []
    for zt in (target * (1 + tol), target * (1 - tol)):      # 阻抗高→线细；低→线粗
        wa = width_analytic(st, idx, kind, zt, gap, planes)
        if wa is None:
            edges.append(None)
            continue
        za = solve(st, idx, kind, wa, gap, refine=refine, with_analytic=False, planes=planes)["z0"]
        if abs(za - z0) < 1e-6:
            edges.append(wa)
        else:
            edges.append(wa + (zt - za) * (w0 - wa) / (z0 - za))
    return edges[0], edges[1]


def sensitivity(st, idx, kind, w, gap=0.0, planes=None, refine=1, span=0.20):
    base = solve(st, idx, kind, w, gap, refine=refine, with_analytic=False, planes=planes)["z0"]
    rows = []

    def probe(name, build):
        zlo = solve(*build(1 - span), refine=refine, with_analytic=False, planes=planes)["z0"]
        zhi = solve(*build(1 + span), refine=refine, with_analytic=False, planes=planes)["z0"]
        rows.append({
            "param": name,
            "minus": (zlo - base) / base * 100.0,
            "plus": (zhi - base) / base * 100.0,
        })

    probe("线宽 w", lambda k: (st, idx, kind, w * k, gap))

    def scale(k, what):
        # 必须深拷贝 Dielectric，否则会改到原叠层对象、参数被反复放大
        s2 = jlc.Stackup(st.name, st.total_mm, list(st.copper),
                         [[Dielectric(d.t, d.er, d.name) for d in g] for g in st.gaps])
        for g in s2.gaps:
            for d in g:
                if what == "h":
                    d.t *= k
                else:
                    d.er *= k
        return (s2, idx, kind, w, gap)

    probe("介质厚度 h", lambda k: scale(k, "h"))
    probe("介电常数 Dk", lambda k: scale(k, "er"))
    if kind.startswith("diff"):
        probe("线距 s", lambda k: (st, idx, kind, w, gap * k))
    return rows, base


# ---------------------------------------------------------------- 叠层规划
def plan(targets, layers=4, total=1.6, planes=None, prefer_w=0.25, top=6):
    """targets: [{"layer":1,"kind":"microstrip","z":50,"gap":0.15?}, ...]（layer 从 1 起）。"""
    cands = []
    for st in jlc.by_layers(layers, total):
        rows, ok, penalty = [], True, 0.0
        for t in targets:
            idx = t["layer"] - 1
            kind = t["kind"]
            gap = t.get("gap", 0.0)
            if planes and (idx + 1) in planes:
                ok = False
                break
            try:
                sec = make_section(st, idx, kind, 0.25, gap, planes)
            except ValueError:
                ok = False
                break
            if kind.endswith("stripline"):
                sec2 = make_section(st, idx, kind, 0.25, gap, planes)
                if not sec2.above:
                    ok = False
                    break
            w = width_analytic(st, idx, kind, t["z"], gap, planes)
            if w is None or w < MIN_W or w > MAX_W:
                ok = False
                break
            if w < 0.12:
                penalty += (0.12 - w) / 0.12 * 2.0
            penalty += abs(math.log(w / prefer_w))
            rows.append({"layer": t["layer"], "kind": kind, "z": t["z"], "w": w, "gap": gap})
        if ok:
            if st.name == "JLC04161H-7628":
                penalty -= 0.6                      # 常规叠构，交期与成本最优
            cands.append({"stackup": st, "rows": rows, "penalty": penalty})

    cands.sort(key=lambda c: c["penalty"])
    return cands[:top] if top else cands


def achievable(st, idx, kind, gap=0.0, planes=None):
    z_lo = analytic(make_section(st, idx, kind, MAX_W, gap, planes))
    z_hi = analytic(make_section(st, idx, kind, MIN_W, gap, planes))
    return z_lo, z_hi

