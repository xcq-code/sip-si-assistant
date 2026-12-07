import time
from sip import board as bmod, engine
from sip import budget as B
t0=time.time()
b = bmod.load_board("out/p_rk3566.json")
segs = B.segments(b, "PCIE_RX_4G")
t = max(segs, key=lambda s: s["len"])
print("load+segments", round(time.time()-t0,1), "s", flush=True)
idx = b["pos"][t["layer"]]
t0=time.time()
r = engine.solve(b["stackup"], idx, "diff_stripline", t["w"], gap=0.15e-3)
print("diff solve", round(time.time()-t0,2), "s →", round(r["z0"],1), "Ω", flush=True)
