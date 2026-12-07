"""渲染 v1.4 增量段（约 74 秒），再与 v1.0 正片拼成一条完整演示。"""
import json
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import make_video as V  # noqa: E402

ROOT = V.ROOT
OUT = os.path.join(ROOT, "out")
W, H, FPS = V.W, V.H, V.FPS


def sc_title(img, d, t, dur):
    V.text(d, (60, 150), "v1.1 → v1.4", V.F(V.F_CN_B, 64), V.BLUE)
    V.text(d, (60, 240), "从阻抗，到眼图，到回归", V.F(V.F_CN_B, 48), V.FG)
    V.text(d, (64, 330), "差分反解 · DDR 蛇形 · 过孔背钻 · 抖动分解 · 多板基线",
           V.F(V.F_CN, 24), V.FG)
    V.text(d, (64, 386), "每一项都是当场跑 CLI 得到的数，不是画的", V.F(V.F_CN, 20), V.DIM)
    x = 60
    for s, c in (("105.0Ω", V.BLUE), ("173.2µm", V.GREEN), ("40.6ps", V.AMBER)):
        if t < 1.0 + x / 400:
            break
        d.rounded_rectangle([x, 480, x + 300, 570], 10, fill=V.CARD, outline=V.LINE)
        V.text(d, (x + 24, 500), s, V.F(V.F_MONO_B, 34), c)
        x += 320


def sc_diff(img, d, t, dur):
    V.text(d, (60, 82), "差分：同一截面解两次场，再反解几何", V.F(V.F_CN_B, 32), V.FG)
    body = """$ sip diff --stackup JLC04161H-7628 --layer 2 \\
    --kind diff_stripline --w 0.15 --gap 0.2
  Zdiff 105.0Ω   Zcomm 39.1Ω
  奇模 52.5 / 偶模 78.3   网格极差 0.3%

$ sip diff ... --gap 0.2 --z 100
  → 线宽 173.2µm   复核 99.6Ω（-0.4%）"""
    V._terminal(img, d, "sip diff  ·  电壁=奇模，磁壁=偶模", body, t, speed=150, top=185)
    if t > 5.5:
        V.text(d, (60, 596), "反解不是查表：10 步二分 + 4/5/6 级网格复核，误差 -0.4%",
               V.F(V.F_CN, 19), V.GREEN)


def sc_ddr(img, d, t, dur):
    V.text(d, (60, 82), "DDR：先认总线，再按 byte lane 分组", V.F(V.F_CN_B, 32), V.FG)
    body = """74 个 DDR 网络 / 4 个 byte lane
lane rank DQ  长度 mm           极差 mm     判定
 0    A    8   21.07~21.16    0.09 ( 1ps)  通过
 1    A    8   20.10~23.39    3.29 (22ps)  ×
 0    B    8   23.30~25.69    2.39 (16ps)  ×
 1    B    8   21.99~22.08    0.10 ( 1ps)  通过

补偿 LPDDR5_DQ14_A  +3.29mm
  → 3 个 U 弯，A=0.55mm，p=2.19mm"""
    V._terminal(img, d, "sip ddr  ·  RK3576 / LPDDR5", body, t, speed=150, top=185)
    if t > 5.5:
        V.text(d, (60, 596), "656 个网络里认出 74 个 LPDDR5；GPIO2_A6 不会被当成地址线 A6",
               V.F(V.F_CN, 19), V.GREEN)


def sc_via(img, d, t, dur):
    V.text(d, (60, 82), "过孔：残桩长度决定谐振", V.F(V.F_CN_B, 32), V.FG)
    body = """板厚 1.58mm   εr 4.5   382 个网络有过孔
残桩 1.22mm → 谐振 29.0GHz
6.4Gb/s 奈奎斯特 3.2GHz，余量 9 倍

背钻：从底面钻 0.97mm，余 0.25mm
（几何下限，不含钻孔公差）"""
    V._terminal(img, d, "sip via  ·  RK3576 十层板", body, t, speed=150, top=200)
    if t > 5.0:
        V.text(d, (60, 596), "导出数据没有起止层，按通孔最坏情况算——盲埋孔的真实残桩只会更小",
               V.F(V.F_CN, 18), V.AMBER)


def sc_eye(img, d, t, dur):
    V._image_scene(img, d, os.path.join(OUT, "eye_edp.png"),
                   "眼图：DJ 算出来，RJ 给进来")
    if t > 1.0:
        V.mono_text(d, 60, 586,
                    "PRBS7 → DJ 12.4ps · TJ 40.6ps @1e-12 · 串 IBIS 后眼高 0.820→0.713",
                    17, V.GREEN)


def sc_baseline(img, d, t, dur):
    V._image_scene(img, d, os.path.join(OUT, "baseline_eye.png"),
                   "多板基线：眼宽 / TJ 也进回归")
    if t > 1.0:
        V.text(d, (60, 588),
               "8 板 · 5Gb/s / RJ 1ps  ·  ↑ p_rk3566：eye_h 0.827→0.806（60.9→88.4mm）",
               V.F(V.F_CN, 17), V.RED)


def sc_close(img, d, t, dur):
    V.text(d, (60, 190), "sip v1.4", V.F(V.F_CN_B, 56), V.BLUE)
    V.text(d, (60, 280), "github.com/xcq-code/sip-si-assistant", V.F(V.F_MONO, 25), V.FG)
    V.text(d, (60, 350), "#嘉立创EDA AI生态热身赛", V.F(V.F_CN, 23), V.GREEN)
    V.text(d, (60, 430), "58 个文件 · 12 套测试 · 8 块真实板", V.F(V.F_CN, 21), V.DIM)
    V.text(d, (60, 474), "能力和边界都写在 README 里，不夸大。", V.F(V.F_CN, 21), V.DIM)


SCENES = [
    ("title", sc_title, "v1.1 到 v1.4：差分、DDR、背钻、眼图、多板基线，全部是当场跑出来的数。"),
    ("diff", sc_diff, "差分阻抗不是查表：同一截面解两次场，再反解线宽。"),
    ("ddr", sc_ddr, "DDR 先认总线前缀，再按 byte lane 分组，直接给蛇形补偿。"),
    ("via", sc_via, "残桩谐振按板厚算；背钻深度是几何下限。"),
    ("eye", sc_eye, "眼图：DJ 来自 ISI，RJ 按输入合成，IBIS 只折一阶极点。"),
    ("baseline", sc_baseline, "把眼宽和 TJ 接进多板基线，改一根线就能看出退化。"),
    ("close", sc_close, ""),
]


def main():
    tl = {x["scene"].replace("v14_", ""): x["dur"]
          for x in json.load(open(os.path.join(OUT, "timeline14.json"), encoding="utf-8"))}
    scenes = [(fn, tl.get(key, 6.0), cap) for key, fn, cap in SCENES]
    total = sum(s[1] for s in scenes)

    ffmpeg = __import__("imageio_ffmpeg").get_ffmpeg_exe()
    silent = os.path.join(OUT, "sip_demo_v14_silent.mp4")
    p = subprocess.Popen(
        [ffmpeg, "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
         "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "medium",
         "-crf", "20", "-pix_fmt", "yuv420p", "-movflags", "+faststart", silent],
        stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    t = 0.0
    n = 0
    for fn, dur, cap in scenes:
        for i in range(int(dur * FPS)):
            img, d = V.base_frame()
            fn(img, d, i / FPS, dur)
            V.caption(d, cap)
            V.progress(d, t, total)
            p.stdin.write(img.tobytes())
            n += 1
        t += dur
        print(f"  {fn.__name__:12s} {dur:5.2f}s  cum {t:5.1f}s", flush=True)
    p.stdin.close()
    p.wait()

    vo = os.path.join(OUT, "vo14", "narration.wav")
    out = os.path.join(OUT, "sip_demo_v14.mp4")
    subprocess.run([ffmpeg, "-y", "-i", silent, "-i", vo,
                    "-c:v", "copy", "-c:a", "aac", "-b:a", "128k",
                    "-shortest", "-movflags", "+faststart", out],
                   check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    print("frames", n, "→", out, os.path.getsize(out) // 1024, "KB", f"{total:.1f}s")


if __name__ == "__main__":
    main()
