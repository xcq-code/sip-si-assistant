"""板级检查：把真实走线几何 + 叠层送进求解器，输出可定位的问题清单。

输入是 eda/export_geometry.js 导出的 JSON：
  { unit, stackup, tracks:[{net,layer,x1,y1,x2,y2,w}], vias:[{net,x,y,d}] }

检查项：
  1) 逐段阻抗剖面（按真实层/线宽/叠层，场求解，带缓存）
  2) 线宽突变（相对该网络主导线宽的颈缩）
  3) 换层过孔缺少就近回流地孔
  4) 差分对内长度失配
"""
from __future__ import annotations

import json
import math
import os
import re
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor

import numpy as np

from . import engine
from . import core
from . import eda as eda_mod
from . import plane
from . import xtalk as xtalk_mod

MIL = 0.0254
SEV = {"high": "高", "mid": "中", "low": "低"}
# 电源/地网络：线宽变化是载流与压降的取舍，不按阻抗一致性判
POWER_RE = re.compile(r"(VCC|VDD|VSS|GND|VBAT|VBUS|VSYS|VIN|VOUT|AVDD|DVDD|PVDD|"
                      r"VREF|PWR|POWER|\d+V\d*|\dV\d)")


# ---------------------------------------------------------------- 载入
def load_board(path: str) -> dict:
    with open(path, encoding="utf-8") as f:
        raw = json.load(f)
    unit = raw.get("unit", "mil")
    k = MIL if unit == "mil" else 1.0
    tracks = [{
        "net": t.get("net") or "",
        "layer": int(t.get("layer", 1)),
        "x1": t["x1"] * k, "y1": t["y1"] * k,
        "x2": t["x2"] * k, "y2": t["y2"] * k,
        "w": t["w"] * k,
    } for t in raw["tracks"]]
    vias = [{
        "net": v.get("net") or "",
        "x": v["x"] * k, "y": v["y"] * k,
        "d": v.get("d", 0) * k,
        "hole": v.get("hole", 0) * k,
    } for v in raw.get("vias", [])]
    stack = eda_mod.to_stackup(raw["stackup"], name="PROJECT")

    # 铜层在叠层中的实际顺序（层号可能是 1,15,16,2 这种）
    layer_order = [int(l.get("layerId")) for l in raw["stackup"].get("layers", [])
                   if l.get("kind") == "copper" and l.get("layerId") is not None]
    if not layer_order:
        layer_order = list(range(1, stack.n_layers + 1))

    # 参考面铜区：填充 + 覆铜边框，按层归并
    polys_by_layer: dict[int, list] = defaultdict(list)
    copper_meta = []
    for key in ("fills", "pours"):
        for f in raw.get(key, []):
            pts = plane.parse_polygon(f.get("poly"), k)
            if not pts:
                continue
            layer = int(f.get("layer", 0))
            polys_by_layer[layer].append(pts)
            copper_meta.append({"net": f.get("net") or "", "layer": layer,
                                "kind": f.get("kind", key), "pts": len(pts)})

    return {"tracks": tracks, "vias": vias, "stackup": stack,
            "pcb": raw.get("pcb", ""), "unit": unit,
            "polys_by_layer": dict(polys_by_layer), "copper_meta": copper_meta,
            "layer_order": layer_order, "pos": {lid: i for i, lid in enumerate(layer_order)}}


# ---------------------------------------------------------------- 阻抗
def _layer_kind(stack, pos: int) -> str:
    return "microstrip" if pos in (0, stack.n_layers - 1) else "stripline"


def impedance_profile(board, refine: int = 1):
    """逐段阻抗；同 (层, 线宽) 只解一次。

    注：试过用 8 进程并行这 42~133 个截面，Windows 上 spawn 成本 ≈ 单次求解成本，
    实测 rk3566 4.0s→4.7s、auto 6.1s→5.5s，净收益为零，故不用；重复调用靠
    sip.cache 的磁盘缓存，第二次运行基本免算。
    """
    stack = board["stackup"]
    pos = board.get("pos") or {L: i for i, L in enumerate(range(1, stack.n_layers + 1))}
    cache: dict[tuple, float] = {}
    segs = []
    for t in board["tracks"]:
        key = (t["layer"], round(t["w"], 4))
        if key not in cache:
            idx = pos.get(t["layer"], t["layer"] - 1)
            kind = _layer_kind(stack, idx)
            try:
                with np.errstate(divide="ignore", invalid="ignore"):
                    z = engine.solve(stack, idx, kind, t["w"],
                                     planes=None, refine=refine, with_analytic=False)["z0"]
                cache[key] = z if math.isfinite(z) else float("nan")
            except Exception:                       # noqa: BLE001
                cache[key] = float("nan")
        length = math.hypot(t["x2"] - t["x1"], t["y2"] - t["y1"])
        segs.append({**t, "z": cache[key], "len": length})
    return segs, cache


# ---------------------------------------------------------------- 检查
def check_board(board, target_z: float | None = None, stitch_radius: float = 5.0,
                neck_ratio: float = 0.8, skew_tol: float = 0.05, refine: int = 1,
                xtalk: bool = True, tr_ps: float = 1000.0):
    segs, cache = impedance_profile(board, refine)
    findings = []

    # 1) 阻抗分布
    zs = [s["z"] for s in segs if s["z"] == s["z"]]
    sig_z = [s["z"] for s in segs if s["z"] == s["z"] and not POWER_RE.search(s["net"].upper())]
    stats = {"min": min(zs) if zs else None, "max": max(zs) if zs else None,
             "count": len(zs), "cache": len(cache),
             "sig_min": min(sig_z) if sig_z else None,
             "sig_max": max(sig_z) if sig_z else None,
             "sig_count": len(sig_z)}
    bad_n = sum(1 for s in segs if not math.isfinite(s["z"]))
    if bad_n:
        findings.append({
            "type": "几何无法解析", "sev": "low",
            "detail": f"{bad_n} 段走线的截面超出求解器适用范围（线宽/介质比例极端），已跳过",
            "where": "见 board_geometry.json",
            "fix": "对这几段单独用 solve 命令指定叠层与参考面复核",
        })

    if target_z:
        bad = [s for s in segs if abs(s["z"] - target_z) / target_z > 0.10]
        if bad:
            worst = max(bad, key=lambda s: abs(s["z"] - target_z))
            findings.append({
                "type": "阻抗偏离", "sev": "high" if len(bad) > len(segs) * 0.3 else "mid",
                "detail": f"{len(bad)}/{len(segs)} 段偏离 {target_z:.0f}Ω 超过 ±10%",
                "where": f"最差：net {worst['net']} L{worst['layer']} w={worst['w']*1000:.0f}µm "
                         f"Z={worst['z']:.1f}Ω @({worst['x1']:.1f},{worst['y1']:.1f})mm",
                "fix": "按 sip find 反解出的线宽重画，或改用带参考平面的叠层",
            })

    # 2) 线宽突变（只对信号网络；电源网络变宽变窄是载流设计，不按阻抗判）
    by_net = defaultdict(list)
    for s in segs:
        if s["net"]:
            by_net[s["net"]].append(s)
    for net, ss in by_net.items():
        if POWER_RE.search(net.upper()):
            continue
        widths = [round(s["w"], 3) for s in ss]
        mode, cnt = Counter(widths).most_common(1)[0]
        if cnt < 2 or mode <= 0:
            continue
        for s in ss:
            if s["w"] < mode * neck_ratio:
                findings.append({
                    "type": "线宽突变", "sev": "mid",
                    "detail": f"net {net} 段宽 {s['w']*1000:.0f}µm，网络主导宽度 {mode*1000:.0f}µm "
                              f"（−{(1-s['w']/mode)*100:.0f}%）",
                    "where": f"({s['x1']:.1f},{s['y1']:.1f}) → ({s['x2']:.1f},{s['y2']:.1f}) mm，L{s['layer']}",
                    "fix": f"该段阻抗约 {s['z']:.1f}Ω，与网络其余段不一致，会造成反射",
                })
                break                                  # 每网只报一处，避免刷屏

    # 3) 换层过孔的回流地孔
    gnd_names = {"GND", "GND0", "AGND", "DGND", "PGND", "0"}
    has_gnd_net = any((t["net"].upper() in gnd_names) for t in board["tracks"]) or \
                  any((v["net"].upper() in gnd_names) for v in board["vias"])
    gnd_vias = [v for v in board["vias"] if v["net"].upper() in gnd_names]
    sig_vias = [v for v in board["vias"] if v["net"].upper() not in gnd_names]
    if board["stackup"].n_layers <= 2:
        # 2 层板的回流走对面整片铜皮，过孔换层不需要在旁边打缝合孔
        sig_vias = []

    if not gnd_vias:
        if sig_vias:
            findings.append({
                "type": "整板无回流地孔", "sev": "high",
                "detail": f"板内有 {len(sig_vias)} 个信号过孔，但全板没有 GND 过孔，"
                          f"换层处的回流路径不存在",
                "where": "全板",
                "fix": "至少给底层铺地并在信号过孔旁加缝合过孔；双面板也要保证信号线下方的地铜连续",
            })
    else:
        # 按网络聚合：一个网络报一条，给最差的那个过孔坐标
        bad = defaultdict(list)
        for v in sig_vias:
            near = min((math.hypot(g["x"] - v["x"], g["y"] - v["y"]) for g in gnd_vias), default=None)
            if near is None or near > stitch_radius:
                bad[v["net"]].append((near if near is not None else float("inf"), v))

        for net, items in sorted(bad.items(), key=lambda kv: -len(kv[1])):
            near, worst = min(items, key=lambda x: -x[0])
            findings.append({
                "type": "换层无回流地孔", "sev": "high" if len(items) >= 5 else "mid",
                "detail": f"net {net} 的 {len(items)} 个换层过孔 {stitch_radius:g}mm 内没有 GND 过孔"
                          + (f"，最远 {near:.1f}mm" if math.isfinite(near) else "（全板无 GND 过孔）"),
                "where": f"({worst['x']:.1f},{worst['y']:.1f}) mm 等 {len(items)} 处",
                "fix": "在信号过孔旁 1~2mm 内加回流地孔，或改在同一层绕行不换层",
            })

    # 4) 差分对内失配
    pairs = defaultdict(dict)
    for net in by_net:
        if POWER_RE.search(net.upper()):        # 电源网络里的 +/- 不是差分对
            continue
        d = core.diff_key(net)
        if d is None:
            continue
        base, side = d
        pairs[base]["p" if side == "P" else "n"] = net
    for base, d in pairs.items():
        if "p" not in d or "n" not in d:
            continue
        lp = sum(s["len"] for s in by_net[d["p"]])
        ln = sum(s["len"] for s in by_net[d["n"]])
        if max(lp, ln) > 0 and abs(lp - ln) / max(lp, ln) > skew_tol:
            findings.append({
                "type": "差分对内失配", "sev": "high",
                "detail": f"{d['p']} {lp:.1f}mm vs {d['n']} {ln:.1f}mm，偏差 {abs(lp-ln):.1f}mm "
                          f"（{abs(lp-ln)/max(lp,ln)*100:.1f}% > {skew_tol*100:.0f}%）",
                "where": f"网络对 {base}",
                "fix": "在短线一侧做等长补偿，保持对内间距不变",
            })

    # 5) 参考面连续性（跨分割）
    split_stats = {"crossed": 0, "unsupported": 0, "plane_layers": []}
    if board.get("polys_by_layer"):
        sf, split_stats = plane.check_split(board, board["polys_by_layer"])
        findings.extend(sf)

    # 6) 同层平行走线串扰（奇偶模两次场解）
    xt_stats = {}
    if xtalk:
        xf, xt_stats = xtalk_mod.check_xtalk(board, tr_ps=tr_ps, refine=refine)
        findings.extend(xf)

    return {"segs": segs, "findings": findings, "stats": stats, "target": target_z,
            "split": split_stats, "xtalk": xt_stats}


def summarize(result) -> str:
    f = result["findings"]
    if not f:
        return "未发现问题"
    cnt = Counter(x["type"] for x in f)
    return "；".join(f"{k} ×{v}" for k, v in cnt.most_common())

