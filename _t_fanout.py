import json
from sip import fanout as F

d = json.load(open("out/pads_rk3576.json", encoding="utf-8"))
b = json.load(open("out/p_rk3576.json", encoding="utf-8"))
vias, tracks = F.board_geom(b)
top = [t for t in tracks if t["layer"] == 1]

for part in d["bigParts"][:4]:
    a = F.analyze(part)
    if not a["ok"]:
        print(part["designator"], a["why"])
        continue
    print(f"{part['designator']:4s} {part['footprint'][:34]:34s} 球{a['n']:4d} pitch{a['pitch']:.3f}mm "
          f"{a['w']:.1f}x{a['h']:.1f}mm 密度{a['density']:.0f}/cm2 焊盘{a['pad_d']:.3f}mm 环{a['rings']}")
    print(f"     信号{a['signals']} 各环{a['ring_sig']} 周长{a['perimeter']:.1f} 通道{a['supply']} "
          f"第1环需求{a['demand1']} 需求/供给={a['ratio1']:.2f}")
    # 空板容量：只看焊盘
    pl, fa = F.try_fanout(a, part, extra_vias=(), tracks=())
    print(f"     空板试扇出(第1环)：成 {len(pl)} / {len(pl)+len(fa)}"
          + (f"  最小余量 {min((x['clear'] for x in pl), default=0):.3f}mm" if pl else ""))
    # 实际占用：落在器件 bbox 内的已有过孔
    x0 = min(p["x"] for p in a["pts"]); x1 = max(p["x"] for p in a["pts"])
    y0 = min(p["y"] for p in a["pts"]); y1 = max(p["y"] for p in a["pts"])
    used = [v for v in vias if x0 <= v["x"] <= x1 and y0 <= v["y"] <= y1]
    print(f"     实测该区域已有过孔 {len(used)} 个  焊盘比 {len(used)/a['n']*100:.0f}%")
