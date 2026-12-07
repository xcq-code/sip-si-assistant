"""把跨分割检测结果画成俯视图：铜区、走线、被切断的线段。

用法：python tools/draw_split.py out/split_geometry.json out/split_check.png
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sip import plane  # noqa: E402

MIL = 0.0254
W, H = 1600, 1180
FONT = "C:/Windows/Fonts/msyh.ttc"


def font(size):
    try:
        return ImageFont.truetype(FONT, size)
    except Exception:                                  # noqa: BLE001
        return ImageFont.load_default()


def main(src: str, dst: str) -> int:
    raw = json.loads(Path(src).read_text(encoding="utf-8"))
    tracks = [{
        "net": t.get("net", ""), "layer": int(t["layer"]),
        "x1": t["x1"] * MIL, "y1": t["y1"] * MIL,
        "x2": t["x2"] * MIL, "y2": t["y2"] * MIL, "w": t["w"] * MIL,
    } for t in raw["tracks"]]

    polys = {}
    for key in ("fills", "pours"):
        for f in raw.get(key, []):
            pts = plane.parse_polygon(f.get("poly"), MIL)
            if pts:
                polys.setdefault(int(f["layer"]), []).append((pts, f.get("net", "")))

    # 取景只按走线，避免个别铜多边形把视野撑爆
    xs = [p[0] for t in tracks for p in ((t["x1"], t["y1"]), (t["x2"], t["y2"]))]
    ys = [p[1] for t in tracks for p in ((t["x1"], t["y1"]), (t["x2"], t["y2"]))]
    if not xs:
        for ps in polys.values():
            for pts, _ in ps:
                xs += [p[0] for p in pts]
                ys += [p[1] for p in pts]
    x0, x1, y0, y1 = min(xs) - 4, max(xs) + 4, min(ys) - 4, max(ys) + 4

    pad_l, pad_t, pad_r, pad_b = 70, 130, 70, 90
    s = min((W - pad_l - pad_r) / (x1 - x0), (H - pad_t - pad_b) / (y1 - y0))

    def P(x, y):
        return (pad_l + (x - x0) * s, pad_t + (y1 - y) * s)

    img = Image.new("RGB", (W, H), "#ffffff")
    d = ImageDraw.Draw(img)

    # 铜区（跳过明显超出板范围的异常多边形）
    for layer, ps in polys.items():
        for pts, net in ps:
            px = [p[0] for p in pts]
            py = [p[1] for p in pts]
            if max(px) < x0 or min(px) > x1 or max(py) < y0 or min(py) > y1:
                continue
            if (max(px) - min(px)) > (x1 - x0) * 2 or (max(py) - min(py)) > (y1 - y0) * 2:
                continue
            d.polygon([P(x, y) for x, y in pts], fill="#dcdcdc", outline="#8a8a8a")

    # 走线：先判断是否跨分割
    plane_polys = {layer: [p for p, _ in ps] for layer, ps in polys.items()}
    masks = {L: plane.CopperMask(ps) for L, ps in plane_polys.items()}
    order = [int(l["layerId"]) for l in raw.get("stackup", {}).get("layers", [])
             if l.get("kind") == "copper" and l.get("layerId") is not None]
    crossing = set()
    for ti, t in enumerate(tracks):
        if not plane_polys:
            break
        ref = plane.reference_layer(order, t["layer"], list(plane_polys))
        if ref is None:
            continue
        pts, _ = plane._sample(t["x1"], t["y1"], t["x2"], t["y2"])
        flags = [masks[ref].covered(x, y) for x, y in pts]
        # 与 check_split 同口径：内部空洞且长度 >= 1mm 才算跨分割
        i, n = 0, len(flags)
        while i < n:
            if flags[i]:
                i += 1
                continue
            j = i
            while j < n and not flags[j]:
                j += 1
            if i > 0 and j < n:
                seg = math.hypot(pts[j - 1][0] - pts[i][0], pts[j - 1][1] - pts[i][1])
                if seg >= 1.0:
                    crossing.add(ti)
                    break
            i = j

    for i, t in enumerate(tracks):
        col = "#d81e06" if i in crossing else "#3a6fc4"
        wpx = max(1, int(t["w"] * s * 0.9)) if i not in crossing else 4
        d.line([P(t["x1"], t["y1"]), P(t["x2"], t["y2"])], fill=col, width=wpx)

    # 标注
    f_title, f_sub, f_tag = font(38), font(24), font(22)
    d.text((pad_l, 44), "跨分割检测：走线跨过地平面开槽", font=f_title, fill="#111111")
    d.text((pad_l, 92), f"{raw.get('pcb','')} · {len(tracks)} 段走线 · 铜区 {len(polys.get(2, []))+len(polys.get(1, []))} 块 · 红=回流被切断",
           font=f_sub, fill="#666666")

    for k, i in enumerate(sorted(crossing)[:4]):
        t = tracks[i]
        mx, my = (t["x1"] + t["x2"]) / 2, (t["y1"] + t["y2"]) / 2
        cx, cy = P(mx, my)
        d.ellipse([cx - 11, cy - 11, cx + 11, cy + 11], outline="#d81e06", width=3)
        ty = cy - 96 - k * 44
        d.line([cx + 12, cy - 12, cx + 80, ty + 26], fill="#d81e06", width=2)
        d.text((cx + 84, ty), f"{t['net']} 跨槽", font=f_tag, fill="#d81e06")

    if len(crossing) > 4:
        d.text((pad_l, H - 92), f"另有 {len(crossing) - 4} 处同类问题，见 CLI 输出", font=font(20), fill="#d81e06")

    d.text((pad_l, H - 56), "铜区来自工程真实填充/铺铜多边形；走线中心线按 0.1mm 采样判铜。",
           font=font(20), fill="#888888")

    img.save(dst)
    print(f"写图：{dst}  跨分割段 {len(crossing)} 条")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1], sys.argv[2]))
