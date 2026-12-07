"""最小 MCP server：把 sip 的命令行包成一个工具，给支持 MCP 的客户端调用。

用法（stdio，无第三方依赖）：
    python mcp_server.py
客户端配置示例（Claude Desktop / 其他 MCP 客户端）：
    {"mcpServers": {"sip": {"command": "python", "args": ["<绝对路径>/mcp_server.py"]}}}

协议：JSON-RPC 2.0，一行一条消息；实现 initialize / tools/list / tools/call。
工具只有一个 sip_cli，参数是 flag 串——因为 sip 自己就是命令行，
再拆成十几个细粒度工具反而把"该跑哪条命令"的判断丢给了模型。
"""
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
ALLOWED = {"lib", "solve", "find", "plan", "sens", "check", "board", "link",
           "diff", "ddr", "via", "rules", "fanout", "fixw", "eye"}

TOOL = {
    "name": "sip_cli",
    "description": (
        "运行 sip（PCB 信号完整性工具）。子命令：\n"
        "lib 列叠层库；solve 给定几何求阻抗；find 反解线宽与工艺窗口；plan 按目标选叠层；"
        "sens 敏感度；check 用工程真实叠层校验；board 板级检查（阻抗/颈缩/回流地孔/差分失配/跨分割/串扰）；"
        "link 链路预算（S11/插损/眼高），可加 --protocol pcie2|hdmi14|usb3|mipi|ddr4|sdio；"
        "diff 差分阻抗（奇偶模两次场解，给 --stackup/--w/--gap 或 --json/--net）；"
        "ddr DDR 等长与拓扑（--json + --tol-dq/--tol-dqs/--tol-ck）；"
        "via 过孔残桩谐振（--json --rate，或 --stackup --stub what-if）；"
        "rules 按目标阻抗导出规则表 CSV；"
        "eye 眼图抖动分解（DJ/RJ/TJ/浴盆，可 --ibis 做 IBIS-lite 级联，--s2p 导出 Touchstone）；"
        "fanout BGA 扇出密度与试扇出；fixw 按目标阻抗改线宽（默认只给建议）。\n"
        "例：link --json out/p_rk3566.json --net PCIE_RX_4G --protocol pcie2"
    ),
    "inputSchema": {
        "type": "object",
        "properties": {"args": {"type": "string", "description": "sip 的参数串，不含 python/cli.py"}},
        "required": ["args"],
    },
}


def run(args: str) -> str:
    parts = args.split()
    if not parts or parts[0] not in ALLOWED:
        return f"sip：不支持的子命令，可用 {sorted(ALLOWED)}"
    if parts[0] == "fixw" and "--session" in parts:
        return "sip：MCP 通道不允许改板（--session）；请在本机用 CLI 显式执行"
    r = subprocess.run([sys.executable, os.path.join(ROOT, "cli.py")] + parts,
                       capture_output=True, text=True, encoding="utf-8", cwd=ROOT, timeout=180)
    return ((r.stdout or "") + (r.stderr or "")).strip()[:8000]


def reply(mid, result=None, error=None):
    msg = {"jsonrpc": "2.0", "id": mid}
    if error:
        msg["error"] = error
    else:
        msg["result"] = result
    sys.stdout.write(json.dumps(msg, ensure_ascii=False) + "\n")
    sys.stdout.flush()


def main():
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except json.JSONDecodeError:
            continue
        method, mid = req.get("method"), req.get("id")
        if method == "initialize":
            reply(mid, {"protocolVersion": "2024-11-05",
                        "capabilities": {"tools": {"listChanged": False}},
                        "serverInfo": {"name": "sip", "version": "1.0"}})
        elif method == "tools/list":
            reply(mid, {"tools": [TOOL]})
        elif method == "tools/call":
            params = req.get("params") or {}
            if params.get("name") != "sip_cli":
                reply(mid, error={"code": -32601, "message": "unknown tool"})
                continue
            out = run((params.get("arguments") or {}).get("args", ""))
            reply(mid, {"content": [{"type": "text", "text": out}], "isError": False})
        elif mid is not None:
            reply(mid, error={"code": -32601, "message": f"unknown method {method}"})


if __name__ == "__main__":
    main()
