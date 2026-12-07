# 同一任务实测：模型能不能真的驱动这个工具

题目：RK3566 工程 `PCIE_RX_4G`，5 Gb/s，按 PCIe 2.x 判据合不合规。
只给一个 `sip_cli` 入口，模型自己拼命令行取数；判分只看**兼容性**——
是否成功调到工具、是否引用了工具算出来的数（0.959 眼高 / 79.9Ω / −13.3dB / 0.48dB）。

> 注：v1.4.0 当前 `link` 输出为眼高 0.958、阻抗 80.0Ω（最后一位小数与当次记录差 0.001/0.1）；`tools/verify_vendors.py` 的判分同时接受 `0.958~0.959` 与 `79.9~80.0`，本表保留当次原始记录。

| 模型 | 工具调用 | 取到真实数据 | 引用数值 | 兼容 | 用时 |
|---|---|---|---|---|---|
| `Agents-A1` | ✓ | ✓ | ✓ | **通过** | 24.9s |
| `Atria-Dawn` | ✓ | ✓ | ✓ | **通过** | 41.8s |
| `Sage-A1.5` | ✓ | ✓ | ✓ | **通过** | 18.6s |
| `Sage-A1.5-Taiyi` | ✗ | ✗ | ✗ | 未通过 | 90.9s |
| `Sage-S2.1-Flash` | ✓ | ✓ | ✓ | **通过** | 15.2s |
| `deepseek-v4.1-flash-1017` | ✓ | ✓ | ✓ | **通过** | 89.0s |
| `glm-5.3` | ✓ | ✓ | ✓ | **通过** | 62.9s |
| `intern-s2` | ✓ | ✓ | ✓ | **通过** | 36.2s |
| `kimi-k3.1-pro` | ✓ | ✓ | ✓ | **通过** | 31.6s |
| `qwen3.8-27b` | ✓ | ✓ | ✓ | **通过** | 56.9s |

**兼容 9/10**。

模型实际执行的命令（截前三条）：

- `Agents-A1`：`sip check --json out/p_rk3566.json --net PCIE_RX_4G --protocol pcie2`；`sip check --help`；`sip link --help`
- `Atria-Dawn`：`sip find --json out/p_rk3566.json --net PCIE_RX_4G`；`sip lib --json out/p_rk3566.json`；`sip link --help`
- `Sage-A1.5`：`sip check --json out/p_rk3566.json --net PCIE_RX_4G --protocol pcie2`；`sip check --help`；`sip link --help`
- `Sage-S2.1-Flash`：`sip link --json out/p_rk3566.json --net PCIE_RX_4G --protocol pcie2`
- `deepseek-v4.1-flash-1017`：`sip --help`；`sip link --json out/p_rk3566.json --net PCIE_RX_4G --protocol pcie2`；`sip check --json out/p_rk3566.json --net PCIE_RX_4G --protocol pcie2`
- `glm-5.3`：`sip --help`；`sip link --json out/p_rk3566.json --net PCIE_RX_4G --protocol pcie2`
- `intern-s2`：`sip check --json out/p_rk3566.json --net PCIE_RX_4G --protocol pcie2`；`sip check --help`；`sip link --help`
- `kimi-k3.1-pro`：`sip link --json out/p_rk3566.json --net PCIE_RX_4G --protocol pcie2`
- `qwen3.8-27b`：`sip board --json out/p_rk3566.json`；`sip find --json out/p_rk3566.json --net PCIE_RX_4G`；`sip link --json out/p_rk3566.json --net PCIE_RX_4G --protocol pcie2`