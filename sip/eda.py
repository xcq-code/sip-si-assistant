"""EDA 工程叠层对接：解析 getStackup() 导出的 JSON，做一致性校验与可制造性反推。"""
from __future__ import annotations

import json

from .core import Dielectric
from . import jlc
from . import engine

MIL = 0.0254


def load(path: str) -> dict:
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def to_stackup(data: dict, name: str = "PROJECT") -> jlc.Stackup:
    """把 IPCB_Stackup（mil 单位）转成 jlc.Stackup（mm）。"""
    unit = data.get("unit", "mil")
    k = MIL if unit == "mil" else 1.0

    layers = sorted(data["layers"], key=lambda x: x["zIndex"])
    copper, gaps, cur = [], [], []
    started = False
    for l in layers:
        kind = l.get("kind")
        if kind == "copper":
            if started:
                gaps.append(cur)
                cur = []
            copper.append(l.get("thickness", 0) * k)
            started = True
        elif kind == "dielectric" and started:
            cur.append(Dielectric(l.get("thickness", 0) * k,
                                  l.get("permittivity") or 4.4,
                                  l.get("material") or "FR4"))
    # 末尾若还有介质（理论上不会），丢弃
    total = sum(copper) + sum(d.t for g in gaps for d in g)
    return jlc.Stackup(name=name, total_mm=round(total, 4), copper=copper, gaps=gaps)


def describe_project(st: jlc.Stackup) -> str:
    out = [f"{st.name}: {st.n_layers} 层, 计算总厚 {st.total_calc():.4f} mm"]
    for i, cu in enumerate(st.copper):
        out.append(f"  L{i+1} 铜 {cu*1000:.1f}µm")
        if i < len(st.gaps):
            for d in st.gaps[i]:
                out.append(f"      {d.name:<8} {d.t*1000:7.1f}µm  Dk={d.er}")
    return "\n".join(out)


def check(project: jlc.Stackup, ref_name: str, layer: int, w: float, z_target: float = 50.0):
    """同一线宽下，工程实际叠层 vs 嘉立创标准叠层的阻抗差异 + 工程叠层需要多宽。"""
    ref = jlc.get(ref_name)
    idx = layer - 1
    planes = list(range(1, project.n_layers + 1))
    res = {"project": {}, "ref": {}}

    # 工程叠层：把该层上下最近的铜层当参考
    p_planes = None
    try:
        z_p = engine.solve(project, idx, "microstrip", w, planes=None)["z0"]
        res["project"]["z"] = z_p
        res["project"]["h"] = project.below(idx)[0].t if project.below(idx) else None
        res["project"]["er"] = engine.er_series(project.below(idx))
    except Exception as e:                                # noqa: BLE001
        res["project"]["error"] = str(e)

    planes_ref = [i + 1 for i in range(ref.n_layers)]
    z_r = engine.solve(ref, idx, "microstrip", w, planes=planes_ref)["z0"]
    res["ref"] = {"z": z_r, "name": ref.name}

    if "z" in res["project"]:
        res["delta_pct"] = (res["project"]["z"] - z_r) / z_r * 100
        w_need = engine.width_analytic(project, idx, "microstrip", z_target, planes=None)
        if w_need is None:
            # 厚板/2 层板需要的线宽可能超过默认上限，放大区间再解一次
            from .core import microstrip as _ms
            h = project.below(idx)[0].t
            er = engine.er_series(project.below(idx))
            lo, hi = 0.05, 20.0
            for _ in range(80):
                mid = 0.5 * (lo + hi)
                if _ms(mid, h, er)[0] > z_target:
                    lo = mid
                else:
                    hi = mid
            w_need = 0.5 * (lo + hi)
        res["width_for_target_mm"] = w_need
    return res
