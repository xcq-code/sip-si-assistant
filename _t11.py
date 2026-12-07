from sip import board as bmod, budget as B
rows = [("RK3566","out/p_rk3566.json","PCIE_RX_4G",5.0),
        ("RK3576","out/p_rk3576.json","HDMI_TX2P",2.5),
        ("FPGA","out/p_fpga.json","HDMI_CLK_P",1.5),
        ("RK3566","out/p_rk3566.json","SDMMC1_D0",50.0),
        ("F1C200S","out/p_f1c200s.json","TV_VRP",0.1)]
for name, path, net, rate in rows:
    b = bmod.load_board(path)
    r = B.analyze(b, net, rate)
    if r.get("error"): print(name, net, r["error"]); continue
    mr = B.max_rate(b, net)
    print(f'{name:8s} {net:12s} {rate:5.1f}Gb/s L={r["len_mm"]:6.1f} Z={r["z_mean"]:5.1f} '
          f'S11={r["s11_db"]:6.1f} IL={r["il_nyq_db"]:5.2f} eye={r["eye"]:.3f} max={mr:4.1f}')
