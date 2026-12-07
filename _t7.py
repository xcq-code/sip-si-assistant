from sip import board as bmod, budget as B
b = bmod.load_board("out/p_rk3566.json")
for r in B.sweep_width(b, "PCIE_RX_4G", 5.0):
    print(f'w={r["w_um"]:6.1f}µm ({r["w_dev"]*100:+4.0f}%)  Z={r["z"]:5.1f}  S11={r["s11_db"]:6.1f}  eye={r["eye"]:.3f}')
t = B.traces(B.segments(b, "PCIE_RX_4G"), 5.0)
print("traces", t["traces"].shape, "n_ui", t["n_ui"], "峰值", round(float(t["traces"].max()),3), "谷", round(float(t["traces"].min()),3))
