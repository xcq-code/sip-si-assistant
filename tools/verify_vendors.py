"""用同一道题实测多个模型厂商：谁能真的调用工具、把结论算对。

题目固定：RK3566 工程的 PCIE_RX_4G，5 Gb/s，按 PCIe 2.x 判据合不合规。
工具只给一个 `sip_cli`——模型必须自己拼命令行去取数，不许凭记忆作答。
评分看三件事：有没有调工具、拿到的是不是真数据、结论对不对。

用法（key 走环境变量，不进仓库）：
  $env:SIP_API_BASE="https://.../v1"; $env:SIP_API_KEY="sk-..."; python tools/verify_vendors.py
"""
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ALLOWED = {"lib", "solve", "find", "plan", "sens", "check", "board", "link", "fanout"}

TASK = (
    "工程几何已导出到 out/p_rk3566.json（嘉立创 EDA 工程导出的走线/过孔/叠层）。"
    "请判断网络 PCIE_RX_4G 在 5 Gb/s 下按 PCIe 2.x 判据是否合规，"
    "并说明哪几项通过、哪几项不通过、眼高是多少。"
    "必须调用 sip_cli 取真实数据，不允许凭经验编造数值。"
)

TOOLS = [{
    "type": "function",
    "function": {
        "name": "sip_cli",
        "description": "运行 sip 命令行工具。可用子命令：lib/solve/find/plan/sens/check/board/link/fanout。"
                       "例如：link --json out/p_rk3566.json --net PCIE_RX_4G --protocol pcie2",
        "parameters": {
            "type": "object",
            "properties": {
                "args": {"type": "string",
                         "description": "sip 的参数串，不要带 python/cli.py 前缀"},
            },
            "required": ["args"],
        },
    },
}]


def run_sip(args: str) -> str:
    parts = args.split()
    if not parts or parts[0] not in ALLOWED:
        return f"拒绝执行：只允许 {sorted(ALLOWED)}"
    if "--dry" not in parts and parts[0] == "fixw":
        parts.append("--dry")
    cmd = [sys.executable, os.path.join(ROOT, "cli.py")] + parts
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8",
                           timeout=120, cwd=ROOT)
        out = (r.stdout or "") + (r.stderr or "")
        return out.strip()[:4000]
    except subprocess.TimeoutExpired:
        return "超时"


def post(url, key, payload, timeout=180):
    req = urllib.request.Request(
        url, data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {key}"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def ask_model(base, key, model, max_rounds=6):
    log = {"model": model, "tool_calls": [], "final": "", "rounds": 0, "err": None}
    messages = [{"role": "user", "content": TASK}]
    for i in range(max_rounds):
        log["rounds"] = i + 1
        body = {"model": model, "messages": messages, "tools": TOOLS,
                "tool_choice": ("none" if i == max_rounds - 1 else "auto"),
                "temperature": 0, "max_tokens": 4000}
        try:
            r = post(base.rstrip("/") + "/chat/completions", key, body)
        except urllib.error.HTTPError as e:
            detail = e.read().decode("utf-8", "ignore")
            # 有些网关不认 tool_choice：去掉再试一次，仍然用 tools 里的函数
            if "tool_choice" in detail:
                body.pop("tool_choice", None)
                try:
                    r = post(base.rstrip("/") + "/chat/completions", key, body)
                except Exception as e2:                            # noqa: BLE001
                    # 连 tools 都不认：这家不支持 function calling，如实记下来
                    body.pop("tools", None)
                    try:
                        r = post(base.rstrip("/") + "/chat/completions", key, body)
                        log["err"] = "不支持 function calling（tools 参数被拒），只能纯文本作答"
                    except Exception as e3:                        # noqa: BLE001
                        log["err"] = f"HTTP {e3}: {str(e3)[:160]}"
                        break
            else:
                log["err"] = f"HTTP {e.code}: {detail[:300]}"
                break
        except Exception as e:                                    # noqa: BLE001
            log["err"] = str(e)[:300]
            break
        msg = r["choices"][0]["message"]
        calls = msg.get("tool_calls") or []
        if calls:
            messages.append({"role": "assistant", "content": msg.get("content") or "",
                             "tool_calls": calls})
            for c in calls:
                args = c["function"]["arguments"]
                try:
                    a = json.loads(args).get("args", "")
                except Exception:                                 # noqa: BLE001
                    a = str(args)
                out = run_sip(a)
                log["tool_calls"].append({"args": a, "out_head": out.splitlines()[0][:120]
                                          if out else ""})
                messages.append({"role": "tool", "tool_call_id": c["id"], "content": out})
            continue
        log["final"] = (msg.get("content") or "").strip()
        break
    if not log["final"]:
        messages.append({"role": "user",
                         "content": "不要再调工具了，直接基于上面的工具输出给出结论。"})
        try:
            r = post(base.rstrip("/") + "/chat/completions", key,
                     {"model": model, "messages": messages, "temperature": 0,
                      "max_tokens": 2000})
            log["final"] = (r["choices"][0]["message"].get("content") or "").strip()
        except Exception as e:                                    # noqa: BLE001
            log["err"] = log["err"] or str(e)[:200]
    return log


def grade(log):
    txt = log["final"] or ""
    called = len(log["tool_calls"]) > 0
    got_data = any("眼高" in c["out_head"] or "PCIE_RX_4G" in c["out_head"]
                   for c in log["tool_calls"])
    ok = ("通过" in txt and "不通过" not in txt.replace("不通过项", "")) or "结论：通过" in txt
    # 更硬的判据：必须提到眼高/阻抗读数，说明真的取到了数
    has_num = any(x in txt for x in ("0.958", "0.959", "0.96", "80.0", "79.9"))
    passed = called and ok and has_num
    return {"called": called, "got_data": got_data, "verdict_ok": ok,
            "has_number": has_num, "passed": passed}


def main():
    base = os.environ.get("SIP_API_BASE", "").strip()
    key = os.environ.get("SIP_API_KEY", "").strip()
    only = os.environ.get("SIP_MODELS", "").strip()
    if not base or not key:
        print("先设 SIP_API_BASE / SIP_API_KEY")
        return 2

    req = urllib.request.Request(base.rstrip("/") + "/models",
                                 headers={"Authorization": f"Bearer {key}"})
    with urllib.request.urlopen(req, timeout=60) as resp:
        models = [m["id"] for m in json.loads(resp.read().decode("utf-8"))["data"]]
    if only:
        models = [m for m in models if m in only.split(",")]

    t0 = time.time()
    rows = []
    for m in models:
        print(f"→ {m} ...", flush=True)
        log = ask_model(base, key, m)
        g = grade(log)
        log.update(g)
        log["sec"] = round(time.time() - t0, 1)
        rows.append(log)
        flag = "PASS" if g["passed"] else ("半对" if g["called"] else "没调工具")
        print(f"   {flag}  tools={len(log['tool_calls'])}  "
              f"verdict={g['verdict_ok']} num={g['has_number']}  {log['err'] or ''}")

    json.dump(rows, open(os.path.join(ROOT, "out", "vendor_verify.json"), "w",
                         encoding="utf-8"), ensure_ascii=False, indent=2)

    lines = ["# 同一任务实测：谁真的会用这个工具", "",
             "题目：RK3566 工程 `PCIE_RX_4G`，5 Gb/s，按 PCIe 2.x 判据合不合规。",
             "工具：只给 `sip_cli` 一个入口，模型自己拼命令行取数。", "",
             "| 厂商/模型 | 调工具 | 拿到真数据 | 结论正确 | 引用数值 | 判定 | 耗时 |",
             "|---|---|---|---|---|---|---|"]
    for r in rows:
        lines.append(f"| `{r['model']}` | {'✓' if r['called'] else '✗'} | "
                     f"{'✓' if r['got_data'] else '✗'} | {'✓' if r['verdict_ok'] else '✗'} | "
                     f"{'✓' if r['has_number'] else '✗'} | "
                     f"{'通过' if r['passed'] else '未通过'} | {r['sec']}s |")
    npass = sum(1 for r in rows if r["passed"])
    lines += ["", f"通过 {npass}/{len(rows)}。", ""]
    for r in rows:
        if r["tool_calls"]:
            lines.append(f"- `{r['model']}` 实际执行的命令：" +
                         "；".join(f"`sip {c['args']}`" for c in r["tool_calls"][:3]))
    open(os.path.join(ROOT, "out", "vendor_verify.md"), "w", encoding="utf-8").write("\n".join(lines))
    print(f"\n通过 {npass}/{len(rows)}，写出 out/vendor_verify.json / .md")
    return 0


if __name__ == "__main__":
    sys.exit(main())
