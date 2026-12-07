"""嘉立创（JLCPCB）标准阻抗叠层库。

数据来源：JLCPCB 官方阻抗页 https://jlcpcb.com/impedance/ 与嘉立创阻抗计算神器说明
- 半固化片 Dk：7628=4.4，3313=4.1，1080=3.91，2116=4.16
- 芯板 Dk：4.6
- 成品铜厚：外层 1oz→1.6mil(0.0406mm)，内层 0.5oz→0.6mil(0.0152mm)、1oz→1.2mil(0.0305mm)
  （压合前棕化/除氧化约 13% 损耗，故小于标称 0.035/0.0175）
- 防焊：基材面 C1=1.2mil，铜面 C2=0.6mil，线间 C3=1.2mil，Dk=3.8
- 蚀刻梯形：线顶宽 W2 = W1 - 0.7mil
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .core import Dielectric, MIL

DK = {"7628": 4.4, "3313": 4.1, "1080": 3.91, "2116": 4.16, "2313": 4.16}
DK_CORE = 4.6

CU_OUTER = 1.6 * MIL      # 0.0406 mm，1oz 成品
CU_INNER_H = 0.6 * MIL    # 0.0152 mm，0.5oz 成品
CU_INNER_1 = 1.2 * MIL    # 0.0305 mm，1oz 成品
TAPER = 0.7 * MIL         # 蚀刻梯形，线顶比线底窄 0.7mil


@dataclass
class Stackup:
    name: str
    total_mm: float
    copper: list[float]                 # 各铜层成品厚度，L1..Ln
    gaps: list[list[Dielectric]]        # 相邻铜层之间的介质（长度 n-1），自上而下
    note: str = ""

    @property
    def n_layers(self) -> int:
        return len(self.copper)

    def total_calc(self) -> float:
        return sum(self.copper) + sum(d.t for g in self.gaps for d in g)

    def layer_name(self, idx: int) -> str:
        return f"L{idx + 1}"

    def is_outer(self, idx: int) -> bool:
        return idx == 0 or idx == self.n_layers - 1

    def below(self, idx: int) -> list[Dielectric]:
        """走线下方介质（从走线底面向下到下一参考面）。"""
        if idx == self.n_layers - 1:
            return list(reversed(self.gaps[-1]))
        return list(reversed(self.gaps[idx]))

    def above(self, idx: int) -> list[Dielectric]:
        """走线上方介质（从走线顶面向上到上一参考面）；外层返回空=开放空气。"""
        if idx == 0 or idx == self.n_layers - 1:
            return []
        return list(self.gaps[idx - 1])

    # ---------------------------------------------------------- 显式参考平面
    def refs(self, idx: int, planes: list[int]):
        """给定实心铜平面层号（1 基），返回 (上方介质, 下方介质, 上参考, 下参考)。

        介质列表均按“离走线由近到远”排列，可直接喂给 Section。
        """
        p = sorted(int(x) - 1 for x in planes)
        up = max([x for x in p if x < idx], default=None)
        dn = min([x for x in p if x > idx], default=None)
        below: list[Dielectric] = []
        above: list[Dielectric] = []
        if dn is not None:
            for i in range(idx, dn):
                below.extend(self.gaps[i])            # gaps[i] 自上而下，天然近→远
        if up is not None:
            for i in range(idx - 1, up - 1, -1):
                above.extend(list(reversed(self.gaps[i])))
        return above, below, up, dn


def _pp(mat: str, t: float) -> Dielectric:
    return Dielectric(t=t, er=DK[mat], name=mat)


def _core(t: float) -> Dielectric:
    return Dielectric(t=t, er=DK_CORE, name="core")


def _mk(name, total, cu_inner, top_pp, core_t, note=""):
    """构造对称四层板：L1 / top_pp / L2 / core / L3 / top_pp / L4。"""
    cu = [CU_OUTER, cu_inner, cu_inner, CU_OUTER]
    gaps = [list(top_pp), [_core(core_t)], list(reversed(top_pp))]
    return Stackup(name=name, total_mm=total, copper=cu, gaps=gaps, note=note)


def _pps(*items):
    return [_pp(m, t) for m, t in items]


# ---------------------------------------------------------------- 四层 1.6mm
JLC_4L_16 = [
    _mk("JLC04161H-7628", 1.6, CU_INNER_H, _pps(("7628", 0.2104)), 1.065, "最常用，交期最快"),
    _mk("JLC04161H-3313", 1.6, CU_INNER_H, _pps(("3313", 0.0994)), 1.265),
    _mk("JLC04161H-1080", 1.6, CU_INNER_H, _pps(("1080", 0.0764)), 1.265),
    _mk("JLC04161H-7628A", 1.6, CU_INNER_H, _pps(("7628", 0.218), ("1080", 0.0764)), 0.865),
    _mk("JLC04161H-3313A", 1.6, CU_INNER_H, _pps(("3313", 0.107), ("3313", 0.0994)), 1.065),
    _mk("JLC04161H-1080A", 1.6, CU_INNER_H, _pps(("1080", 0.084), ("1080", 0.0764)), 1.065),
    _mk("JLC04161H-7628B", 1.6, CU_INNER_H, _pps(("7628", 0.218), ("7628", 0.218), ("2116", 0.1164)), 0.400, "内层薄，适合内层阻抗"),
    _mk("JLC04161H-2116A", 1.6, CU_INNER_H, _pps(("2116", 0.124), ("7628", 0.218), ("2116", 0.1164)), 0.600),
    _mk("JLC04161H-2116B", 1.6, CU_INNER_H, _pps(("2116", 0.124), ("7628", 0.2104)), 0.865),
    _mk("JLC04161H-2116C", 1.6, CU_INNER_H, _pps(("2116", 0.124), ("1080", 0.0764)), 1.065),
    _mk("JLC04161H-7628G", 1.6, CU_INNER_H, _pps(("7628", 0.218), ("7628", 0.218), ("1080", 0.0764)), 0.500),
    _mk("JLC04161H-2116", 1.6, CU_INNER_H, _pps(("2116", 0.1164)), 1.265),
    _mk("JLC04161H-7628E", 1.6, CU_INNER_H, _pps(("7628", 0.218), ("7628", 0.2104)), 0.600),
    _mk("JLC04161H-2116D", 1.6, CU_INNER_H, _pps(("2116", 0.124), ("7628", 0.2104)), 0.700),
    _mk("JLC04161H-7628F", 1.6, CU_INNER_H, _pps(("7628", 0.218), ("7628", 0.218), ("7628", 0.2104)), 0.250),
    _mk("JLC04161H-2116E", 1.6, CU_INNER_H, _pps(("2116", 0.124), ("2116", 0.1164)), 0.865),
    _mk("JLC04161H-7628C", 1.6, CU_INNER_H, _pps(("7628", 0.218), ("7628", 0.218), ("7628", 0.2104)), 0.150),
]

# ---------------------------------------------------------------- 四层 1.0mm（外层更近，阻抗更低，适合细线）
JLC_4L_10 = [
    _mk("JLC04101H-7628", 1.0, CU_INNER_H, _pps(("7628", 0.2104)), 0.465),
    _mk("JLC04101H-2116", 1.0, CU_INNER_H, _pps(("2116", 0.1164)), 0.665),
    _mk("JLC04101H-1080", 1.0, CU_INNER_H, _pps(("1080", 0.0764)), 0.765),
]

# ---------------------------------------------------------------- 六层 1.6mm
def _mk6(name, total, cu_inner, pp_top, core1, pp_mid, core2, pp_bot, note=""):
    cu = [CU_OUTER, cu_inner, cu_inner, cu_inner, cu_inner, CU_OUTER]
    gaps = [
        list(pp_top),
        [_core(core1)],
        list(pp_mid),
        [_core(core2)],
        list(reversed(pp_top)),
    ]
    return Stackup(name=name, total_mm=total, copper=cu, gaps=gaps, note=note)


JLC_6L_16 = [
    _mk6("JLC06161H-7628", 1.6, CU_INNER_H, _pps(("7628", 0.2104)), 0.400, _pps(("7628", 0.2028)), 0.400, None, "六层常规"),
    _mk6("JLC06161H-3313", 1.6, CU_INNER_H, _pps(("3313", 0.0994)), 0.550, _pps(("2116", 0.1088)), 0.550, None),
    _mk6("JLC06161H-1080", 1.6, CU_INNER_H, _pps(("1080", 0.0764)), 0.550, _pps(("7628", 0.2104)), 0.550, None),
    _mk6("JLC06161H-2116", 1.6, CU_INNER_H, _pps(("2116", 0.127), ("2313", 0.0964)), 0.300, _pps(("7628", 0.2084), ("7628", 0.2084)), 0.300, None),
]

ALL = JLC_4L_16 + JLC_4L_10 + JLC_6L_16
_BY_NAME = {s.name: s for s in ALL}


def get(name: str) -> Stackup:
    if name not in _BY_NAME:
        raise KeyError(f"未知叠层 {name}，可用：{', '.join(_BY_NAME)}")
    return _BY_NAME[name]


def by_layers(n: int, total: float | None = None) -> list[Stackup]:
    out = [s for s in ALL if s.n_layers == n]
    if total is not None:
        out = [s for s in out if abs(s.total_mm - total) < 1e-6]
    return out


def describe(s: Stackup) -> str:
    lines = [f"{s.name}  {s.n_layers} 层  标称 {s.total_mm}mm  计算 {s.total_calc():.4f}mm"]
    for i, cu in enumerate(s.copper):
        lines.append(f"  {'='*4} L{i+1} 铜 {cu*1000:.1f}um")
        if i < len(s.gaps):
            for d in s.gaps[i]:
                lines.append(f"      {d.name:<6} {d.t:.4f}mm  Dk={d.er}")
    return "\n".join(lines)
