"""高速协议判据表：把"能跑多少"变成"合不合规范"。

数值取各规范里最常被引用的工程判据（目标阻抗、回损门限、插损预算），
不是规范原文，够用来判"这条线该不该返工"，不够用来做认证。
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Proto:
    key: str
    name: str
    rate: float                 # Gb/s（每 lane 的速率，不是 GT/s 的编码前速率）
    z: float                    # 目标阻抗 Ω
    z_tol: float                # 阻抗容差（相对）
    s11_max: float              # 回损门限 dB（负数）
    il_max: float               # 插损预算 dB @ Nyquist
    eye_min: float              # 眼高判据（相对满幅）
    mode: str = "se"            # se / diff
    note: str = ""


PROTOCOLS: dict[str, Proto] = {p.key: p for p in [
    Proto("pcie1", "PCIe 1.x", 2.5, 100, 0.10, -10.0, 4.0, 0.70, "diff", "2.5GT/s，8b/10b"),
    Proto("pcie2", "PCIe 2.x", 5.0, 100, 0.10, -10.0, 6.0, 0.70, "diff", "5GT/s，8b/10b"),
    Proto("pcie3", "PCIe 3.x", 8.0, 100, 0.10, -10.0, 8.0, 0.65, "diff", "8GT/s，128b/130b"),
    Proto("usb2", "USB 2.0 HS", 0.48, 45, 0.15, -12.0, 2.0, 0.70, "diff", "480Mb/s"),
    Proto("usb3", "USB 3.x", 5.0, 45, 0.10, -10.0, 6.0, 0.65, "diff", "5Gb/s，8b/10b"),
    Proto("hdmi14", "HDMI 1.4", 3.4, 50, 0.10, -10.0, 6.0, 0.70, "diff", "TMDS 3.4Gb/s/lane"),
    Proto("hdmi20", "HDMI 2.0", 6.0, 50, 0.10, -10.0, 8.0, 0.65, "diff", "TMDS 6Gb/s/lane"),
    Proto("mipi", "MIPI D-PHY", 2.5, 50, 0.10, -10.0, 5.0, 0.70, "diff", "2.5Gb/s/lane"),
    Proto("sata3", "SATA 3.0", 6.0, 50, 0.10, -10.0, 8.0, 0.65, "diff", "6Gb/s"),
    Proto("ddr4", "DDR4-2400", 1.2, 40, 0.15, -12.0, 3.0, 0.60, "se", "单端，按数据速率算"),
    Proto("rgmii", "RGMII", 1.0, 50, 0.15, -12.0, 2.0, 0.70, "se", "千兆以太 MAC-PHY"),
    Proto("sdio", "SDIO 200MHz", 0.2, 50, 0.20, -12.0, 1.0, 0.70, "se", "SDR104"),
]}


def get(key: str) -> Proto:
    k = key.strip().lower()
    if k not in PROTOCOLS:
        raise KeyError(f"未知协议 {key}，可选：{', '.join(sorted(PROTOCOLS))}")
    return PROTOCOLS[k]


def judge(p: Proto, m: dict, is_diff_net: bool = False, zdiff: dict | None = None) -> list[dict]:
    """m 是 budget.analyze 的结果；zdiff 是 diff.solve 的结果（有就按差分判阻抗）。"""
    rows = []

    if p.mode == "diff":
        lo, hi = p.z * (1 - p.z_tol), p.z * (1 + p.z_tol)
        if zdiff:
            z = zdiff["z_diff"]
            ok = lo <= z <= hi
            why = "" if ok else f"偏 {(z - p.z) / p.z * 100:+.0f}%"
            if not zdiff.get("converged", True):
                why = (why + "；" if why else "") + f"网格极差 {zdiff['delta_pct']:.1f}%，结果带不确定度"
            rows.append({"item": "阻抗", "want": f"{lo:.0f}~{hi:.0f}Ω（差分）",
                         "got": f"{z:.1f}Ω 差分", "ok": ok, "why": why})
        else:
            rows.append({"item": "阻抗", "want": f"{p.z:.0f}Ω±{p.z_tol*100:.0f}%（差分）",
                         "got": f"{m['z_mean']:.1f}Ω 单端", "ok": None,
                         "why": "这条网络不是差分对（或未给 -pair），取不到差分阻抗，这一项不给结论"})
    else:
        lo, hi = p.z * (1 - p.z_tol), p.z * (1 + p.z_tol)
        ok = lo <= m["z_mean"] <= hi
        rows.append({"item": "阻抗", "want": f"{lo:.0f}~{hi:.0f}Ω",
                     "got": f"{m['z_mean']:.1f}Ω", "ok": ok,
                     "why": "" if ok else f"偏 {(m['z_mean']-p.z)/p.z*100:+.0f}%"})

    ok = m["s11_db"] <= p.s11_max
    rows.append({"item": "回损", "want": f"≤ {p.s11_max:.0f}dB", "got": f"{m['s11_db']:.1f}dB",
                 "ok": ok, "why": "" if ok else f"超 {m['s11_db']-p.s11_max:.1f}dB"})

    ok = m["il_nyq_db"] <= p.il_max
    rows.append({"item": "插损", "want": f"≤ {p.il_max:.1f}dB", "got": f"{m['il_nyq_db']:.2f}dB",
                 "ok": ok, "why": "" if ok else f"超 {m['il_nyq_db']-p.il_max:.1f}dB"})

    ok = m["eye"] >= p.eye_min
    rows.append({"item": "眼高", "want": f"≥ {p.eye_min:.2f}", "got": f"{m['eye']:.3f}",
                 "ok": ok, "why": "" if ok else "眼已闭合"})
    return rows
