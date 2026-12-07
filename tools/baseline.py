"""多板回归基线：把同一组检查跑在多块板上，落一份 CSV，下次对比看有没有退化。

只跑便宜且与几何强相关的三项（DDR 等长、过孔残桩、板级统计），不做逐段场解——
基线是"每天/每次改动都能跑"的东西，不是完整报告。

用法：
    python tools/baseline.py out/p_*.json --out out/baseline.csv
    python tools/baseline.py out/p_*.json --compare out/baseline.csv
"""
import argparse
import csv
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sip import board as B, ddr, via  # noqa: E402

FIELDS = ["board", "layers", "nets", "tracks", "vias", "ddr_groups", "ddr_fail",
          "dq_spread_max", "ck_delta", "stub_max", "via_risk", "thickness"]


def one(path: str) -> dict:
    b = B.load_board(path)
    d = ddr.analyze(b)
    v = via.analyze(b, rate_gbps=6.4)
    ext = (d.get("groups") or [{}])
    return {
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


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("boards", nargs="+")
    ap.add_argument("--out", default="out/baseline.csv")
    ap.add_argument("--compare", default="", help="拿旧 CSV 对比，标出退化的项")
    a = ap.parse_args()

    rows = [one(p) for p in a.boards]
    os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
    with open(a.out, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(rows)
    print(f"{len(rows)} 块板 → {a.out}")

    if a.compare and os.path.exists(a.compare):
        old = {r["board"]: r for r in csv.DictReader(open(a.compare, encoding="utf-8"))}
        worse = 0
        for r in rows:
            o = old.get(r["board"])
            if not o:
                print(f"  + {r['board']}：新板，无基线")
                continue
            diffs = []
            for k in ("ddr_fail", "dq_spread_max", "stub_max", "via_risk"):
                if float(r[k]) > float(o[k]) + 1e-9:
                    diffs.append(f"{k} {o[k]}→{r[k]}")
            if diffs:
                worse += 1
                print(f"  ↑ {r['board']}：" + "，".join(diffs))
        print("没有退化" if not worse else f"{worse} 块板有指标变差")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
