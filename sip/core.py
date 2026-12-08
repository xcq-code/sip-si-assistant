"""解析模型层：椭圆积分、微带/带状线/耦合带状线/共面波导闭式解。

所有长度单位统一为 mm，阻抗单位 ohm。
"""
from __future__ import annotations

import math
from dataclasses import dataclass

ETA0 = 376.730313668          # 自由空间波阻抗
C0 = 299792458.0              # 光速 m/s
EPS0 = 8.8541878128e-12       # F/m
MIL = 0.0254                  # mm


# ---------------------------------------------------------------- 椭圆积分
def _agm(a: float, b: float, it: int = 60) -> float:
    for _ in range(it):
        a, b = 0.5 * (a + b), math.sqrt(a * b)
    return a


def K(k: float) -> float:
    """第一类完全椭圆积分 K(k)。"""
    if k >= 1.0:
        return float("inf")
    k = abs(k)
    if k == 0.0:
        return math.pi / 2
    return math.pi / (2.0 * _agm(1.0, math.sqrt(1.0 - k * k)))


def Kp(k: float) -> float:
    """K(k')，k' = sqrt(1-k^2)。"""
    return K(math.sqrt(max(0.0, 1.0 - k * k)))


# ---------------------------------------------------------------- 微带线
def microstrip(w: float, h: float, er: float, t: float = 0.0):
    """Hammerstad-Jensen (1980) 微带模型，含厚度修正。

    返回 (Z0, eps_eff)。
    """
    u = w / h
    if t > 0.0:
        coth = 1.0 / math.tanh(math.sqrt(6.517 * u))
        du = (t / (math.pi * h)) * math.log(1.0 + 4.0 * math.e / ((t / h) ** 2 * coth ** 2))
        u += du
    f = 6.0 + (2.0 * math.pi - 6.0) * math.exp(-((30.666 / u) ** 0.7528))
    z0_air = (ETA0 / (2.0 * math.pi)) * math.log(f / u + math.sqrt(1.0 + 4.0 / (u * u)))
    a = (1.0 + (1.0 / 49.0) * math.log((u ** 4 + (u / 52.0) ** 2) / (u ** 4 + 0.432))
         + (1.0 / 18.7) * math.log(1.0 + (u / 18.1) ** 3))
    b = 0.564 * ((er - 0.9) / (er + 3.0)) ** 0.053
    eeff = (er + 1.0) / 2.0 + (er - 1.0) / 2.0 * (1.0 + 10.0 / u) ** (-a * b)
    return z0_air / math.sqrt(eeff), eeff


# ---------------------------------------------------------------- 带状线
def stripline(w: float, b: float, er: float, t: float = 0.0) -> float:
    """对称带状线（零厚度解析解 + 厚度等效加宽）。b 为两参考面总间距。"""
    we = w
    if t > 0.0 and w > 1e-9:
        we = w + (t / math.pi) * (1.0 + math.log(4.0 * math.pi * w / t))
    k = math.tanh(math.pi * we / (2.0 * b))
    return (30.0 * math.pi / math.sqrt(er)) * Kp(k) / K(k)


def offset_stripline(w: float, h_below: float, h_above: float, er: float,
                     t: float = 0.0) -> float:
    """偏移（不对称）带状线：两条对称带状线的电容并联。

    把上下两个半空间各看成一条"介质厚 2h"的对称带状线，电容相加：
    1/Z ≈ 1/Z(2h1) + 1/Z(2h2)，即 Z = 2·Z1·Z2/(Z1+Z2)。
    近平面的那侧主导。工程口径（IPC 系计算器同款），
    中等偏移下与本工具场解的偏差在几个百分点内；极端偏移请以场解为准。
    """
    z1 = stripline(w, 2.0 * h_below + t, er, t)
    z2 = stripline(w, 2.0 * h_above + t, er, t)
    if z1 <= 0.0 or z2 <= 0.0:
        return float("nan")
    return 2.0 * z1 * z2 / (z1 + z2)


# ---------------------------------------------------------------- 耦合带状线
def coupled_stripline(w: float, s: float, b: float, er: float):
    """Cohn (1955) 边缘耦合对称带状线。

    ko = tanh(pi*w/2b) * coth(pi*(w+s)/2b)
    Z0o = 30*pi/sqrt(er) * K(ko')/K(ko),  Zdiff = 2*Z0o
    返回 (Zdiff, Z0_odd)。
    """
    ko = math.tanh(math.pi * w / (2.0 * b)) / math.tanh(math.pi * (w + s) / (2.0 * b))
    z0o = (30.0 * math.pi / math.sqrt(er)) * Kp(ko) / K(ko)
    return 2.0 * z0o, z0o


# ---------------------------------------------------------------- 耦合微带
def coupled_microstrip(w: float, s: float, h: float, er: float, t: float = 0.0):
    """耦合微带经验式：Zdiff = 2*Z0*(1 - 0.48*exp(-0.96 s/h))。

    仅作初值/对照，最终以内场求解为准。
    """
    z0, eeff = microstrip(w, h, er, t)
    k = 0.48 * math.exp(-0.96 * s / h)
    return 2.0 * z0 * (1.0 - k), z0


# ---------------------------------------------------------------- 共面波导
def cpw(w: float, s: float, h: float, er: float):
    """接地共面波导（有限厚基板、无背面地）近似解。"""
    k0 = w / (w + 2.0 * s)
    k1 = math.sinh(math.pi * w / (4.0 * h)) / math.sinh(math.pi * (w + 2.0 * s) / (4.0 * h))
    eeff = 1.0 + (er - 1.0) / 2.0 * (Kp(k1) / K(k1)) * (K(k0) / Kp(k0))
    z0 = (30.0 * math.pi / math.sqrt(eeff)) * Kp(k0) / K(k0)
    return z0, eeff


# ---------------------------------------------------------------- 数据结构
@dataclass
class Dielectric:
    t: float          # 厚度 mm
    er: float         # 相对介电常数
    name: str = ""


@dataclass
class Trace:
    w: float                  # 线宽 mm
    t: float = 0.0406         # 成品铜厚 mm（外层 1oz = 1.6mil）


@dataclass
class Section:
    """一个阻抗截面：走线 + 上下介质（各自从走线表面到参考面）。"""
    kind: str                         # microstrip / stripline / diff_microstrip / diff_stripline
    trace: Trace
    below: list[Dielectric]           # 走线下方介质，从走线底面往下
    above: list[Dielectric] = None    # 走线上方介质，从走线顶面往上；微带可为空
    gap: float = 0.0                  # 差分线距（边到边）mm
    taper: float = 0.0                # 蚀刻梯形：线顶比线底窄的量 mm
    wall: str = "odd"                 # diff 的对称面：odd=电壁(奇模) even=磁壁(偶模)
    mask_c1: float = 1.2 * MIL        # 防焊：基材面厚度
    mask_c2: float = 0.6 * MIL        # 防焊：铜面厚度
    mask_er: float = 3.8
    name: str = ""

    def h_below(self) -> float:
        return sum(d.t for d in self.below)

    def h_above(self) -> float:
        return sum(d.t for d in (self.above or []))


# ---------------------------------------------------------------- 差分命名
_MARK = {"P": "P", "N": "N", "M": "N", "+": "P", "-": "N"}


def diff_key(net: str):
    """网络名像差分的一半时返回 (基名, 'P'|'N')，否则 None。

    实际工程里的命名比文档杂，见过的四类：
      HDMI_CLK_P / _N、EDP_TX_D2P / D2N、HUB_DP7 / DM7、HDMI_TX1N_PORT / TX1P_PORT
    所以先看结尾（剥掉编号后最后一位是 P/N/M/+/-），
    再看中间的分隔 token——P/N 夹在中间、后面还带 _PORT 这种只能按 token 比。
    """
    import re

    u = net.upper()
    core = u.rstrip("0123456789")
    digits = u[len(core):]
    if len(core) >= 2 and core[-1] in _MARK:
        return net[:len(core) - 1] + digits, _MARK[core[-1]]

    parts = re.split(r"([_\-/])", net)
    hits = [i for i, p in enumerate(parts)
            if p and p not in "_-/" and len(p) >= 2 and p[-1].upper() in _MARK]
    if hits:
        i = hits[-1]
        base = list(parts)
        base[i] = "*"
        return "".join(base).upper(), _MARK[parts[i][-1].upper()]
    return None
