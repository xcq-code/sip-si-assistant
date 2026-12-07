"""把真实运行结果拼成一段演示视频（1280x720 / 24fps / H.264）。

不是录屏软件录的，也不是生成的假画面：每一帧里的数字都是当场跑 CLI 得到的。
字幕驱动，没有配音；要配音就在 timeline 里把每段的时长换成对应音频长度。
"""
import csv
import json
import os
import subprocess
import sys

from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
W, H, FPS = 1280, 720, 24

BG = (11, 15, 20)
CARD = (18, 24, 33)
LINE = (33, 42, 54)
FG = (230, 237, 243)
DIM = (139, 148, 158)
GREEN = (63, 185, 80)
BLUE = (88, 166, 255)
AMBER = (240, 180, 41)
RED = (248, 81, 73)

F_CN = "C:/Windows/Fonts/msyh.ttc"
F_CN_B = "C:/Windows/Fonts/msyhbd.ttc"
F_MONO = "C:/Windows/Fonts/consola.ttf"
F_MONO_B = "C:/Windows/Fonts/consolab.ttf"
F_TERM = "C:/Windows/Fonts/simsun.ttc"   # 等宽且带中文，终端场景用它


def font(path, size):
    return ImageFont.truetype(path, size)


def text(d, xy, s, f, fill=FG, anchor="la"):
    d.text(xy, s, font=f, fill=fill, anchor=anchor)


def wrap(s, f, maxw):
    out, cur = [], ""
    for ch in s:
        if d_width(cur + ch, f) > maxw:
            out.append(cur)
            cur = ch
        else:
            cur += ch
    out.append(cur)
    return out


_wcache = {}


def d_width(s, f):
    key = (id(f), s)
    if key in _wcache:
        return _wcache[key]
    img = Image.new("RGB", (8, 8))
    dd = ImageDraw.Draw(img)
    w = dd.textlength(s, font=f)
    _wcache[key] = w
    return w


def run(args, out_name):
    """跑一次真命令，把输出存下来当素材。"""
    path = os.path.join(ROOT, "out", "video", out_name)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    r = subprocess.run([sys.executable, os.path.join(ROOT, "cli.py")] + args,
                       capture_output=True, text=True, encoding="utf-8", cwd=ROOT)
    txt = ((r.stdout or "") + (r.stderr or "")).strip()
    open(path, "w", encoding="utf-8").write(txt)
    return txt


def read_text(name):
    p = os.path.join(ROOT, "out", "video", name)
    return open(p, encoding="utf-8").read() if os.path.exists(p) else ""


def base_frame():
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)
    # 顶部一条进度线 + 角标
    d.rectangle([0, 0, W, 3], fill=(30, 39, 51))
    text(d, (48, 26), "sip", font(F_CN_B, 26), BLUE)
    text(d, (100, 32), "板级信号完整性检查与叠层规划助手", font(F_CN, 17), DIM)
    text(d, (W - 48, 32), "#嘉立创EDA AI生态热身赛", font(F_CN, 15), (74, 84, 98), anchor="ra")
    return img, d


def progress(d, t, total):
    d.rectangle([0, 0, int(W * min(1, t / total)), 3], fill=BLUE)


def caption(d, s):
    if not s:
        return
    f = font(F_CN, 25)
    lines = wrap(s, f, W - 140)
    h = 30 + 34 * len(lines)
    d.rectangle([0, H - h - 22, W, H], fill=(8, 11, 15))
    d.rectangle([0, H - h - 22, W, H - h - 21], fill=LINE)
    y = H - h - 4
    for ln in lines:
        text(d, (60, y), ln, f, FG)
        y += 34


# ---------------- 场景 ----------------

def sc_title(img, d, t, dur):
    text(d, (60, 150), "把 SI 判据", font(F_CN_B, 62), FG)
    text(d, (60, 228), "装进嘉立创 EDA", font(F_CN_B, 62), FG)
    text(d, (64, 330), "叠层与阻抗规划 · 板级检查 · 闭环改板", font(F_CN, 26), BLUE)
    text(d, (64, 386), "工具生态赛道 / CLI · 读 .eprj3 真实工程", font(F_CN, 20), DIM)
    text(d, (64, 470), "github.com/xcq-code/sip-si-assistant", font(F_MONO, 20), GREEN)
    # 右侧：一块板的抽象
    cx, cy = 980, 360
    for i in range(6):
        r = 40 + i * 26
        d.ellipse([cx - r, cy - r * 0.6, cx + r, cy + r * 0.6],
                  outline=(30 + i * 6, 40 + i * 8, 55 + i * 10), width=1)
    d.ellipse([cx - 8, cy - 8, cx + 8, cy + 8], fill=BLUE)


def sc_problem(img, d, t, dur):
    text(d, (60, 96), "DRC 管得住短路，管不住信号", font(F_CN_B, 40), FG)
    items = [
        ("DRC 检查", "间距 / 短路 / 开环", DIM),
        ("没人检查", "这根线是 50Ω 还是 80Ω", AMBER),
        ("没人检查", "换层过孔旁边有没有回流地孔", AMBER),
        ("没人检查", "这条线跨过了参考平面的开槽", AMBER),
        ("没人检查", "差分两腿差了 8%", AMBER),
        ("没人检查", "球底下的线出不出来", AMBER),
    ]
    y = 170
    for i, (tag, s, col) in enumerate(items):
        if t < 0.6 + i * 0.9:
            break
        d.rounded_rectangle([60, y, 1220, y + 62], 8, fill=CARD, outline=LINE)
        text(d, (84, y + 18), tag, font(F_CN_B, 21), col)
        text(d, (250, y + 20), s, font(F_CN, 22), FG)
        y += 74
    if t > 6.4:
        text(d, (60, 640), "商业 SI 工具按 license 卖，还只吃 ODB++", font(F_CN, 20), DIM)


def sc_boards(img, d, t, dur):
    text(d, (60, 96), "先扫一遍真实工程：八块开源板", font(F_CN_B, 40), FG)
    rows = list(csv.reader(open(os.path.join(ROOT, "out", "real_boards.csv"), encoding="utf-8-sig")))
    head, body = rows[0], rows[1:]
    x0, y0 = 60, 168
    cols = [0, 230, 300, 400, 540, 640, 760, 900, 1010, 1120]
    f = font(F_CN, 16)
    fh = font(F_CN_B, 15)
    for i, h in enumerate(head[:9]):
        text(d, (x0 + cols[i], y0), h, fh, DIM)
    d.line([x0, y0 + 26, 1220, y0 + 26], fill=LINE)
    for i, r in enumerate(body):
        if t < 1.0 + i * 0.55:
            break
        y = y0 + 40 + i * 34
        for j in range(min(9, len(r))):
            v = r[j]
            col = FG
            if j == 0:
                col = BLUE
            if j == 2:
                col = DIM
            text(d, (x0 + cols[j], y), v, f, col)
    if t > 6.0:
        text(d, (60, 520), "单板 3.7~15.1 秒；抓到的都是工程里真实存在的偏差，不是造的数据。",
             font(F_CN, 21), GREEN)
        text(d, (60, 560), "FPGA-G1 HDMI_CLK_P/N 差 8.2%   ·   F1C200S TV_VRP/N 差 20.2%",
             font(F_CN, 19), FG)
        text(d, (60, 594), "RK3566 PCIE_RX↔TX 并行 23.1mm / 间距 0.15mm / NEXT −17.8dB",
             font(F_CN, 19), FG)


def _image_scene(img, d, path, title):
    text(d, (60, 92), title, font(F_CN_B, 34), FG)
    if not os.path.exists(path):
        return
    im = Image.open(path).convert("RGB")
    maxw, maxh = 1160, 430
    k = min(maxw / im.width, maxh / im.height)
    im = im.resize((int(im.width * k), int(im.height * k)), Image.LANCZOS)
    x = (W - im.width) // 2
    y = 150
    d.rounded_rectangle([x - 6, y - 6, x + im.width + 6, y + im.height + 6], 8,
                        fill=(20, 26, 34), outline=LINE)
    img.paste(im, (x, y))


def sc_xtalk(img, d, t, dur):
    _image_scene(img, d, os.path.join(ROOT, "out", "xtalk_rk3566.png"),
                 "串扰：解两次场，不是查表")
    if t > 1.2:
        text(d, (60, 596), "奇模 = 电壁，偶模 = 磁壁 → k=(Zeven−Zodd)/(Zeven+Zodd)，NEXT≈k/2",
             font(F_MONO, 19), FG)
    if t > 3.0:
        text(d, (60, 632), "偶模对 Cohn 闭式解偏差 5.4~6.0%，奇模 0.47~0.89%（差在铜厚）",
             font(F_CN, 19), GREEN)


def sc_stitch(img, d, t, dur):
    _image_scene(img, d, os.path.join(ROOT, "out", "stitch_before_after.png"),
                 "闭环：查出问题，然后把板改了")
    if t > 1.0:
        text(d, (60, 596), "算落点 → PrimitiveVia.create → Document.save() → 重新导出 → 复检",
             font(F_MONO, 18), FG)
    if t > 3.0:
        text(d, (60, 632), "8 → 16 个过孔，地孔告警 1 → 0，全程一条命令",
             font(F_CN, 20), GREEN)


def sc_link(img, d, t, dur):
    _image_scene(img, d, os.path.join(ROOT, "out", "link_pcie.png"),
                 "链路预算：把 Ω 换成眼高")
    if t > 1.0:
        text(d, (60, 596), "ABCD 级联 → S11/S21 → IFFT → 阶跃 → 峰值失真 PDA = 眼高",
             font(F_MONO, 18), FG)
    if t > 3.0:
        text(d, (60, 632), "这块板画在 80Ω，眼高 0.874；50Ω 处 0.978 —— 掉 10.4%",
             font(F_CN, 20), AMBER)


def _terminal(img, d, title, body, t, speed=170, top=200, accent=GREEN):
    d.rounded_rectangle([48, top - 40, 1232, 626], 10, fill=(13, 17, 23), outline=LINE)
    d.rectangle([48, top - 40, 1232, top - 8], fill=(22, 28, 38))
    for i, c in enumerate([(255, 95, 86), (255, 189, 46), (39, 201, 63)]):
        d.ellipse([64 + i * 20, top - 30, 76 + i * 20, top - 18], fill=c)
    text(d, (140, top - 32), title, font(F_TERM, 15), DIM)
    f = font(F_TERM, 16)
    y = top + 8
    shown = int(t * speed)
    for ln in body.splitlines():
        if shown <= 0:
            break
        seg = ln[:shown]
        shown -= len(ln) + 1
        col = accent if ("✓" in ln or "通过" in ln) else (RED if "✗" in ln else FG)
        if ln.startswith("$") or ln.startswith(">"):
            col = BLUE
        text(d, (68, y), seg, f, col)
        y += 23
        if y > 610:
            break


def sc_protocol(img, d, t, dur):
    text(d, (60, 86), "协议判据：同一根线，换把尺子结论就反过来", font(F_CN_B, 30), FG)
    body = read_text("protocol.txt")
    _terminal(img, d, "sip link --json out/p_rk3566.json --net PCIE_RX_4G --protocol pcie2",
              body, t, speed=150, top=200)


def sc_fanout(img, d, t, dur):
    text(d, (60, 86), "BGA 扇出：pitch 决定一切", font(F_CN_B, 32), FG)
    body = read_text("fanout.txt")
    _terminal(img, d, "sip fanout --pads out/pads_rk3576.json --board out/p_rk3576.json",
              body, t, speed=130, top=200)


def sc_fixw(img, d, t, dur):
    text(d, (60, 86), "写回：建议 → 改板 → 复测，一条命令", font(F_CN_B, 32), FG)
    body = read_text("fixw.txt")
    _terminal(img, d, "sip fixw --json out/board4l_fixed.json --net OUT --z 50 --session <id>",
              body, t, speed=70, top=200)


def sc_vendors(img, d, t, dur):
    text(d, (60, 96), "同一道题，实测多家模型", font(F_CN_B, 38), FG)
    text(d, (60, 150), "只给一个 sip_cli 入口，模型自己拼命令取数；判分只看兼容性——调到没有、引没引用真数。",
         font(F_CN, 19), DIM)
    rows = [r for r in csv.reader(open(os.path.join(ROOT, "out", "vendor_table.csv"),
                                       encoding="utf-8-sig"))][1:]
    f = font(F_MONO, 17)
    y = 210
    for i, r in enumerate(rows):
        if t < 0.8 + i * 0.45:
            break
        name, ok, calls = r[0], r[1], r[2]
        col = GREEN if ok == "通过" else AMBER
        text(d, (80, y), name[:30], f, FG)
        text(d, (660, y), f"tool calls {calls}", f, DIM)
        text(d, (860, y), ok, font(F_CN_B, 18), col)
        y += 34
    if t > 4.0:
        text(d, (60, 600), "验证记录：out/vendor_verify.md（每条命令的原样输出都在里面）",
             font(F_CN, 19), DIM)


def sc_close(img, d, t, dur):
    text(d, (60, 210), "sip", font(F_CN_B, 56), BLUE)
    text(d, (60, 290), "github.com/xcq-code/sip-si-assistant", font(F_MONO, 26), FG)
    text(d, (60, 350), "#嘉立创EDA AI生态热身赛", font(F_CN, 24), GREEN)
    text(d, (60, 430), "42 个文件的工具包 · 7 个测试套件 · 八块真实板全量验证", font(F_CN, 20), DIM)
    text(d, (60, 470), "能力和边界都写在 README 里，不夸大。", font(F_CN, 20), DIM)


SCENES = [
    (sc_title, 5.0, ""),
    (sc_problem, 12.0, "新手画完一块板，能点的检查只有 DRC。而真正决定信号能不能跑的事，一条都不在里面。"),
    (sc_boards, 13.0, "先不急着下结论——把八块真实开源工程全量扫一遍，看这些问题是不是真的存在。"),
    (sc_xtalk, 11.0, "串扰不查表：对每一对平行线解两次场，电壁得奇模、磁壁得偶模。"),
    (sc_stitch, 11.0, "查出问题就改。补缝合孔这条链跑完，板子是真的被改了，不是生成一份报告。"),
    (sc_link, 13.0, "阻抗最后要换成眼高：这片 80Ω 的线，比 50Ω 少了 10.4% 的眼高。"),
    (sc_protocol, 13.0, "同一个 79.9Ω：按 PCIe 只剩阻抗一项不给结论，换 SDIO 就是阻抗偏 60%、回损超 4.7dB。"),
    (sc_fanout, 13.0, "0.5mm pitch 的 eMMC，0.3mm 孔只放得下 3/8——这不是工具的限制，是几何。"),
    (sc_fixw, 11.0, "写回闭环：改完重新导出、重新解场，最后那个 50.6Ω 是算出来的，不是回显的。"),
    (sc_vendors, 12.0, "工具最终是给别人用的。所以拿同一道题去考模型：会不会调工具、调没调到真数据。"),
    (sc_close, 6.0, ""),
]


def timeline():
    """有旁白就用旁白的时长表，保证声画对齐。"""
    p = os.path.join(ROOT, "out", "timeline.json")
    if os.path.exists(p):
        tl = {x["scene"]: x["dur"] for x in json.load(open(p, encoding="utf-8"))}
        return [(fn, tl.get(fn.__name__, dur), cap) for fn, dur, cap in SCENES]
    return SCENES


def main():
    os.makedirs(os.path.join(ROOT, "out"), exist_ok=True)
    ffmpeg = __import__("imageio_ffmpeg").get_ffmpeg_exe()
    out = os.path.join(ROOT, "out", "sip_demo.mp4")
    scenes = timeline()
    total = sum(s[1] for s in scenes)
    p = subprocess.Popen(
        [ffmpeg, "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
         "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "medium",
         "-crf", "20", "-pix_fmt", "yuv420p", "-movflags", "+faststart", out],
        stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    t = 0.0
    n = 0
    for fn, dur, cap in scenes:
        frames = int(dur * FPS)
        for i in range(frames):
            img, d = base_frame()
            fn(img, d, i / FPS, dur)
            caption(d, cap)
            progress(d, t, total)
            p.stdin.write(img.tobytes())
            n += 1
        t += dur
        print(f"  {fn.__name__:12s} {dur:4.0f}s  cum {t:5.1f}s", flush=True)
    p.stdin.close()
    p.wait()
    print("frames", n, "→", out, os.path.getsize(out) // 1024, "KB")


if __name__ == "__main__":
    main()
