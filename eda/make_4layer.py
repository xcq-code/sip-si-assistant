"""把一块空 PCB 写成 4 层 1.6mm（嘉立创 JLC04161H-7628）的 epcb2。

只用 LAYER + LAYER_PHYS 两类记录：前者决定层是否存在/启用，后者决定物理叠层。
这是 API 写不进去时的落地路径。
"""
from __future__ import annotations

import json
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


def phys(lid, material, thickness, er, zindex, ticket):
    return rec("LAYER_PHYS", ticket, json.dumps(["LAYER_PHYS", lid], separators=(",", ":")), {
        "material": material, "thickness": round(thickness, 4),
        "permittivity": er, "lossTangent": 0.02 if material == "" else 0,
        "isKeepIsland": True, "zIndex": zindex,
    })


def build(title: str, uuid: str) -> str:
    t = 100
    out = [
        rec("DOCHEAD", 1, None, {"docType": "PCB", "client": "4layer", "uuid": uuid,
                                 "updateTime": 1796535427866, "version": "1796535427866",
                                 "editVersion": "4.1.126", "user": {}}),
        rec("META", 2, "META", {"title": title, "parent": "", "source": "", "board": "", "zIndex": None}),
    ]

    # 图层（丝印/阻焊/锡膏/铜/介电）
    out += [
        layer(3, "SILKSCREEN", "Top Silkscreen Layer", True, "#ffffff", t + 1),
        layer(4, "SILKSCREEN", "Bottom Silkscreen Layer", True, "#ffffff", t + 2),
        layer(5, "SOLDER_MASK", "Top Solder Mask Layer", True, "#8800ff", t + 3),
        layer(6, "SOLDER_MASK", "Bottom Solder Mask Layer", True, "#8800ff", t + 4),
        layer(7, "PASTE_MASK", "Top Paste Mask Layer", True, "#888888", t + 5),
        layer(8, "PASTE_MASK", "Bottom Paste Mask Layer", True, "#888888", t + 6),
        layer(1, "TOP", "Top Layer", True, "#ff0000", t + 7),
        layer(15, "SIGNAL", "Inner1", True, "#999966", t + 8),
        layer(16, "SIGNAL", "Inner2", True, "#008000", t + 9),
        layer(2, "BOTTOM", "Bottom Layer", True, "#0000ff", t + 10),
        layer(361, "SUBSTRATE", "Dielectric1", False, "#000000", t + 11),
        layer(362, "SUBSTRATE", "Dielectric2", False, "#000000", t + 12),
        layer(363, "SUBSTRATE", "Dielectric3", False, "#000000", t + 13),
    ]

    # 物理叠层：JLC04161H-7628
    out += [
        phys(3, "", 0, 0, 1, t + 20),
        phys(7, "", 0, 0, 2, t + 21),
        phys(5, "", 0.394, 3.3, 3, t + 22),
        phys(1, "", 1.6, 0, 1000, t + 23),                             # 外层 1.6 mil
        phys(361, "FR4", 0.2104 * MM, 4.4, 1001, t + 24),              # 7628 PP
        phys(15, "", 0.6, 0, 2000, t + 25),                            # 内层 0.6 mil
        phys(362, "FR4", 1.065 * MM, 4.6, 2001, t + 26),               # 芯板
        phys(16, "", 0.6, 0, 3000, t + 27),
        phys(363, "FR4", 0.2104 * MM, 4.4, 3001, t + 28),
        phys(2, "", 1.6, 0, 9000, t + 29),
        phys(6, "", 0.394, 3.3, 10000, t + 30),
        phys(8, "", 0, 0, 10001, t + 31),
        phys(4, "", 0, 0, 10002, t + 32),
    ]
    return "\n".join(out)


def main(path: str, title: str, uuid: str) -> int:
    p = Path(path)
    p.write_text(build(title, uuid), encoding="utf-8")
    print(f"写入 {p}  ({p.stat().st_size} B)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1], sys.argv[2], sys.argv[3]))
