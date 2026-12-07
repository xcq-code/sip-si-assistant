"""闭环：查 → 补缝合地孔 → 存盘 → 重新导出 → 复查。

用法：
  python tools/fix_stitch.py --json out/board4l_geometry.json \
      --project "C:/Users/admin/Documents/LCEDA-Pro/projects/SI-跨分割验证板/555呼吸灯板.eprj3" \
      --out out/board4l_fixed.json [--session <id>] [--dry]

--dry 只算落点不写板。没给 --session 就自己开一个 headless 会话，用完关掉。
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from sip import board as bmod  # noqa: E402
from plan_stitch import plan  # noqa: E402

CLI = "C:/Users/admin/AppData/Local/Programs/lceda-pro/lceda-pro.exe"
ROOT = Path(__file__).resolve().parent.parent


def call(args: list[str], timeout: int = 300) -> dict:
    p = subprocess.run(args, capture_output=True, text=True, timeout=timeout, encoding="utf-8")
    line = [ln for ln in p.stdout.splitlines() if ln.strip().startswith("{")]
    if not line:
        raise RuntimeError(f"无 JSON 输出：{p.stdout[-400:]} {p.stderr[-400:]}")
    out = json.loads(line[-1])
    if not out.get("ok"):
        raise RuntimeError(f"{out.get('error')}")
    return out


def invoke(session: str, script: str, args: dict, timeout: int = 300) -> dict:
    return call([CLI, "invoke", "--session", session,
                 "--code-file", str(ROOT / script).replace("\\", "/"),
                 "--args", json.dumps(args, ensure_ascii=False),
                 "--timeout", str(timeout * 1000)], timeout + 60)["value"]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", required=True)
    ap.add_argument("--project", required=True, help=".eprj3 路径")
    ap.add_argument("--out", required=True, help="修复后几何的落盘路径")
    ap.add_argument("--session", default=None)
    ap.add_argument("--pcb", default=None, help="PCB 名，默认第一块")
    ap.add_argument("--dry", action="store_true")
    a = ap.parse_args(argv)

    board = bmod.load_board(a.json)
    before = bmod.check_board(board, xtalk=False)
    n_before = sum(1 for f in before["findings"] if "地孔" in f["type"])

    spots, todo = plan(board)
    print(f"查：{len(board['vias'])} 个过孔，{todo} 个缺回流地孔，可用落点 {len(spots)} 个")
    if a.dry or not spots:
        return 0

    session, opened = a.session, False
    if not session:
        r = call([CLI, "open", "--path", a.project.replace("\\", "/"),
                  "--headless", "true"])["value"]
        session, opened = r["sessionId"], True

    try:
        res = invoke(session, "eda/apply_stitch.js",
                     {"vias": [{**{"net": s["net"]}, **s["mil"]} for s in spots],
                      "pcbName": a.pcb, "save": True})
        print(f"改：PCB {res['pcb']} 过孔 {res['before']} → {res['after']}（+{res['added']}）")

        ex = invoke(session, "eda/export_geometry.js", {"out": a.out.replace("\\", "/")})
        print(f"导：{ex['tracks']} 段走线 / {ex['vias']} 个过孔 → {a.out}")

        after = bmod.check_board(bmod.load_board(a.out), xtalk=False)
        n_after = sum(1 for f in after["findings"] if "地孔" in f["type"])
        print(f"复查：地孔类问题 {n_before} → {n_after}")
        print(f"       全部问题：{bmod.summarize(after)}")
    finally:
        if opened:
            call([CLI, "session", "close", "--session", session, "--destroy"])
            print("关会话")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
