"""把已有 epcb2 追加成 4 层（保留全部图元）。

做法：在文件末尾追加高 ticket 的 LAYER / LAYER_PHYS 记录。
加载器按 ticket 后写覆盖先写，所以不必动原有记录。
目标叠构：JLC04161H-7628（L1/L4 1.6mil，L2/L3 0.6mil，
7628 PP 0.2104mm@4.4 / 芯板 1.065mm@4.6 / 7628 PP 0.2104mm@4.4）
"""
from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

MM = 1 / 0.0254


def rec(t: str, ticket: int, rid: str | None, payload: dict) -> str:
    head = {"type": t, "ticket": ticket}
    if rid is not None:
        head["id"] = rid
    return json.dumps(head, ensure_ascii=False, separators=(",", ":")) + "||" \
        + json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "|"


def layer(lid, ltype, name, use, color, ticket):
    return rec("LAYER", ticket, json.dumps(["LAYER", lid], separators=(",", ":")), {
        "layerId": lid, "layerType": ltype, "layerName": name,
        "use": use, "show": use, "locked": False,
        "activeColor": color, "activateTransparency": 1,
        "inactiveColor": color, "inactiveTransparency": 0.5 if use else 1,
    })


def phys(lid, material, thickness, er, zindex, ticket, loss=0.0):
    return rec("LAYER_PHYS", ticket, json.dumps(["LAYER_PHYS", lid], separators=(",", ":")), {
        "material": material, "thickness": round(thickness, 4),
        "permittivity": er, "lossTangent": loss,
        "isKeepIsland": True, "zIndex": zindex,
    })


def main(path: str) -> int:
    p = Path(path)
    bak = p.with_suffix(".epcb2.bak2l")
    if not bak.exists():
        shutil.copy2(p, bak)

    t = 9000
    rows = [
        layer(15, "SIGNAL", "Inner1", True, "#999966", t + 1),
        layer(16, "SIGNAL", "Inner2", True, "#008000", t + 2),
        layer(361, "SUBSTRATE", "Dielectric1", False, "#000000", t + 3),
        layer(362, "SUBSTRATE", "Dielectric2", False, "#000000", t + 4),
        layer(363, "SUBSTRATE", "Dielectric3", False, "#000000", t + 5),
        phys(1, "", 1.6, 0, 1000, t + 10),
        phys(361, "FR4", 0.2104 * MM, 4.4, 1001, t + 11),
        phys(15, "", 0.6, 0, 2000, t + 12),
        phys(362, "FR4", 1.065 * MM, 4.6, 2001, t + 13),
        phys(16, "", 0.6, 0, 3000, t + 14),
        phys(363, "FR4", 0.2104 * MM, 4.4, 3001, t + 15),
        phys(2, "", 1.6, 0, 9000, t + 16),
    ]

    text = p.read_text(encoding="utf-8")
    if not text.endswith("\n"):
        text += "\n"
    p.write_text(text + "\n".join(rows) + "\n", encoding="utf-8")
    print(f"追加 {len(rows)} 条记录 -> {p}（备份 {bak.name}）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1]))
