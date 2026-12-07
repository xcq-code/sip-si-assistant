"""抖动分解与浴盆曲线：DJ 来自 ISI 仿真，RJ 由用户给，TJ 按高斯尾概率合成。

这不是全波、也不是统计眼图（statistical eye）：它把"确定性抖动"用真实码型过信道算出来，
"随机抖动"当一个输入参数，两者按一阶模型相加。够回答"这条线在 1e-12 下还剩多少眼宽"，
不适合替代带测量的合规报告。
"""
from __future__ import annotations

import math
from statistics import NormalDist

import numpy as np

from . import budget

__all__ = ["analyze", "prbs7", "tj_at_ber"]


def prbs7(n: int = 127) -> np.ndarray:
    """7 位 PRBS，一个周期 127 个码。"""
    reg = np.array([1, 1, 1, 1, 1, 1, 1], dtype=np.int8)
    out = []
    for _ in range(n):
        out.append(int(reg[-1]))
        fb = int(reg[-1] ^ reg[-2])
        reg = np.roll(reg, 1)
        reg[0] = fb
    return np.array(out)


def tj_at_ber(dj_ui: float, rj_ui: float, ber: float) -> float:
    """一阶 TJ：DJ_pp + 2·Q⁻¹(BER)·RJ_rms。"""
    if ber <= 0 or ber > 0.5:
        raise ValueError("BER 要在 (0, 0.5] 之间")
    q = NormalDist().inv_cdf(1.0 - ber)
    return dj_ui + 2.0 * q * rj_ui


def _crossings(y: np.ndarray, n_ui: int, nbits: int,
               shift_ui: float = 0.0) -> tuple[np.ndarray, np.ndarray]:
    """在每两个码的边界附近找 0.5 穿越，返回 (相对理想格点的偏差 UI, 极性)。

    shift_ui 是信道群延迟（UI），不先扣掉它，长线的穿越点会落到别的码边界窗口里。
    """
    dev, pol = [], []
    for k in range(1, nbits - 1):
        c = (k + 1 + shift_ui) * n_ui
        lo, hi = int(c - 0.5 * n_ui), int(c + 0.5 * n_ui)
        lo, hi = max(lo, 1), min(hi, len(y) - 2)
        seg = y[lo:hi] - 0.5
        s = np.sign(seg)
        idx = np.where(s[:-1] * s[1:] < 0)[0]
        if len(idx) == 0:
            continue
        # 取离理想边界最近的那次穿越
        i = lo + idx[np.argmin(np.abs(lo + idx - c))]
        y0, y1 = y[i], y[i + 1]
        frac = (0.5 - y0) / (y1 - y0) if y1 != y0 else 0.0
        dev.append((i + frac) / n_ui - (k + 1 + shift_ui))
        pol.append(1 if y1 > y0 else -1)
    return np.array(dev), np.array(pol)


def analyze(segs: list[dict], rate_gbps: float, rj_ps: float = 0.0,
            ber: float = 1e-12, nbits: int = 127, fmax: float = None,
            xtalk_lin: float = 0.0, h_extra=None) -> dict:
    """返回眼高/眼宽、DJ、RJ、TJ 与浴盆曲线采样点。"""
    fmax = fmax or max(8.0 * rate_gbps, 20.0)
    n = 4097
    f = np.linspace(0.0, fmax * 1e9, n)
    _, s21 = budget.s_params(segs, f, 50.0)
    if h_extra is not None:
        s21 = s21 * (h_extra(f) if callable(h_extra) else h_extra)
    s, dt = budget.step_response(s21, fmax * 1e9)
    ui = 1.0 / (rate_gbps * 1e9)
    n_ui = max(2, int(round(ui / dt)))
    sp = np.concatenate([np.zeros(n_ui), s])
    p = sp[n_ui:] - sp[:-n_ui]

    bits = prbs7(nbits)
    y = np.zeros(len(p) + nbits * n_ui)
    for k, b in enumerate(bits):
        if b:
            y[k * n_ui:k * n_ui + len(p)] += p

    # 信道群延迟：阶跃首次到 0.5 的时刻（以 UI 计），扣掉它再把穿越点归到码边界
    above = np.where(s >= 0.5)[0]
    if len(above) == 0:
        return {"ok": False, "note": "阶跃响应到不了 0.5，眼图已闭合"}
    j = above[0]
    frac = (0.5 - s[j - 1]) / (s[j] - s[j - 1]) if j > 0 and s[j] != s[j - 1] else 0.0
    shift_ui = (j - 1 + frac) * dt / ui

    dev, pol = _crossings(y, n_ui, nbits, shift_ui)
    if len(dev) < 4:
        return {"ok": False, "note": "码型太短或 UI 采样不足，取不到穿越点"}
    center = float(np.median(dev))
    dev = dev - center
    dj = float(np.max(dev) - np.min(dev))
    rj = rj_ps / (ui * 1e12)
    tj = tj_at_ber(dj, rj, ber)

    # 浴盆：采样点偏离眼中心 x UI 时，误码来自抖动超过 (0.5-x)
    xs = np.linspace(0.0, 0.5, 26)
    sigma = max(rj, 1e-6)
    bins = np.linspace(dev.min() - 3 * sigma, dev.max() + 3 * sigma, 25)
    hist, edges = np.histogram(dev, bins=bins, density=False)
    hist = hist / max(hist.sum(), 1)
    mids = 0.5 * (edges[:-1] + edges[1:])
    nd = NormalDist()
    bathtub = []
    for x in xs:
        a = 0.5 - x
        p_err = 0.0
        for wgt, mu in zip(hist, mids):
            z = (a - mu) / sigma
            p_err += wgt * 0.5 * math.erfc(z / math.sqrt(2.0))
        bathtub.append({"offset_ui": float(x), "log10_ber": math.log10(max(p_err, 1e-18))})

    ew = max(0.0, 1.0 - tj) * (1.0 - 2.0 * xtalk_lin)
    ey = budget.eye(s, dt, rate_gbps, xtalk_lin)
    return {
        "ok": True, "ui_ps": ui * 1e12,
        "eye_height": ey["height"], "pda_width_ui": ey["width_ui"],
        "dj_pp_ui": dj, "dj_pp_ps": dj * ui * 1e12,
        "rj_rms_ui": rj, "rj_rms_ps": rj_ps,
        "tj_ui": tj, "tj_ps": tj * ui * 1e12,
        "eye_width_ui": ew, "ber": ber,
        "n_cross": int(len(dev)),
        "bathtub": bathtub,
        "dj_hist": {"bins_ui": mids.tolist(), "weight": hist.tolist()},
        "_wave": y,
        "_n_ui": n_ui,
        "_dev_ui": dev,
    }
