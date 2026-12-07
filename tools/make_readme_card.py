"""给 README 首屏画一张“三条命令”的终端卡片（内容取自当场 CLI 输出）。"""
import os

from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
W, H = 1280, 700
BG = (11, 15, 20)
PANEL = (16, 22, 30)
LINE = (33, 42, 54)
FG = (230, 237, 243)
DIM = (139, 148, 158)
GREEN = (63, 185, 80)
BLUE = (88, 166, 255)
AMBER = (240, 180, 41)

F_CN = "C:/Windows/Fonts/msyh.ttc"
F_CN_B = "C:/Windows/Fonts/msyhbd.ttc"
F_MONO = "C:/Windows/Fonts/consola.ttf"

img = Image.new("RGB", (W, H), BG)
d = ImageDraw.Draw(img)

d.rectangle([0, 0, W, 4], fill=BLUE)
d.text((48, 30), "sip", font=ImageFont.truetype(F_CN_B, 30), fill=BLUE)
d.text((118, 38), "三分钟上手：三条命令，三种回答", font=ImageFont.truetype(F_CN, 18), fill=DIM)
d.text((W - 48, 38), "github.com/xcq-code/sip-si-assistant",
       font=ImageFont.truetype(F_MONO, 14), fill=(74, 84, 98), anchor="ra")

# 终端窗口
d.rounded_rectangle([40, 96, W - 40, H - 40], radius=10, fill=PANEL, outline=LINE)
for i, c in enumerate([(248, 81, 73), (240, 180, 41), (63, 185, 80)]):
    d.ellipse([62 + i * 22, 112, 72 + i * 22, 122], fill=c)

mono = ImageFont.truetype(F_MONO, 19)
mono_b = ImageFont.truetype(F_MONO, 19)
cn = ImageFont.truetype(F_CN, 19)
cn_small = ImageFont.truetype(F_CN, 16)


def rich(x, y, s, fill, size=19):
    for ch in s:
        f = ImageFont.truetype(F_MONO, size) if ord(ch) < 128 else ImageFont.truetype(F_CN, size)
        d.text((x, y), ch, font=f, fill=fill)
        x += f.getlength(ch)
    return x


y = 146
blocks = [
    ('$ sip plan --layers 4 --total 1.6 --targets "L1:se:50,L1:diff:100@0.2"', [
        ("[1] JLC04161H-7628  总厚 1.598mm  罚分 -0.13", DIM),
        ("    L1 单端微带   50Ω  w=338um", FG),
        ("    L1 差分微带   100Ω  w=212um  s=200um", FG),
    ]),
    ('$ sip board --json out/p_rk3566.json', [
        ("PCB PCB-V1.1.0  走线 14103 段 / 网络 580 / 过孔 1896", DIM),
        ("问题：换层无回流地孔 ×23；线宽突变 ×9；跨分割回流断裂 ×6", AMBER),
        ("      平行走线串扰 ×3；差分对内失配 ×1；参考面缺失 ×1", AMBER),
    ]),
    ('$ sip eye --json out/p_rk3566.json --net EDP_TX_D0P --rate 5 --rj 2', [
        ("EDP_TX_D0P  5 Gb/s  UI 200.0ps  PRBS7（63 个穿越点）", DIM),
        ("眼高 0.820   眼宽@BER 1e-12  0.850 UI", FG),
        ("DJ 2.0ps  RJ(rms) 2.0ps  TJ 30.1ps（0.150 UI）", FG),
    ]),
]
for cmd, outs in blocks:
    rich(72, y, cmd, GREEN, 19)
    y += 32
    for line, color in outs:
        rich(90, y, line, color, 18)
        y += 28
    y += 16

d.text((72, H - 60), "画面里的数来自 out/p_rk3566.json 的当场运行；换一块板，命令不变。",
       font=cn_small, fill=(110, 120, 132))

out = os.path.join(ROOT, "out", "readme_quickstart.png")
img.save(out)
print(out)
