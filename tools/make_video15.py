"""渲染 v1.5 增量段（约 68 秒）：网格自证、自动定级、偏移带状线、截面缓存。"""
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
    V.text(d, (60, 140), "sip v1.5", V.F(V.F_CN_B, 58), V.BLUE)
    V.text(d, (60, 228), "把精度这件事，自证一遍", V.F(V.F_CN_B, 46), V.FG)
    V.text(d, (64, 316), "网格到底够不够细 · 偏移带状线的解析式错在哪 · 重复计算能不能省",
           V.F(V.F_CN, 22), V.FG)
    V.text(d, (64, 366), "没有新功能，只有三个能被当场复算的数", V.F(V.F_CN, 19), V.DIM)
    x = 60
    for s, c, at in (("59.60→58.29Ω", V.BLUE, 1.2), ("74.9→60.4Ω", V.GREEN, 2.4),
                     ("3.9→2.7s", V.AMBER, 3.6)):
        if t < at:
            break
        d.rounded_rectangle([x, 470, x + 340, 556], 10, fill=V.CARD, outline=V.LINE)
        V.text(d, (x + 22, 488), s, V.F(V.F_MONO_B, 30), c)
        x += 360


def sc_conv(img, d, t, dur):
    V.text(d, (60, 82), "网格自证：同一截面，六级加密", V.F(V.F_CN_B, 32), V.FG)
    body = """$ sip conv --stackup JLC04161H-7628 --layer 2 \\
    --kind stripline --w 0.2 --planes 1,3 --levels 1,2,3,4,5,6
级别      节点      Z0/Ω   相对上一级   耗时
 1       7938     59.60       —       92ms
 2      22638     58.95    -1.08%    391ms
 3      43659     58.69    -0.44%    832ms
 4      71027     58.29    -0.69%   1799ms
 5     104228     58.47    +0.30%   3099ms
 6     143603     58.22    -0.42%   4528ms
最细 3 级 58.22~58.47Ω（极差 0.42%，1 处回弹）
推荐 --refine 4（71027 节点，1676ms）
       --refine auto：本截面 4 级（与 auto 一致）"""
    V._terminal(img, d, "sip conv  ·  不是拍脑袋选网格", body, t, speed=170, top=175)
    if t > 6.5:
        V.text(d, (60, 596), "58.2~58.5Ω 之间小幅振荡；默认 1 级偏高 2.4%，这是网格，不是模型",
               V.F(V.F_CN, 18), V.GREEN)


def sc_solve(img, d, t, dur):
    V.text(d, (60, 82), "默认网格按铜厚定，不按固定级数", V.F(V.F_CN_B, 32), V.FG)
    body = """$ sip solve ... --refine 1
  "z0": 59.599   "nodes": 7938
提示：refine=1 时铜厚只占约 1.5 层网格，Z0 会偏高；
      本截面 auto 取 4 级（6 层），加 --refine auto 即可

$ sip solve ... --refine auto
  "z0": 58.29    "nodes": 71027"""
    V._terminal(img, d, "sip solve  ·  手填 1 级会被提示", body, t, speed=150, top=190)
    if t > 5.0:
        V.text(d, (60, 596), "微带铜厚相对介质大 → 停在 1 级；厚介质里的薄铜 → 自动加到 4 级",
               V.F(V.F_CN, 18), V.GREEN)


def sc_offset(img, d, t, dur):
    V.text(d, (60, 82), "偏移带状线：闭式解原来错了 20%+", V.F(V.F_CN_B, 32), V.FG)
    body = """7 块真实板 / 36 个非对称截面（上下介质厚比 5:1）
口径                最大偏差    典型偏差
按总厚当居中（旧）    43.0%     -22% ~ -36%
两条对称线并联（新）   5.3%      -2% ~ -5%

JLC04161H-7628  L2  w=200µm
  旧 74.9Ω    新 60.4Ω    场解 58.3Ω"""
    V._terminal(img, d, "sip solve  ·  analytic vs 场解", body, t, speed=150, top=190)
    if t > 5.5:
        V.text(d, (60, 596), "Z = 2*Z1*Z2/(Z1+Z2)：两侧等厚时自动退化回原公式，不会跳变",
               V.F(V.F_CN, 18), V.GREEN)


def sc_perf(img, d, t, dur):
    V.text(d, (60, 82), "重复计算：缓存，而不是并进程", V.F(V.F_CN_B, 32), V.FG)
    body = """$ sip board --json out/p_rk3566.json
  阻抗 19.5~88.8Ω（14103 段，42 次场求解）      冷 3.9s
  同一条命令再跑一遍                            热 2.7s
  --refine auto                                 5.7s → 2.5s

8 进程并行：4.0s → 4.7s
  Windows spawn 成本 ≈ 单次求解，净收益为零，不采用"""
    V._terminal(img, d, "sip board  ·  冷启动 vs 缓存命中", body, t, speed=150, top=180)
    if t > 8.0:
        V.text(d, (60, 596), "缓存只存“截面几何 → Z0”，不改口径；改了网格就把版本号加一",
               V.F(V.F_CN, 18), V.GREEN)


def sc_close(img, d, t, dur):
    V.text(d, (60, 170), "sip v1.5", V.F(V.F_CN_B, 54), V.BLUE)
    V.text(d, (60, 256), "github.com/xcq-code/sip-si-assistant", V.F(V.F_MONO, 24), V.FG)
    V.text(d, (60, 312), "#嘉立创EDA AI生态热身赛", V.F(V.F_CN, 23), V.GREEN)
    V.text(d, (60, 392), "14 个测试脚本 · 57 项校验 · 8 块真实板 · 36 个偏移截面",
           V.F(V.F_CN, 20), V.DIM)
    V.text(d, (60, 434), "仓库地址、视频地址都没变；能力与边界仍然写在 README 里。",
           V.F(V.F_CN, 20), V.DIM)


SCENES = [
    ("title", sc_title, "v1.5 不加功能，自证三件事：网格、偏移解析式、重复计算。"),
    ("conv", sc_conv, "同一截面加密六级，看阻抗是不是还在动。"),
    ("solve", sc_solve, "默认按铜厚定级；手填一级会被明确提示。"),
    ("offset", sc_offset, "偏移带状线换成两条对称线并联，和场解只差 3.6%。"),
    ("perf", sc_perf, "并行亏在启动成本，缓存赢在第二次。"),
    ("close", sc_close, ""),
]


def main():
    tl = {x["scene"].replace("v15_", ""): x["dur"]
          for x in json.load(open(os.path.join(OUT, "timeline15.json"), encoding="utf-8"))}
    scenes = [(fn, tl.get(key, 8.0), cap) for key, fn, cap in SCENES]
    total = sum(s[1] for s in scenes)

    ffmpeg = __import__("imageio_ffmpeg").get_ffmpeg_exe()
    silent = os.path.join(OUT, "sip_demo_v15_silent.mp4")
    p = subprocess.Popen(
        [ffmpeg, "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
         "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "medium",
         "-crf", "20", "-pix_fmt", "yuv420p", "-movflags", "+faststart", silent],
        stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    t, n = 0.0, 0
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

    vo = os.path.join(OUT, "vo15", "narration.wav")
    out = os.path.join(OUT, "sip_demo_v15.mp4")
    subprocess.run([ffmpeg, "-y", "-i", silent, "-i", vo,
                    "-c:v", "copy", "-c:a", "aac", "-b:a", "128k",
                    "-shortest", "-movflags", "+faststart", out],
                   check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    print("frames", n, "→", out, os.path.getsize(out) // 1024, "KB", f"{total:.1f}s")


if __name__ == "__main__":
    main()
