"""链路预算三联图：眼图 / 眼高-阻抗 / S 参数。

用法：python tools/draw_link.py out/p_rk3566.json PCIE_RX_4G 5.0 out/link_pcie.png
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sip import board as bmod, budget as B  # noqa: E402

BG, GRID, TXT, DIM = "#0f1419", "#232a33", "#f5f7fa", "#8b98a5"
CY, OR, GR, RD = "#33d6c8", "#f0a13c", "#2ecc71", "#d81e06"


def font(size, bold=False):
    name = "C:/Windows/Fonts/msyhbd.ttc" if bold else "C:/Windows/Fonts/msyh.ttc"
    try:
        return ImageFont.truetype(name, size)
    except Exception:                                    # noqa: BLE001
        return ImageFont.load_default()


def eye_density(traces: np.ndarray, w: int, h: int) -> np.ndarray:
    """把波形栅格化成命中密度，画眼图用。"""
    dens = np.zeros((h, w))
    n = traces.shape[1]
    for tr in traces:
        xs = np.linspace(0, w - 1, n)
        ys = (1.08 - tr) / 1.16 * (h - 1)
        for i in range(n - 1):
            x0, y0, x1, y1 = xs[i], ys[i], xs[i + 1], ys[i + 1]
            steps = max(int(abs(x1 - x0)), int(abs(y1 - y0)), 1)
            for s in range(steps + 1):
                px = int(round(x0 + (x1 - x0) * s / steps))
                py = int(round(y0 + (y1 - y0) * s / steps))
                if 0 <= px < w and 0 <= py < h:
                    dens[py, px] += 1.0
    return dens


def colorize(dens: np.ndarray) -> Image.Image:
    d = np.log1p(dens)
    d = d / (d.max() or 1.0)
    h, w = dens.shape
    lo = np.array([10, 26, 38], float)
    mid = np.array([26, 120, 150], float)
    hi = np.array([235, 250, 255], float)
    t = d[..., None]
    rgb = np.where(t < 0.5, lo + (mid - lo) * (t / 0.5), mid + (hi - mid) * ((t - 0.5) / 0.5))
    img = Image.fromarray(rgb.astype(np.uint8), "RGB")
    return img.resize((w, h), Image.LANCZOS)


def main(src: str, net: str, rate: float, dst: str) -> int:
    board = bmod.load_board(src)
    segs = B.segments(board, net)
    if not segs:
        print(f"没有网络 {net}")
        return 1
    r = B.analyze(board, net, rate)
    tr = B.traces(segs, rate)
    sw = B.sweep_width(board, net, rate,
                       widths_um=[50, 80, 110, 127, 160, 200, 260, 340, 440, 560, 700])

    f = np.linspace(0.0, 10e9, 401)
    s11, s21 = B.s_params(segs, f)
    s11_db = 20 * np.log10(np.abs(s11) + 1e-9)
    s21_db = 20 * np.log10(np.abs(s21) + 1e-9)

    W, H = 1740, 700
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)
    d.text((56, 34), f"链路预算：{net} @ {rate:g} Gb/s", font=font(38, True), fill=TXT)
    d.text((56, 90), f"{r['len_mm']:.1f}mm / {r['n_seg']} 段 / 平均 {r['z_mean']:.0f}Ω  |  "
                    f"眼高 {r['eye']:.3f}  眼宽 {r['eye_width_ui']:.2f} UI  |  "
                    f"S11 {r['s11_db']:.1f}dB  插损 {r['il_nyq_db']:.2f}dB @ {rate/2:g}GHz",
           font=font(19), fill=DIM)

    # ---- 面板 1：眼图
    px, py, pw, ph = 56, 150, 520, 420
    d.rounded_rectangle([px - 10, py - 10, px + pw + 10, py + ph + 10], 10, outline="#283039", width=2)
    eye_img = colorize(eye_density(tr["traces"], pw, ph))
    img.paste(eye_img, (px, py))
    for gx in (px, px + pw // 2, px + pw):
        d.line([gx, py, gx, py + ph], fill="#1a2028", width=1)
    for gy in (py, py + ph):
        d.line([px, gy, px + pw, gy], fill="#1a2028", width=1)
    for lv in (0.0, 0.5, 1.0):
        yy = int(py + (1.08 - lv) / 1.16 * ph)
        d.text((px - 34, yy - 9), f"{lv:.1f}", font=font(14), fill=DIM)
    hi = r["eye"]
    y0 = int(py + (1.0 - (hi / 2 + 0.5)) * ph)
    d.line([px, y0, px + pw, y0], fill=OR, width=1)
    d.text((px + 8, y0 - 22), f"眼高 {hi:.3f}", font=font(16, True), fill=OR)
    d.text((px, py + ph + 22), "眼图（160 位随机码型，折 2 UI）", font=font(18, True), fill=TXT)
    d.text((px, py + ph + 50), f"UI = {1e3/rate:.0f} ps", font=font(16), fill=DIM)

    # ---- 面板 2：眼高 vs 阻抗
    px2, pw2 = 660, 500
    d.rounded_rectangle([px2 - 10, py - 10, px2 + pw2 + 10, py + ph + 10], 10, outline="#283039", width=2)
    zs = [x["z"] for x in sw]
    ys = [x["eye"] for x in sw]
    zlo, zhi = min(min(zs), 50) - 10, max(zs) + 8
    ylo, yhi = min(ys) - 0.03, max(ys) + 0.02
    X = lambda z: px2 + (z - zlo) / (zhi - zlo) * pw2
    Y = lambda e: py + ph - (e - ylo) / (yhi - ylo) * ph
    for z in range(int(zlo // 10 * 10), int(zhi) + 1, 10):
        d.line([X(z), py, X(z), py + ph], fill=GRID, width=1)
        d.text((X(z) - 12, py + ph + 6), f"{z}", font=font(15), fill=DIM)
    for e in np.arange(math.ceil(ylo * 10) / 10, yhi, 0.05):
        d.line([px2, Y(e), px2 + pw2, Y(e)], fill=GRID, width=1)
        d.text((px2 - 44, Y(e) - 9), f"{e:.2f}", font=font(15), fill=DIM)
    d.line([X(50), py, X(50), py + ph], fill=GR, width=2)
    d.text((X(50) + 8, py + ph - 26), "50Ω", font=font(16, True), fill=GR)
    pts = [(X(z), Y(e)) for z, e in zip(zs, ys)]
    d.line(pts, fill=CY, width=3)
    for p in pts:
        d.ellipse([p[0] - 4, p[1] - 4, p[0] + 4, p[1] + 4], fill=CY)
    cx, cy = X(r["z_mean"]), Y(r["eye"])
    d.ellipse([cx - 7, cy - 7, cx + 7, cy + 7], outline=OR, width=3)
    d.text((cx + 12, cy - 26), f"当前 {r['z_mean']:.0f}Ω / {r['eye']:.3f}", font=font(16, True), fill=OR)
    lo_w = min(x["w_um"] for x in sw)
    hi_w = max(x["w_um"] for x in sw)
    d.text((px2, py + ph + 22), f"眼高 vs 阻抗（线宽 {lo_w:.0f}~{hi_w:.0f}µm 重画）", font=font(18, True), fill=TXT)
    d.text((px2, py + ph + 50), "x 轴为场解出的阻抗 Ω；每点线宽见 cli link --sweep", font=font(16), fill=DIM)

    # ---- 面板 3：S 参数
    px3, pw3 = 1200, 430
    d.rounded_rectangle([px3 - 10, py - 10, px3 + pw3 + 44, py + ph + 10], 10, outline="#283039", width=2)
    fl = 0.0
    FX = lambda fq: px3 + (fq - fl) / (10 - fl) * pw3
    SY = lambda v: py + ph - (v + 40) / 40 * ph            # S11：-40..0 dB
    SY2 = lambda v: py + ph - (v + 4.5) / 4.5 * ph         # S21：-4.5..0 dB
    for db in (-40, -30, -20, -10, 0):
        d.line([px3, SY(db), px3 + pw3, SY(db)], fill=GRID, width=1)
        d.text((px3 - 38, SY(db) - 9), f"{db}", font=font(15), fill=DIM)
    for db in (0, -1.5, -3, -4.5):
        d.text((px3 + pw3 - 34, SY2(db) - 9), f"{db}", font=font(15), fill=CY)
    for g in (2, 4, 6, 8, 10):
        d.line([FX(g), py, FX(g), py + ph], fill=GRID, width=1)
        d.text((FX(g) - 10, py + ph + 6), f"{g}", font=font(15), fill=DIM)
    d.line([FX(rate / 2), py, FX(rate / 2), py + ph], fill=GR, width=1)
    d.text((FX(rate / 2) - 4, py + ph - 78), f"Nyq {rate/2:g}", font=font(14), fill=GR)
    d.line([(FX(x), SY2(y)) for x, y in zip(f / 1e9, s21_db)], fill=CY, width=3)
    d.line([(FX(x), SY(y)) for x, y in zip(f / 1e9, s11_db)], fill=RD, width=2)
    d.text((px3 + 12, py + ph - 56), "S11 回损（左轴）", font=font(16, True), fill=RD)
    d.text((px3 + 12, py + ph - 30), "S21 插损（右轴）", font=font(16, True), fill=CY)
    d.text((px3, py + ph + 22), "S 参数", font=font(18, True), fill=TXT)
    d.text((px3, py + ph + 50), "ABCD 级联，含趋肤效应与介质损耗", font=font(16), fill=DIM)

    img.save(dst)
    print(f"{dst}  {W}x{H}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1], sys.argv[2], float(sys.argv[3]), sys.argv[4]))
