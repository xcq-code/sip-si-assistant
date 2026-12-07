"""把 eye 命令的结果画成四联图：波形 + DJ 直方图 + 浴盆 + S21。"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

from sip import board as B, budget as BU, ibis as IB, jitter as J  # noqa: E402

plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", required=True)
    ap.add_argument("--net", required=True)
    ap.add_argument("--rate", type=float, required=True)
    ap.add_argument("--rj", type=float, default=1.0)
    ap.add_argument("--ibis", default="")
    ap.add_argument("--model", default="")
    ap.add_argument("--out", default="out/eye.png")
    a = ap.parse_args()

    b = B.load_board(a.json)
    segs = BU.segments(b, a.net)
    h = None
    tag = ""
    if a.ibis:
        info = IB.load(a.ibis, a.model or None)
        h = lambda f: IB.pole_filter(f, info, 50.0)
        tag = f" + IBIS-lite({info['model']})"

    r = J.analyze(segs, a.rate, rj_ps=a.rj, ber=1e-12, h_extra=h)
    ui_ps = r["ui_ps"]
    n_ui = r["_n_ui"]
    y = r["_wave"]
    dev_ps = r["_dev_ui"] * ui_ps

    fig, ax = plt.subplots(2, 2, figsize=(11, 7), dpi=140)
    fig.suptitle(f"{a.net}  {a.rate:g} Gb/s{tag}  DJ {r['dj_pp_ps']:.1f}ps / "
                 f"RJ {r['rj_rms_ps']:.1f}ps / TJ {r['tj_ps']:.1f}ps @1e-12",
                 fontsize=11)

    # (a) 波形：前 40 UI
    nshow = min(40, len(y) // n_ui)
    t = np.arange(nshow * n_ui) / n_ui
    ax[0, 0].plot(t, y[:nshow * n_ui], lw=0.9, color="#1a6fb5")
    ax[0, 0].axhline(0.5, color="0.5", ls=":", lw=0.8)
    ax[0, 0].set_xlim(0, nshow)
    ax[0, 0].set_xlabel("UI")
    ax[0, 0].set_ylabel("幅度（归一）")
    ax[0, 0].set_title("PRBS7 波形（含 ISI）")
    ax[0, 0].grid(alpha=0.25)

    # (b) DJ 直方图
    ax[0, 1].hist(dev_ps, bins=24, color="#c0504d", alpha=0.8)
    ax[0, 1].set_xlabel("穿越点偏差（ps）")
    ax[0, 1].set_ylabel("次数")
    ax[0, 1].set_title(f"确定性抖动 DJpp = {r['dj_pp_ps']:.1f} ps")
    ax[0, 1].grid(alpha=0.25)

    # (c) 浴盆
    xs = [p["offset_ui"] for p in r["bathtub"]]
    ys = [p["log10_ber"] for p in r["bathtub"]]
    ax[1, 0].plot(xs, ys, "o-", ms=3, color="#4f81bd")
    ax[1, 0].axhline(-12, color="0.6", ls="--", lw=0.8)
    ax[1, 0].set_xlabel("采样点偏离眼中心（UI）")
    ax[1, 0].set_ylabel("log10(BER)")
    ax[1, 0].set_ylim(-18, 0)
    ax[1, 0].set_title("浴盆曲线（RJ 高斯尾 + DJ 直方图）")
    ax[1, 0].grid(alpha=0.25)

    # (d) S21
    fmax = max(8 * a.rate, 20.0)
    f = np.linspace(0, fmax * 1e9, 1200)
    _, s21 = BU.s_params(segs, f, 50.0)
    if h is not None:
        s21 = s21 * h(f)
    ax[1, 1].plot(f / 1e9, 20 * np.log10(np.abs(s21) + 1e-12), color="#2e7d32")
    ax[1, 1].set_xlim(0, 2 * a.rate)
    ax[1, 1].set_xlabel("GHz")
    ax[1, 1].set_ylabel("|S21| dB")
    ax[1, 1].set_title("插损（含 IBIS-lite 极点）")
    ax[1, 1].grid(alpha=0.25)

    fig.tight_layout(rect=(0, 0, 1, 0.95))
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    fig.savefig(a.out)
    print("写出", a.out, f"{os.path.getsize(a.out)/1024:.0f}KB")


if __name__ == "__main__":
    main()
