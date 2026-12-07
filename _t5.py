from sip import board as bmod, budget as B
for name, net, rate in [("out/p_rk3566.json","PCIE_RX_4G",5.0),
                        ("out/p_rk3566.json","SDMMC1_D0",50.0),
                        ("out/p_rk3576.json","HDMI_TX2P",2.5),
                        ("out/p_fpga.json","HDMI_CLK_P",1.5)]:
    b = bmod.load_board(name)
    r = B.analyze(b, net, rate)
    if r.get("error"): print(name, net, r["error"]); continue
    print(f'{name.split("/")[-1]:14s} {net:14s} {rate:5.1f}Gb/s  L={r["len_mm"]:6.1f}mm segs={r["n_seg"]:2d} '
          f'Z={r["z_mean"]:5.1f}({r["z_min"]:.0f}~{r["z_max"]:.0f}) S11={r["s11_db"]:6.1f}dB '
          f'S11@nyq={r["s11_nyq_db"]:6.1f} IL={r["il_nyq_db"]:5.2f}dB eye={r["eye"]:.3f} w={r["eye_width_ui"]:.2f}')
