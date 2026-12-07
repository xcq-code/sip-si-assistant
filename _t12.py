from sip import board as bmod, engine, core, xtalk
b = bmod.load_board("out/p_rk3566.json")
segs = B = None
from sip import budget as B
segs = B.segments(b, "PCIE_RX_4G")
t = max(segs, key=lambda s: s["len"])
print("最长段:", round(t["len"]*1e3,1), "mm  w=", round(t["w"]*1e3,1), "µm  L", t["layer"])
print("diff_key:", core.diff_key("PCIE_RX_4G"), core.diff_key("PCIE_TX_4G"))
# 找这对线的间距
runs = xtalk.find_runs(b)
pair = [r for r in runs if {r["a"], r["b"]} == {"PCIE_RX_4G", "PCIE_TX_4G"}]
print("平行段对:", len(pair), [(round(r["len"],1), round(r["gap"],2), r["layer"]) for r in pair][:3])
idx = b["pos"][t["layer"]]
for kind in ("stripline", "diff_stripline"):
    r = engine.solve(b["stackup"], idx, kind, t["w"], gap=0.15e-3)
    print(kind, "z0=", round(r["z0"],1), "eeff=", round(r["eeff"],2))
