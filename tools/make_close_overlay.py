"""在旧 v1.0 收尾卡上覆盖一行“最终统计”，并把两段视频的接缝说明白。

只改画面文字，不动音轨：收尾旁白本来就是“代码和验证记录都在 GitHub，
能力和边界都写在 README 里”，没有报数字，所以不会声画不一致。
"""
import os

from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
W, H = 1280, 720
BG = (11, 15, 20)
DIM = (139, 148, 158)
AMBER = (240, 180, 41)
F_CN = "C:/Windows/Fonts/msyh.ttc"
F_CN_B = "C:/Windows/Fonts/msyhbd.ttc"

img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
d = ImageDraw.Draw(img)

# 盖掉旧卡上的“45 个文件 · 7 个测试套件”
d.rectangle([50, 416, 1230, 459], fill=BG + (255,))

f20 = ImageFont.truetype(F_CN, 20)
f20b = ImageFont.truetype(F_CN_B, 20)
d.text((60, 430), "工具包不大 · 11 个测试脚本 / 44 项用例 · 八块真实板全量验证",
       font=f20, fill=DIM)
d.text((60, 505), "v1.0 能力版图到此；下面是 v1.1 → v1.4 增量。",
       font=f20b, fill=AMBER)

out = os.path.join(ROOT, "out", "close_overlay.png")
img.save(out)
print(out)
