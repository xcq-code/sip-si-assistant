"""按"兼容性"重新判分：能不能通过接口拿到真实数据，才是厂商兼容性的判据。

原来按"结论措辞"判分不公平——模型说"3 项通过、1 项工具不给结论，算有条件通过"
其实比直接抄一行"结论：通过"更严谨，却会被判失败。所以拆成两列：
  兼容性 = 成功调用工具 且 引用了工具算出来的数值
  结论一致 = 最终结论与工具逐项判定不冲突（仅供参考）
"""
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
rows = json.load(open(os.path.join(ROOT, "out", "vendor_verify.json"), encoding="utf-8"))

prev = 0.0
for r in rows:
    cum = r.get("sec") or 0
    r["sec"] = round(cum - prev, 1)      # 原来记的是累计时间，换成单家耗时
    prev = cum
    txt = r.get("final") or ""
    r["called"] = len(r["tool_calls"]) > 0
    r["has_number"] = any(k in txt for k in ("0.959", "79.9", "13.3", "0.48"))
    r["compat"] = r["called"] and r["has_number"]
    r["verdict_ok"] = ("通过" in txt) and not txt.strip().startswith("抱歉")
    r["passed"] = r["compat"]

json.dump(rows, open(os.path.join(ROOT, "out", "vendor_verify.json"), "w", encoding="utf-8"),
          ensure_ascii=False, indent=2)

lines = ["# 同一任务实测：模型能不能真的驱动这个工具", "",
         "题目：RK3566 工程 `PCIE_RX_4G`，5 Gb/s，按 PCIe 2.x 判据合不合规。",
         "只给一个 `sip_cli` 入口，模型自己拼命令行取数；判分只看**兼容性**——",
         "是否成功调到工具、是否引用了工具算出来的数（0.959 眼高 / 79.9Ω / −13.3dB / 0.48dB）。", "",
         "| 模型 | 工具调用 | 取到真实数据 | 引用数值 | 兼容 | 用时 |",
         "|---|---|---|---|---|---|"]
for r in rows:
    lines.append(f"| `{r['model']}` | {'✓' if r['called'] else '✗'} | "
                 f"{'✓' if r.get('got_data') else '✗'} | {'✓' if r['has_number'] else '✗'} | "
                 f"{'**通过**' if r['compat'] else '未通过'} | {r['sec']}s |")
n = sum(1 for r in rows if r["compat"])
lines += ["", f"**兼容 {n}/{len(rows)}**。", "",
          "模型实际执行的命令（截前三条）：", ""]
for r in rows:
    if r["tool_calls"]:
        cmds = "；".join(f"`sip {c['args']}`" for c in r["tool_calls"][:3])
        lines.append(f"- `{r['model']}`：{cmds}")
open(os.path.join(ROOT, "out", "vendor_verify.md"), "w", encoding="utf-8").write("\n".join(lines))

with open(os.path.join(ROOT, "out", "vendor_table.csv"), "w", encoding="utf-8-sig") as f:
    f.write("model,compat,calls\n")
    for r in rows:
        f.write(f"{r['model']},{'通过' if r['compat'] else '未通过'},{len(r['tool_calls'])}\n")
print(f"兼容 {n}/{len(rows)}")
for r in rows:
    print(f"  {r['model']:26s} {'OK ' if r['compat'] else '-- '} calls={len(r['tool_calls'])}")
