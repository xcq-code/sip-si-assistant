"""板级串扰：找同层平行走线，用奇模/偶模两次场解算耦合系数，估计近端串扰 NEXT。

和"数线宽"那类规则不同，这里必须解两次二维场：一次电壁（奇模）、一次磁壁（偶模），
两条线的耦合强弱由 Z_even 与 Z_odd 的差直接给出，不是查表也不是经验系数。

物理口径（写在代码里，也写在 README 里）：
  k = (Z_even - Z_odd) / (Z_even + Z_odd)
  长线（耦合长度 > 饱和长度）近端串扰 NEXT ≈ k/2     —— 均匀介质下是严格解
  短线的幅度按 L/L_sat 线性缩小，L_sat = v·tr/2
  微带的感性耦合强于容性，真实 NEXT 比该式高 2~4dB，所以这里的数偏保守。
"""
from __future__ import annotations

import math
from collections import defaultdict

from . import engine
from .core import C0, diff_key
from .fdm import solve_section

MAX_ANGLE = 15.0            # 判「平行」的夹角上限（度）
GRID = 3.0                  # 空间哈希网格边长 mm

# 边沿速率按网络类型猜：不猜的话，I2C 和 EDP 会被同样对待，
# 结果就是满屏 -18dB，没有区分度。
FAST_RE = ("USB", "HDMI", "EDP", "MIPI", "DSI", "CSI", "PCIE", "SATA", "DDR",
           "LPDDR", "SDIO", "SDMMC", "LVDS", "TMDS", "SERDES", "RGMII", "CLK")
SLOW_RE = ("I2C", "SDA", "SCL", "UART", "TXD", "RXD", "PWM", "ADC", "GPIO",
           "LED", "KEY", "BOOT", "RESET", "SPI", "CAN", "RS485", "EN_", "PWR",
           "HPD", "REG_ON", "DET", "INT", "CTRL", "SWD", "SWCLK", "SWDIO",
           "JTAG", "TCK", "TMS", "MIC")


def net_tr_ps(net: str, fast: float = 250.0, slow: float = 5000.0,
              default: float = 1000.0) -> float:
    u = net.upper()
    # 慢总线优先：I2C4_M0_SCL_CSI 属于 CSI 相机，但走的是 I2C，不是 MIPI
    if any(k in u for k in SLOW_RE):
        return slow
    if any(k in u for k in FAST_RE):
        return fast
    return default


def _layer_kind(stack, idx: int) -> str:
    return "diff_microstrip" if idx in (0, stack.n_layers - 1) else "diff_stripline"


def couple(stack, idx: int, w: float, gap: float, refine: int = 1, tol: float = 1e-6) -> dict:
    """一对平行线的奇偶模求解。返回 k / z_odd / z_even / eeff。"""
    kind = _layer_kind(stack, idx)
    sec = engine.make_section(stack, idx, kind, w, gap)
    odd = solve_section(sec, refine=refine, tol=tol)
    sec.wall = "even"
    even = solve_section(sec, refine=refine, tol=tol)

    z_odd = odd["z0"] / 2.0                    # solve 返回的是 Zdiff，取单端
    z_even = even["z0"]
    k = (z_even - z_odd) / (z_even + z_odd) if (z_even + z_odd) > 0 else 0.0
    return {"k": k, "z_odd": z_odd, "z_even": z_even,
            "eeff": odd["eeff"], "kind": kind}


# ------------------------------------------------------------------ 几何
def _pair_run(a, b, max_gap, min_len, sin_max):
    """两段线是否构成一段平行耦合，返回 (边到边间距, 重叠长度, 中点)。"""
    ax, ay = a["x2"] - a["x1"], a["y2"] - a["y1"]
    la = math.hypot(ax, ay)
    bx, by = b["x2"] - b["x1"], b["y2"] - b["y1"]
    lb = math.hypot(bx, by)
    if la < 1e-9 or lb < 1e-9:
        return None
    ux, uy = ax / la, ay / la
    if abs(ux * (by / lb) - uy * (bx / lb)) > sin_max:
        return None

    # 到 a 所在直线的带符号横向距离
    d1 = -(b["x1"] - a["x1"]) * uy + (b["y1"] - a["y1"]) * ux
    d2 = -(b["x2"] - a["x1"]) * uy + (b["y2"] - a["y1"]) * ux
    if d1 * d2 <= 0.0:
        return None                                  # 交叉而非并行
    d = 0.5 * (abs(d1) + abs(d2))
    if abs(abs(d1) - abs(d2)) > max(0.3 * max_gap, 0.05):
        return None                                  # 间距沿线不稳定
    gap = d - 0.5 * (a["w"] + b["w"])
    if gap > max_gap or gap < -0.05:
        return None

    proj = lambda x, y: (x - a["x1"]) * ux + (y - a["y1"]) * uy  # noqa: E731
    t1, t2 = sorted((proj(b["x1"], b["y1"]), proj(b["x2"], b["y2"])))
    lo, hi = max(0.0, t1), min(la, t2)
    ov = hi - lo
    if ov < min_len:
        return None
    tm = 0.5 * (lo + hi)
    return gap, ov, (a["x1"] + ux * tm, a["y1"] + uy * tm)


def find_runs(board, max_gap: float = 0.6, min_len: float = 3.0) -> list[dict]:
    """空间哈希找同层平行段，按 (网络对, 层) 汇总耦合长度。

    每对格子只在 N/NE/E/SE 四个方向上被访问一次，避免重复配对。
    """
    sin_max = math.sin(math.radians(MAX_ANGLE))
    tracks = board["tracks"]
    cells = defaultdict(list)
    for i, t in enumerate(tracks):
        if not t["net"]:
            continue
        x0, x1 = sorted((t["x1"], t["x2"]))
        y0, y1 = sorted((t["y1"], t["y2"]))
        for ix in range(int(x0 // GRID), int(x1 // GRID) + 1):
            for iy in range(int(y0 // GRID), int(y1 // GRID) + 1):
                cells[(t["layer"], ix, iy)].append(i)

    box = {}
    for i, t in enumerate(tracks):
        box[i] = (min(t["x1"], t["x2"]), max(t["x1"], t["x2"]),
                  min(t["y1"], t["y2"]), max(t["y1"], t["y2"]))

    def far(i, j):
        ax0, ax1, ay0, ay1 = box[i]
        bx0, bx1, by0, by1 = box[j]
        pad = max_gap + 0.1
        return (ax1 + pad < bx0 or bx1 + pad < ax0 or
                ay1 + pad < by0 or by1 + pad < ay0)

    seen = set()

    def test(i, j, out):
        key = (i, j) if i < j else (j, i)
        if key in seen:
            return
        seen.add(key)
        a, b = tracks[i], tracks[j]
        if a["net"] == b["net"] or far(i, j):
            return
        r = _pair_run(a, b, max_gap, min_len, sin_max)
        if r:
            gap, ov, mid = r
            out.append({"a": a["net"], "b": b["net"], "layer": a["layer"],
                        "gap": gap, "len": ov, "x": mid[0], "y": mid[1],
                        "w": 0.5 * (a["w"] + b["w"])})

    runs = []
    for (layer, ix, iy), own in cells.items():
        for ii in range(len(own)):
            for jj in range(ii + 1, len(own)):
                test(own[ii], own[jj], runs)
        for nb in ((0, 1), (1, 1), (1, 0), (1, -1)):
            near = cells.get((layer, ix + nb[0], iy + nb[1]))
            if not near:
                continue
            for i in own:
                for j in near:
                    test(i, j, runs)
    return runs


def _is_diff_pair(n1: str, n2: str) -> bool:
    b1, b2 = diff_key(n1), diff_key(n2)
    return bool(b1 and b2 and b1[0] == b2[0] and b1[1] != b2[1])


def group_runs(runs, board) -> list[dict]:
    """同一网络对在同一层可能被切成很多小段，合并成一条。"""
    power = {"GND", "AGND", "DGND", "PGND", "0"}
    agg = {}
    for r in runs:
        if r["a"].upper() in power or r["b"].upper() in power:
            continue
        if _is_diff_pair(r["a"], r["b"]):
            continue
        key = (min(r["a"], r["b"]), max(r["a"], r["b"]), r["layer"])
        g = agg.setdefault(key, {"len": 0.0, "gap": r["gap"], "x": r["x"], "y": r["y"],
                                 "w": r["w"], "n": 0})
        g["len"] += r["len"]
        g["n"] += 1
        if r["gap"] < g["gap"]:
            g["gap"] = r["gap"]
            g["x"], g["y"] = r["x"], r["y"]
    return [{"a": k[0], "b": k[1], "layer": k[2], **v} for k, v in agg.items()]


def estimate(stack, pos: dict, group: dict, tr_s: float, cache: dict, refine: int = 1) -> dict:
    """单对网络：奇偶模求解 + NEXT 估计。"""
    idx = pos.get(group["layer"], group["layer"] - 1)
    w = max(round(group["w"], 3), 0.05)
    gap = max(round(group["gap"], 3), 0.05)
    key = (idx, w, gap)
    if key not in cache:
        try:
            cache[key] = couple(stack, idx, w, gap, refine)
        except Exception:                            # noqa: BLE001
            cache[key] = None
    c = cache[key]
    if c is None or c["k"] <= 0:
        return {}

    v = C0 / math.sqrt(max(c["eeff"], 1e-6))         # m/s
    l_sat = v * tr_s / 2.0 * 1000.0                  # mm
    ratio = min(1.0, group["len"] / l_sat) if l_sat > 0 else 1.0
    amp = 0.5 * c["k"] * ratio
    if amp <= 1e-9:
        return {}
    return {"next": amp, "next_db": 20.0 * math.log10(amp),
            "k": c["k"], "z_odd": c["z_odd"], "z_even": c["z_even"],
            "l_sat": l_sat, "ratio": ratio, "kind": c["kind"]}


def check_xtalk(board, tr_ps: float = 1000.0, max_gap: float = 0.6,
                min_len: float = 3.0, worst_db: float = -30.0,
                top: int = 8, max_solve: int = 24, refine: int = 1):
    """返回 (findings, stats)。只报超过 worst_db 的，按响度排序取前 top 条。

    全板可能有几百对平行线，逐对解场没必要：先按几何（耦合长度与间距）排序，
    只对最可能强耦合的 max_solve 对做奇偶模场解，其余按几何淘汰。
    """
    stack = board["stackup"]
    pos = board.get("pos") or {}
    runs = find_runs(board, max_gap=max_gap, min_len=min_len)
    groups = group_runs(runs, board)

    for g in groups:
        g["_score"] = g["len"] * math.exp(-max(g["gap"], 0.0) / 0.18)
    groups.sort(key=lambda g: -g["_score"])
    shortlist = groups[:max_solve]

    cache: dict = {}
    rows = []
    for g in shortlist:
        # 边沿取两条线里更快的那条：谁是攻击方不确定，按最坏情况算
        tr = min(net_tr_ps(g["a"], default=tr_ps), net_tr_ps(g["b"], default=tr_ps))
        e = estimate(stack, pos, g, tr * 1e-12, cache, refine)
        if e and e["next_db"] > worst_db:
            rows.append({**g, **e, "tr_ps": tr})
    rows.sort(key=lambda r: -r["next_db"])

    findings = []
    for r in rows[:top]:
        sev = "high" if r["next_db"] > -24 else "mid"
        findings.append({
            "type": "平行走线串扰", "sev": sev,
            "detail": f"{r['a']} ↔ {r['b']} 在 L{r['layer']} 平行 {r['len']:.1f}mm，"
                      f"间距 {r['gap']:.2f}mm，Zodd/Zeven={r['z_odd']:.1f}/{r['z_even']:.1f}Ω，"
                      f"k={r['k']*100:.1f}%，NEXT≈{r['next_db']:.1f}dB"
                      + ("（已饱和）" if r["ratio"] >= 0.999 else
                         f"（耦合长度 {r['ratio']*100:.0f}% 于饱和长度 {r['l_sat']:.0f}mm）")
                      + f"，按 {r['tr_ps']/1000:g}ns 边沿",
            "where": f"({r['x']:.1f},{r['y']:.1f}) mm 一带，L{r['layer']}",
            "fix": "拉开到 3 倍介质厚度以上；拉不开就在两线之间加地孔墙，或把其中一根换层",
        })

    stats = {"pairs": len(groups), "solved": len(shortlist), "over": len(rows),
             "runs": len(runs), "worst_db": rows[0]["next_db"] if rows else None,
             "cache": len(cache), "tr_ps": tr_ps}
    return findings, stats
