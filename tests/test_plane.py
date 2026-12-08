"""跨分割检测的构造用例：不依赖 EDA，纯几何。

场景：参考层两块铜中间留 5mm 槽
  - SIG_A 横穿槽          -> 必须报 1 条
  - SIG_B 在左侧铜内竖走   -> 必须不报
  - SIG_C 完全在槽里        -> 报「参考面缺失」，不报跨分割
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sip import plane  # noqa: E402


class _D:
    def __init__(self, t):
        self.t = t


class _Stack:
    n_layers = 2
    copper = [0.04, 0.04]
    gaps = [[_D(1.5)]]


def _board():
    return {"stackup": _Stack()}


# 单位统一用 mm；两块铜：x 0..26.67 与 31.75..60，槽 26.67..31.75
POLYS = {
    2: [
        plane.parse_polygon(["R", 0, 0, 26.67, 30, 0, 0], 1.0),
        plane.parse_polygon(["R", 31.75, 0, 28.25, 30, 0, 0], 1.0),
    ]
}
TRACKS = [
    {"net": "SIG_A", "layer": 1, "x1": 10, "y1": 15, "x2": 50, "y2": 15, "w": 0.254},   # 跨槽
    {"net": "SIG_B", "layer": 1, "x1": 10, "y1": 5, "x2": 10, "y2": 25, "w": 0.254},    # 不跨
    {"net": "SIG_C", "layer": 1, "x1": 27.5, "y1": 5, "x2": 30, "y2": 25, "w": 0.254},  # 全在槽里
]


def main() -> int:
    board = _board()
    board["tracks"] = TRACKS
    findings, stats = plane.check_split(board, POLYS)

    crossed = [f for f in findings if f["type"] == "跨分割回流断裂"]
    missing = [f for f in findings if f["type"] == "参考面缺失"]
    nets = {f["detail"].split()[1] for f in crossed}

    missing_expect = []
    if nets != {"SIG_A"}:
        missing_expect.append(f"跨分割应只报 SIG_A，实际 {sorted(nets)}")
    if not crossed or not (4.5 < float(crossed[0]["detail"].split("无铜段长 ")[1].split("mm")[0]) < 5.6):
        missing_expect.append("跨槽长度应约 5.1mm")
    if any("SIG_B" in f["detail"] for f in crossed):
        missing_expect.append("SIG_B 不该被判跨分割")
    if not missing:
        missing_expect.append("SIG_C 应报参考面缺失")

    print("检出：", sorted({f["type"] for f in findings}))
    print("统计：", stats)
    for f in findings:
        print(f"  [{f['sev']}] {f['type']} — {f['detail']}")
    if missing_expect:
        print("失败：", "；".join(missing_expect))
        return 1
    print("ok plane       跨分割只报 SIG_A、参考面缺失检出")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
