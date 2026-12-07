"""把最响的一对串扰画出来：整板俯视 + 耦合区放大。

用法：python tools/draw_xtalk.py out/p_rk3566.json out/xtalk_rk3566.png
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sip import board as bmod, xtalk  # noqa: E402

W, H = 1600, 1180
PANEL_W = 470                          # 右侧放大区宽度
FONT = "C:/Windows/Fonts/msyh.ttc"
A_COL, B_COL = "#d81e06", "#1b6fd8"


def font(size):
    try:
        return ImageFont.truetype(FONT, size)
    except Exception:                                  # noqa: BLE001
        return ImageFont.load_default()


def main(src: str, dst: str) -> int:
    board = bmod.load_board(src)
    tracks = board["tracks"]

    runs = xtalk.find_runs(board)
    groups = xtalk.group_runs(runs, board)
    pos = board.get("pos") or {}
    cache: dict = {}
    rows = []
    for g in groups:
        tr = min(xtalk.net_tr_ps(g["a"]), xtalk.net_tr_ps(g["b"]))
        e = xtalk.estimate(board["stackup"], pos, g, tr * 1e-12, cache)
        if e:
            rows.append({**g, **e, "tr_ps": tr})
    if not rows:
        print("没有找到可画的串扰对")
        return 1
    rows.sort(key=lambda r: -r["next_db"])
    r = rows[0]
    print(f"最响：{r['a']} ↔ {r['b']}  L{r['layer']}  {r['next_db']:.1f}dB  "
          f"间距 {r['gap']:.2f}mm  耦合 {r['len']:.1f}mm")

    other = [t for t in tracks if t["layer"] != r["layer"]]
    same = [t for t in tracks if t["layer"] == r["layer"]]
    pair = [t for t in same if t["net"] in (r["a"], r["b"])]

    xs = [p for t in tracks for p in (t["x1"], t["x2"])]
    ys = [p for t in tracks for p in (t["y1"], t["y2"])]
    x0, x1, y0, y1 = min(xs) - 4, max(xs) + 4, min(ys) - 4, max(ys) + 4

    pad_l, pad_t, pad_r, pad_b = 70, 130, 90, 90
    s = (W - PANEL_W - pad_l - pad_r) / (x1 - x0)
    canvas_h = int(pad_t + (y1 - y0) * s + pad_b)
    if canvas_h < 780:
        s *= (780 - pad_t - pad_b) / ((y1 - y0) * s)
        canvas_h = 780
    elif canvas_h > 1500:
        s *= (1500 - pad_t - pad_b) / ((y1 - y0) * s)
        canvas_h = 1500
    H = canvas_h

    def P(x, y):
        return (pad_l + (x - x0) * s, pad_t + (y1 - y) * s)

    img = Image.new("RGB", (W, H), "#ffffff")
    d = ImageDraw.Draw(img)
    f_title, f_sub, f_tag, f_num = font(38), font(24), font(20), font(22)

    for t in other:
        d.line([P(t["x1"], t["y1"]), P(t["x2"], t["y2"])], fill="#e8e8e8", width=1)
    for t in same:
        d.line([P(t["x1"], t["y1"]), P(t["x2"], t["y2"])], fill="#b9c4d4", width=1)
    for t in pair:
        col = A_COL if t["net"] == r["a"] else B_COL
        d.line([P(t["x1"], t["y1"]), P(t["x2"], t["y2"])], fill=col, width=3)

    cx, cy = P(r["x"], r["y"])
    d.ellipse([cx - 16, cy - 16, cx + 16, cy + 16], outline=A_COL, width=3)

    # 放大窗口：以耦合点为心，±5mm；单独画一张再贴，避免线条溢出边框
    half = 5.0
    zx0, zx1 = r["x"] - half, r["x"] + half
    zy0, zy1 = r["y"] - half, r["y"] + half
    zw = PANEL_W - 40
    zh = zw
    zs = min(zw / (2 * half), zh / (2 * half))
    zpx, zpy = W - PANEL_W + 10, 250

    zoom = Image.new("RGB", (zw, zh), "#fdfdfd")
    zd = ImageDraw.Draw(zoom)

    def Z(x, y):
        return ((x - zx0) * zs, (zy1 - y) * zs)

    for t in same:
        if (min(t["x1"], t["x2"]) > zx1 or max(t["x1"], t["x2"]) < zx0 or
                min(t["y1"], t["y2"]) > zy1 or max(t["y1"], t["y2"]) < zy0):
            continue
        col, wp = "#c6ceda", 1
        if t["net"] == r["a"]:
            col, wp = A_COL, max(3, int(t["w"] * zs))
        elif t["net"] == r["b"]:
            col, wp = B_COL, max(3, int(t["w"] * zs))
        zd.line([Z(t["x1"], t["y1"]), Z(t["x2"], t["y2"])], fill=col, width=wp)

    # 比例尺 1mm
    zd.line([(12, zh - 16), (12 + zs, zh - 16)], fill="#333333", width=3)
    zd.text((12, zh - 40), "1mm", font=font(16), fill="#333333")

    img.paste(zoom, (zpx, zpy))
    d.rectangle([zpx - 1, zpy - 1, zpx + zw, zpy + zh], outline="#aaaaaa", width=1)
    d.line([cx + 18, cy - 18, zpx - 30, zpy + 40], fill="#bbbbbb", width=2)
    d.text((zpx, zpy + zh + 12), f"耦合区放大（{2*half:.0f}×{2*half:.0f}mm）", font=f_tag, fill="#555555")

    # 文字
    d.text((pad_l, 44), "同层平行走线串扰：最响的一对", font=f_title, fill="#111111")
    d.text((pad_l, 92), f"{board.get('pcb','')} · {len(tracks)} 段走线 · "
                        f"筛出 {len(groups)} 对平行线，逐对解奇偶模",
           font=f_sub, fill="#666666")
    d.text((pad_l, 148), r["a"], font=f_num, fill=A_COL)
    tail = pad_l + d.textlength(r["a"], font=f_num)
    d.text((tail + 14, 148), "<->", font=f_num, fill="#555555")
    d.text((tail + 68, 148), r["b"], font=f_num, fill=B_COL)

    lines = [
        f"L{r['layer']} 并排 {r['len']:.1f}mm，边到边 {r['gap']:.2f}mm",
        f"Z_odd {r['z_odd']:.1f}Ω / Z_even {r['z_even']:.1f}Ω → k = {r['k']*100:.1f}%",
        f"NEXT ≈ {r['next_db']:.1f}dB（{'已饱和' if r['ratio']>=0.999 else f'耦合长度 {r["ratio"]*100:.0f}% 于饱和长度 {r["l_sat"]:.0f}mm'}）",
        f"按 {r['tr_ps']/1000:g}ns 边沿估计",
    ]
    for k, line in enumerate(lines):
        d.text((pad_l, 200 + k * 34), line, font=f_tag, fill="#333333")

    d.text((pad_l, H - 56), "两条线用同一个二维场求解器解了两次：电壁得 Z_odd，磁壁得 Z_even。",
           font=font(20), fill="#888888")

    img.save(dst)
    print(f"写图：{dst}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1], sys.argv[2]))
