#!/usr/bin/env python3
"""sip 命令行入口：叠层与阻抗规划助手。

用法示例：
  python cli.py lib --layers 4
  python cli.py solve --stackup JLC04161H-7628 --layer 1 --kind microstrip --w 0.363 --planes 2,3
  python cli.py find  --stackup JLC04161H-7628 --layer 1 --kind microstrip --z 50 --planes 2,3
  python cli.py plan  --layers 4 --total 1.6 --planes 2,3 --targets "L1:se:50,L1:diff:90@0.15,L4:se:50,L4:diff:100@0.15"
  python cli.py sens  --stackup JLC04161H-7628 --layer 1 --w 0.363 --planes 2,3
  python cli.py eda   --stackup JLC04161H-7628 --planes 2,3 --out eda/write_plan.js
  python cli.py report
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import os
import subprocess
import sys

from sip import engine, jlc

KIND_ZH = {
    "microstrip": "单端微带",
    "stripline": "单端带状线",
    "diff_microstrip": "差分微带",
    "diff_stripline": "差分带状线",
}


def _planes(s):
    if not s:
        return None
    return [int(x) for x in s.split(",") if x.strip()]


def _rf(s):
    """--refine：整数级数，或 auto（按铜厚自动定级，见 sip.fdm.auto_refine）。"""
    v = str(s).strip().lower()
    if v in ("auto", "a"):
        return "auto"
    n = int(v)
    if not 1 <= n <= 12:
        raise argparse.ArgumentTypeError("refine 取 1~12，或 auto")
    return n


def _auto_kind(st, layer, planes, base):
    """根据该层上下是否有参考平面，决定微带还是带状线。"""
    above, below, up, dn = st.refs(layer - 1, planes) if planes else (None, None, None, None)
    has_above = bool(above) if planes else (layer - 1 > 0)
    has_below = bool(below) if planes else (layer < st.n_layers)
    if base == "se":
        return "stripline" if (has_above and has_below) else "microstrip"
    return "diff_stripline" if (has_above and has_below) else "diff_microstrip"


def parse_targets(spec, st, planes):
    out = []
    for item in spec.split(","):
        item = item.strip()
        if not item:
            continue
        lay, base, rest = item.split(":")
        gap = 0.0
        if "@" in rest:
            rest, g = rest.split("@")
            gap = float(g)
        out.append({"layer": int(lay[1:]), "kind": _auto_kind(st, int(lay[1:]), planes, base),
                    "z": float(rest), "gap": gap})
    return out


def cmd_lib(a):
    for s in jlc.by_layers(a.layers, a.total):
        print(jlc.describe(s))
        print()


def cmd_solve(a):
    st = jlc.get(a.stackup)
    r = engine.solve(st, a.layer - 1, a.kind, a.w, a.gap, refine=a.refine, planes=_planes(a.planes))
    print(json.dumps({k: (round(v, 3) if isinstance(v, float) else v) for k, v in r.items()},
                     ensure_ascii=False, indent=2))
    if a.refine == 1:                       # 手填 1 级时提醒：这个截面可能需要更细网格
        from sip import fdm
        sec = engine.make_section(st, a.layer - 1, a.kind, a.w, a.gap, _planes(a.planes))
        lv = fdm.auto_refine(sec)
        if lv > 1:
            print(f"提示：refine=1 时铜厚只占约 {fdm.CELLS_ACROSS_T / lv:.1f} 层网格，Z0 会偏高；"
                  f"本截面 auto 取 {lv} 级（{fdm.CELLS_ACROSS_T} 层），加 --refine auto 即可", file=sys.stderr)


def cmd_find(a):
    st = jlc.get(a.stackup)
    planes = _planes(a.planes)
    w, r = engine.width_fdm(st, a.layer - 1, a.kind, a.z, a.gap, planes, refine=a.refine)
    lo, hi = engine.window_fdm(st, a.layer - 1, a.kind, a.z, a.gap, planes,
                               w0=w, z0=r["z0"], refine=a.refine)
    print(json.dumps({
        "stackup": st.name, "layer": a.layer, "kind": a.kind, "target": a.z,
        "width_mm": round(w, 4), "width_um": round(w * 1000, 1),
        "z_fdm": round(r["z0"], 2),
        "window_um": [round(lo * 1000, 1) if lo else None, round(hi * 1000, 1) if hi else None],
        "wall_ms": round(r["ms"], 1),
    }, ensure_ascii=False, indent=2))


def cmd_plan(a):
    planes = _planes(a.planes)
    probe = jlc.by_layers(a.layers, a.total)[0]
    targets = parse_targets(a.targets, probe, planes)
    cands = engine.plan(targets, layers=a.layers, total=a.total, planes=planes, top=a.top)
    if not cands:
        print("没有可行叠层：请放宽阻抗目标、线距或层数", file=sys.stderr)
        return 2
    for i, c in enumerate(cands):
        st = c["stackup"]
        print(f"[{i+1}] {st.name}  总厚 {st.total_calc():.3f}mm  罚分 {c['penalty']:.2f}")
        for r in c["rows"]:
            print(f"    L{r['layer']} {KIND_ZH[r['kind']]:<6} {r['z']:.0f}Ω  "
                  f"w={r['w']*1000:.0f}um" + (f"  s={r['gap']*1000:.0f}um" if r['gap'] else ""))
    return 0


def cmd_rules(a):
    """把一组目标导出成规则表：层号 / 类型 / 目标阻抗 / 线宽 / 线距 / 复核值。"""
    st = jlc.get(a.stackup)
    planes = _planes(a.planes)
    targets = parse_targets(a.targets, st, planes)
    rows = []
    for t in targets:
        idx = t["layer"] - 1
        gap = t["gap"]
        w, r = engine.width_fdm(st, idx, t["kind"], t["z"], gap, planes, refine=a.refine)
        rows.append({
            "layer": t["layer"], "type": t["kind"], "target_ohm": t["z"],
            "tol_pct": 10, "width_um": round(w * 1000, 1),
            "gap_um": round(gap * 1000, 1) if gap else "",
            "z_check": round(r["z0"], 2),
        })
        print(f"  L{t['layer']} {KIND_ZH[t['kind']]:<6} {t['z']:.0f}Ω  "
              f"w={w*1000:.1f}µm" + (f"  gap={gap*1000:.1f}µm" if gap else "")
              + f"  复核 {r['z0']:.1f}Ω")
    if a.out:
        with open(a.out, "w", newline="", encoding="utf-8") as f:
            wr = csv.DictWriter(f, fieldnames=list(rows[0]))
            wr.writeheader()
            wr.writerows(rows)
        print(f"  写出 {a.out}（{len(rows)} 条）")
    return 0


def cmd_eye(a):
    from sip import board as bmod, budget as BU, jitter as J, ibis as IB

    b = bmod.load_board(a.json)
    segs = BU.segments(b, a.net, refine=a.refine)
    if not segs:
        print(f"没有这个网络的走线：{a.net}")
        return 1
    fmax = max(8.0 * a.rate, 20.0)
    h = None
    info = None
    if a.ibis:
        info = IB.load(a.ibis, a.model or None)
        h = lambda ff: IB.pole_filter(ff, info, z0=a.z0)

    r = J.analyze(segs, a.rate, rj_ps=a.rj, ber=a.ber, fmax=fmax, h_extra=h)
    ey = BU.analyze(b, a.net, a.rate, refine=a.refine, zref=a.z0, h_extra=h)

    print(f"{a.net}  {a.rate:g} Gb/s  UI {r['ui_ps']:.1f}ps  PRBS7（{r['n_cross']} 个穿越点）")
    print(f"  眼高 {ey['eye']:.3f}   眼宽@BER {a.ber:g}  {r['eye_width_ui']:.3f} UI")
    print(f"  DJ {r['dj_pp_ps']:.1f}ps  RJ(rms) {r['rj_rms_ps']:.1f}ps  "
          f"TJ {r['tj_ps']:.1f}ps（{r['tj_ui']:.3f} UI）")
    if info:
        print(f"  IBIS {info['model']}：tr={info['tr_s']*1e12:.0f}ps  "
              f"C_comp={info['C_comp']*1e12:.2f}pF  "
              f"L_pkg={info['L_pkg']*1e9:.2f}nH  R_pkg={info['R_pkg']:.2f}Ω")
        print(f"  注：{info['note']}")
    # 浴盆：挑几个 BER 看还剩多少眼宽
    for target in (1e-6, 1e-9, a.ber):
        w = None
        for pt in r["bathtub"]:
            if pt["log10_ber"] <= __import__("math").log10(target):
                w = 2 * pt["offset_ui"]
        if w is not None:
            print(f"  BER {target:g} 时眼宽约 {w:.3f} UI")
    if a.json_out:
        with open(a.json_out, "w", encoding="utf-8") as fh:
            json.dump({"jitter": {k: v for k, v in r.items() if not k.startswith("_")},
                       "eye": {k: v for k, v in ey.items() if not k.startswith("_")},
                       "ibis": info}, fh,
                      ensure_ascii=False, indent=2, default=_json_default)
        print(f"  写出 {a.json_out}")
    if a.s2p:
        _write_s2p(a.s2p, segs, fmax, a.z0)
        print(f"  写出 {a.s2p}（Touchstone 2-port）")
    return 0


def _json_default(o):
    if hasattr(o, "tolist"):
        return o.tolist()
    if isinstance(o, (complex,)):
        return [o.real, o.imag]
    return str(o)


def _write_s2p(path, segs, fmax_ghz, z0):
    from sip import budget as BU
    import numpy as np

    f = np.linspace(0.0, fmax_ghz * 1e9, 401)
    s11, s21 = BU.s_params(segs, f, z0)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("! sip channel, single-ended 2-port, reciprocal\n")
        fh.write(f"# HZ S RI R {z0:g}\n")
        for fi, a11, a21 in zip(f, s11, s21):
            fh.write(f"{fi:.6e} {a11.real:.6e} {a11.imag:.6e} "
                     f"{a21.real:.6e} {a21.imag:.6e} "
                     f"{a21.real:.6e} {a21.imag:.6e} "
                     f"{a11.real:.6e} {a11.imag:.6e}\n")


def cmd_conv(a):
    """网格收敛：逐级加密同一截面，看阻抗是否已稳定（只报实测变化，不外推）。"""
    st = jlc.get(a.stackup)
    planes = _planes(a.planes)
    levels = [int(x) for x in a.levels.split(",") if x.strip()]
    rows = []
    for lv in levels:
        r = engine.solve(st, a.layer - 1, a.kind, a.w, a.gap, refine=lv,
                         with_analytic=False, planes=planes, use_cache=False)
        rows.append({"refine": lv, "z0": r["z0"], "nodes": r["nodes"], "ms": r["ms"]})

    head = f"{st.name}  L{a.layer} {KIND_ZH.get(a.kind, a.kind)}  w={a.w * 1000:.1f}µm"
    if a.gap:
        head += f"  gap={a.gap * 1000:.0f}µm"
    print(head)
    print(f"{'级别':<5}{'节点':>8}{'Z0/Ω':>9}{'相对上一级':>12}{'耗时':>9}")
    for i, r in enumerate(rows):
        d = "—" if i == 0 else f"{(r['z0'] - rows[i - 1]['z0']) / rows[i - 1]['z0'] * 100:+.2f}%"
        print(f"{r['refine']:<5}{r['nodes']:>8}{r['z0']:>9.2f}{d:>12}{r['ms']:>7.0f}ms")

    # 判据只看"最细几级是否还在动"：网格收敛常带小幅振荡，三点差分算阶、拟和外推
    # 都会给出好看但不稳的 Z∞，容易误读，所以不外推，只报实测极差。
    steps = [(rows[i]["z0"] - rows[i - 1]["z0"]) / rows[i - 1]["z0"] * 100
             for i in range(1, len(rows))]
    z_ref, band = rows[-1]["z0"], 0.0
    if len(rows) >= 2:
        tail = rows[-min(3, len(rows)):]
        vals = [r["z0"] for r in tail]
        z_ref = sorted(vals)[len(vals) // 2]                # 最细三级的中位数，抗单点振荡
        band = (max(vals) - min(vals)) / z_ref * 100
        osc = sum(1 for s in steps if s > 0)
        ok = abs(steps[-1]) < a.tol or band <= 2 * a.tol
        print(f"\n最细 {len(tail)} 级 {min(vals):.2f}~{max(vals):.2f}Ω（极差 {band:.2f}%"
              + (f"，{osc} 处回弹" if osc else "，单调") + "）")
        print(f"结论：{'已收敛' if ok else '未收敛，建议再加一级'}"
              f"（阈值 {a.tol:g}%，判据看最细几级的极差）")

    # 推荐生产级别：收敛后，第一次落进 z_ref±tol 的那一级；没收敛就先别给级别
    from sip import fdm
    sec = engine.make_section(st, a.layer - 1, a.kind, a.w, a.gap, planes)
    lv_auto = fdm.auto_refine(sec)
    if len(rows) >= 2 and not ok:
        print(f"推荐：先再加一级再判；按铜厚 auto 会取 {lv_auto} 级")
        return 0
    rec = None
    for r in rows:
        if abs(r["z0"] - z_ref) / z_ref * 100 <= a.tol:
            rec = r
            break
    if rec:
        print(f"推荐 --refine {rec['refine']}（{rec['nodes']} 节点，{rec['ms']:.0f}ms，"
              f"相对最细三级中位数 {abs(rec['z0'] - z_ref) / z_ref * 100:.2f}%）")
        same = "与 auto 一致" if lv_auto == rec["refine"] else f"auto 取 {lv_auto} 级"
        print(f"       --refine auto 按铜厚定级：本截面 {lv_auto} 级（{same}）")
    else:
        print(f"推荐：没有级别落在 {a.tol:g}% 内，把 levels 再加一级或放宽 tol")


def cmd_sens(a):
    st = jlc.get(a.stackup)
    rows, base = engine.sensitivity(st, a.layer - 1, a.kind, a.w, a.gap,
                                    planes=_planes(a.planes), refine=a.refine)
    print(f"基准 Z0 = {base:.2f}Ω")
    for r in rows:
        print(f"  {r['param']:<12} -20% → {r['minus']:+.1f}%   +20% → {r['plus']:+.1f}%")


def cmd_report(a):
    import build_report
    path = build_report.main()
    print(path)


def cmd_board(a):
    from sip import board as bmod
    b = bmod.load_board(a.json)
    r = bmod.check_board(b, target_z=(a.z if a.z else None),
                         stitch_radius=a.stitch, refine=a.refine,
                         xtalk=not a.no_xtalk, tr_ps=a.tr)
    nets = len({t["net"] for t in b["tracks"]})
    print(f"PCB {b['pcb']}  走线 {len(b['tracks'])} 段 / 网络 {nets} / 过孔 {len(b['vias'])}")
    print(f"叠层 {b['stackup'].n_layers} 层，计算总厚 {b['stackup'].total_calc():.3f}mm")
    st = r["stats"]
    print(f"阻抗 {st['min']:.1f}~{st['max']:.1f}Ω（{st['count']} 段，{st['cache']} 次场求解）")
    if st.get("sig_count"):
        print(f"其中信号线 {st['sig_min']:.1f}~{st['sig_max']:.1f}Ω（{st['sig_count']} 段，电源网络不计入）")
    if a.refine == 1:
        print("网格：批量路径默认 refine=1 求速度；复核单条网络可加 --refine auto（按铜厚自动加密，单板约慢一半）")
    print(f"问题：{bmod.summarize(r)}")
    xt = r.get("xtalk") or {}
    if xt:
        worst = xt.get("worst_db")
        print(f"串扰：筛出 {xt['pairs']} 对平行线，{xt['solved']} 对做奇偶模场解，"
              + (f"最响 {worst:.1f}dB（{xt['over']} 对超 -30dB）" if worst is not None else "无超 -30dB 的对"))
    for f in r["findings"]:
        print(f"  [{bmod.SEV[f['sev']]}] {f['type']}：{f['detail']}")
        print(f"        {f['where']}")
    return 0


def cmd_check(a):
    from sip import eda as eda_mod
    data = eda_mod.load(a.json)
    proj = eda_mod.to_stackup(data)
    print(eda_mod.describe_project(proj))
    r = eda_mod.check(proj, a.ref, a.layer, a.w, a.z)
    print(json.dumps(r, ensure_ascii=False, indent=2, default=lambda x: round(float(x), 4)))


def cmd_eda(a):
    st = jlc.get(a.stackup)
    planes = _planes(a.planes) or []
    plan = {
        "stackup": st.name,
        "layers": st.n_layers,
        "total_mm": round(st.total_calc(), 4),
        "copper_mm": st.copper,
        "gaps": [[{"t": round(d.t, 4), "er": d.er, "name": d.name} for d in g] for g in st.gaps],
    }
    js = f"""// 由 sip 生成：把叠层方案写入当前 PCB 工程
// 说明：本版本 EDA 仅开放「铜层数」写入口（PCB_Layer.setTheNumberOfCopperLayers），
// 介质厚度与 Dk 需在「设计 - 层管理器」按下方 stackup 参数手动填写。
const PLAN = {json.dumps(plan, ensure_ascii=False, indent=2)};

const pcbs = await eda.dmt_Pcb.getAllPcbsInfo();
const pcb = pcbs[0];
const tabId = await eda.dmt_EditorControl.openDocument(pcb.uuid);
await eda.dmt_EditorControl.waitForDocumentReady(tabId, 120000).catch(() => false);
await new Promise(r => eda.sys_Timer.setTimeoutTimer('sip', 600, r));

const before = await eda.pcb_Layer.getStackup();
const ok = await eda.pcb_Layer.setTheNumberOfCopperLayers(PLAN.layers);
await new Promise(r => eda.sys_Timer.setTimeoutTimer('sip2', 1200, r));
const after = await eda.pcb_Layer.getStackup();

return {{
  ok,
  plan: {{ stackup: PLAN.stackup, layers: PLAN.layers, total_mm: PLAN.total_mm }},
  before: {{ layers: before.layers.length, total: before.totalThickness, unit: before.unit }},
  after: {{ layers: after.layers.length, total: after.totalThickness, unit: after.unit }},
  layersAfter: after.layers.map(l => ({{ z: l.zIndex, name: l.layerName || l.name, type: l.type, t: l.thickness, er: l.er }})),
}};
"""
    out = a.out or "eda/write_plan.js"
    os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
    with open(out, "w", encoding="utf-8") as f:
        f.write(js)
    print(f"written {out}  ({st.name}, {st.n_layers} layers)")


def cmd_link(a):
    from sip import board as bmod, budget as B, core, protocol as P

    if a.protocol:
        p = P.get(a.protocol)
        a.rate, a.z0 = p.rate, p.z
        print(f"按 {p.name} 判据：{p.rate:g} Gb/s，目标 {p.z:.0f}Ω±{p.z_tol*100:.0f}%，"
              f"回损 {p.s11_max:.0f}dB，插损 {p.il_max:.1f}dB，眼高 {p.eye_min:.2f}")
    elif a.rate <= 0:
        print("要给 --rate 或 --protocol")
        return 1

    b = bmod.load_board(a.json)
    segs = B.segments(b, a.net, refine=a.refine)
    if not segs:
        print(f"没有网络 {a.net} 的走线；先跑 board 看看有哪些网络")
        return 1
    r = B.analyze(b, a.net, a.rate, zref=a.z0, refine=a.refine, xtalk_lin=a.xtalk)
    print(f"{a.net}  {a.rate:g} Gb/s  {r['len_mm']:.1f}mm  {r['n_seg']} 段  "
          f"L{segs[0]['layer']}")
    print(f"  阻抗  {r['z_mean']:.1f}Ω（{r['z_min']:.1f}~{r['z_max']:.1f}）"
          f"    参考 {a.z0:g}Ω 系统：S11 最差 {r['s11_db']:.1f}dB，"
          f"@{0.5*a.rate:g}GHz {r['s11_nyq_db']:.1f}dB")
    print(f"  损耗  {r['il_nyq_db']:.2f}dB @ {0.5*a.rate:g}GHz")
    print(f"  眼高  {r['eye']:.3f}（满幅 1.0）   眼宽 {r['eye_width_ui']:.2f} UI"
          + (f"   （含串扰 {20*__import__('math').log10(a.xtalk):.1f}dB）" if a.xtalk > 0 else ""))
    if a.max_rate:
        mr = B.max_rate(b, a.net, refine=a.refine)
        print(f"  上限  眼高 0.75 判据下最高 {mr:.1f} Gb/s")
    verdict = ("余量充足" if r["eye"] >= 0.75 else
               "勉强可用，建议收紧阻抗或缩短" if r["eye"] >= 0.5 else "眼已闭合，跑不了这个速率")
    print(f"  判定  {verdict}")
    if a.protocol:
        p = P.get(a.protocol)
        is_diff = core.diff_key(a.net) is not None
        zd = None
        if p.mode == "diff" and is_diff:
            try:
                from sip import diff as D
                dr = D.from_board(b, a.net, levels=(4, 5, 6))
                zd = dr.as_dict()
                print(f"  差分  {zd['z_diff']:.1f}Ω 差分（奇模 {zd['z_odd']:.1f} / 偶模 "
                      f"{zd['z_even']:.1f}）  网格极差 {zd['delta_pct']:.1f}%"
                      f"  线距 {dr.gap*1000:.0f}µm")
            except Exception as e:                  # noqa: BLE001
                print(f"  差分  取不到（{e}）")
        rows = P.judge(p, r, is_diff, zd)
        print()
        for x in rows:
            mark = "✓" if x["ok"] else ("—" if x["ok"] is None else "✗")
            print(f"  {mark} {x['item']}  要求 {x['want']:<18} 实测 {x['got']:<14} {x['why']}")
        bad = [x for x in rows if x["ok"] is False]
        print(f"  结论：{'通过' if not bad else '不通过（' + '、'.join(x['item'] for x in bad) + '）'}")
        for x in rows:
            if x["ok"] is None:
                print(f"       注：{x['why']}")

    if a.sweep:
        print("\n  线宽扫描（同一层、同一截面，整条线按新线宽重画）：")
        rows = B.sweep_width(b, a.net, a.rate, zref=a.z0, refine=a.refine)
        base = next((x for x in rows if abs(x["w_dev"]) < 1e-6), None)
        for x in rows:
            mark = " <-当前" if base is x else ""
            print(f"    {x['w_um']:6.1f}µm ({x['w_dev']*100:+4.0f}%)  Z={x['z']:5.1f}Ω  "
                  f"S11={x['s11_db']:6.1f}dB  eye={x['eye']:.3f}{mark}")
    if a.json_out:
        out = {k: v for k, v in r.items() if not k.startswith("_")}
        with open(a.json_out, "w", encoding="utf-8") as f:
            json.dump(out, f, ensure_ascii=False, indent=2)
        print(f"\n  写出 {a.json_out}")
    return 0


def cmd_diff(a):
    from sip import diff as D, protocol as P

    levels = tuple(int(x) for x in str(a.levels).split(",") if x.strip())
    design = a.z > 0
    if a.json:
        from sip import board as bmod
        b = bmod.load_board(a.json)
        g = D.pair_geometry(b, a.net)
        st, idx, kind = g["st"], g["idx"], g["kind"]
        w0, gap0 = g["w"], g["gap"]
        head = (f"{g['pair'][0]} / {g['pair'][1]}   L{g['layer']}   "
                f"w={w0*1000:.1f}µm  gap={gap0*1000:.1f}µm")
    else:
        st = jlc.get(a.stackup)
        idx = a.layer - 1
        kind = a.kind or ("diff_microstrip" if st.is_outer(idx) else "diff_stripline")
        w0, gap0 = a.w, a.gap
        head = (f"{st.name}  L{a.layer}  {KIND_ZH.get(kind, kind)}   "
                f"w={w0*1000:.1f}µm  gap={gap0*1000:.1f}µm")

    if design:
        if a.w and a.gap:
            print("  --w 与 --gap 只给一个：固定线宽就只给 --w，固定线距就只给 --gap")
            return 1
        if a.json:
            print(f"{g['pair'][0]} / {g['pair'][1]}   L{g['layer']}   目标 {a.z:g}Ω   "
                  f"现有 w={w0*1000:.1f}µm  gap={gap0*1000:.1f}µm")
            # 板上已有几何：线宽保持不变，反解需要的线距
            d = D.design(st, idx, kind, a.z, w=w0, verify=levels)
            print(f"  保持线宽 {w0*1000:.1f}µm → 线距需 {d['gap']*1000:.1f}µm"
                  f"（现有 {gap0*1000:.1f}µm）")
        elif a.w:
            print(f"{st.name}  L{a.layer}  {KIND_ZH.get(kind, kind)}   目标 {a.z:g}Ω   "
                  f"固定 w={a.w*1000:.1f}µm")
            d = D.design(st, idx, kind, a.z, w=a.w, verify=levels)
            print(f"  → 线距需 {d['gap']*1000:.1f}µm")
        else:
            print(f"{st.name}  L{a.layer}  {KIND_ZH.get(kind, kind)}   目标 {a.z:g}Ω   "
                  f"固定 gap={a.gap*1000:.1f}µm")
            d = D.design(st, idx, kind, a.z, gap=a.gap, verify=levels)
            print(f"  → 线宽需 {d['w']*1000:.1f}µm")
        r = d["result"]
        print(f"  复核 Zdiff {r.z_diff:.1f}Ω（{d['err_pct']:+.1f}%）    "
              f"网格极差 {r.delta_pct:.1f}%")
        if a.json_out:
            with open(a.json_out, "w", encoding="utf-8") as f:
                json.dump({"design": {k: v for k, v in d.items() if k != "result"},
                           "verify": r.as_dict()}, f, ensure_ascii=False, indent=2)
            print(f"  写出 {a.json_out}")
        return 0

    r = D.solve(st, idx, kind, w0, gap0, levels=levels, tol=a.tol)
    print(head)
    print(f"  Zdiff {r.z_diff:.1f}Ω    Zcomm {r.z_comm:.1f}Ω    "
          f"Z0 奇 {r.z_odd:.1f} / 偶 {r.z_even:.1f}")
    txt = " / ".join(f"{lv}:{z:.1f}" for lv, z in r.levels)
    print(f"  εeff  奇 {r.eeff_odd:.3f} / 偶 {r.eeff_even:.3f}    "
          f"网格 {txt} → 极差 {r.delta_pct:.1f}%"
          + ("" if r.converged else "（>1.5%，结果按带不确定度看）"))
    if a.protocol:
        p = P.get(a.protocol)
        lo, hi = p.z * (1 - p.z_tol), p.z * (1 + p.z_tol)
        ok = lo <= r.z_diff <= hi
        print(f"  判定  {p.name} {p.z:.0f}Ω±{p.z_tol*100:.0f}%："
              + ("通过" if ok else f"不通过（{(r.z_diff-p.z)/p.z*100:+.0f}%）"))
    if a.json_out:
        with open(a.json_out, "w", encoding="utf-8") as f:
            json.dump(r.as_dict(), f, ensure_ascii=False, indent=2)
        print(f"  写出 {a.json_out}")
    return 0


def cmd_ddr(a):
    from sip import board as bmod, ddr as D

    b = bmod.load_board(a.json)
    r = D.analyze(b, tol_dq=a.tol_dq, tol_dqs=a.tol_dqs, tol_ck=a.tol_ck,
                  ps_per_mm=a.ps_mm, via_mm=(0.0 if a.no_via else None))
    if not r["found"]:
        print(r.get("note", "没有 DDR 网络"))
        return 1

    print(f"{r['nets']} 个 DDR 网络，{len(r['groups'])} 个 byte lane，"
          f"过孔纵向按 {r['via_mm']:.2f}mm/孔计")
    print(f"  {'lane':<5}{'rank':<5}{'DQ':<4}{'长度 mm':<16}{'极差 mm':<10}"
          f"{'DQS-DQ':<9}{'判定'}")
    for g in r["groups"]:
        d2d = g.get("dqs_to_dq")
        print(f"  {g['lane']:<5}{str(g['rank'] or '-'):<5}{g['n_dq']:<4}"
              f"{g['min']:5.2f}~{g['max']:5.2f}   {g['spread']:5.2f} "
              f"({g['skew_ps']:3.0f}ps)  "
              f"{('%.2f' % d2d) if d2d is not None else '-':<8}"
              f"{'通过' if g['ok'] else '不通过'}")
    if r["ck"]:
        c = r["ck"]
        print(f"  CK 均值 {c['ck_mean']:.2f}mm，地址/命令 {c['addr_min']:.2f}~{c['addr_max']:.2f}mm，"
              f"最大差 {c['delta']:.2f}mm（{c['skew_ps']:.0f}ps）"
              + ("  通过" if c["ok"] else "  不通过"))
    if r["topology_kinds"]:
        print("  拓扑：" + "，".join(f"{k} {v} 条" for k, v in r["topology_kinds"].items()))

    if r["findings"]:
        print(f"\n  问题 {len(r['findings'])} 项：")
        for i, f in enumerate(r["findings"], 1):
            print(f"  {i}. [{f['sev']}] {f['type']}——{f['detail']}")
            if f.get("fix"):
                print(f"     改法：{f['fix']}")
    else:
        print("\n  没有超限项")

    if r["compensation"]:
        print("\n  补偿建议（目标：补到组内最长；A=幅值，p=节距，均 mm）：")
        print(f"  {'网络':<24}{'补 mm':<9}{'ps':<6}{'A':<7}{'U 弯':<6}{'p':<7}")
        for c in r["compensation"][:10]:
            print(f"  {c['net'][:23]:<24}{c['delta_mm']:<9.2f}{c['delta_ps']:<6.0f}"
                  f"{c['amp_mm']:<7.2f}{c['bends']:<6}{c['pitch_mm']:<7.2f}")
        print("  注：直角近似，每个 U 弯补 2A；实际圆角略短，落完要复测一次长度。")

    if a.json_out:
        with open(a.json_out, "w", encoding="utf-8") as f:
            json.dump(r, f, ensure_ascii=False, indent=2)
        print(f"\n  写出 {a.json_out}")
    return 0


def cmd_via(a):
    from sip import board as bmod, via as V

    if a.stub is not None and a.stackup:
        st = jlc.get(a.stackup)
        er = st.gaps[0][0].er if st.gaps else 4.3
        thick = V.total_mm(st)
        nyq = a.rate / 2 if a.rate else 0.0
        f = V.resonant_ghz(a.stub, er)
        c = V.antipad_cap_pf(a.stub, a.drill, a.clear, er)
        print(f"{st.name}  板厚 {thick:.2f}mm  εr {er:.1f}  残桩 {a.stub:.2f}mm（假设通孔）")
        print(f"  λ/4 谐振 {f:.1f}GHz   反焊盘电容 {c:.3f}pF（孔径 {a.drill}mm + 间隙 {a.clear}mm）")
        if nyq:
            print(f"  奈奎斯特 {nyq:.1f}GHz → 谐振/奈奎斯特 {f/nyq:.1f}×"
                  + ("  余量不足" if f < 3 * nyq else "  余量够"))
        return 0

    b = bmod.load_board(a.json)
    r = V.analyze(b, rate_gbps=a.rate, clearance=a.clear, er=a.er,
                  warn_ratio=a.warn, include_auto=a.all, target_stub=a.target_stub)
    print(f"板厚 {r['total_mm']:.2f}mm  εr {r['er']:.1f}  "
          f"{r['n_nets']} 个网络有过孔（{r['skipped']} 个单层网络按盲孔跳过）")
    if r["nyquist_ghz"]:
        print(f"  按 {r['rate_gbps']:g}Gb/s → 奈奎斯特 {r['nyquist_ghz']:g}GHz，"
              f"残桩报警线 {a.warn * r['nyquist_ghz']:.1f}GHz")
    print(f"  {'网络':<26}{'层':<4}{'孔':<4}{'残桩mm':<8}{'谐振GHz':<9}{'C pF':<7}")
    for x in r["rows"][:a.top]:
        print(f"  {x['net'][:25]:<26}{x['layers']:<4}{x['vias']:<4}"
              f"{x['stub']:<8.2f}{x['f_ghz']:<9.1f}{x['c_pf']:<7.3f}")
    if r["findings"]:
        for f in r["findings"]:
            print(f"\n  [{f['sev']}] {f['type']}——{f['detail']}")
    else:
        print("\n  没有残桩谐振风险（最坏假设下）")

    bd = [x for x in r["rows"] if x.get("backdrill")]
    if bd:
        print(f"\n  背钻建议（残桩目标 ≤{r['target_stub']:g}mm，从对应板面钻）：")
        for x in bd[:a.top]:
            p = x["backdrill"]
            print(f"  {x['net'][:23]:<24}残桩 {x['stub']:.2f}mm → "
                  f"从{'底' if p['side']=='bottom' else '顶'}面钻 {p['depth_mm']:.2f}mm，"
                  f"余 {p['residual_mm']:.2f}mm")

    print("\n  注：导出数据无起止层，按“全部通孔”取最坏情况；反焊盘直径按孔径+2×间隙估。")
    if a.json_out:
        with open(a.json_out, "w", encoding="utf-8") as f:
            json.dump(r, f, ensure_ascii=False, indent=2)
        print(f"  写出 {a.json_out}")
    return 0


def cmd_fanout(a):
    from sip import fanout as F, board as bmod

    d = F.load(a.pads)
    b = bmod.load_board(a.board)
    vias, tracks = F.board_geom(b)
    top = [t for t in tracks if t["layer"] == 1]

    parts = [p for p in d["bigParts"] if not a.part or p["designator"] == a.part]
    if not parts:
        print(f"没有这个位号：{a.part}")
        return 1

    rows_out = []
    print(f"{'位号':<6}{'封装':<34}{'球数':>5}{'pitch':>8}{'尺寸mm':>13}"
          f"{'密度/cm2':>9}{'环':>4}{'通道':>5}{'环1':>5}{'扇出':>8}")
    for part in parts:
        r = F.analyze(part, via_d=a.via, clear=a.clear)
        if not r["ok"]:
            print(f"{part['designator']:<6}{part['footprint'][:32]:<34}  —  {r['why']}")
            continue
        x0 = min(p["x"] for p in r["pts"])
        x1 = max(p["x"] for p in r["pts"])
        y0 = min(p["y"] for p in r["pts"])
        y1 = max(p["y"] for p in r["pts"])
        used = [v for v in vias if x0 <= v["x"] <= x1 and y0 <= v["y"] <= y1]
        pl, fa = F.try_fanout(r, part, extra_vias=(), tracks=(), via_d=a.via, clear=a.clear)
        rows_out.append({
            "designator": part["designator"], "footprint": part["footprint"],
            "balls": r["n"], "pitch_mm": round(r["pitch"], 3),
            "w_mm": round(r["w"], 2), "h_mm": round(r["h"], 2),
            "density_cm2": round(r["density"], 0), "pad_mm": round(r["pad_d"], 3),
            "rings": r["rings"], "signals": r["signals"], "ring_sig": r["ring_sig"],
            "perimeter_mm": round(r["perimeter"], 1), "channels": r["supply"],
            "fanout_ok": len(pl), "fanout_try": len(pl) + len(fa),
            "vias_used": len(used), "via_per_ball": round(len(used) / r["n"], 3),
        })
        print(f"{part['designator']:<6}{part['footprint'][:32]:<34}{r['n']:>5}"
              f"{r['pitch']:>8.3f}{r['w']:>6.1f}x{r['h']:<6.1f}"
              f"{r['density']:>9.0f}{r['rings']:>4}{r['supply']:>5}"
              f"{r['demand1']:>5}{len(pl):>4}/{len(pl)+len(fa):<4}")

    print("\n  解读：pitch 决定单层能过几条线；环1 是被外圈挡住、必须打孔或走盘中孔的那一圈；")
    print("        扇出一列是空板假设下能塞下的 dogbone 孔数/尝试数。")
    for o in rows_out:
        print(f"  · {o['designator']}：{o['balls']} 球 / 器件里已落 {o['vias_used']} 个过孔"
              f"（{o['via_per_ball']*100:.0f} 个每百球）")
    for o in rows_out:
        if o["fanout_try"] and o["fanout_ok"] < o["fanout_try"]:
            print(f"  · {o['designator']}：{o['fanout_try']-o['fanout_ok']} 个球在 "
                  f"{o['pitch_mm']}mm pitch 下 {a.via}mm 孔放不进去——这些球要么走盘中孔，"
                  f"要么换 {a.via*0.7:.2f}mm 激光孔")

    if a.json_out:
        with open(a.json_out, "w", encoding="utf-8") as f:
            json.dump(rows_out, f, ensure_ascii=False, indent=2)
        print(f"\n  写出 {a.json_out}")
    return 0


def cmd_fixw(a):
    from sip import budget as B, board as bmod

    b = bmod.load_board(a.json)
    rows = B.sweep_width(b, a.net, a.rate)
    if not rows:
        print(f"没有网络 {a.net} 的走线")
        return 1
    best = min(rows, key=lambda x: abs(x["z"] - a.z))
    cur = next((x for x in rows if abs(x["w_dev"]) < 1e-6), rows[0])
    print(f"{a.net}  当前 {cur['w_um']:.1f}µm → {cur['z']:.1f}Ω  "
          f"眼高 {cur['eye']:.3f}")
    print(f"  目标 {a.z:.0f}Ω：{best['w_um']:.1f}µm（{best['w_dev']*100:+.0f}%）→ "
          f"{best['z']:.1f}Ω  眼高 {best['eye']:.3f}")
    if abs(best["w_dev"]) < 1e-6:
        print("  已经在线宽表里的当前值，不用改")
        return 0
    if a.dry or not a.session:
        print(f"  未写板（{'--dry' if a.dry else '没给 --session'}）；"
              f"要写的话加 --session <id>")
        return 0

    exe = os.environ.get("LCEDA_EXE",
                         r"C:\Users\admin\AppData\Local\Programs\lceda-pro\lceda-pro.exe")
    root = os.path.dirname(os.path.abspath(__file__))
    w_mil = round(best["w_um"] / 25.4, 2)
    args = json.dumps({"net": a.net, "width": w_mil})
    cmd = [exe, "invoke", "--session", a.session,
           "--code-file", os.path.join(root, "eda", "apply_width.js").replace("\\", "/"),
           "--args", args, "--timeout", "120000"]
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8")
    print("  写回：", (r.stdout or "").strip().splitlines()[-1][:200])
    if not a.out:
        return 0
    a.out = os.path.abspath(a.out)
    args2 = json.dumps({"out": a.out.replace("\\", "/")})
    cmd = [exe, "invoke", "--session", a.session,
           "--code-file", os.path.join(root, "eda", "export_geometry.js").replace("\\", "/"),
           "--args", args2, "--timeout", "180000"]
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8")
    print("  复导：", (r.stdout or "").strip().splitlines()[-1][:200])
    b2 = bmod.load_board(a.out)
    rows2 = B.sweep_width(b2, a.net, a.rate)
    cur2 = next((x for x in rows2 if abs(x["w_dev"]) < 1e-6), rows2[0])
    print(f"  复核：{cur2['w_um']:.1f}µm → {cur2['z']:.1f}Ω  眼高 {cur2['eye']:.3f}")
    return 0


def cmd_fix(a) -> int:
    """把闭环交给 tools/fix_stitch.py：算落点 → 打孔存盘 → 复导 → 复检。"""
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "tools"))
    from fix_stitch import main as fix_main
    argv = ["--json", a.json, "--project", a.project, "--out", a.out]
    if a.session:
        argv += ["--session", a.session]
    if a.pcb:
        argv += ["--pcb", a.pcb]
    if a.dry:
        argv += ["--dry"]
    return fix_main(argv)


def main(argv=None):
    p = argparse.ArgumentParser(prog="sip", description="叠层与阻抗规划助手")
    sub = p.add_subparsers(dest="cmd", required=True)

    q = sub.add_parser("lib", help="列出叠层库")
    q.add_argument("--layers", type=int, default=4)
    q.add_argument("--total", type=float, default=None)
    q.set_defaults(func=cmd_lib)

    q = sub.add_parser("solve", help="给定几何求阻抗（默认 auto 网格）")
    q.add_argument("--stackup", required=True)
    q.add_argument("--layer", type=int, required=True)
    q.add_argument("--kind", default="microstrip",
                   choices=list(KIND_ZH))
    q.add_argument("--w", type=float, required=True)
    q.add_argument("--gap", type=float, default=0.0)
    q.add_argument("--planes", default="")
    q.add_argument("--refine", type=_rf, default="auto", help="整数级数或 auto（按铜厚自动定级）")
    q.set_defaults(func=cmd_solve)

    q = sub.add_parser("find", help="反解线宽与工艺窗口")
    q.add_argument("--stackup", required=True)
    q.add_argument("--layer", type=int, required=True)
    q.add_argument("--kind", default="microstrip", choices=list(KIND_ZH))
    q.add_argument("--z", type=float, required=True)
    q.add_argument("--gap", type=float, default=0.0)
    q.add_argument("--planes", default="")
    q.add_argument("--refine", type=_rf, default=1)
    q.set_defaults(func=cmd_find)

    q = sub.add_parser("plan", help="按目标阻抗选叠层")
    q.add_argument("--layers", type=int, default=4)
    q.add_argument("--total", type=float, default=1.6)
    q.add_argument("--planes", default="")
    q.add_argument("--targets", required=True,
                   help='如 "L1:se:50,L1:diff:90@0.15,L4:se:50"')
    q.add_argument("--top", type=int, default=5)
    q.set_defaults(func=cmd_plan)

    q = sub.add_parser("rules", help="把目标阻抗导出成规则表（层号/类型/目标/线宽/线距）")
    q.add_argument("--stackup", required=True)
    q.add_argument("--planes", default="")
    q.add_argument("--targets", required=True,
                   help='如 "L1:se:50,L1:diff:90@0.15,L4:se:50"')
    q.add_argument("--refine", type=_rf, default=1)
    q.add_argument("--out", default="rules.csv")
    q.set_defaults(func=cmd_rules)


    q = sub.add_parser("eye", help="眼图与抖动分解：DJ(ISI)/RJ/TJ、浴盆曲线、Touchstone（默认 auto 网格）")
    q.add_argument("--json", required=True)
    q.add_argument("--net", required=True)
    q.add_argument("--rate", type=float, required=True, help="速率 Gb/s")
    q.add_argument("--rj", type=float, default=0.0, help="随机抖动 RMS ps，默认 0")
    q.add_argument("--ber", type=float, default=1e-12, help="目标误码率，默认 1e-12")
    q.add_argument("--ibis", default="", help=".ibs 文件（IBIS-lite）")
    q.add_argument("--model", default="", help="IBIS 里的 Model 名")
    q.add_argument("--z0", type=float, default=50.0)
    q.add_argument("--refine", type=_rf, default="auto", help="整数级数或 auto（按铜厚自动定级）")
    q.add_argument("--s2p", default="", help="导出 Touchstone .s2p")
    q.add_argument("--json-out", default="")
    q.set_defaults(func=cmd_eye)

    q = sub.add_parser("conv", help="网格收敛：逐级加密看阻抗是否稳定")
    q.add_argument("--stackup", required=True)
    q.add_argument("--layer", type=int, required=True)
    q.add_argument("--kind", default="microstrip", choices=list(KIND_ZH))
    q.add_argument("--w", type=float, required=True)
    q.add_argument("--gap", type=float, default=0.0)
    q.add_argument("--planes", default="")
    q.add_argument("--levels", default="1,2,3,4")
    q.add_argument("--tol", type=float, default=0.3, help="收敛阈值 %%，默认 0.3")
    q.set_defaults(func=cmd_conv)

    q = sub.add_parser("sens", help="敏感度分析（默认 auto 网格）")
    q.add_argument("--stackup", required=True)
    q.add_argument("--layer", type=int, required=True)
    q.add_argument("--kind", default="microstrip", choices=list(KIND_ZH))
    q.add_argument("--w", type=float, required=True)
    q.add_argument("--gap", type=float, default=0.0)
    q.add_argument("--planes", default="")
    q.add_argument("--refine", type=_rf, default="auto", help="整数级数或 auto（按铜厚自动定级）")
    q.set_defaults(func=cmd_sens)

    q = sub.add_parser("report", help="生成 HTML 校验报告")
    q.set_defaults(func=cmd_report)

    q = sub.add_parser("eda", help="导出 EDA 写回脚本")
    q.add_argument("--stackup", required=True)
    q.add_argument("--planes", default="")
    q.add_argument("--out", default="")
    q.set_defaults(func=cmd_eda)

    q = sub.add_parser("check", help="用工程真实叠层做阻抗校验")
    q.add_argument("--json", required=True, help="getStackup() 导出的 JSON")
    q.add_argument("--ref", default="JLC04161H-7628", help="对照的标准叠层")
    q.add_argument("--layer", type=int, default=1)
    q.add_argument("--w", type=float, default=0.30)
    q.add_argument("--z", type=float, default=50.0)
    q.set_defaults(func=cmd_check)

    q = sub.add_parser("board", help="板级检查：阻抗/颈缩/回流地孔/差分失配/跨分割/串扰")
    q.add_argument("--json", required=True, help="export_geometry.js 导出的 JSON")
    q.add_argument("--z", type=float, default=0.0, help="目标阻抗（不填只做相对检查）")
    q.add_argument("--stitch", type=float, default=5.0, help="回流地孔搜索半径 mm")
    q.add_argument("--refine", type=_rf, default=1)
    q.add_argument("--tr", type=float, default=1000.0, help="无法判断类型时的上升时间 ps")
    q.add_argument("--no-xtalk", action="store_true", help="跳过串扰检查（最快）")
    q.set_defaults(func=cmd_board)

    q = sub.add_parser("link", help="链路预算：S11/插损/眼高（按目标速率，默认 auto 网格）")
    q.add_argument("--json", required=True, help="export_geometry.js 导出的 JSON")
    q.add_argument("--net", required=True, help="网络名，如 PCIE_RX_4G")
    q.add_argument("--rate", type=float, default=0.0,
                   help="速率 Gb/s（PCIe2=5, HDMI1.4=3.4, USB2=0.48）；给了 --protocol 可省")
    q.add_argument("--z0", type=float, default=50.0, help="系统阻抗 Ω，默认 50")
    q.add_argument("--xtalk", type=float, default=0.0, help="串扰幅度（线性，10^(dB/20)）")
    q.add_argument("--refine", type=_rf, default="auto", help="整数级数或 auto（按铜厚自动定级）")
    q.add_argument("--sweep", action="store_true", help="附带线宽扫描")
    q.add_argument("--json-out", default="")
    q.add_argument("--protocol", default="", help="按协议判据：pcie2 / hdmi14 / usb3 / mipi / ddr4 …")
    q.add_argument("--max-rate", action="store_true", help="二分求眼高 0.75 对应的最高速率")
    q.set_defaults(func=cmd_link)

    q = sub.add_parser("diff", help="差分阻抗：奇模+偶模两次场解，带网格收敛判定")
    q.add_argument("--stackup", default=None, help="叠层名（给几何时用）")
    q.add_argument("--layer", type=int, default=1, help="铜层号，从 1 起")
    q.add_argument("--kind", choices=["diff_microstrip", "diff_stripline"], default=None)
    q.add_argument("--w", type=float, default=0.0, help="线宽 mm（给 --z 时表示保持该线宽，反解线距）")
    q.add_argument("--gap", type=float, default=0.0, help="边到边线距 mm（给 --z 时表示保持该线距，反解线宽）")
    q.add_argument("--z", type=float, default=0.0, help="目标 Zdiff Ω：反解线宽/线距")
    q.add_argument("--json", default="", help="export_geometry.js 导出的板几何 JSON")
    q.add_argument("--net", default="", help="差分网络的 P 端或 N 端（自动找对、取线距）")
    q.add_argument("--levels", default="4,5,6", help="网格级数，逗号分隔")
    q.add_argument("--tol", type=float, default=0.015, help="收敛判据（相对极差），默认 1.5%%")
    q.add_argument("--protocol", default="", help="按协议判阻抗，如 pcie3")
    q.add_argument("--json-out", default="")
    q.set_defaults(func=cmd_diff)

    q = sub.add_parser("ddr", help="DDR 等长与拓扑：组内偏移/DQS/CK/多点负载")
    q.add_argument("--json", required=True, help="export_geometry.js 导出的板几何 JSON")
    q.add_argument("--tol-dq", type=float, default=2.0, help="DQ 组内极差上限 mm，默认 2.0")
    q.add_argument("--tol-dqs", type=float, default=2.0, help="DQS 与 DQ 差上限 mm，默认 2.0")
    q.add_argument("--tol-ck", type=float, default=5.0, help="CK 与地址差上限 mm，默认 5.0")
    q.add_argument("--ps-mm", type=float, default=6.8, help="每 mm 时延 ps，默认 6.8（εeff≈4.2）")
    q.add_argument("--no-via", action="store_true", help="不计过孔纵向长度")
    q.add_argument("--json-out", default="")
    q.set_defaults(func=cmd_ddr)

    q = sub.add_parser("via", help="过孔残桩谐振与反焊盘电容（按通孔最坏假设）")
    q.add_argument("--json", default="", help="export_geometry.js 导出的板几何 JSON")
    q.add_argument("--stackup", default=None, help="只做 what-if：叠层名 + --stub")
    q.add_argument("--stub", type=float, default=None, help="what-if 残桩长度 mm")
    q.add_argument("--drill", type=float, default=0.30, help="过孔外径 mm，默认 0.30")
    q.add_argument("--clear", type=float, default=0.25, help="反焊盘单边间隙 mm，默认 0.25")
    q.add_argument("--er", type=float, default=None, help="介电常数，默认取叠层第一层")
    q.add_argument("--rate", type=float, default=0.0, help="速率 Gb/s，给了才和奈奎斯特比")
    q.add_argument("--warn", type=float, default=3.0, help="谐振低于 N×Nyquist 报警，默认 3")
    q.add_argument("--target-stub", type=float, default=0.25,
                   help="背钻后允许的残桩 mm，默认 0.25")
    q.add_argument("--top", type=int, default=8, help="列前 N 个最长残桩")
    q.add_argument("--all", action="store_true", help="包含 $ 开头的自动网络")
    q.add_argument("--json-out", default="")
    q.set_defaults(func=cmd_via)

    q = sub.add_parser("fanout", help="BGA 扇出密度与试扇出")
    q.add_argument("--pads", required=True, help="export_pads.js 导出的引脚 JSON")
    q.add_argument("--board", required=True, help="同板的 export_geometry.js JSON（查已用过的过孔）")
    q.add_argument("--part", default="", help="只分析某个位号，默认全部面阵列封装")
    q.add_argument("--via", type=float, default=0.30, help="拟用过孔外径 mm，默认 0.30")
    q.add_argument("--clear", type=float, default=0.10, help="孔到焊盘/走线的最小间隙 mm")
    q.add_argument("--json-out", default="")
    q.set_defaults(func=cmd_fanout)

    q = sub.add_parser("fixw", help="闭环：按目标阻抗改线宽并存盘，再复导复核")
    q.add_argument("--json", required=True, help="export_geometry.js 导出的 JSON")
    q.add_argument("--net", required=True)
    q.add_argument("--z", type=float, default=50.0, help="目标单端阻抗 Ω")
    q.add_argument("--rate", type=float, default=0.5, help="算眼高用的速率 Gb/s")
    q.add_argument("--session", default=None, help="lceda-pro 会话 ID；给了才真写板")
    q.add_argument("--out", default="", help="写回后重新导出的几何路径")
    q.add_argument("--dry", action="store_true", help="只给建议，不写板")
    q.set_defaults(func=cmd_fixw)

    q = sub.add_parser("fix", help="闭环：自动补缝合地孔并存盘，再复检")
    q.add_argument("--json", required=True, help="export_geometry.js 导出的 JSON")
    q.add_argument("--project", required=True, help=".eprj3 工程路径")
    q.add_argument("--out", required=True, help="修复后几何的落盘路径")
    q.add_argument("--session", default=None, help="复用已有 CLI 会话；不填则自己开一个")
    q.add_argument("--pcb", default=None, help="PCB 名，默认第一块")
    q.add_argument("--dry", action="store_true", help="只算落点，不写板")
    q.set_defaults(func=cmd_fix)

    a = p.parse_args(argv)
    return a.func(a) or 0


if __name__ == "__main__":
    sys.exit(main())





