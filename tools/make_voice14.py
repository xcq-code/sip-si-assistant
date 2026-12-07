"""v1.4 增量视频的旁白：统一加速 1.25×、去首尾静音、按场景拼成一条 48k 单声道。"""
import json
import os
import subprocess
import wave

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VO = os.path.join(ROOT, "out", "vo14")
TMP = os.path.join(VO, "_sped")
NAMES = ["title", "diff", "ddr", "via", "eye", "baseline", "close"]
MIN = {"title": 5.0, "diff": 11.0, "ddr": 10.0, "via": 10.0,
       "eye": 13.0, "baseline": 9.0, "close": 5.0}
SPEED = 1.25
PAD = 0.45
LEAD = 0.15


def read_wav(path):
    with wave.open(path) as w:
        sr, ch, n = w.getframerate(), w.getnchannels(), w.getnframes()
        a = np.frombuffer(w.readframes(n), dtype=np.int16).astype(np.float32) / 32768
    return a.reshape(-1, ch).mean(axis=1), sr


def trim(a, sr):
    idx = np.where(np.abs(a) > 0.02)[0]
    if len(idx) == 0:
        return a
    lo = max(0, idx[0] - int(0.08 * sr))
    hi = min(len(a), idx[-1] + int(0.12 * sr))
    return a[lo:hi]


def main():
    os.makedirs(TMP, exist_ok=True)
    ffmpeg = __import__("imageio_ffmpeg").get_ffmpeg_exe()
    timeline, chunks, sr_out = [], [], 48000
    for name in NAMES:
        src = os.path.join(VO, name + ".wav")
        dst = os.path.join(TMP, name + ".wav")
        subprocess.run([ffmpeg, "-y", "-i", src, "-filter:a", f"atempo={SPEED}",
                        "-ar", str(sr_out), "-ac", "1", dst],
                       check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        a, sr = read_wav(dst)
        a = trim(a, sr)
        peak = float(np.abs(a).max()) or 1.0
        a = a / peak * 0.72
        lead = np.zeros(int(LEAD * sr_out), dtype=np.float32)
        need = max(MIN[name], LEAD + len(a) / sr_out + PAD)
        tail = np.zeros(int((need - LEAD - len(a) / sr_out) * sr_out), dtype=np.float32)
        seg = np.concatenate([lead, a, tail])
        chunks.append(seg)
        timeline.append({"scene": "v14_" + name, "dur": round(len(seg) / sr_out, 2),
                         "voice": round(len(a) / sr_out, 2)})
        print(f"  {name:9s} {len(a)/sr_out:5.2f}s → {len(seg)/sr_out:5.2f}s")

    track = np.concatenate(chunks)
    with wave.open(os.path.join(VO, "narration.wav"), "w") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr_out)
        w.writeframes(np.clip(track * 32767, -32768, 32767).astype(np.int16).tobytes())
    json.dump(timeline, open(os.path.join(ROOT, "out", "timeline14.json"), "w",
                             encoding="utf-8"), ensure_ascii=False, indent=1)
    print("总时长", round(len(track) / sr_out, 1), "s")


if __name__ == "__main__":
    main()
