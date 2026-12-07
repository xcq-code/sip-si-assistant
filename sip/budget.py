"""链路预算：把 Ω 换成 dB 和眼高。

做法不是查表，是一条链路一路算下去：
  每段走线 → 单位长度 R/L/C/G（L、C 由场解出的 Z0 与 εeff 反推，R 含趋肤效应，G 含介质损耗）
  → 逐段 ABCD 级联 → S11 / S21（50Ω 端口）
  → IFFT 得冲激响应 → 阶跃响应 → 眼高 = min_t [s(t) − s(t−UI)]

眼高用「长连 0 后接 1」的最坏码型，等价于脉冲响应的峰值；串扰按最坏相位直接压眼高。
"""
from __future__ import annotations

import math
from collections import defaultdict

import numpy as np

from . import engine
from .board import _layer_kind

C0 = 299792458.0
MU0 = 4.0e-7 * math.pi
RHO = 1.72e-8           # 铜电阻率 Ω·m
TAND = 0.020            # FR4 介质损耗角正切（1GHz 量级）


# ---------------------------------------------------------------- 几何：把网络的段串成一条路
def _q(x: float, y: float, tol: float = 0.02) -> tuple:
    return (round(x / tol), round(y / tol))


def order_path(tracks: list[dict]) -> tuple[list[dict], bool]:
    """按端点连接把走线串成一条路径。分叉时走"最直"的那条。

    返回 (路径, 是否为单一连续链)。串不起来就按长度降序拼，并标记 False。
    """
    if len(tracks) <= 1:
        return list(tracks), True

    ends = defaultdict(list)                    # 节点 → [(段号, 端点)]
    for i, t in enumerate(tracks):
        ends[_q(t["x1"], t["y1"])].append((i, 0))
        ends[_q(t["x2"], t["y2"])].append((i, 1))

    used: set[int] = set()
    path: list[dict] = []

    def heading(t, rev):
        x1, y1, x2, y2 = t["x1"], t["y1"], t["x2"], t["y2"]
        return (x1 - x2, y1 - y2) if rev else (x2 - x1, y2 - y1)

    # 起点优先取"只连一段"的端点，这样不会从中间开始
    deg = {k: len(v) for k, v in ends.items()}
    starts = [k for k, d in deg.items() if d == 1] or list(ends)
    if not starts:
        return sorted(tracks, key=lambda t: -math.hypot(t["x2"] - t["x1"], t["y2"] - t["y1"])), False

    node = starts[0]
    prev_dir = None
    while True:
        cand = [(i, e) for i, e in ends[node] if i not in used]
        if not cand:
            break
        if len(cand) > 1 and prev_dir is not None:
            # 分叉：挑方向最接近"继续往前走"的
            def score(c):
                i, e = c
                d = heading(tracks[i], e)
                n = math.hypot(*d) or 1.0
                return (prev_dir[0] * d[0] + prev_dir[1] * d[1]) / n
            cand.sort(key=score, reverse=True)
        i, e = cand[0]
        used.add(i)
        t = tracks[i]
        path.append(t)
        prev_dir = heading(t, 1 - e)
        n = math.hypot(*prev_dir) or 1.0
        prev_dir = (prev_dir[0] / n, prev_dir[1] / n)
        node = _q(t["x2"], t["y2"]) if e == 0 else _q(t["x1"], t["y1"])

    complete = len(path) == len(tracks)
    if not complete:                            # 有没走到的段（网络分叉），按长度降序补在后面
        rest = sorted((t for i, t in enumerate(tracks) if i not in used),
                      key=lambda t: -math.hypot(t["x2"] - t["x1"], t["y2"] - t["y1"]))
        path += rest
    return path, complete


def segments(board, net: str, refine: int = 1) -> list[dict]:
    """该网络按路径排好的段，每段带 z0 / eeff / len / w / t。"""
    tracks = [t for t in board["tracks"] if (t["net"] or "").upper() == net.upper()]
    path, _ = order_path(tracks)
    stack, pos = board["stackup"], board.get("pos") or {}
    cache: dict[tuple, tuple] = {}
    out = []
    for t in path:
        idx = pos.get(t["layer"], t["layer"] - 1)
        kind = _layer_kind(stack, idx)
        key = (t["layer"], round(t["w"], 4))
        if key not in cache:
            try:
                with np.errstate(divide="ignore", invalid="ignore"):
                    r = engine.solve(stack, idx, kind, t["w"], planes=None,
                                     refine=refine, with_analytic=False)
                z, e = r["z0"], r["eeff"]
                cache[key] = (z, e) if (math.isfinite(z) and math.isfinite(e) and z > 0) else (float("nan"), float("nan"))
            except Exception:                                    # noqa: BLE001
                cache[key] = (float("nan"), float("nan"))
        z, e = cache[key]
        out.append({**t, "z0": z, "eeff": e,
                    "len": math.hypot(t["x2"] - t["x1"], t["y2"] - t["y1"]) * 1e-3,   # mm → m
                    "t": stack.copper[idx] if idx < len(stack.copper) else 35e-6})
    return [s for s in out if math.isfinite(s["z0"])]


# ---------------------------------------------------------------- 电学：单位长度参数 + ABCD
def per_length(seg: dict, f: np.ndarray) -> tuple:
    z0, eeff, w, t = seg["z0"], seg["eeff"], max(seg["w"], 1e-5), max(seg["t"], 5e-6)
    v = C0 / math.sqrt(eeff)
    L = z0 / v
    Cc = 1.0 / (z0 * v)
    r_dc = RHO / (w * t)
    r_sk = np.sqrt(np.pi * np.maximum(f, 1.0) * MU0 * RHO) / w
    R = np.hypot(r_dc, r_sk)
    G = 2.0 * np.pi * np.maximum(f, 0.0) * Cc * TAND
    wf = 2.0 * np.pi * np.maximum(f, 1e-9)
    gamma = np.sqrt((R + 1j * wf * L) * (G + 1j * wf * Cc))
    zc = np.sqrt((R + 1j * wf * L) / (G + 1j * wf * Cc))
    return gamma, zc


def s_params(segs: list[dict], freqs: np.ndarray, zref: float = 50.0) -> tuple:
    """逐段 ABCD 级联 → (S11, S21)，端口阻抗 zref。"""
    A = np.ones_like(freqs, dtype=complex)
    B = np.zeros_like(freqs, dtype=complex)
    C = np.zeros_like(freqs, dtype=complex)
    D = np.ones_like(freqs, dtype=complex)
    for s in segs:
        g, zc = per_length(s, freqs)
        gl = g * s["len"]
        ch, sh = np.cosh(gl), np.sinh(gl)
        a, b, c, d = ch, zc * sh, sh / zc, ch
        A, B, C, D = A * a + B * c, A * b + B * d, C * a + D * c, C * b + D * d
    den = A + B / zref + C * zref + D
    return (A + B / zref - C * zref - D) / den, 2.0 / den


def total_length(segs: list[dict]) -> float:
    return sum(s["len"] for s in segs)


def mean_z(segs: list[dict]) -> float:
    tot = total_length(segs) or 1.0
    return sum(s["z0"] * s["len"] for s in segs) / tot


# ---------------------------------------------------------------- 时域：眼高
def step_response(s21: np.ndarray, fmax: float, taper: float = 0.15) -> tuple:
    """由 S21 采样序列反变换得阶跃响应。s21 长度 N（f=0..fmax），返回 (s, dt)。

    频带末端加余弦滚降：直接截断会在时域留下 ~0.3% 的振铃，逐符号取绝对值累加后
    会虚报 20% 以上的眼闭（这是截断伪影，不是信道特性）。
    """
    n = len(s21)
    if taper > 0:
        k = int(n * (1.0 - taper))
        m = n - k
        win = np.ones(n)
        win[k:] = 0.5 * (1.0 + np.cos(np.pi * np.arange(m) / m))
        s21 = s21 * win
    h = np.fft.irfft(s21, n=2 * (n - 1))
    df = fmax / (n - 1)
    dt = 1.0 / (2 * (n - 1) * df)
    # H(f) 是连续谱，irfft 出来的 h[n] 已经是「乘过 dt」的采样：Σ irfft = ∫h dt = 阶跃
    s = np.cumsum(h)
    s = s / s[-1] if s[-1] != 0 else s
    return s, dt


def eye(s: np.ndarray, dt: float, rate_gbps: float, xtalk_lin: float = 0.0,
        phases: int = 64, thresh: float = 0.5, span: int = 80) -> dict:
    """眼高/眼宽：最坏码型峰值失真（peak distortion analysis）。

    脉冲响应 p(t)=s(t)−s(t−UI)；在相位 t0 处的张开量
        opening(t0) = p(t0) − Σ_{k≠0} |p(t0−kT)|
    眼高取 opening 在 UI 内的最大值（最佳采样相位），眼宽取 opening ≥ 0.5×眼高 的相位占比。
    s 为归一到 0..1 的阶跃响应。
    """
    ui = 1.0 / (rate_gbps * 1e9)
    n = int(round(ui / dt))
    if n < 1 or len(s) < 8 * n:
        return {"height": float("nan"), "height_peak": float("nan"), "width_ui": float("nan")}
    # t<0 时阶跃响应为 0，补一段零再取样，避免负索引把首点当成"前一拍"
    pad = 4 * n
    sp = np.concatenate([np.zeros(pad), s])
    edge = pad + int(np.searchsorted(s, 0.5))
    idx = edge + (np.arange(phases) * (n / phases)).astype(int)
    lim = len(sp) - 1
    p0 = sp[idx] - sp[idx - n]
    isi = np.zeros_like(p0, dtype=float)
    for k in range(1, span + 1):
        fwd = np.abs(sp[np.minimum(idx + k * n, lim)] - sp[np.minimum(idx + (k - 1) * n, lim)])
        bwd = np.abs(sp[np.maximum(idx - k * n, 0)] - sp[np.maximum(idx - (k + 1) * n, 0)])
        isi += np.where(fwd > 1e-4, fwd, 0.0) + np.where(bwd > 1e-4, bwd, 0.0)
    opening = p0 - isi
    h = float(np.max(opening))
    if not math.isfinite(h):
        return {"height": float("nan"), "height_peak": float("nan"), "width_ui": float("nan")}
    wide = float(np.sum(opening >= thresh * h)) / phases if h > 0 else 0.0
    return {"height": h - 2.0 * xtalk_lin, "height_peak": float(np.max(p0)), "width_ui": wide}


def analyze(board, net: str, rate_gbps: float, fmax: float = None,
            refine: int = 1, xtalk_lin: float = 0.0, zref: float = 50.0,
            h_extra=None) -> dict:
    segs = segments(board, net, refine=refine)
    if not segs:
        return {"net": net, "error": "没有这个网络的走线"}
    fmax = fmax or max(5.0 * rate_gbps, 10.0)
    n = 2049
    f = np.linspace(0.0, fmax * 1e9, n)
    s11, s21 = s_params(segs, f, zref)
    if h_extra is not None:
        s21 = s21 * (h_extra(f) if callable(h_extra) else h_extra)
    s, dt = step_response(s21, fmax * 1e9)
    ey = eye(s, dt, rate_gbps, xtalk_lin)
    iq = int(round(0.5 * rate_gbps * 1e9 / (f[-1] / (n - 1))))
    il = -20.0 * math.log10(abs(s21[iq]) + 1e-12)
    return {
        "net": net, "len_mm": total_length(segs) * 1e3, "n_seg": len(segs),
        "z_mean": mean_z(segs), "z_min": min(x["z0"] for x in segs),
        "z_max": max(x["z0"] for x in segs),
        "s11_db": 20.0 * math.log10(np.max(np.abs(s11)) + 1e-12),
        "s11_nyq_db": 20.0 * math.log10(abs(s11[iq]) + 1e-12),
        "il_nyq_db": il,
        "eye": ey["height"], "eye_peak": ey["height_peak"], "eye_width_ui": ey["width_ui"],
        "rate_gbps": rate_gbps, "_s": s, "_dt": dt,
    }


# ---------------------------------------------------------------- 扫参：阻抗偏差 → 眼高
def sweep_z(board, net: str, rate_gbps: float, devs=None, **kw) -> list[dict]:
    """把整条链路阻抗整体缩放，看眼高/回损怎么走——回答"±10% 到底值多少钱"。"""
    segs = segments(board, net, kw.get("refine", 1))
    if not segs:
        return []
    devs = devs if devs is not None else [i / 100.0 for i in range(-40, 41, 5)]
    base = mean_z(segs)
    out = []
    for d in devs:
        scaled = [{**s, "z0": s["z0"] * (1 + d)} for s in segs]
        r = analyze_segs(scaled, rate_gbps, xtalk_lin=kw.get("xtalk_lin", 0.0))
        out.append({"dev": d, "z": base * (1 + d), **r})
    return out


def analyze_segs(segs: list[dict], rate_gbps: float, fmax: float = None,
                 xtalk_lin: float = 0.0, zref: float = 50.0) -> dict:
    fmax = fmax or max(5.0 * rate_gbps, 10.0)
    n = 2049
    f = np.linspace(0.0, fmax * 1e9, n)
    s11, s21 = s_params(segs, f, zref)
    s, dt = step_response(s21, fmax * 1e9)
    ey = eye(s, dt, rate_gbps, xtalk_lin)
    iq = int(round(0.5 * rate_gbps * 1e9 / (f[-1] / (n - 1))))
    return {
        "s11_db": 20.0 * math.log10(np.max(np.abs(s11)) + 1e-12),
        "s11_nyq_db": 20.0 * math.log10(abs(s11[iq]) + 1e-12),
        "il_nyq_db": -20.0 * math.log10(abs(s21[iq]) + 1e-12),
        "eye": ey["height"], "eye_width_ui": ey["width_ui"],
    }

# ---------------------------------------------------------------- 眼图波形（给画图用）
def traces(segs: list[dict], rate_gbps: float, zref: float = 50.0,
           nbits: int = 160, seed: int = 7, fmax: float = None) -> dict:
    """随机码型叠加脉冲响应，折成 2 UI 的波形，用来画眼图。"""
    fmax = fmax or max(10.0 * rate_gbps, 20.0)   # 画图用的带宽给宽一点，时间分辨率更细
    n = 4097
    f = np.linspace(0.0, fmax * 1e9, n)
    _, s21 = s_params(segs, f, zref)
    s, dt = step_response(s21, fmax * 1e9)
    ui = 1.0 / (rate_gbps * 1e9)
    n_ui = max(int(round(ui / dt)), 2)
    sp = np.concatenate([np.zeros(n_ui), s])
    p = sp[n_ui:] - sp[:-n_ui]                            # p(t) = s(t) − s(t−UI)
    rng = np.random.default_rng(seed)
    bits = rng.integers(0, 2, nbits)
    y = np.zeros(len(p) + nbits * n_ui)
    for k, b in enumerate(bits):
        if b:
            y[k * n_ui:k * n_ui + len(p)] += p
    out = []
    for i in range(2, nbits - 2):
        seg = y[i * n_ui:i * n_ui + 2 * n_ui]
        if len(seg) == 2 * n_ui:
            out.append(seg)
    return {"traces": np.array(out), "n_ui": n_ui, "dt": dt}


def sweep_width(board, net: str, rate_gbps: float, widths_um=None,
                zref: float = 50.0, refine: int = 1) -> list[dict]:
    """把整条线按不同线宽重画（同一层、同一截面类型），看阻抗和眼高怎么变。"""
    segs = segments(board, net, refine=refine)
    if not segs:
        return []
    st, pos = board["stackup"], board.get("pos") or {}
    ref = max(segs, key=lambda s: s["len"])
    idx = pos.get(ref["layer"], ref["layer"] - 1)
    kind = _layer_kind(st, idx)
    w0 = ref["w"] * 1e3                                   # mm → µm
    if widths_um is None:
        widths_um = [max(w0 * (1 + d), 50.0) for d in
                     (-0.65, -0.5, -0.35, -0.2, -0.1, 0.0, 0.15, 0.4, 0.9, 1.6, 2.5)]
    tot = total_length(segs)
    out = []
    for wmm in widths_um:
        try:
            with np.errstate(divide="ignore", invalid="ignore"):
                r = engine.solve(st, idx, kind, wmm * 1e-3, planes=None, refine=refine,
                                 with_analytic=False)
            z = r["z0"]
        except Exception:                                    # noqa: BLE001
            continue
        if not math.isfinite(z):
            continue
        scaled = [{**s, "z0": z, "len": s["len"]} for s in segs]
        res = analyze_segs(scaled, rate_gbps, zref=zref)
        out.append({"w_um": wmm, "w_mm": wmm * 1e-3, "z": z, "len_mm": tot * 1e3,
                    "w_dev": wmm / w0 - 1.0, **res})
    return out


def max_rate(board, net: str, eye_min: float = 0.75, lo: float = 0.1,
             hi: float = 12.0, refine: int = 1, iters: int = 14) -> float:
    """二分找「眼高刚好掉到 eye_min」的速率（Gb/s）。

    上限默认 12Gb/s：准静态 TEM 模型在更高频段不再可信，跑到头就返回上限。
    """
    segs = segments(board, net, refine=refine)
    if not segs:
        return float("nan")
    def ok(r):
        return analyze_segs(segs, r)["eye"] >= eye_min
    if not ok(lo):
        return lo
    if ok(hi):
        return hi
    a, b = lo, hi
    for _ in range(iters):
        m = 0.5 * (a + b)
        a, b = (m, b) if ok(m) else (a, m)
    return a
