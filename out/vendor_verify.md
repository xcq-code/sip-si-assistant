# 同一任务实测：谁真的会用这个工具

题目：RK3566 工程 `PCIE_RX_4G`，5 Gb/s，按 PCIe 2.x 判据合不合规。
工具：只给 `sip_cli` 一个入口，模型自己拼命令行取数。

| 厂商/模型 | 调工具 | 拿到真数据 | 结论正确 | 引用数值 | 判定 | 耗时 |
|---|---|---|---|---|---|---|
| `deepseek-v4.1-flash-1017` | ✓ | ✓ | ✓ | ✓ | 通过 | 100.4s |

通过 1/1。

- `deepseek-v4.1-flash-1017` 实际执行的命令：`sip --help`；`sip link --json out/p_rk3566.json --net PCIE_RX_4G --protocol pcie2`；`sip check --json out/p_rk3566.json --net PCIE_RX_4G --protocol pcie2`