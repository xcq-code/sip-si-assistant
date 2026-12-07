"""同一块板、不同叠层的对照：走线几何不变，只换叠层，看阻抗与检查结论怎么变。

用法：python tools/compare.py out/split_geometry.json out/board4l_geometry.json
输出：控制台表格 + out/compare_stackup.csv
"""
from __future__ import annotations

import csv
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sip import board as bmod  # noqa: E402

ROWS = ("叠层铜层数", "总厚(mm)", "走线段数", "阻抗范围(Ω)", "跨分割", "回流地孔", "参考面缺失")


def profile(path: str):
    b = bmod.load_board(path)
    r = bmod.check_board(b)
    zs = [s["z"] for s in r["segs"] if s["z"] == s["z"]]
    f = r["findings"]
    return {
        "叠层铜层数": b["stackup"].n_layers,
        "总厚(mm)": round(b["stackup"].total_calc(), 3),
        "走线段数": len(b["tracks"]),
        "阻抗范围(Ω)": f"{min(zs):.1f}~{max(zs):.1f}" if zs else "-",
        "跨分割": sum(1 for x in f if x["type"] == "跨分割回流断裂"),
        "回流地孔": sum(1 for x in f if "地孔" in x["type"]),
        "参考面缺失": sum(1 for x in f if x["type"] == "参考面缺失"),
    }


def main(a: str, b: str) -> int:
    rows = [profile(a), profile(b)]
    labels = [Path(a).stem, Path(b).stem]

    w = max(len(r) for r in ROWS)
    print("指标".ljust(w + 2) + "".join(l.ljust(16) for l in labels))
    for k in ROWS:
        print(k.ljust(w + 2 - len(k) * 0) + "".join(str(r[k]).ljust(16) for r in rows))

    out = Path("out/compare_stackup.csv")
    out.parent.mkdir(exist_ok=True)
    with out.open("w", newline="", encoding="utf-8-sig") as fh:
        wtr = csv.writer(fh)
        wtr.writerow(["指标", *labels])
        for k in ROWS:
            wtr.writerow([k, *(r[k] for r in rows)])
    print(f"\n写表：{out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1], sys.argv[2]))
