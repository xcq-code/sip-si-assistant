"""对一批真实工程跑板级检查，输出对照表。

用法：python tools/scan_real.py out/p_rk3566.json out/p_rk3576.json ...
输出：控制台 + out/real_boards.csv
"""
from __future__ import annotations

import csv
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sip import board as bmod  # noqa: E402

COLS = ("工程", "层数", "总厚mm", "走线", "网络", "过孔", "信号Z Ω", "跨分割", "颈缩",
        "地孔", "差分", "串扰dB", "耗时s")


def one(path: str):
    import time
    t0 = time.time()
    b = bmod.load_board(path)
    r = bmod.check_board(b)
    dt = time.time() - t0
    st = r["stats"]

    def cnt(t):
        return sum(1 for f in r["findings"] if f["type"] == t)

    return {
        "工程": Path(path).stem.replace("p_", ""),
        "层数": b["stackup"].n_layers,
        "总厚mm": round(b["stackup"].total_calc(), 2),
        "走线": len(b["tracks"]),
        "网络": len({t["net"] for t in b["tracks"]}),
        "过孔": len(b["vias"]),
        "信号Z Ω": f"{st['sig_min']:.0f}~{st['sig_max']:.0f}" if st.get("sig_min") else "-",
        "跨分割": cnt("跨分割回流断裂"),
        "颈缩": cnt("线宽突变"),
        "地孔": sum(1 for f in r["findings"] if "地孔" in f["type"]),
        "差分": cnt("差分对内失配"),
        "串扰dB": (f"{r['xtalk']['worst_db']:.0f}" if (r.get("xtalk") or {}).get("worst_db") is not None else "-"),
        "耗时s": round(dt, 1),
    }


def main(paths) -> int:
    rows = [one(p) for p in paths]
    widths = {c: max(max(len(str(row[c])) for row in rows), len(c)) + 2 for c in COLS}
    print("".join(str(c).ljust(widths[c]) for c in COLS))
    for r in rows:
        print("".join(str(r[c]).ljust(widths[c]) for c in COLS))

    out = Path("out/real_boards.csv")
    out.parent.mkdir(exist_ok=True)
    with out.open("w", newline="", encoding="utf-8-sig") as fh:
        w = csv.DictWriter(fh, fieldnames=list(COLS))
        w.writeheader()
        w.writerows(rows)
    print(f"\n写表：{out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
