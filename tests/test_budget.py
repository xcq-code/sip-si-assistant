"""链路预算的校验：解析对拍 + 时域仿真对照。"""
from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sip import budget as B  # noqa: E402


def seg(l_mm, z=50.0, eeff=4.0, w=0.25e-3, t=35e-6):
    return {"z0": z, "eeff": eeff, "len": l_mm * 1e-3, "w": w, "t": t}


def test_analytic():
    """插损对解析式 2αl 的偏差 < 1%。"""
    f = np.linspace(0, 25e9, 2049)
    s11, s21 = B.s_params([seg(100)], f)
    g, _ = B.per_length(seg(100), f)
    for i in (100, 1000, 2000):
        got = -20 * math.log10(abs(s21[i]))
        want = 8.686 * g.real[i] * 0.1
        assert abs(got - want) / want < 0.01, f"f={f[i]/1e9:.1f}GHz {got:.4f} vs {want:.4f}"
    worst = 20 * math.log10(np.max(np.abs(s11)) + 1e-12)
    assert worst < -35, f"理想线 S11 只有 {worst:.1f}dB"
    print(f"  插损对解析：偏差 <1%；理想线 S11 {worst:.1f}dB")


def test_monotonic():
    """线越长眼高越低。"""
    eyes = [B.analyze_segs([seg(L)], 5.0)["eye"] for L in (50, 200, 400)]
    assert eyes[0] > eyes[1] > eyes[2], eyes
    assert eyes[0] > 0.9 and eyes[2] < 0.6, eyes
    print(f"  长度 50/200/400mm → 眼高 {eyes[0]:.3f} / {eyes[1]:.3f} / {eyes[2]:.3f}")


def test_peak_at_50():
    """阻抗偏离 50Ω 会掉眼高，且不对称：欠阻抗（线更宽、电容更大）比过阻抗更伤。"""
    rows = {d: B.analyze_segs([seg(200, z=50 * (1 + d))], 5.0)["eye"]
            for d in (-0.3, -0.15, 0.0, 0.15, 0.3)}
    base = rows[0.0]
    best = max(rows, key=rows.get)
    assert abs(best) <= 0.2, f"最优点偏离 50Ω 太多：{best:+.2f}"
    assert rows[-0.3] < base - 0.05, "欠阻抗应明显掉眼高"
    assert rows[0.3] < base + 0.02, "过阻抗不应带来大幅提升"
    assert rows[-0.3] < rows[0.3] - 0.05, "欠阻抗应比过阻抗更伤"
    print("  阻抗 -30/-15/0/+15/+30% → 眼高 "
          + " / ".join(f"{rows[d]:.3f}" for d in (-0.3, -0.15, 0.0, 0.15, 0.3))
          + f"（峰值在 {best*100:+.0f}%）")


def sim_eye(segs, rate_gbps, nbits=4000, seed=11, fmax=None):
    """时域叠加随机码型，直接量眼高（与 PDA 完全独立的算法）。"""
    fmax = fmax or max(5.0 * rate_gbps, 10.0)
    n = 2049
    f = np.linspace(0.0, fmax * 1e9, n)
    _, s21 = B.s_params(segs, f)
    s, dt = B.step_response(s21, fmax * 1e9)
    ui = 1.0 / (rate_gbps * 1e9)
    n_ui = max(int(round(ui / dt)), 2)
    sp = np.concatenate([np.zeros(n_ui), s])
    p = sp[n_ui:] - sp[:-n_ui]
    rng = np.random.default_rng(seed)
    bits = rng.integers(0, 2, nbits)
    up = np.zeros(nbits * n_ui)
    up[::n_ui] = bits
    y = np.convolve(up, p)[:len(up)]
    tpk = int(np.argmax(p))                  # 采样点落在脉冲峰上（含线延迟）
    vals = y[tpk::n_ui][:nbits - 4]
    a = bits[:len(vals)]
    hi = vals[a == 1].min()
    lo = vals[a == 0].max()
    return hi - lo


def test_pda_vs_sim():
    """频域 PDA 与时域随机码型仿真一致（差 <0.06，且 PDA 略保守）。"""
    for L in (120, 300):
        s = [seg(L)]
        pda = B.analyze_segs(s, 5.0)["eye"]
        sim = sim_eye(s, 5.0)
        assert pda - sim < 0.06, f"PDA {pda:.3f} 比仿真 {sim:.3f} 乐观太多"
        assert pda >= sim - 0.03, f"PDA {pda:.3f} 比仿真 {sim:.3f} 还悲观"
        print(f"  {L}mm：PDA {pda:.3f} vs 4000 位时域仿真 {sim:.3f}")


def test_xtalk():
    """串扰直接压眼高，且随幅度线性。"""
    a = B.analyze_segs([seg(200)], 5.0)["eye"]
    b = B.analyze_segs([seg(200)], 5.0, xtalk_lin=0.05)["eye"]
    assert abs((a - b) - 0.10) < 1e-6, (a, b)
    print(f"  串扰 5% 幅度 → 眼高 {a:.3f} → {b:.3f}")


if __name__ == "__main__":
    test_analytic()
    test_monotonic()
    test_peak_at_50()
    test_pda_vs_sim()
    test_xtalk()
    print("OK")
