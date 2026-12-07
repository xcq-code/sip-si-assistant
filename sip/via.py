"""过孔残桩（stub）谐振与反焊盘容性：只算通孔。

导出几何里只有 `{net, x, y, d, hole}`，没有起止层，所以这里按两条明确假设算：
  1. 所有过孔都是通孔（贯穿全板），残桩 = 从最外层连接铜层到板面的距离；
  2. 反焊盘直径 = 孔径 + 2×clearance（默认 0.25mm），板厂没给就按这个估。
两条都会写进输出，不能当成实测值。

残桩按 λ/4 谐振：f = c / (4·L·√εr)。板子越厚、连接层越靠内，残桩越长、谐振越低。
"""
from __future__ import annotations

import math
from collections import defaultdict

C0 = 299_792_458.0
EPS0 = 8.854_187_8128e-12


def layer_z(st, idx: int) -> float:
    """第 idx 层（0 起，从上往下）铜箔中心到板顶的距离，mm。"""
    z = 0.0
    for i in range(idx):
        z += st.copper[i] + sum(d.t for d in st.gaps[i])
    z += st.copper[idx] / 2.0
    return z


def total_mm(st) -> float:
    return sum(st.copper) + sum(sum(d.t for d in g) for g in st.gaps)


def layer_index(board, layer_id: int) -> int:
    return board["pos"][layer_id]


def stub_of(st, idxs) -> tuple[float, float]:
    """(上残桩, 下残桩) mm；idxs 是该网络用到的层索引集合。"""
    lo, hi = min(idxs), max(idxs)
    return layer_z(st, lo), total_mm(st) - layer_z(st, hi)


def resonant_ghz(stub_mm: float, er: float) -> float:
    if stub_mm <= 0:
        return float("inf")
    return C0 / (4.0 * stub_mm * 1e-3 * math.sqrt(er)) / 1e9


def antipad_cap_pf(stub_mm: float, d_mm: float, clearance_mm: float, er: float) -> float:
    """残桩段的反焊盘电容，pF。stub=0 时没有多余铜，返回 0。"""
    if stub_mm <= 0:
        return 0.0
    r_ant = (d_mm + 2 * clearance_mm) / 2.0
    r_hole = d_mm / 2.0
    area = math.pi * (r_ant ** 2 - r_hole ** 2) * 1e-6      # m²
    c = EPS0 * er * area / (stub_mm * 1e-3)
    return c * 1e12


def analyze(board: dict, rate_gbps: float = 0.0, clearance: float = 0.25,
            er: float | None = None, warn_ratio: float = 3.0,
            stub_override: float | None = None, include_auto: bool = False,
            target_stub: float = 0.25):
    st = board["stackup"]
    if er is None:
        er = st.gaps[0][0].er if st.gaps else 4.3
    nyq = rate_gbps / 2.0 if rate_gbps else 0.0
    total = total_mm(st)

    lay = defaultdict(set)
    for t in board["tracks"]:
        lay[t["net"]].add(layer_index(board, t["layer"]))
    vias = defaultdict(list)
    for v in board["vias"]:
        vias[v["net"]].append(v)

    rows = []
    skipped = 0
    for net, vs in vias.items():
        idxs = lay.get(net)
        if not idxs:
            continue
        if net.startswith("$") and not include_auto:
            continue
        if len(idxs) < 2 and stub_override is None:
            # 整条网络只在一层上，过孔只能是盲孔/盘中孔，通孔残桩模型不适用
            skipped += 1
            continue
        top, bot = stub_of(st, idxs)
        worst = max(top, bot)
        if stub_override is not None:
            worst = stub_override
        d = max(v["d"] for v in vs)
        f = resonant_ghz(worst, er)
        c = antipad_cap_pf(worst, d, clearance, er)
        bd = None
        if worst > target_stub:
            side = "bottom" if bot >= top else "top"
            bd = {"side": side, "depth_mm": worst - target_stub,
                  "residual_mm": target_stub}
        rows.append({
            "net": net, "vias": len(vs), "layers": len(idxs),
            "stub_top": top, "stub_bottom": bot, "stub": worst,
            "d": d, "f_ghz": f, "c_pf": c, "backdrill": bd,
            "z_at_nyq": (1.0 / (2 * math.pi * nyq * 1e9 * c * 1e-12)) if (nyq and c) else None,
        })
    rows.sort(key=lambda r: (r["stub"], r["vias"]), reverse=True)

    findings = []
    if nyq:
        bad = [r for r in rows if r["f_ghz"] < warn_ratio * nyq]
        if bad:
            w = bad[0]
            findings.append({
                "type": "过孔残桩谐振接近奈奎斯特",
                "sev": "high" if w["f_ghz"] < 1.5 * nyq else "mid",
                "detail": (f"{len(bad)} 个网络的残桩 λ/4 谐振低于 {warn_ratio:g}×Nyquist"
                           f"（{nyq:g}GHz）：最差 {w['net']} 残桩 {w['stub']:.2f}mm → "
                           f"{w['f_ghz']:.1f}GHz"),
                "fix": "改盲埋孔/背钻，或把该网络换到更靠外的层；至少把残桩压到 1/3 以下",
            })
    return {"total_mm": total, "er": er, "clearance": clearance,
            "rate_gbps": rate_gbps, "nyquist_ghz": nyq, "rows": rows[:40],
            "n_nets": len(rows), "skipped": skipped, "findings": findings,
            "target_stub": target_stub,
            "max_stub": rows[0]["stub"] if rows else 0.0}
