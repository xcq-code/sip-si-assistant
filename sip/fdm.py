"""二维准静态场求解器（有限体积 / 非均匀网格 / 共轭梯度）。

求解 ∇·(εr∇φ)=0，通过导体表面电荷积分提取单位长度电容，
再用 Z0 = 1/(c0*sqrt(C*C_air)) 得到特性阻抗（TEM 准静态近似）。

支持：微带、对称带状线、差分微带（奇模）、差分带状线（奇模）、共形防焊层、铜厚。
"""
from __future__ import annotations

import time
import numpy as np

from .core import C0, EPS0, Section

try:                                    # 有 scipy 就直接解，没有就退回 CG
    from scipy.sparse import coo_matrix
    from scipy.sparse.linalg import spsolve

    _HAS_SCIPY = True
except Exception:                       # noqa: BLE001
    _HAS_SCIPY = False

__all__ = ["solve_section", "solve_z0"]



# ------------------------------------------------------------------ 网格
def _core_nodes(segments):
    """segments: [(length, ncells)] -> 从 0 开始的节点数组。"""
    nodes = [0.0]
    for L, n in segments:
        n = max(1, int(n))
        for _ in range(n):
            nodes.append(nodes[-1] + L / n)
    return np.array(nodes)


def _expand(nodes, target, ratio=1.22):
    """从 nodes[-1] 继续向正方向几何扩张，并把最后一个节点精确落在 target。

    最后一步如果按比例冲过头，外边界距离就会随网格密度变化，
    收敛曲线会出现“偶数次 refine 偏低”的假振荡（0.15/0.20 那组见过 0.7%）。
    """
    out = list(nodes)
    d = nodes[-1] - nodes[-2] if len(nodes) > 1 else max(target * 1e-3, 1e-4)
    while out[-1] < target:
        d *= ratio
        out.append(out[-1] + d)
    out[-1] = target
    return np.array(out)


def _harmonic(a, b):
    s = a + b
    return np.where(s > 0, 2.0 * a * b / np.where(s > 0, s, 1.0), 0.0)


# ------------------------------------------------------------------ 组装
def _assemble(nodes_x, nodes_y, er):
    """返回 (aE,aW,aN,aS,aP)，索引 [j,i]，i 沿 x，j 沿 y。"""
    dx = np.diff(nodes_x)
    dy = np.diff(nodes_y)
    ny, nx = er.shape

    dx_cv = np.empty(nx)
    dx_cv[1:-1] = 0.5 * (dx[:-1] + dx[1:])
    dx_cv[0] = 0.5 * dx[0]
    dx_cv[-1] = 0.5 * dx[-1]

    dy_cv = np.empty(ny)
    dy_cv[1:-1] = 0.5 * (dy[:-1] + dy[1:])
    dy_cv[0] = 0.5 * dy[0]
    dy_cv[-1] = 0.5 * dy[-1]

    aE = np.zeros((ny, nx))
    aW = np.zeros((ny, nx))
    aN = np.zeros((ny, nx))
    aS = np.zeros((ny, nx))

    # 水平面：节点 i 与 i+1 之间
    ef = _harmonic(er[:, :-1], er[:, 1:])
    aE[:, :-1] = ef * dy_cv[:, None] / dx[None, :]
    aW[:, 1:] = aE[:, :-1]

    # 垂直面：节点 j 与 j+1 之间
    ef = _harmonic(er[:-1, :], er[1:, :])
    aN[:-1, :] = ef * dx_cv[None, :] / dy[:, None]
    aS[1:, :] = aN[:-1, :]

    aP = aE + aW + aN + aS
    return aE, aW, aN, aS, aP


def _apply(aE, aW, aN, aS, aP, phi):
    out = aP * phi
    out[:, :-1] -= aE[:, :-1] * phi[:, 1:]
    out[:, 1:] -= aW[:, 1:] * phi[:, :-1]
    out[:-1, :] -= aN[:-1, :] * phi[1:, :]
    out[1:, :] -= aS[1:, :] * phi[:-1, :]
    return out


def _cg(coef, fixed, phi, tol=1e-9, maxit=20000):
    aE, aW, aN, aS, aP = coef
    free = ~fixed
    r = -_apply(aE, aW, aN, aS, aP, phi)
    r[fixed] = 0.0
    z = np.where(free, r / np.maximum(aP, 1e-30), 0.0)
    p = z.copy()
    rz = float((r * z).sum())
    rz0 = max(abs(rz), 1e-300)
    it = 0
    for it in range(1, maxit + 1):
        ap = _apply(aE, aW, aN, aS, aP, p)
        ap[fixed] = 0.0
        denom = float((p * ap).sum())
        if denom == 0.0:
            break
        alpha = rz / denom
        phi = phi + alpha * p
        r = r - alpha * ap
        if np.abs(r).max() < tol:
            break
        z = np.where(free, r / np.maximum(aP, 1e-30), 0.0)
        rz_new = float((r * z).sum())
        p = z + (rz_new / rz) * p
        rz = rz_new
    return phi, it


def _direct(coef, fixed, phi):
    """稀疏直接解（scipy）。固定节点消元后只剩自由节点，比 CG 稳得多。"""
    aE, aW, aN, aS, aP = coef
    ny, nx = aP.shape
    free = ~fixed
    nf = int(free.sum())
    if nf == 0:
        return phi, 0
    uid = np.full((ny, nx), -1, dtype=np.int64)
    uid[free] = np.arange(nf, dtype=np.int64)

    rows, cols, vals = [], [], []
    b = np.zeros(nf)

    def link(py, px, qy, qx, c):
        qfree = free[qy, qx]
        p = uid[py, px]
        # 自由-自由：进矩阵
        rows.append(p[qfree])
        cols.append(uid[qy[qfree], qx[qfree]])
        vals.append(-c[qfree])
        # 自由-固定：进右端
        if (~qfree).any():
            pfix = p[~qfree]
            b[pfix] += c[~qfree] * phi[qy[~qfree], qx[~qfree]]

    py, px = np.nonzero(free[:, :-1])
    link(py, px, py, px + 1, aE[py, px])
    py, px = np.nonzero(free[:, 1:])
    link(py, px + 1, py, px, aW[py, px + 1])
    py, px = np.nonzero(free[:-1, :])
    link(py, px, py + 1, px, aN[py, px])
    py, px = np.nonzero(free[1:, :])
    link(py + 1, px, py, px, aS[py + 1, px])

    rows.append(np.arange(nf))
    cols.append(np.arange(nf))
    vals.append(aP[free])
    A = coo_matrix((np.concatenate(vals), (np.concatenate(rows), np.concatenate(cols))),
                   shape=(nf, nf)).tocsc()
    x = spsolve(A, b)
    out = phi.copy()
    out[free] = x
    return out, 0


def _linear(coef, fixed, phi, use_direct=True):
    if use_direct and _HAS_SCIPY and int((~fixed).sum()) > 4000:
        return _direct(coef, fixed, phi)
    return _cg(coef, fixed, phi)


# ------------------------------------------------------------------ 几何
def _er_at(y, layers, y0):
    """分层介质：y 处（相对 y0）的介电常数。"""
    acc = y0
    for d in layers:
        if y <= acc + d.t + 1e-12:
            return d.er
        acc += d.t
    return layers[-1].er if layers else 1.0


def _build(sec: Section, nw: int, ny_core: int):
    """构建网格、介电常数分布、导体掩码。"""
    w = sec.trace.w
    t = max(sec.trace.t, 1e-4)
    hb = sec.h_below()
    ha = sec.h_above()
    is_diff = sec.kind.startswith("diff")
    is_strip = sec.kind.endswith("stripline")

    half = w / 2.0
    x_end = (sec.gap + w) if is_diff else half          # 核心区右边界
    x_max = 14.0 * (x_end + hb + t)

    # x 网格：核心区细分，之后几何扩张
    if is_diff:
        # 线距和线宽用同一个目标单元尺寸，否则每次 refine 的网格拓扑都在变，
        # 收敛曲线会上下跳（0.127mm 线宽 / 0.1mm 介质那组就是这么跳的）
        ng = max(2, int(round((sec.gap / 2.0) / (w / nw))))
        segs = [(sec.gap / 2.0, ng), (w, nw)]
    else:
        segs = [(half, nw // 2)]
    nodes_x = _expand(_core_nodes(segs), x_max)

    # y 网格
    n_h = max(8, ny_core)
    # 铜厚方向的网格跟着横向单元走：铜厚只有 1µm 时不该切 40 层，
    # 否则单元长宽比能到 50:1，解会随 refine 抖
    n_t = max(2, min(max(2, ny_core // 6), int(round(t / max(w / nw, 1e-6)))))
    if is_strip:
        n_a = max(8, int(ny_core * ha / max(hb, 1e-6)))
        nodes_y = _core_nodes([(hb, n_h), (t, n_t), (ha, n_a)])
        y_top = nodes_y[-1]
        plane_top = True
    else:
        nodes_y = _core_nodes([(hb, n_h), (t, n_t)])
        top0 = nodes_y[-1]
        nodes_y = _expand(nodes_y, top0 + 20.0 * (hb + t))
        y_top = nodes_y[-1]
        plane_top = False

    nx, ny = len(nodes_x), len(nodes_y)
    X, Y = np.meshgrid(nodes_x, nodes_y)

    # 介电常数分布
    er = np.ones((ny, nx))
    if is_strip:
        for j in range(ny):
            y = nodes_y[j]
            if y < hb:
                er[j, :] = _er_at(y, sec.below, 0.0)
            elif y > hb + t:
                er[j, :] = _er_at(y - hb - t, sec.above or [], 0.0)
    else:
        sub = sec.below[0] if sec.below else None
        for j in range(ny):
            y = nodes_y[j]
            if y < hb:
                er[j, :] = _er_at(y, sec.below, 0.0)
            elif y <= hb + t + 1e-12:
                er[j, :] = 1.0                     # 走线本体（被导体覆盖）
            elif sub is not None and y < hb + sec.mask_c1:
                er[j, :] = sec.mask_er            # 基材面防焊 C1
            elif y < hb + t + sec.mask_c2:
                er[j, :] = sec.mask_er            # 铜面防焊 C2
            else:
                er[j, :] = 1.0

    # 导体掩码
    fixed = np.zeros((ny, nx), dtype=bool)
    phi = np.zeros((ny, nx))
    fixed[0, :] = True                              # 下参考面
    if plane_top:
        fixed[-1, :] = True                         # 上参考面

    if is_diff:
        wy = w - sec.taper * np.clip((Y - hb) / t, 0.0, 1.0)
        in_trace = (X >= sec.gap / 2.0 - 1e-9) & (X <= sec.gap / 2.0 + wy + 1e-9) & (Y >= hb - 1e-9) & (Y <= hb + t + 1e-9)
        if getattr(sec, "wall", "odd") == "even":
            # 偶模：对称面是磁壁（法向场为零）。左边界不固定、也不置零，
            # 有限体积在边界上没有西侧通量，天然就是零法向导数。
            v_sig = 1.0
        else:
            v_sig = 0.5
            fixed[:, 0] = True                      # 奇模对称面 φ=0
            phi[:, 0] = 0.0
    else:
        wy = w - sec.taper * np.clip((Y - hb) / t, 0.0, 1.0)
        in_trace = (X >= -1e-9) & (X <= wy / 2.0 + 1e-9) & (Y >= hb - 1e-9) & (Y <= hb + t + 1e-9)
        v_sig = 1.0

    fixed |= in_trace
    phi[in_trace] = v_sig
    return nodes_x, nodes_y, er, fixed, phi, in_trace


# ------------------------------------------------------------------ 求解
CELLS_ACROSS_T = 6              # 铜厚方向至少压 6 层网格
AUTO_NODE_BUDGET = 120_000      # auto 单截面网格上限
AUTO_MAX_LEVEL = 6


def _base_grid(w: float, hb: float):
    nw = int(np.clip(round(w / max(min(w, hb) / 40.0, 1e-4)), 24, 96))
    ny = int(np.clip(round(hb / max(min(w, hb) / 40.0, 1e-4)), 24, 120))
    return max(nw, 24), max(ny, 24)


def auto_refine(sec: Section) -> int:
    """按"铜厚方向上至少 6 层网格"选加密级数（节点预算封顶）。

    网格误差的主项不在线宽方向，而在厚度方向：1oz 铜 35µm 落在 0.1~1mm 介质里，
    refine=1 时常常只占 1~2 层网格，台阶化会把 Z0 抬高 1~2.5%。所以判据用
    "几层网格跨过铜厚"，而不是固定级数或节点数——对微带（hb 小、t/hb 大）自动
    保持 refine=1，对厚介质里的窄线才加密。
    """
    w = sec.trace.w
    hb = sec.h_below()
    t = max(abs(sec.trace.t), 1e-3)
    nw, ny = _base_grid(w, hb)
    need_ny = int(np.ceil(CELLS_ACROSS_T * hb / t))
    lv = int(np.clip(np.ceil(need_ny / ny), 1, AUTO_MAX_LEVEL))
    while lv > 1 and (nw * lv) * (ny * lv) > AUTO_NODE_BUDGET:
        lv -= 1
    return lv


def solve_section(sec: Section, nw: int | None = None, refine: int | str = 1, tol: float = 1e-10,
                  use_cache: bool = True):
    """求解一个截面，返回 dict(z0, c, c_air, iters, nodes, ms)。

    refine 可取整数级数，也可取 "auto"（按铜厚自动定级，见 auto_refine）。
    结果会写进 sip.cache 的磁盘缓存；命中时 ms=0、cached=True。
    """
    from . import cache

    if isinstance(refine, str):
        if refine.lower() != "auto":
            raise ValueError(f"refine 只接受整数或 'auto'，收到 {refine!r}")
        refine = auto_refine(sec)
    key = cache.key_of(sec, refine) if (use_cache and cache.enabled()) else None
    if key:
        hit = cache.get(key)
        if hit:
            return {
                "z0": hit["z0"], "c": hit["c"], "c_air": hit["c_air"],
                "iters": hit["iters"], "nodes": hit["nodes"], "ms": 0.0,
                "eeff": hit["eeff"], "cached": True,
            }
    w = sec.trace.w
    hb = sec.h_below()
    if nw is None:
        nw = int(np.clip(round(w / max(min(w, hb) / 40.0, 1e-4)), 24, 96))
        nw = max(nw, 24)
    nw *= refine
    ny_core = int(np.clip(round(hb / max(min(w, hb) / 40.0, 1e-4)), 24, 120))
    ny_core = max(ny_core, 24) * refine

    t0 = time.perf_counter()
    nodes_x, nodes_y, er, fixed, phi, trace_mask = _build(sec, nw, ny_core)
    coef = _assemble(nodes_x, nodes_y, er)
    phi, it1 = _linear(coef, fixed, phi.copy())

    # 空气填充对照
    er_air = np.where(trace_mask, 1.0, 1.0)
    coef_air = _assemble(nodes_x, nodes_y, er_air)
    phi_air, it2 = _linear(coef_air, fixed, phi.copy())

    aE, aW, aN, aS, aP = coef
    q = float(_apply(aE, aW, aN, aS, aP, phi)[trace_mask].sum())
    q_air = float(_apply(*coef_air, phi_air)[trace_mask].sum())
    # 半域 → 乘 2：单端线半域只含半根线，需还原；
    # 差分奇模半域已含完整正极走线，不能再乘 2
    sym = 1.0 if sec.kind.startswith("diff") else 2.0
    c = q * EPS0 * sym
    c_air = q_air * EPS0 * sym

    if sec.kind.startswith("diff"):
        v = 1.0 if getattr(sec, "wall", "odd") == "even" else 0.5
    else:
        v = 1.0
    c /= v
    c_air /= v

    z0 = 1.0 / (C0 * np.sqrt(c * c_air))
    ms = (time.perf_counter() - t0) * 1e3
    if sec.kind.startswith("diff") and getattr(sec, "wall", "odd") != "even":
        z0 *= 2.0                                    # Zdiff = 2*Z0_odd；偶模要的是 Z0_even，不乘
    out = {
        "z0": float(z0),
        "c": float(c),
        "c_air": float(c_air),
        "iters": (it1 + it2),
        "nodes": (len(nodes_x) * len(nodes_y)),
        "ms": ms,
        "eeff": float(c / c_air) if c_air else float("nan"),
    }
    if key:
        cache.put(key, out)
    return out
    return out


def solve_z0(sec: Section, refine: int = 1):
    """便捷入口：返回阻抗数值。"""
    return solve_section(sec, refine=refine)["z0"]
