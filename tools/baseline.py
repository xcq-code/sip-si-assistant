"""多板回归基线：把同一组检查跑在多块板上，落一份 CSV，下次对比看有没有退化。

跑四项：DDR 等长、过孔残桩、板级统计、眼图/抖动（每块板取最长的高速网络，
固定参考速率）。基线是"每次改动都能跑"的东西，所以眼图只解一条代表网络，
不做全板普查；要逐网络签核用 `link` / `eye`。

用法：
    python tools/baseline.py out/p_*.json --out out/baseline.csv
    python tools/baseline.py out/p_*.json --compare out/baseline.csv
    python tools/baseline.py out/p_*.json --no-eye        # 只跑几何三项
"""
import argparse
import csv
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sip import board as B, budget as BU, ddr, jitter as J, via  # noqa: E402

FIELDS = ["board", "layers", "nets", "tracks", "vias", "ddr_groups", "ddr_fail",
          "dq_spread_max", "ck_delta", "stub_max", "via_risk", "thickness",
          "eye_net", "eye_len_mm", "eye_h", "eye_w_ui", "dj_ps", "tj_ps"]

POWER = ("GND", "VCC", "VDD", "VSS", "VBUS", "VBAT", "PWR", "VREF", "VIN",
         "AVDD", "DVDD", "VDDIO", "3V3", "5V", "1V8", "1V2", "0V9", "12V")
CTRL = ("HPD", "HOT", "RESET", "RST", "DET", "INT", "SEL", "BOOT", "LED",
        "SCL", "SDA", "SCK", "MISO", "MOSI", "SWD", "SWCLK", "JTAG",
        "REFCLK", "EN-", "_EN", "EN_", "-EN")
# 协议优先级：同一块板优先拿数据 lane，不拿复位/热插拔/使能这类控制线
RANK = (("PCIE", 9), ("USB", 8), ("HDMI", 7), ("SATA", 6), ("EDP", 5),
        ("LPDDR", 5), ("DDR", 4), ("MIPI", 3), ("DQS", 2), ("CLK", 1), ("CK", 1))


def _net_len(board):
    out = {}
    for t in board["tracks"]:
        n = (t.get("net") or "").upper()
        if n:
            out[n] = out.get(n, 0.0) + math.hypot(t["x2"] - t["x1"], t["y2"] - t["y1"])
    return out


def _rank(net: str) -> int:
    for tok, r in RANK:
        if tok in net:
            return r
    return 0


def _pick_net(board):
    """最像高速数据线的网络：先看协议优先级，再看长度；控制线/电源排除。"""
    lens = _net_len(board)
    cand = []
    for n, l in lens.items():
        if any(p in n for p in POWER) or any(c in n for c in CTRL):
            continue
        r = _rank(n)
        if r:
            cand.append((r, l, n))
    if cand:
        return max(cand)[2]
    # 没有协议名可认（小板常把网络叫 NET1/IO2），退到最长的 TX/RX/DATA 类信号线
    rest = [(l, n) for n, l in lens.items()
            if not any(p in n for p in POWER) and not any(c in n for c in CTRL)
            and any(t in n for t in ("TX", "RX", "D+", "D-", "DATA"))]
    return max(rest)[1] if rest else None


def _eye(b, rate_gbps, rj_ps):
    net = _pick_net(b)
    if not net:
        return {"eye_net": "", "eye_len_mm": "", "eye_h": "",
                "eye_w_ui": "", "dj_ps": "", "tj_ps": ""}
    segs = BU.segments(b, net)
    if not segs:
        return {"eye_net": net, "eye_len_mm": "", "eye_h": "",
                "eye_w_ui": "", "dj_ps": "", "tj_ps": ""}
    r = J.analyze(segs, rate_gbps, rj_ps=rj_ps, ber=1e-12)
    if not r.get("ok"):
        return {"eye_net": net, "eye_len_mm": round(BU.total_length(segs) * 1e3, 2),
                "eye_h": "", "eye_w_ui": "", "dj_ps": "", "tj_ps": ""}
    return {"eye_net": net,
            "eye_len_mm": round(BU.total_length(segs) * 1e3, 2),
            "eye_h": round(r["eye_height"], 3),
            "eye_w_ui": round(r["eye_width_ui"], 3),
            "dj_ps": round(r["dj_pp_ps"], 2),
            "tj_ps": round(r["tj_ps"], 2)}


def one(path: str, rate_gbps: float = 5.0, rj_ps: float = 1.0,
        with_eye: bool = True) -> dict:
    b = B.load_board(path)
    d = ddr.analyze(b)
    v = via.analyze(b, rate_gbps=6.4)
    row = {
        "board": os.path.basename(path),
        "layers": b["stackup"].n_layers,
        "nets": len({t["net"] for t in b["tracks"]}),
        "tracks": len(b["tracks"]),
        "vias": len(b["vias"]),
        "ddr_groups": len(d.get("groups", [])),
        "ddr_fail": sum(1 for g in d.get("groups", []) if not g["ok"]),
        "dq_spread_max": round(max([g["spread"] for g in d.get("groups", [])] or [0]), 3),
        "ck_delta": round((d.get("ck") or {}).get("delta", 0.0), 3),
        "stub_max": round(v.get("max_stub", 0.0), 3),
        "via_risk": len(v.get("findings", [])),
        "thickness": round(v.get("total_mm", 0.0), 3),
    }
    row.update(_eye(b, rate_gbps, rj_ps) if with_eye else
               {k: "" for k in ("eye_net", "eye_len_mm", "eye_h",
                                "eye_w_ui", "dj_ps", "tj_ps")})
    return row


def _f(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _regressions(r: dict, o: dict) -> tuple[list[str], list[str]]:
    """返回 (变差项, 提示项)。阈值是为了不被数值噪声触发。"""
    diffs, notes = [], []
    for k in ("ddr_fail", "dq_spread_max", "stub_max", "via_risk"):
        a, b = _f(r.get(k)), _f(o.get(k))
        if a is not None and b is not None and a > b + 1e-9:
            diffs.append(f"{k} {o[k]}→{r[k]}")
    for k, drop in (("eye_h", 0.02), ("eye_w_ui", 0.02)):
        a, b = _f(r.get(k)), _f(o.get(k))
        if a is not None and b is not None and a < b - drop:
            diffs.append(f"{k} {o[k]}→{r[k]}")
    for k, rise in (("dj_ps", 1.0), ("tj_ps", 1.0)):
        a, b = _f(r.get(k)), _f(o.get(k))
        if a is not None and b is not None and a > b + rise:
            diffs.append(f"{k} {o[k]}→{r[k]}")
    if r.get("eye_net") and o.get("eye_net") and r["eye_net"] != o["eye_net"]:
        notes.append(f"基准网络 {o['eye_net']}→{r['eye_net']}")
    return diffs, notes


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("boards", nargs="+")
    ap.add_argument("--out", default="out/baseline.csv")
    ap.add_argument("--compare", default="", help="拿旧 CSV 对比，标出退化的项")
    ap.add_argument("--rate", type=float, default=5.0, help="眼图参考速率 Gb/s")
    ap.add_argument("--rj", type=float, default=1.0, help="RJ RMS ps")
    ap.add_argument("--no-eye", action="store_true", help="跳过眼图，只跑几何三项")
    a = ap.parse_args()

    rows = [one(p, a.rate, a.rj, not a.no_eye) for p in a.boards]
    os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
    with open(a.out, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(rows)
    print(f"{len(rows)} 块板 → {a.out}")
    for r in rows:
        if r.get("eye_net"):
            print(f"  {r['board']}: {r['eye_net']}  {r['eye_len_mm']}mm  "
                  f"眼高 {r['eye_h']}  眼宽 {r['eye_w_ui']}UI  TJ {r['tj_ps']}ps")

    if a.compare and os.path.exists(a.compare):
        old = {r["board"]: r for r in csv.DictReader(open(a.compare, encoding="utf-8"))}
        worse = 0
        for r in rows:
            o = old.get(r["board"])
            if not o:
                print(f"  + {r['board']}：新板，无基线")
                continue
            diffs, notes = _regressions(r, o)
            for n in notes:
                print(f"  · {r['board']}：{n}（眼图数值不可直接跨网络比较）")
            if diffs:
                worse += 1
                print(f"  ↑ {r['board']}：" + "，".join(diffs))
        print("没有退化" if not worse else f"{worse} 块板有指标变差")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
