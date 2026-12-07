from sip import board as bmod, budget as B
b = bmod.load_board("out/p_rk3566.json")
for r in B.sweep_width(b, "PCIE_RX_4G", 5.0, widths_um=[80,100,127,160,200,250,300,350,420,500]):
    print(f'{r["w_um"]:6.0f}µm  Z={r["z"]:5.1f}Ω  S11={r["s11_db"]:6.1f}  eye={r["eye"]:.3f}')
