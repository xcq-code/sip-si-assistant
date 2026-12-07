"""DDR 等长与拓扑检查：组内偏移、DQS/DQ 关系、CK/地址，以及多点负载的拓扑类型。

只做“能从几何上量出来”的事，不做时序仿真：
  · 长度 = 走线中心线长度之和（不含过孔纵向，过孔数单独给）
  · 时差 = 长度差 × 6.8 ps/mm（εeff≈4.2 时的经验值，可按叠层改）
  · 拓扑 = 把网络看成图，端点/分支点数 → 点对点 / 菊花链 / T 型

判据默认用板级常用经验值（DQ 组内 2mm、DQS-DQ 2mm、CK-地址 5mm），
可以命令行改。这些不是 JEDEC 原文，够用来判“要不要返工”。
"""
from __future__ import annotations

import math
import re
from collections import defaultdict, deque

PS_PER_MM = 6.8

_DQ = re.compile(r"DQ(\d+)")
_DQS = re.compile(r"(?:RDQS|DQS)(\d*)([PN])?")
_WCK = re.compile(r"WCK(\d*)([PN])?")
_DM = re.compile(r"(?:DMI|DM)(\d+)")
_CK = re.compile(r"(?:^|_)(?:CLK|CK)([PN])?(?:_|$)")
_ADDR = re.compile(r"^(?:A|BA|BG|CS|CA|RAS|CAS|WE|CKE|ODT|ACT|PAR|ALERT)\d*$")
_RANK = re.compile(r"_(A|B)$")


def parse(net: str):
    """把网络名的“总线内部分”拆成 (kind, lane, side, rank)；不是 DDR 网络返回 None。

    调用方先剥掉总线前缀（LPDDR5_ / DDR0_ 之类），这里只认 DQ0_A、RDQS0P_A、CLKP_A 这种。
    """
    u = net.upper()
    rank = None
    m = _RANK.search(u)
    if m:
        rank = m.group(1)
        u = u[:m.start()]
    core = u.split("_")[-1] if "_" in u else u

    m = _WCK.search(core)
    if m:
        return ("wck", int(m.group(1) or 0), m.group(2) or "P", rank)
    m = _DQS.search(core)
    if m:
        return ("dqs", int(m.group(1) or 0), m.group(2) or "P", rank)
    m = _DQ.search(core)
    if m:
        return ("dq", int(m.group(1)), None, rank)
    m = _DM.search(core)
    if m:
        return ("dm", int(m.group(1)), None, rank)
    m = _CK.search(core)
    if m:
        return ("ck", 0, m.group(1), rank)
    if _ADDR.match(core):
        return ("addr", 0, None, rank)
    return None


def bus_prefixes(nets) -> list[str]:
    """从 DQ 网络名找出总线前缀，例如 LPDDR5_DQ0_A -> LPDDR5_。

    只靠 A0/CS 这类短名字去匹配会把 GPIO2_A6 也算成地址线，必须先限定总线。
    """
    out = set()
    for n in nets:
        u = n.upper()
        for m in re.finditer(r"DQ(\d)", u):
            i = m.start()
            if i > 0 and not u[i - 1].isalnum():
                out.add(n[:i])
    return sorted(out, key=len, reverse=True)


# ------------------------------------------------------------------ 图
def _topology(segs):
    """segments -> {endpoints, branches, total, diameter, kind}。"""
    if not segs:
        return None
    adj = defaultdict(list)
    total = 0.0
    for s in segs:
        a = (round(s["x1"], 3), round(s["y1"], 3))
        b = (round(s["x2"], 3), round(s["y2"], 3))
        if a == b:
            continue
        w = math.hypot(s["x2"] - s["x1"], s["y2"] - s["y1"])
        adj[a].append((b, w))
        adj[b].append((a, w))
        total += w
    if not adj:
        return None
    deg = {k: len(v) for k, v in adj.items()}
    ends = [k for k, d in deg.items() if d == 1]
    branches = [k for k, d in deg.items() if d >= 3]

    def far(src):
        dist = {src: 0.0}
        q = deque([src])
        while q:
            u = q.popleft()
            for v, w in adj[u]:
                if v not in dist:
                    dist[v] = dist[u] + w
                    q.append(v)
        k = max(dist, key=dist.get)
        return k, dist[k]

    if not ends:
        return {"endpoints": 0, "branches": len(branches), "total": total,
                "diameter": total, "kind": "环形/闭合"}
    a, _ = far(ends[0])
    b, diam = far(a)
    if not branches:
        kind = "点对点"
    elif total / max(diam, 1e-9) < 1.35:
        kind = "菊花链（fly-by，含短桩）"
    else:
        kind = "T 型 / 星型"
    return {"endpoints": len(ends), "branches": len(branches), "total": total,
            "diameter": diam, "kind": kind}


# ------------------------------------------------------------------ 检查
def analyze(board: dict, tol_dq=2.0, tol_dqs=2.0, tol_ck=5.0, ps_per_mm=PS_PER_MM,
            via_mm=None, max_topology_nets=6):
    st = board.get("stackup")
    if via_mm is None:
        try:
            via_mm = float(st.total_calc())
        except Exception:
            via_mm = 0.0
    by_net = defaultdict(list)
    for t in board["tracks"]:
        by_net[t["net"]].append(t)
    vias = defaultdict(int)
    for v in board.get("vias", []):
        vias[v["net"]] += 1

    prefixes = bus_prefixes(by_net)
    items = {}
    for net, segs in by_net.items():
        pre = next((p for p in prefixes if net.upper().startswith(p.upper())), None)
        if pre is None:
            continue
        p = parse(net[len(pre):])
        if p is None:
            continue
        ln = sum(math.hypot(s["x2"] - s["x1"], s["y2"] - s["y1"]) for s in segs)
        ln += vias.get(net, 0) * via_mm
        items[net] = {"net": net, "kind": p[0], "lane": p[1], "side": p[2],
                      "rank": p[3], "len": ln, "vias": vias.get(net, 0),
                      "layers": len({s["layer"] for s in segs}), "prefix": pre,
                      "w": sorted(s.get("w", 0.1) for s in segs)[len(segs) // 2]}
    if not items:
        return {"found": False, "groups": [], "findings": [],
                "nets": 0, "note": "没有识别到 DDR 网络（DQ/DQS/DM/CK/A* 命名）"}

    groups = []
    findings = []
    lanes = defaultdict(lambda: {"dq": {}, "dqs": {}, "dm": {}})
    for net, it in items.items():
        if it["kind"] == "dq":
            lanes[(it["rank"], it["lane"] // 8)]["dq"][net] = it
        elif it["kind"] == "dqs":
            lanes[(it["rank"], it["lane"])]["dqs"][net] = it
        elif it["kind"] == "dm":
            lanes[(it["rank"], it["lane"])]["dm"][net] = it

    for (rank, lane), g in sorted(lanes.items(), key=lambda kv: (str(kv[0][0]), kv[0][1])):
        dq = sorted(g.get("dq", {}).values(), key=lambda x: x["net"])
        if not dq:
            continue
        lengths = [x["len"] for x in dq]
        lo, hi = min(lengths), max(lengths)
        spread = hi - lo
        gd = {"rank": rank, "lane": lane, "n_dq": len(dq),
              "min": lo, "max": hi, "spread": spread,
              "skew_ps": spread * ps_per_mm, "ok": spread <= tol_dq,
              "dqs": {}, "dq_mean": sum(lengths) / len(lengths),
              "lengths": {x["net"]: x["len"] for x in dq},
              "widths": {x["net"]: x["w"] for x in dq}}
        for net, it in sorted(g.get("dqs", {}).items()):
            gd["dqs"][it["side"] or "P"] = it["len"]
        if gd["dqs"]:
            ps = [v for k, v in gd["dqs"].items()]
            gd["dqs_mean"] = sum(ps) / len(ps)
            gd["dqs_pn_skew"] = (max(ps) - min(ps)) if len(ps) > 1 else 0.0
            gd["dqs_to_dq"] = abs(gd["dqs_mean"] - gd["dq_mean"])
        groups.append(gd)
        if spread > tol_dq:
            worst = max(dq, key=lambda x: x["len"])
            shortest = min(dq, key=lambda x: x["len"])
            findings.append({
                "type": "DQ 组内不等长", "sev": "high" if spread > tol_dq * 1.5 else "mid",
                "detail": (f"{rank or ''} lane{lane}：{len(dq)} 根 DQ 长度 {lo:.2f}~{hi:.2f}mm，"
                           f"极差 {spread:.2f}mm（{spread*ps_per_mm:.0f}ps）> {tol_dq:g}mm"),
                "where": f"{worst['net']} 最长，{shortest['net']} 最短",
                "fix": "在短线一侧蛇形补偿；注意别破坏组内间距与参考面",
            })
        if gd.get("dqs") and gd.get("dqs_to_dq", 0) > tol_dqs:
            findings.append({
                "type": "DQS 与 DQ 不匹配", "sev": "high",
                "detail": (f"{rank or ''} lane{lane}：DQS 均值 {gd['dqs_mean']:.2f}mm，"
                           f"DQ 均值 {gd['dq_mean']:.2f}mm，差 {gd['dqs_to_dq']:.2f}mm "
                           f"（{gd['dqs_to_dq']*ps_per_mm:.0f}ps）> {tol_dqs:g}mm"),
                "where": "/".join(sorted(g.get("dqs", {}))),
                "fix": "DQS 与 DQ 同组同层布线，长度差压到组内同一档",
            })
        if gd.get("dqs_pn_skew", 0) > tol_dqs:
            findings.append({
                "type": "DQS 对内失配", "sev": "mid",
                "detail": (f"{rank or ''} lane{lane}：DQS P/N 差 {gd['dqs_pn_skew']:.2f}mm "
                           f"（{gd['dqs_pn_skew']*ps_per_mm:.0f}ps）"),
                "where": "/".join(sorted(g.get("dqs", {}))),
                "fix": "对内等长补偿，保持差分间距",
            })

    # CK 与 地址/命令
    ck = {n: it for n, it in items.items() if it["kind"] == "ck"}
    addr = {n: it for n, it in items.items() if it["kind"] == "addr"}
    ck_stats = {}
    if ck and addr:
        ck_mean = sum(x["len"] for x in ck.values()) / len(ck)
        a_lo = min(x["len"] for x in addr.values())
        a_hi = max(x["len"] for x in addr.values())
        d = max(abs(a_lo - ck_mean), abs(a_hi - ck_mean))
        ck_stats = {"ck_mean": ck_mean, "addr_min": a_lo, "addr_max": a_hi,
                    "delta": d, "skew_ps": d * ps_per_mm, "ok": d <= tol_ck}
        if d > tol_ck:
            findings.append({
                "type": "CK 与地址/命令不匹配", "sev": "mid",
                "detail": (f"CK 均值 {ck_mean:.2f}mm，地址/命令 {a_lo:.2f}~{a_hi:.2f}mm，"
                           f"最大差 {d:.2f}mm（{d*ps_per_mm:.0f}ps）> {tol_ck:g}mm"),
                "where": "、".join(sorted(ck)[:3]),
                "fix": "CK 与地址/命令按同一参考长度对齐，注意 fly-by 拓扑下逐颗 DRAM 的支路长度",
            })

    # 拓扑
    topo = []
    for net, it in items.items():
        if it["kind"] not in ("dq", "dqs", "ck", "addr"):
            continue
        t = _topology(by_net[net])
        if t and it["kind"] in ("dq", "addr"):
            topo.append({"net": net, **t})
    kinds = defaultdict(list)
    for t in topo:
        kinds[t["kind"]].append(t["net"])
    multi = [t for t in topo if t["branches"] > 0]
    if multi:
        worst = max(multi, key=lambda t: t["total"] / max(t["diameter"], 1e-9))
        findings.append({
            "type": "多点负载拓扑", "sev": "low",
            "detail": (f"{len(multi)} 个网络有分支："
                       + "、".join(f"{k}×{len(v)}" for k, v in kinds.items())
                       + f"；分支最多的是 {worst['net']}（{worst['branches']} 个节点，{worst['kind']}）"),
            "where": "/".join(sorted(n for n in kinds.get("T 型 / 星型", [])[:3])),
            "fix": "fly-by 时保证每颗 DRAM 的桩长一致；T 型要保证两臂等长",
        })

    comp = compensate(groups)
    return {"found": True, "groups": groups, "findings": findings,
            "ck": ck_stats, "topology": topo[:max_topology_nets],
            "topology_kinds": {k: len(v) for k, v in kinds.items()},
            "compensation": comp,
            "via_mm": via_mm, "nets": len(items)}


def _meander_table(delta: float, w: float, pitch_ratio=4.0,
                   bends=(2, 3, 4, 5, 6), a_lo=0.15, a_hi=1.2):
    """给一段要补的长度，反推蛇形参数：U 弯个数 n、幅值 A、节距 p。

    直角近似下每个 U 弯补 2A，所以取 A = delta/(2n) 就能精确补上，不留余量。
    在 n=2..6 里挑幅值贴近 4 倍线宽的方案（太浅占地方、太深容易跟邻居耦合）。
    """
    best = None
    for n in bends:
        a = delta / (2.0 * n)
        if not (a_lo <= a <= a_hi) or a < 1.5 * w:
            continue
        score = abs(a - 4.0 * w)     # 幅值贴近 4 倍线宽最好布
        cand = {"amp": a, "bends": n, "pitch": pitch_ratio * a, "added": 0.0,
                "score": score}
        if best is None or cand["score"] < best["score"]:
            best = cand
    if best is None:
        n = max(2, min(6, int(round(delta / (2 * 0.4)))))
        a = delta / (2.0 * n)
        best = {"amp": a, "bends": n, "pitch": pitch_ratio * a, "added": 0.0, "score": 0}
    best.pop("score", None)
    return best


def compensate(groups: list) -> list:
    """对每个超差的 byte lane 给出"哪根线补多少、怎么补"。"""
    out = []
    for g in groups:
        if g.get("ok") or not g.get("lengths"):
            continue
        target = g["max"]
        for net, ln in sorted(g["lengths"].items()):
            delta = target - ln
            if delta <= 0.02:
                continue
            w = g.get("widths", {}).get(net, 0.1)
            m = _meander_table(delta, w)
            out.append({"net": net, "rank": g.get("rank"), "lane": g["lane"],
                        "delta_mm": delta, "delta_ps": delta * PS_PER_MM,
                        "amp_mm": m["amp"], "bends": m["bends"],
                        "pitch_mm": m["pitch"], "over_mm": m["added"],
                        "w_mm": w})
    out.sort(key=lambda x: (str(x["rank"]), x["lane"], -x["delta_mm"]))
    return out
