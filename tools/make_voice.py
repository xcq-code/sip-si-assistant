"""把 11 段旁白拼成一条与画面对齐的音轨，并写出 timeline.json。

每段旁白按场景顺序编号；场景时长 = 旁白时长 + 尾部留白（默认 0.6s），
视频渲染直接读 timeline.json，保证声画同一套时长。
"""
import json
import os
import subprocess
import wave

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VO = os.path.join(ROOT, "out", "vo")
URLS = [
    ("sc_title", "https://aka.doubaocdn.com/s/6u6Shga3rV"),
    ("sc_problem", "https://aka.doubaocdn.com/s/G7BhsfpOUQ"),
    ("sc_boards", "https://aka.doubaocdn.com/s/w7ULXoAE9O"),
    ("sc_xtalk", "https://aka.doubaocdn.com/s/AYJNZt5bF8"),
    ("sc_stitch", "https://aka.doubaocdn.com/s/J19paQ99jd"),
    ("sc_link", "https://aka.doubaocdn.com/s/tgB3BZ5Mk5"),
    ("sc_protocol", "https://aka.doubaocdn.com/s/MqKs2nLzLK"),
    ("sc_fanout", "https://aka.doubaocdn.com/s/wME2UjqlA1"),
    ("sc_fixw", "https://aka.doubaocdn.com/s/ybnlmf0f9h"),
    ("sc_vendors", "https://aka.doubaocdn.com/s/yzK1UKuXas"),
    ("sc_close", "https://aka.doubaocdn.com/s/htCDWVeXK4"),
]
PAD = 0.45      # 每段尾部留白，别让下一句顶上来
MIN = {"sc_title": 5, "sc_problem": 9, "sc_boards": 11, "sc_xtalk": 10, "sc_stitch": 9,
       "sc_link": 10, "sc_protocol": 10, "sc_fanout": 10, "sc_fixw": 8, "sc_vendors": 11,
       "sc_close": 6}
LEAD = 0.15     # 段首留白


def fetch(name, url):
    path = os.path.join(VO, name + ".wav")
    if not os.path.exists(path):
        subprocess.run(["powershell", "-NoProfile", "-Command",
                        f"Invoke-WebRequest -Uri '{url}' -OutFile '{path}' -TimeoutSec 90"],
                       check=True, capture_output=True)
    return path


def read_wav(path):
    with wave.open(path) as w:
        sr, ch, n = w.getframerate(), w.getnchannels(), w.getnframes()
        a = np.frombuffer(w.readframes(n), dtype=np.int16).astype(np.float32) / 32768
    a = a.reshape(-1, ch).mean(axis=1)
    return a, sr


def main():
    os.makedirs(VO, exist_ok=True)
    timeline, chunks, sr_out = [], [], 48000
    for name, url in URLS:
        p = fetch(name, url)
        a, sr = read_wav(p)
        # 线性插值重采样到 48k
        if sr != sr_out:
            idx = np.arange(int(len(a) * sr_out / sr)) * sr / sr_out
            a = np.interp(idx, np.arange(len(a)), a).astype(np.float32)
        peak = float(np.abs(a).max()) or 1.0
        a = a / peak * 0.72
        lead = np.zeros(int(LEAD * sr_out), dtype=np.float32)
        need = max(MIN.get(name, 6), LEAD + len(a) / sr_out + PAD)
        tail = np.zeros(int((need - LEAD - len(a) / sr_out) * sr_out), dtype=np.float32)
        seg = np.concatenate([lead, a, tail])
        chunks.append(seg)
        timeline.append({"scene": name, "dur": round(len(seg) / sr_out, 2),
                         "voice": round(len(a) / sr_out, 2)})
        print(f"  {name:12s} 旁白 {len(a)/sr_out:5.2f}s → 场景 {len(seg)/sr_out:5.2f}s")

    track = np.concatenate(chunks)
    ints = np.clip(track * 32767, -32768, 32767).astype(np.int16)
    with wave.open(os.path.join(ROOT, "out", "vo", "narration.wav"), "w") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr_out)
        w.writeframes(ints.tobytes())

    json.dump(timeline, open(os.path.join(ROOT, "out", "timeline.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    print("总时长", round(len(track) / sr_out, 1), "s")


if __name__ == "__main__":
    main()
