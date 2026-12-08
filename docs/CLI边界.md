# CLI 边界速查

> 面向把 `sip` 接进脚本 / CI / MCP 的人：每个子命令吃什么、吐什么、**不保证什么**。
> 数值口径以 `README.md` 的「能力边界（写在明处）」为准；本表只做签名与边界速查。
> 版本：v1.5.0（缓存模型 `fdm-v4`）。

## 一、通用约定

- 入口：`sip <cmd>`（等价 `python cli.py <cmd>`）；MCP 通道为单一工具 `sip_cli`，参数是 flag 串。
- 几何输入：`--json out/p_rk3566.json`（嘉立创 EDA 导出的走线/过孔/铜区/叠层）。离线案例不需要 EDA、不需要模型 key。
- 叠层输入：`--stackup JLC04161H-7628 --layer 2`（层号从 1 起）；`--kind` 取 `microstrip/stripline/diff_microstrip/diff_stripline`。
- 网格：`--refine` 取整数 1–12 或 `auto`。`solve/eye/sens/link` 默认 `auto`（按铜厚方向 ≥6 层反推、节点预算 12 万封顶）；`find/plan/rules/board` 默认 1（批量），复核单条网络请显式 `--refine auto|6`。
- 缓存：截面结果落 `%LOCALAPPDATA%\sip-cache\sections.db`；键含几何+级数+**奇偶模 wall**+模型版本。`SIP_NO_CACHE=1` 关闭、`SIP_CACHE_DIR` 改目录。缓存只省时间不改数值。
- 改板类命令（`fixw`/`fix`）在 MCP 通道被禁用，必须本地 CLI 显式执行。

## 二、子命令签名与边界

| 命令 | 关键参数 | 输出 | 不保证 |
|---|---|---|---|
| `lib` | `--layers --total` | 叠层库列表 | 只覆盖嘉立创；换板厂要换 Dk 表 |
| `solve` | `--stackup --layer --kind --w [--gap --planes --refine]` | Z0/C/εeff/节点/耗时 | 准静态 TEM；不含频散/粗糙度 |
| `conv` | `--stackup --layer --kind --w [--planes --levels --tol]` | 逐级 Z/偏差/耗时 + 收敛结论与推荐级数 | 判据看最细三级极差；振荡时不给假收敛 |
| `sens` | 同 solve | 各参数敏感度 | 一阶局部敏感度 |
| `find` / `plan` | `--layers --total --targets "层:类型:目标[@线距]"` | 推荐叠层+线宽+±10% 窗口 | 离散解；遍历叠构，非连续设计曲线 |
| `rules` | `--json --net` | 规则表导出 | 经验判据，非 JEDEC 原文 |
| `board` | `--json [--refine]` | 六类问题落到网络+坐标 | 串扰只算同层边缘耦合、最强 24 对；NEXT 为 k/2 一阶 |
| `link` | `--json --net --protocol [--rate]` | S11/插损/眼高 + 逐项判定 | 不含过孔/连接器/封装；>10Gb/s 眼高偏乐观 |
| `diff` | `--stackup --layer --kind --w --gap` 或 `--z` 反解 | Zdiff/Zcomm/奇偶模 | 同截面两次场；不含频散；细线厚介质 ~1% 摆动 |
| `ddr` | `--json [--tol-*]` | byte lane 聚合/偏移/拓扑/蛇形 | 长度只算铜箔中心线+通孔纵向 |
| `via` | `--json [--stub --rate]` | λ/4 谐振/背钻深度 | 无起止层按通孔取最坏；背钻为几何下限 |
| `eye` | `--json --net --rate [--rj --ber --ibis]` | DJ/RJ/TJ/浴盆/眼高眼宽 | 一阶模型；DJ 只含 PRBS7 一周期 ISI |
| `fanout` | `--json` | 环号/容量/落点 | 只给容量与落点，不自动打孔 |
| `fixw` / `fix` | `--json --net --target` | 改线宽/补缝合孔并复测 | 叠层写回受 EDA API 限制（文件层追加） |

## 三、明确不做

全波 3D / 模态转换 / 过孔 S 参数 / 4 端口混合模 S；频散与铜箔粗糙度；自动 BGA 打孔；替代 DRC；统计眼图与合规签核。要这些请换 HFSS/Clarity 或厂商 IBIS 在 SPICE 里跑。

## 四、复现

```bash
pip install -e .
sip conv --stackup JLC04161H-7628 --layer 2 --kind stripline --w 0.2 --planes 1,3 --levels 1,2,3,4,5,6
sip board --json out/p_rk3566.json
sip link --json out/p_rk3566.json --net PCIE_RX_4G --protocol pcie2
# 全量校验：14 个脚本 / 57 项 ok
for f in tests/test_*.py; do python "$f" || exit 1; done
```
