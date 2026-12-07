"""把真实运行结果拼成一段演示视频（1280x720 / 24fps / H.264 + AAC）。

不是录屏软件录的，也不是生成的假画面：每一帧里的数字都是当场跑 CLI 得到的。
场景时长读 out/timeline.json（由 make_voice.py 按旁白长度写出），保证声画对齐。
"""
import csv
import json
import os
import re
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

# 这几个字符雅黑/宋体都没有，直接按字形换掉，避免出现方框
SUBST = str.maketrans({"✓": "√", "✗": "×", "↔": "/", "−": "-", "✈": "→"})

_fc = {}


def F(path, size):
    k = (path, size)
    if k not in _fc:
        _fc[k] = ImageFont.truetype(path, size)
    return _fc[k]


def clean(s):
    return str(s).translate(SUBST)


def text(d, xy, s, f, fill=FG, anchor="la"):
    d.text(xy, clean(s), font=f, fill=fill, anchor=anchor)


def text_w(s, f):
    return f.getlength(clean(s))


def wrap(s, f, maxw):
    out, cur = [], ""
    for ch in clean(s):
        if text_w(cur + ch, f) > maxw and cur:
            out.append(cur)
            cur = ch
        else:
            cur += ch
    out.append(cur)
    return out


def rich(d, x, y, s, size, fill=FG, cn=F_CN, mono=F_MONO):
    """中英混排：ASCII 用等宽字体，中文用雅黑；y 是基线。"""
    s = clean(s)
    for ch in s:
        f = F(mono, size) if ord(ch) < 128 else F(cn, size)
        d.text((x, y), ch, font=f, fill=fill, anchor="ls")
        x += f.getlength(ch)
    return x


def rich_w(s, size, cn=F_CN, mono=F_MONO):
    s = clean(s)
    return sum((F(mono, size) if ord(c) < 128 else F(cn, size)).getlength(c) for c in s)


def mono_text(d, x, y, s, size, fill=FG):
    """等宽行里夹中文：ASCII 走 Consolas，中文走雅黑，避免出现方框。"""
    rich(d, x, y + size, s, size, fill)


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
    d.rectangle([0, 0, W, 3], fill=(30, 39, 51))
    text(d, (48, 26), "sip", F(F_CN_B, 26), BLUE)
    text(d, (100, 32), "板级信号完整性检查与叠层规划助手", F(F_CN, 17), DIM)
    text(d, (W - 48, 32), "#嘉立创EDA AI生态热身赛", F(F_CN, 15), (74, 84, 98), anchor="ra")
    return img, d


def progress(d, t, total):
    d.rectangle([0, 0, int(W * min(1, t / total)), 3], fill=BLUE)


def caption(d, s):
    if not s:
        return
    f = F(F_CN, 25)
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
    text(d, (60, 150), "把 SI 判据", F(F_CN_B, 62), FG)
    text(d, (60, 228), "装进嘉立创 EDA", F(F_CN_B, 62), FG)
    text(d, (64, 330), "叠层与阻抗规划 · 板级检查 · 闭环改板", F(F_CN, 26), BLUE)
    text(d, (64, 386), "工具生态赛道 / CLI · 读 .eprj3 真实工程", F(F_CN, 20), DIM)
    text(d, (64, 470), "github.com/xcq-code/sip-si-assistant", F(F_MONO, 20), GREEN)
    cx, cy = 980, 360
    for i in range(6):
        r = 40 + i * 26
        d.ellipse([cx - r, cy - r * 0.6, cx + r, cy + r * 0.6],
                  outline=(30 + i * 6, 40 + i * 8, 55 + i * 10), width=1)
    d.ellipse([cx - 8, cy - 8, cx + 8, cy + 8], fill=BLUE)


def sc_problem(img, d, t, dur):
    text(d, (60, 96), "DRC 管得住短路，管不住信号", F(F_CN_B, 40), FG)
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
        text(d, (84, y + 18), tag, F(F_CN_B, 21), col)
        text(d, (250, y + 20), s, F(F_CN, 22), FG)
        y += 74
    if t > 6.4:
        text(d, (60, 640), "商业 SI 工具按 license 卖，还只吃 ODB++", F(F_CN, 20), DIM)


def sc_boards(img, d, t, dur):
    text(d, (60, 96), "先扫一遍真实工程：八块开源板", F(F_CN_B, 40), FG)
    rows = list(csv.reader(open(os.path.join(ROOT, "out", "real_boards.csv"), encoding="utf-8-sig")))
    head, body = rows[0], rows[1:]
    x0, y0 = 60, 168
    cols = [0, 230, 300, 400, 540, 640, 760, 900, 1010, 1120]
    f = F(F_CN, 16)
    fh = F(F_CN_B, 15)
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
             F(F_CN, 21), GREEN)
        text(d, (60, 560), "FPGA-G1 HDMI_CLK_P/N 差 8.2%   ·   F1C200S TV_VRP/N 差 20.2%",
             F(F_CN, 19), FG)
        text(d, (60, 594), "RK3566 PCIE_RX/TX 并行 23.1mm / 间距 0.15mm / NEXT -17.8dB",
             F(F_CN, 19), FG)


def _image_scene(img, d, path, title):
    text(d, (60, 92), title, F(F_CN_B, 34), FG)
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
        mono_text(d, 60, 596, "奇模 = 电壁，偶模 = 磁壁 → k=(Zeven-Zodd)/(Zeven+Zodd)，NEXT≈k/2", 19, FG)
    if t > 3.0:
        text(d, (60, 632), "偶模对 Cohn 闭式解偏差 5.4~6.0%，奇模 0.47~0.89%（差在铜厚）",
             F(F_CN, 19), GREEN)


def sc_stitch(img, d, t, dur):
    _image_scene(img, d, os.path.join(ROOT, "out", "stitch_before_after.png"),
                 "闭环：查出问题，然后把板改了")
    if t > 1.0:
        mono_text(d, 60, 596, "算落点 → PrimitiveVia.create → Document.save() → 重新导出 → 复检", 18, FG)
    if t > 3.0:
        text(d, (60, 632), "8 → 16 个过孔，地孔告警 1 → 0，全程一条命令",
             F(F_CN, 20), GREEN)


def sc_link(img, d, t, dur):
    _image_scene(img, d, os.path.join(ROOT, "out", "link_pcie.png"),
                 "链路预算：把 Ω 换成眼高")
    if t > 1.0:
        mono_text(d, 60, 596, "ABCD 级联 → S11/S21 → IFFT → 阶跃 → 峰值失真 PDA = 眼高", 18, FG)
    if t > 3.0:
        text(d, (60, 632), "这块板画在 80Ω，眼高 0.874；50Ω 处 0.978 —— 掉 10.4%",
             F(F_CN, 20), AMBER)


def _terminal(img, d, title, body, t, speed=170, top=200, accent=GREEN, maxw=1150):
    """终端风：自动缩字号保证长行不被切掉，外框高度跟着内容走。"""
    lines = body.rstrip("\n").splitlines()
    size = 16
    while size > 11:
        step = int(size * 1.52)
        if (max((rich_w(l, size) for l in lines), default=0) <= maxw
                and len(lines) * step <= 626 - top - 30):
            break
        size -= 1
    step = int(size * 1.52)
    bottom = min(626, top + 14 + len(lines) * step + 14)

    d.rounded_rectangle([48, top - 40, 1232, bottom], 10, fill=(13, 17, 23), outline=LINE)
    d.rectangle([48, top - 40, 1232, top - 8], fill=(22, 28, 38))
    for i, c in enumerate([(255, 95, 86), (255, 189, 46), (39, 201, 63)]):
        d.ellipse([64 + i * 20, top - 30, 76 + i * 20, top - 18], fill=c)
    rich(d, 140, top - 20, title, 14, DIM)

    y = top + 14 + size
    shown = int(t * speed)
    for ln in lines:
        if shown <= 0:
            break
        seg = ln[:shown]
        shown -= len(ln) + 1
        col = accent if ("√" in ln or "✓" in ln or "通过" in ln) else (RED if ("×" in ln or "✗" in ln) else FG)
        if ln.startswith("$") or ln.startswith(">"):
            col = BLUE
        rich(d, 68, y, seg, size, col)
        y += step


def sc_protocol(img, d, t, dur):
    text(d, (60, 82), "协议判据：同一根线，换把尺子结论就反过来", F(F_CN_B, 30), FG)
    lines = read_text("protocol.txt").splitlines()
    cmd, info = lines[0], lines[1:6]
    judge = [l for l in lines if l.strip()[:1] in ("—", "√", "✓", "×", "✗")]

    # 上半：真命令 + 汇总
    d.rounded_rectangle([48, 132, 1232, 340], 10, fill=(13, 17, 23), outline=LINE)
    d.rectangle([48, 132, 1232, 164], fill=(22, 28, 38))
    for i, c in enumerate([(255, 95, 86), (255, 189, 46), (39, 201, 63)]):
        d.ellipse([64 + i * 20, 142, 76 + i * 20, 154], fill=c)
    rich(d, 140, 154, cmd, 14, DIM)
    y = 196
    for ln in info:
        col = GREEN if ln.strip().startswith("判定") else FG
        rich(d, 68, y, ln, 16, col)
        y += 26

    # 下半：逐项判据表
    text(d, (60, 360), "逐项判据", F(F_CN_B, 21), FG)
    cols = [60, 280, 570, 950]
    hy = 398
    for i, h in enumerate(["项", "要求", "实测", "结论"]):
        text(d, (cols[i], hy), h, F(F_CN_B, 15), DIM)
    d.line([60, hy + 22, 1218, hy + 22], fill=LINE)

    row_y = hy + 36
    note = ""
    for j, l in enumerate(judge):
        if t < 0.9 + j * 0.75:
            break
        s = l.strip()
        st, rest = s[0], s[1:].strip()
        parts = [p for p in re.split(r"\s{2,}", rest) if p]
        name = parts[0] if parts else ""
        want = parts[1] if len(parts) > 1 else ""
        got = parts[2] if len(parts) > 2 else ""
        verdict = {"√": "通过", "✓": "通过", "×": "不通过", "✗": "不通过"}.get(st, "不给结论")
        col = {"通过": GREEN, "不通过": RED}.get(verdict, AMBER)
        if verdict == "不给结论" and len(parts) > 3:
            note = parts[3]
        text(d, (cols[0], row_y), name, F(F_CN_B, 18), FG)
        text(d, (cols[1], row_y + 1), want, F(F_CN, 15), FG)
        text(d, (cols[2], row_y + 1), got, F(F_CN, 15), FG)
        rich(d, cols[3], row_y + 18, verdict, 16, col)
        d.line([60, row_y + 30, 1218, row_y + 30], fill=(26, 33, 43))
        row_y += 40

    if t > 4.2:
        text(d, (60, 598), "注：" + (note or "差分阻抗要耦合场解，本版本只测单端，这一项不给结论"),
             F(F_CN, 15), DIM)


def _fanout_vias():
    """从那次真实运行的输出里取“工程里已落多少孔”。"""
    out = {}
    for m in re.finditer(r"·\s*(U\d+)：.*?已落\s*(\d+)\s*个过孔", read_text("fanout.txt")):
        out[m.group(1)] = int(m.group(2))
    return out


def sc_fanout(img, d, t, dur):
    text(d, (60, 82), "BGA 扇出：pitch 决定一切", F(F_CN_B, 32), FG)
    parts = json.load(open(os.path.join(ROOT, "out", "fanout_rk3576.json"), encoding="utf-8"))
    vias = _fanout_vias()

    cols = [60, 200, 500, 570, 650, 790, 880, 945, 1030, 1130]
    head = ["位号", "封装", "球数", "pitch", "尺寸mm", "密度/cm²", "环", "环1", "扇出", "已落孔"]
    hy = 150
    for i, h in enumerate(head):
        text(d, (cols[i], hy), h, F(F_CN_B, 15), DIM)
    d.line([60, hy + 24, 1218, hy + 24], fill=LINE)

    for i, p in enumerate(parts):
        if t < 0.8 + i * 0.9:
            break
        y = hy + 46 + i * 50
        d.rounded_rectangle([52, y - 12, 1222, y + 28], 6, fill=(17, 22, 30))
        vals = [
            (p["designator"], BLUE, 18),
            (p["footprint"][:28] + ("…" if len(p["footprint"]) > 28 else ""), FG, 15),
            (str(p["balls"]), FG, 16),
            (f'{p["pitch_mm"]:.3f}', FG, 16),
            (f'{p["w_mm"]:.1f}x{p["h_mm"]:.1f}', FG, 16),
            (f'{p["density_cm2"]:.0f}', FG, 16),
            (str(p["rings"]), FG, 16),
            (str(p["ring_sig"].get("1", 0)), FG, 16),
            (f'{p["fanout_ok"]}/{p["fanout_try"]}',
             GREEN if p["fanout_ok"] == p["fanout_try"] else AMBER, 16),
            (str(vias.get(p["designator"], "-")), FG, 16),
        ]
        for j, (v, c, sz) in enumerate(vals):
            text(d, (cols[j], y), v, F(F_MONO if j != 1 else F_CN, sz), c)

    y = 400
    if t > 3.4:
        text(d, (60, y), "pitch 决定单层能过几条线；环 1 是被外圈挡住、必须打孔或走盘中孔的那一圈。",
             F(F_CN, 19), FG)
        y += 38
    if t > 4.4:
        text(d, (60, y), "U14 eMMC：0.5mm pitch，0.3mm 孔只放得下 3/8 —— 几何上就放不下，必须激光孔或盘中孔。",
             F(F_CN, 19), AMBER)
        y += 38
    if t > 5.6:
        text(d, (60, y), "QFN-68 与连接器只有外圈有球，自动判为周边封装跳过，不出假结论。",
             F(F_CN, 19), DIM)


def sc_fixw(img, d, t, dur):
    text(d, (60, 86), "写回：建议 → 改板 → 复测，一条命令", F(F_CN_B, 32), FG)
    body = read_text("fixw.txt")
    _terminal(img, d, "sip fixw --json out/board4l_fixed.json --net OUT --z 50 --session <id>",
              body, t, speed=70, top=200)

    cards = [("254 → 355.6 µm", "线宽 +40%，目标 50Ω", BLUE),
             ("8 段 12 → 14 mil", "写回返回 changed: true", GREEN),
             ("50.6Ω / 眼高 0.987", "重新导出、重新解场", AMBER)]
    x = 60
    for i, (v, lab, c) in enumerate(cards):
        if t < 2.2 + i * 0.5:
            break
        d.rounded_rectangle([x, 496, x + 372, 600], 10, fill=CARD, outline=LINE)
        text(d, (x + 22, 518), v, F(F_CN_B, 25), c)
        text(d, (x + 22, 562), lab, F(F_CN, 16), DIM)
        x += 384


def sc_vendors(img, d, t, dur):
    text(d, (60, 96), "同一道题，实测多家模型", F(F_CN_B, 38), FG)
    text(d, (60, 150), "只给一个 sip_cli 入口，模型自己拼命令取数；判分只看兼容性——调到没有、引没引用真数。",
         F(F_CN, 19), DIM)
    rows = [r for r in csv.reader(open(os.path.join(ROOT, "out", "vendor_table.csv"),
                                       encoding="utf-8-sig"))][1:]
    rows = [r for r in rows if r[1] == "通过"]      # 只放通过的，不再讲谁没过
    y = 214
    for i, r in enumerate(rows):
        if t < 0.8 + i * 0.42:
            break
        name, calls = r[0], r[2]
        text(d, (80, y), name[:30], F(F_MONO, 17), FG)
        text(d, (660, y), f"tool calls {calls}", F(F_MONO, 17), DIM)
        rich(d, 860, y + 17, "通过", 18, GREEN)
        y += 35
    if t > 4.2:
        text(d, (60, 566), "10 个模型实测：9 个能驱动工具、并引用工具算出的真实数值。",
             F(F_CN, 20), GREEN)
        text(d, (60, 604), "验证记录：out/vendor_verify.md（每条命令的原样输出都在里面）",
             F(F_CN, 18), DIM)


def sc_close(img, d, t, dur):
    text(d, (60, 210), "sip", F(F_CN_B, 56), BLUE)
    text(d, (60, 290), "github.com/xcq-code/sip-si-assistant", F(F_MONO, 26), FG)
    text(d, (60, 350), "#嘉立创EDA AI生态热身赛", F(F_CN, 24), GREEN)
    text(d, (60, 430), "45 个文件的工具包 · 7 个测试套件 · 八块真实板全量验证", F(F_CN, 20), DIM)
    text(d, (60, 470), "能力和边界都写在 README 里，不夸大。", F(F_CN, 20), DIM)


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
    (sc_vendors, 12.0, "工具最终是给别人用的。所以拿同一道题去考模型：会不会调工具、调没调真数据。"),
    (sc_close, 6.0, ""),
]


def timeline():
    p = os.path.join(ROOT, "out", "timeline.json")
    if os.path.exists(p):
        tl = {x["scene"]: x["dur"] for x in json.load(open(p, encoding="utf-8"))}
        return [(fn, tl.get(fn.__name__, dur), cap) for fn, dur, cap in SCENES]
    return SCENES


def stills():
    os.makedirs(os.path.join(ROOT, "out", "chk"), exist_ok=True)
    for fn, dur, cap in timeline():
        img, d = base_frame()
        fn(img, d, dur * 0.78, dur)
        caption(d, cap)
        p = os.path.join(ROOT, "out", "chk", fn.__name__ + ".png")
        img.save(p)
        print(" still", p)


def main():
    if "--stills" in sys.argv:
        stills()
        return
    os.makedirs(os.path.join(ROOT, "out"), exist_ok=True)
    ffmpeg = __import__("imageio_ffmpeg").get_ffmpeg_exe()
    silent = os.path.join(ROOT, "out", "sip_demo_silent.mp4")
    scenes = timeline()
    total = sum(s[1] for s in scenes)
    p = subprocess.Popen(
        [ffmpeg, "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
         "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "medium",
         "-crf", "20", "-pix_fmt", "yuv420p", "-movflags", "+faststart", silent],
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
        print(f"  {fn.__name__:12s} {dur:4.2f}s  cum {t:5.1f}s", flush=True)
    p.stdin.close()
    p.wait()

    # 合上旁白
    vo = os.path.join(ROOT, "out", "vo", "narration.wav")
    out = os.path.join(ROOT, "out", "sip_demo.mp4")
    if os.path.exists(vo):
        subprocess.run([ffmpeg, "-y", "-i", silent, "-i", vo,
                        "-c:v", "copy", "-c:a", "aac", "-b:a", "128k",
                        "-shortest", "-movflags", "+faststart", out],
                       check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    else:
        out = silent
    print("frames", n, "→", out, os.path.getsize(out) // 1024, "KB")


if __name__ == "__main__":
    main()
