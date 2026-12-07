from sip import board as bmod, budget as B
b = bmod.load_board("out/p_rk3566.json")
t = B.traces(B.segments(b, "PCIE_RX_4G"), 5.0)
print("traces", t["traces"].shape, "n_ui", t["n_ui"], "dt_ps", round(t["dt"]*1e12,2))
