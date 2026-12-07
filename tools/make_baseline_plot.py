import csv
import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
rows = [r for r in csv.DictReader(open(os.path.join(ROOT, "out", "baseline.csv"),
                                        encoding="utf-8")) if r.get("eye_net")]
names = [r["board"].replace("p_", "").replace(".json", "") for r in rows]
ew = [float(r["eye_w_ui"]) for r in rows]
tj = [float(r["tj_ps"]) for r in rows]
h = [float(r["eye_h"]) for r in rows]

plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False
fig, ax = plt.subplots(1, 2, figsize=(12, 4.2), dpi=150)
fig.suptitle("8 块真实板：每板一条代表网络，5Gb/s / RJ 1ps / BER 1e-12", fontsize=11)

b1 = ax[0].bar(names, ew, color="#4f81bd")
ax[0].set_ylim(0.85, 0.95)
ax[0].set_ylabel("眼宽 UI")
ax[0].set_title("眼宽（越高越好）")
ax[0].tick_params(axis="x", rotation=30)
for b, v, e in zip(b1, ew, h):
    ax[0].text(b.get_x() + b.get_width() / 2, v + 0.002, f"{v:.3f}", ha="center", fontsize=7)

b2 = ax[1].bar(names, tj, color="#c0504d")
ax[1].set_ylim(12, 20)
ax[1].set_ylabel("TJ ps")
ax[1].set_title("总抖动 TJ（越低越好）")
ax[1].tick_params(axis="x", rotation=30)
for b, v in zip(b2, tj):
    ax[1].text(b.get_x() + b.get_width() / 2, v + 0.2, f"{v:.1f}", ha="center", fontsize=7)

for a in ax:
    a.grid(axis="y", alpha=0.25)
fig.tight_layout(rect=(0, 0, 1, 0.93))
out = os.path.join(ROOT, "out", "baseline_eye.png")
fig.savefig(out)
print("写出", out, os.path.getsize(out) // 1024, "KB")
