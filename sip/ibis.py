"""IBIS-lite：只读 .ibs 里的 Ramp、C_comp、[Package] RLC，折成一阶极点接到信道 S21 上。

**不是**完整 IBIS：不做 V-I 曲线、不跑非线性求解、不做 SSO/地弹。它能回答的是
"这颗 driver 的上升时间与接收端电容会把眼图再压掉多少"，不是"这个 IBIS 模型仿真结果"。
写清楚这条，比给一个看起来很专业的假眼图有用。
"""
from __future__ import annotations

import math
import re

__all__ = ["load", "pole_filter", "TRANSPORT_NOTE"]

TRANSPORT_NOTE = "IBIS-lite：只用 Ramp/C_comp/封装 RLC 折成一阶极点，不含 V-I 非线性"


def _num(s: str) -> float:
    """IBIS 数值：'3.0pF'、'1.2/0.4n'、（裸数）→ 基本单位。"""
    s = s.strip()
    m = re.match(r"^([-+0-9.eE]+)\s*([pnumkKMG]?)([FfHhSs]?)$", s)
    if not m:
        raise ValueError(f"看不懂的 IBIS 数值：{s}")
    v = float(m.group(1))
    scale = {"p": 1e-12, "n": 1e-9, "u": 1e-6, "m": 1e-3,
             "k": 1e3, "K": 1e3, "M": 1e6, "G": 1e9, "": 1.0}[m.group(2)]
    return v * scale


def _typ(parts: list[str]) -> float:
    """min/typ/max → 取 typ（中间那个）；只有一个就取它。"""
    return _num(parts[1] if len(parts) >= 3 else parts[0])


def _ramp(s: str) -> float:
    """'1.2/0.4n' → 斜率 V/s。"""
    a, b = s.split("/")
    return _num(a) / _num(b)


def load(path: str, model: str | None = None) -> dict:
    txt = open(path, encoding="utf-8", errors="ignore").read().splitlines()
    pkg = {"R_pkg": None, "L_pkg": None, "C_pkg": None}
    models = {}
    cur = None
    in_ramp = False
    vmeas = None
    for raw in txt:
        line = raw.split("|", 1)[0].strip()
        if not line:
            continue
        low = line.lower()
        if low.startswith("[package]"):
            cur = None
            continue
        if low.startswith("[model]"):
            name = line.split("]", 1)[1].strip()
            cur = {"name": name, "C_comp": None, "tr": None, "tf": None}
            models[name] = cur
            in_ramp = False
            continue
        if low.startswith("["):
            in_ramp = low.startswith("[ramp]")
            continue
        if cur is None:
            for k in pkg:
                if low.startswith(k.lower()):
                    try:
                        pkg[k] = _typ(line.split()[1:])
                    except Exception:
                        pass
            continue
        if low.startswith("c_comp"):
            parts = line.split()[1:]
            if parts:
                cur["C_comp"] = _typ(parts)
        elif low.startswith("vmeas"):
            try:
                vmeas = _num(line.split()[1])
            except Exception:
                pass
        elif in_ramp and low.startswith("dv/dt_r"):
            cur["tr"] = _ramp(line.split(None, 1)[1])
        elif in_ramp and low.startswith("dv/dt_f"):
            cur["tf"] = _ramp(line.split(None, 1)[1])

    if model:
        if model not in models:
            raise ValueError(f"{path} 里没有 Model {model}；有：{', '.join(models)}")
        m = models[model]
    elif models:
        m = next(iter(models.values()))
    else:
        raise ValueError(f"{path} 里没有 [Model] 段")

    vswing = vmeas or 3.3
    tr = 0.8 * vswing / m["tr"] if m.get("tr") else None
    tf = 0.8 * vswing / m["tf"] if m.get("tf") else None
    return {"model": m["name"], "C_comp": m.get("C_comp") or 0.0,
            "tr_s": tr, "tf_s": tf, "vswing": vswing, "vmeas": vmeas,
            "R_pkg": pkg["R_pkg"] or 0.0, "L_pkg": pkg["L_pkg"] or 0.0,
            "C_pkg": pkg["C_pkg"] or 0.0,
            "note": TRANSPORT_NOTE}


def pole_filter(f: "object", ibis: dict, z0: float = 50.0, use_pkg: bool = True,
                use_rx_cap: bool = True) -> "object":
    """把 IBIS 参数折成一阶极点，返回 H(f)（复数数组）。"""
    import numpy as np

    w = 2.0 * math.pi * np.asarray(f)
    h = np.ones_like(w, dtype=complex)

    tr = ibis.get("tr_s")
    if tr and tr > 0:
        tau = tr / 2.197          # 10-90% 与单极点时间常数
        h /= (1.0 + 1j * w * tau)

    if use_rx_cap:
        c = ibis.get("C_comp") or 0.0
        if c > 0:
            tau = (z0 / 2.0) * c   # 接收端看过去 25Ω 与 C_comp
            h /= (1.0 + 1j * w * tau)

    if use_pkg:
        l = ibis.get("L_pkg") or 0.0
        if l > 0:
            h /= (1.0 + 1j * w * (l / z0))
        r = ibis.get("R_pkg") or 0.0
        if r > 0:
            h *= z0 / (z0 + r)
    return h
