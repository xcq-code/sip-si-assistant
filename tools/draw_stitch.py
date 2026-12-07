"""闭环对照图：左「补孔前」中「补孔后」右「局部放大」。

用法：python tools/draw_stitch.py out/board4l_geometry.json out/board4l_fixed.json out/stitch_before_after.png
"""
from __future__ import annotations

import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sip import board as bmod  # noqa: E402

BG, TRACK, VIA, GND, TXT, DIM = "#0f1419", "#5d6b7a", "#d81e06", "#2ecc71", "#f5f7fa", "#8b98a5"


def font(size, bold=False):
    name = "C:/Windows/Fonts/msyhbd.ttc" if bold else "C:/Windows/Fonts/msyh.ttc"
    try:
        return ImageFont.truetype(name, size)
    except Exception:                                    # noqa: BLE001
        return ImageFont.load_default()


def draw_board(size, tracks, vias, box, extra=(), scale_track=True, zoom=False):
    """在独立画布上画板，天然裁剪。box=(x0, y1, s) → 像素 = ((x-x0)*s, (y1-y)*s)。"""
    im = Image.new("RGBA", size, (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    x0, y1, s = box
    tw = max(2, round(0.254 * s)) if scale_track else 9
    for t in tracks:
        d.line([(t["x1"] - x0) * s, (y1 - t["y1"]) * s,
                (t["x2"] - x0) * s, (y1 - t["y2"]) * s], fill=TRACK, width=tw)
    for v, host in extra:
        d.line([(host["x"] - x0) * s, (y1 - host["y"]) * s,
                (v["x"] - x0) * s, (y1 - v["y"]) * s], fill=GND, width=2)
    for v in vias:
        cx, cy = (v["x"] - x0) * s, (y1 - v["y"]) * s
        r = 14 if zoom else 7
        d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=VIA, width=4 if zoom else 2)
        if not zoom:
            d.line([cx - r - 4, cy, cx + r + 4, cy], fill=VIA, width=1)
            d.line([cx, cy - r - 4, cx, cy + r + 4], fill=VIA, width=1)
    for v, host in extra:
        cx, cy = (v["x"] - x0) * s, (y1 - v["y"]) * s
        r = 16 if zoom else 6
        d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=GND)
    return im


def main(before: str, after: str, dst: str) -> int:
    b0, b1 = bmod.load_board(before), bmod.load_board(after)
    tracks = b1["tracks"]
    xs = [p for t in tracks for p in (t["x1"], t["x2"])]
    ys = [p for t in tracks for p in (t["y1"], t["y2"])]
    x0, x1, y0, y1 = min(xs) - 5, max(xs) + 5, min(ys) - 5, max(ys) + 5

    panel_w = 560
    s = (panel_w - 30) / (x1 - x0)
    ph = int((y1 - y0) * s) + 30
    pad_l, pad_t, gap, col3 = 56, 150, 48, 420
    W = pad_l * 2 + panel_w * 2 + gap * 2 + col3
    H = pad_t + ph + 140

    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)
    d.text((pad_l, 34), "查出 → 改板 → 复验：缝合地孔闭环", font=font(38, True), fill=TXT)
    d.text((pad_l, 90), "4 层验证板（555 呼吸灯板副本）｜工具算落点 → CLI 打孔并存盘 → 重新导出几何 → 再检一遍",
           font=font(19), fill=DIM)

    def panel(ox, title, sub, vias, extra=(), sub_col=DIM):
        d.rounded_rectangle([ox - 12, pad_t - 12, ox + panel_w - 18, pad_t + ph - 12], 10,
                            outline="#283039", width=2)
        im = draw_board((panel_w, ph), tracks, vias, (x0, y1, s), extra)
        img.paste(im, (ox, pad_t), im)
        d.text((ox, pad_t + ph + 10), title, font=font(26, True), fill=TXT)
        d.text((ox, pad_t + ph + 48), sub, font=font(19), fill=sub_col)

    panel(pad_l, "补孔前", f"{len(b0['vias'])} 个过孔，0 个 GND → 报「整板无回流地孔」", b0["vias"])

    ox2 = pad_l + panel_w + gap
    new = [v for v in b1["vias"] if (v["net"] or "").upper() == "GND"]
    hosts = [v for v in b1["vias"] if (v["net"] or "").upper() != "GND"]
    pairs = []
    for nv in new:
        host = min(hosts, key=lambda h: (h["x"] - nv["x"]) ** 2 + (h["y"] - nv["y"]) ** 2)
        pairs.append((nv, host))
    panel(ox2, "补孔后", f"{len(b1['vias'])} 个过孔，{len(new)} 个 GND → 该条归零", b1["vias"], pairs, GND)

    def density(pair):
        ax = (pair[0]["x"] + pair[1]["x"]) / 2
        ay = (pair[0]["y"] + pair[1]["y"]) / 2
        return sum(1 for t in tracks
                   if abs(t["x1"] - ax) < 3 or abs(t["x2"] - ax) < 3
                   or abs(t["y1"] - ay) < 3 or abs(t["y2"] - ay) < 3)

    nv, host = max(pairs, key=density)
    cx, cy = (nv["x"] + host["x"]) / 2, (nv["y"] + host["y"]) / 2
    half, zbox = 1.4, col3 - 40
    zs = zbox / (2 * half)
    ix = pad_l + panel_w * 2 + gap * 2
    d.rounded_rectangle([ix - 10, pad_t - 12, ix + zbox + 10, pad_t + zbox + 10], 10,
                        outline=GND, width=2)
    im = draw_board((zbox, zbox), tracks, [host], (cx - half, cy + half, zs),
                    [(nv, host)], scale_track=False, zoom=True)
    img.paste(im, (ix, pad_t), im)
    px, py = (nv["x"] - (cx - half)) * zs, (cy + half - nv["y"]) * zs
    d.text((ix + px + 18, pad_t + py - 12), "GND", font=font(18, True), fill=GND)
    hx, hy = (host["x"] - (cx - half)) * zs, (cy + half - host["y"]) * zs
    d.text((ix + hx + 18, pad_t + hy - 12), "信号孔", font=font(18, True), fill=VIA)

    off = min(((n["x"] - h["x"]) ** 2 + (n["y"] - h["y"]) ** 2) ** 0.5 for n, h in pairs)
    d.text((ix, pad_t + zbox + 26), f"放大 {2 * half:.1f}×{2 * half:.1f}mm：GND 孔距信号孔 {off:.2f}mm",
           font=font(18), fill=DIM)
    d.text((ix, pad_t + zbox + 54), "不压走线、不压过孔、不出板", font=font(18), fill=DIM)

    img.save(dst)
    print(f"{dst}  {W}x{H}  新孔 {len(new)} 个，最小偏移 {off:.2f}mm")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1], sys.argv[2], sys.argv[3]))
