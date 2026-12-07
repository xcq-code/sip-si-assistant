---
name: stackup-impedance-planner
description: 叠层与阻抗规划。给一组目标阻抗（单端 50Ω、差分 90/100Ω），反推嘉立创标准叠层里的层序、介质组合与每层线宽，输出可直接下单的工艺参数与 ±10% 阻抗窗口。也可对已有工程做叠层校验：读出真实 Dk 与介质厚度，算出"现在这块板离目标阻抗差多少"；并能对整板做阻抗/颈缩/回流地孔/跨分割/串扰检查、差分阻抗奇偶模场解、DDR 等长与拓扑检查、过孔残桩谐振、链路预算、眼图抖动分解与多板基线回归。
---

# 叠层与阻抗规划助手（sip）

纯本地 Python（numpy 必需，scipy 可选——有则走稀疏直接解，细网格快一个量级），不需要联网、不需要 EDA 打开就能算；需要落到工程时再通过 `lceda-pro` CLI 读取真实叠层。

## 什么时候用

- 用户要在**画 PCB 之前**定层数、板厚、叠层结构
- 用户问"50Ω 线要画多宽""90Ω 差分要多宽多距"
- 用户已经有工程，问"现在这块板能控阻抗吗""为什么算出来 50Ω 打样回来不对"
- 用户要下单，需要一个能让板厂照着做的叠层 + 线宽表
- 用户已经有板子，问"这块板哪里阻抗不对/哪里可能串扰""并排走的这两根线会不会互相干扰"
- 用户说"那就帮我改啊"——缺回流地孔可以自动补孔存盘，见下面 `fix_stitch.py`
- 用户问"这条线能不能跑 5G""眼图还剩多少""回损多少"——用 `link` 算链路预算，用 `eye` 看 DJ/TJ 与浴盆

不要用于：布线拓扑、EMC/EMI 仿真、全波 S 参数/模态转换、电源完整性（这些超出准静态 TEM 模型的适用范围）。

## 核心命令

```bash
# 1. 看叠层库里有什么
python cli.py lib --layers 4 --total 1.6

# 2. 单点求解（给定叠层/层号/线宽，返回场求解阻抗）
python cli.py solve --stackup JLC04161H-7628 --layer 1 --kind microstrip --w 0.363 --planes 2,3

# 3. 反解线宽 + ±10% 工艺窗口（这是最常用的）
python cli.py find --stackup JLC04161H-7628 --layer 1 --kind microstrip --z 50 --planes 2,3

# 4. 给一组目标，直接选叠层
python cli.py plan --layers 4 --total 1.6 --planes 2,3 \
  --targets "L1:se:50,L1:diff:90@0.15,L4:se:50,L4:diff:100@0.15"

# 5. 敏感度（哪个参数不能松）
python cli.py sens --stackup JLC04161H-7628 --layer 1 --w 0.363 --planes 2,3

# 6. 用工程真实叠层做校验
python cli.py check --json out/project_stackup.json --ref JLC04161H-7628 --layer 1 --w 0.30

# 7. 板级检查（真实走线 + 真实铜区）：逐段阻抗、颈缩、回流地孔、差分失配、跨分割、串扰
python cli.py board --json out/board_geometry.json [--z 50] [--stitch 5] [--tr 1000] [--no-xtalk]

# 8. 跨分割结果画成俯视图
python tools/draw_split.py out/split_geometry.json out/split_check.png

# 9. 同一块板换叠层的对照（几何不变，只换叠层）
python tools/compare.py out/split_geometry.json out/board4l_geometry.json

# 10. 批量扫真实工程
python tools/scan_real.py out/p_rk3566.json out/p_rk3576.json ...

# 11. 按协议判据判一条线（pcie2 / hdmi14 / usb3 / mipi / ddr4 / sdio / rgmii …）
python cli.py link --json out/p_rk3566.json --net PCIE_RX_4G --protocol pcie2

# 12. BGA 扇出密度与试扇出（先 export_pads.js 导引脚）
python cli.py fanout --pads out/pads_rk3576.json --board out/p_rk3576.json [--part U1] [--via 0.3]

# 13. 按目标阻抗改线宽并复核（给了 --session 才真写板）
python cli.py fixw --json out/board4l_fixed.json --net OUT --z 50 --session <sid> --out out/after.json

# 14. 差分阻抗：奇模 + 偶模两次场解，带网格收敛判定
python cli.py diff --stackup JLC04161H-7628 --layer 2 --w 0.15 --gap 0.2 --protocol pcie3
python cli.py diff --json out/p_rk3566.json --net EDP_TX_D0P --protocol pcie3
# 反解：给目标 Zdiff，固定线距求线宽 / 固定线宽求线距
python cli.py diff --stackup JLC04161H-7628 --layer 2 --gap 0.2 --z 100
python cli.py diff --json out/p_rk3566.json --net EDP_TX_D0P --z 100   # 保线宽，求线距

# 15. DDR 等长与拓扑：byte lane 组内、DQS-DQ、CK-地址、点对点/菊花链/T 型
python cli.py ddr --json out/p_rk3576.json [--tol-dq 2] [--tol-dqs 2] [--tol-ck 5] [--no-via]
# 输出里带“补偿建议”：每根超差线补多少 mm、几个 U 弯、幅值 A、节距 p

# 16. 过孔残桩 λ/4 谐振、反焊盘电容、背钻深度（按通孔最坏假设）
python cli.py via --json out/p_rk3576.json --rate 6.4 [--target-stub 0.25]
python cli.py via --stackup JLC04161H-7628 --stub 12 --rate 25    # what-if

# 17. 多板回归基线：DDR/残桩/统计/每板一条眼图，落 CSV，下次对比看退化
python tools/baseline.py out/p_*.json --out out/baseline.csv [--compare out/baseline.csv]
python tools/baseline.py out/p_*.json --rate 5 --rj 1 --no-eye

# 18. 把目标阻抗导成规则表（层号/类型/目标/线宽/线距/复核值）
python cli.py rules --stackup JLC04161H-7628 --planes 2,3 \
  --targets "L1:se:50,L1:diff:100@0.2,L4:se:50" --out out/rules.csv

# 19. 眼图抖动分解：DJ(ISI)/RJ/TJ、浴盆、IBIS-lite、Touchstone
python cli.py eye --json out/p_rk3566.json --net EDP_TX_D0P --rate 5 \
  --rj 2 --ber 1e-12 --ibis tests/test_drv.ibs --model PCIE_TX \
  --s2p out/edp_d0p.s2p --json-out out/eye_edp.json
```

导出一整个工程（云端工程也能导）：`eda/export_project.js`，参数
`{"projectUuid":"...","out":".../out/p_xxx.json"}`。它会打开工程、遍历 PCB、挑走线最多的那块导出。

导引脚（BGA 扇出用）：`eda/export_pads.js`，参数 `{"out":".../out/pads_xxx.json","minPads":49}`。
它按器件取 `getAllPins()`（焊盘本身不带父器件 id），顺带读 `getState_Pad()` 拿到真实焊盘直径——
这个值不能假设，0.65mm pitch 的球焊盘只有 0.24mm，用 0.8×pitch 估会大出一倍。

**协议判据**：`sip/protocol.py` 收 12 个接口的阻抗容差/回损门限/插损预算/眼高下限。
差分协议（pcie*/usb*/hdmi*/mipi/sata3）的阻抗项：`link` 遇到 P/N 命名的网络会自动调 `diff` 解出 Zdiff 再判；
网络本身不是差分对（如 `PCIE_RX_4G`）时返回 `—` 并写明"取不到差分阻抗"，不硬凑结论。
判据是工程口径，不是规范原文，够判"要不要返工"，不够做认证。

**差分阻抗**：`sip/diff.py` 对同一截面解两次——电壁（奇模，φ=0）与磁壁（偶模，∂φ/∂n=0），
从电荷积分得 $Z_{0,odd}$、$Z_{0,even}$、$Z_{diff}=2Z_{0,odd}$、$Z_{comm}$。
`diff --json ... --net <P端>` 会自动找对端、取同层最小线距（中心距扣除线宽）与中位线宽。
取多级网格的中位数作结果、极差作不确定度；极差 > `--tol`（默认 1.5%）时明确标"未收敛"。
`--z` 给目标阻抗时反解几何：固定 `--gap` 求线宽、固定 `--w` 求线距（二分 10 步 + 细网格复核，约 40 秒，实测误差 −0.4%）。
细线 + 厚介质（0.127mm 线 / 0.1mm 介质 / 1oz 铜）下会有 ~1% 的网格奇偶摆动，这是离散解本身的性质，不是电荷提取错。

**DDR 等长**：`sip/ddr.py` 先从 DQ 网络名提取总线前缀（如 `LPDDR5_`），只在该前缀下解析，
避免 `GPIO2_A6` 被当成地址线 `A6`；再按 (rank, lane=n//8) 聚合 DQ/DQS/DM，报组内极差、DQS-DQ 差、
CK 与地址/命令差，并把每条网络当图判拓扑（无分支且 total/diameter<1.35 为菊花链，否则 T 型）。
默认判据 DQ 2mm / DQS 2mm / CK 5mm 是板级经验值，`--tol-*` 可改。长度 = 中心线 + 通孔纵向（按叠层总厚自动加，`--no-via` 关掉）。
输出里的"补偿建议"按 A = 差额/(2n)、每弯补 2A 反推蛇形幅值/弯数/节距（直角近似，落完要复测）。

**过孔残桩**：`sip/via.py` 按叠层算铜层深度，残桩 = 该网络最外层连接层到板面的距离，$f_{res}=c/(4L\sqrt{\varepsilon_r})$ 与奈奎斯特比。
导出数据没有过孔起止层，所以按"全部通孔"取最坏情况；反焊盘直径按 `孔径 + 2×间隙`（默认 0.25mm）估。
单层网络上的过孔按盲孔/盘中孔跳过，不套通孔模型。
背钻建议 = 残桩 − `--target-stub`（默认 0.25mm），从残桩所在板面钻；这是几何下限，不含钻孔公差。

**眼图抖动**：`sip/jitter.py` 用 PRBS7 卷积脉冲响应，逐码边界找 0.5 穿越；
扣掉阶跃 50% 的群延迟后取峰峰值作 DJ（确定性抖动，来自 ISI），RJ 由 `--rj` 给高斯 RMS，
按 `TJ = DJ + 2Q⁻¹(BER)·RJ` 合成；浴盆是 DJ 直方图与高斯尾的卷积。
`--ibis` 读 `.ibs` 的 `Ramp`/`C_comp`/`[Package]` RLC，折成一阶极点串到 S21（不做 V-I 非线性）；
`--s2p` 导出单端 2 端口 Touchstone。实测 EDP 5Gb/s、86mm、Z 86.7Ω：不加 IBIS 眼高 0.820 / DJ 2.0ps，
加 PCIe TX 模型（tr 54ps / C 1.2pF / L 1.8nH）后 0.713 / 12.4ps / TJ 40.6ps。

**多板基线**：`tools/baseline.py` 每块板按"协议优先级 + 长度"挑一条代表网络算眼图/抖动（排除电源、复位、使能、热插拔、参考时钟），
统一 5Gb/s / RJ 1ps / BER 1e-12；无高速网络时退到最长 TX/RX/DATA 信号并标出网络名。
`--compare` 除 `ddr_fail`/`dq_spread_max`/`stub_max`/`via_risk` 变大外，还报 `eye_h`/`eye_w_ui` 掉 >0.02、`dj_ps`/`tj_ps` 涨 >1ps；基准网络变了只提示不判退化。

**BGA 扇出**：`sip/fanout.py` 不比规则栅格，用最近邻 pitch + 凸包距离定环号，再用极坐标搜索给
每个需要打孔的球找落点。输出"空板容量"（能放多少 dogbone 孔）与"已落孔数"（工程里真实的），
两者之比就是球底下的拥挤度。它**不自动打孔**——自动加孔会撞上已有的盘中孔与布线。

**改线宽（闭环）**：`fixw` 用 `sweep_width` 找命中目标阻抗的线宽，经 `eda/apply_width.js` 调
`pcb_PrimitiveLine.modify(id,{lineWidth})` + `pcb_Document.save()`，再重新导出、重解场复核。
没给 `--session` 只打印建议，不动板。

`board` 的输入由 `eda/export_geometry.js` 生成（走线 + 过孔 + 填充/铺铜多边形 + 真实叠层）。它不再只算一根线：
对每段走线按所在层和实际线宽求解，输出阻抗分布与可定位到坐标的问题清单。

跨分割的判定：走线中心线按 0.1mm 采样，若出现「有铜 → 无铜 → 有铜」，说明回流的直线路径被开槽切断，
报出槽心坐标与无铜段长度。它需要同时有走线与参考层铜区，缺一不可；只有走线时该检查静默跳过。

串扰的判定：同层走线先按空间哈希找平行段（夹角 <15°、间距 ≤0.6mm、重叠 ≥3mm），
再对几何上最强的 24 对做奇偶模场解——电壁得 Z_odd、磁壁得 Z_even，
`k=(Z_even−Z_odd)/(Z_even+Z_odd)`、`NEXT≈k/2`（短线按 L/L_sat 缩）。

- 边沿按网络名猜：`USB/HDMI/EDP/MIPI/SDIO/DDR` 250ps，`I2C/UART/GPIO/SWD/JTAG` 5ns，其余 1ns；两条线取更快的
- 差分对内部（P/N 之间）不算串扰，那是设计使然；USB 的 `DP/DM` 也认
- `--tr` 改「无法判断类型」时的默认边沿；`--no-xtalk` 跳过这一类（大板能省 1~6 秒）

导出几何：`eda/export_geometry.js`，用 `--args '{"out":".../out/board_geometry.json"}'` 指定落盘路径。
注意它返回的 `layers` 是「**有走线**的层」，不是叠层层数；层数只能看 `stackup.layers` 里的铜层。

**补缝合孔（闭环，会真的改板）**：`python cli.py fix --json <几何> --project <.eprj3 绝对路径> --out <修复后几何>`
（等价：`python tools/fix_stitch.py` 同参数）
一条命令跑完「算落点 → `pcb_PrimitiveVia.create(SUTURE)` → `pcb_Document.save()` → 重新导出 → 复检」，打印

```
查：8 个过孔，8 个缺回流地孔，可用落点 8 个
改：PCB PCB1 过孔 8 → 16（+8）
复查：地孔类问题 1 → 0
```

- 落点规则：每个缺地孔的信号过孔，8 方向 × 6 半径（0.8~4.0mm）生成候选，要求与走线间距 ≥ 线宽/2 + 孔半径 + 0.2mm、不与已有过孔重叠、不出板框，取最近合格点
- `--dry` 只算不写；不加 `--session` 会自己开 headless 会话、跑完关掉
- 只加过孔，**不挪走线、不补铺铜**——跨分割断裂这类改不了，仍是"查出 + 建议"
- 2 层板不做这类判定，自然也不会补
- 回退用 `eda/delete_vias.js --args '{"nets":["GND"]}'`（按网络删孔，慎用：会删掉该网络全部过孔）

`--planes` 是**实心铜平面所在层号**（从 1 起）。4 层板常规是 `2,3`：L2 地、L3 电源，L1/L4 才能走阻抗线。填错参考平面，算出来的厚度关系就是错的。

`--targets` 语法：`L<层号>:<se|diff>:<阻抗>[@线距mm]`。`se`/`diff` 会自动按该层上下是否有参考平面判断微带还是带状线。

**链路预算**：`python cli.py link --json <几何> --net <网络> --rate <Gb/s> [--z0 50] [--sweep] [--max-rate]`

一条命令给出：阻抗、S11（最差/奈奎斯特）、插损、眼高、眼宽、判定。

- 做法：逐段 ABCD（R 含趋肤、G 含介质损耗）→ S 参数 → IFFT 得阶跃 → 最坏码型峰值失真算眼高
- `--z0` 是系统阻抗，默认 50；差分网络目前按单端算，自己按目标换算
- `--sweep` 附带线宽扫描：同一截面把整条线按不同线宽重画，看阻抗和眼高怎么变
- `--max-rate` 二分求眼高 0.75 对应的最高速率，上限 12Gb/s（准静态模型的边界）
- 三条校验：插损对解析式 `2αl` 偏差 <1%；PDA 对 4000 位时域仿真差 <0.02；理想 50Ω 线 S11 −44dB

**规则表导出**：`cli.py rules` 用 `width_fdm` 逐层反解线宽（差分同时给 gap），复核后写 CSV
（layer/type/target_ohm/tol_pct/width_um/gap_um/z_check）。不是 EDA 原生格式，是给规则管理器照着录的中间表。

## 输出怎么读

`find` 返回：

```json
{"width_mm": 0.3633, "z_fdm": 50.05, "window_um": [306.2, 436.3], "wall_ms": 93.2}
```

- `width_mm` 是**场求解**收敛后的线宽，不是闭式公式估的
- `window_um` 是阻抗 ±10% 对应的线宽区间，下单时连同叠层编号给板厂
- 只有 `window_um` 的下沿以上才有工艺余量，线宽低于 90µm 直接被 `plan` 判为不可行

## 结果可信度

- 带状线 / 差分带状线：与 Cohn 解析解偏差 <0.1%
- 微带：与 Hammerstad-Jensen 偏差 <1.5%（网格离散误差，refine=2 可再降）
- 差分带状线对官方 101Ω 基准：偏差 0.1%
- 差分阻抗（JLC04161H-7628 L2，w=0.15/gap=0.2）：105.0Ω，网格 4→6 级极差 0.3%
- 偶模（磁壁）对 Cohn 偶模闭式：偏差 5~6%（解析解不计铜厚，属系统偏差）；k 在 refine 1→3 间只动 0.001
- 单次求解 80~200ms（9k~10k 节点）

## 已知边界（不要越过）

1. **写回分三条通道，能力不同**：过孔（`pcb_PrimitiveVia.create` + `pcb_Document.save()`，已实测）与线宽（`pcb_PrimitiveLine.modify(id,{lineWidth})`，beta，已实测 8 段 12→14mil 并重读确认）能写；叠层只能走文件层——v4.1.126 的 `PCB_Layer.setTheNumberOfCopperLayers()` 返回 `true` 但层数不生效（实测），Dk/厚度没有写入口。
   - **改层数的可落地路径**：在 `.epcb2` 末尾追加高 ticket 的 `LAYER`（layerId 15/16 为内层，use=true）与 `LAYER_PHYS`（zIndex 排：外层 1000、内介质 1001、内层 2000…、底层 9000），加载器按 ticket 后写覆盖先写。`eda/upgrade_4layer.py` 已封装，改完用 `getStackup()` 复核铜层数与介质厚度。
2. **建铜区**：`pcb_PrimitivePour.create` 与 `pcb_PrimitiveFill.create` 都抛 `Not implemented`；要造铜区只能 `pcb_PrimitivePolyline.create(net, layer, poly, 0, false)` 之后 `.convertToFill()`。读回时多边形在 `complexPolygon.getSource()`，`discretize()` 是空实现。
3. 模型是准静态 TEM，不含频散、损耗、过孔、表面粗糙度；1GHz 以上请换高频板材并改用全波工具。
4. **差分只解奇模/偶模这一对正交模**：不给模态转换（Scd21）与共模噪声；Zdiff 是准静态值，不含频散。
5. **串扰只算同层边缘耦合**：相邻层上下重叠（宽边耦合）没算；同层两侧铺铜对偶模的屏蔽也没算，密布地铜的区域真实值会低于报出值。NEXT 是 k/2 的一阶估计，>1GHz 或耦合长度接近半波长时不适用。
6. **DDR 判据是经验值**（不是 JEDEC 原文），长度不含封装内走线与芯片到球的距离；要签核请按自己的时序预算改 `--tol-*`。
7. **过孔残桩按通孔最坏情况**：盲埋孔的真实残桩更小；反焊盘直径没有数据，按 `孔径 + 2×间隙` 估；只算 λ/4，不含过孔阻抗不连续与谐振 Q。
8. 叠层库是嘉立创 4 层 1.6mm(17 套) / 4 层 1.0mm(3 套) / 6 层 1.6mm(4 套)，不含其他板厚与其它板厂；换板厂要换 Dk 表。
9. **眼图/抖动是一阶模型**：DJ 只含 PRBS7 一个周期的 ISI，RJ 是输入参数，不含 DCD/SJ/抖动传递函数；浴盆是近似，不能替代合规测试。
10. **IBIS 只做线性化极点**：不跑 V-I 曲线/非线性/SSO，`R_pkg` 按分压、`L_pkg`/`C_comp` 各折一个极点；签核请用厂商模型跑 SPICE。
11. **没有全波与模态转换**：二维准静态给不了 3D 辐射、过孔 S 参数、频散与 4 端口 SCD21；`--s2p` 是单端 2 端口。要这些得换 HFSS/Clarity。

## 典型串联流程

1. `plan` 选叠层 → 2. 对每层 `find` 出线宽与窗口 → 3. 把线宽写进设计规则 → 4. 布线 → 5. `check` 复核工程真实叠层 → 6. 下单勾选「阻抗管控 ±10%」。

改板回路：`check` 报出「缺回流地孔」→ `tools/fix_stitch.py` 补孔存盘 → 复检归零 → 再导出几何进下一轮检查。迁移到别的工程前先 `copyProject` 建副本——本版本该接口返回 `null`，只能手工复制工程再跑。

签核回路：`board` 找出可疑网络 → `link --net <网络> --protocol <协议>` 判合不合规 → 不够就 `--sweep` 看线宽该怎么调 → `fixw --z <目标>` 改板并复核。

布局回路：`fanout --pads <引脚> --board <几何>` 看球底下还剩多少空位 → 环 1 放不下 0.3mm 孔就说明这器件必须盘中孔或激光孔，早改叠层/改方案，别等布完才发现出不来。
