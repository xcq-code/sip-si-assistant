import numpy as np
from sip import board as bmod, budget as B
b = bmod.load_board("out/p_rk3576.json")
segs = B.segments(b, "HDMI_TX2P")
print("段:", [(round(s["len"]*1e3,1), round(s["z0"],1), round(s["eeff"],2), s["layer"]) for s in segs][:8])
print("总长 mm", round(B.total_length(segs)*1e3,2))
f = np.linspace(0, 10e9, 2049)
s11, s21 = B.s_params(segs, f)
print("S21 |0|,|末|", abs(s21[0]).round(4), abs(s21[-1]).round(4))
s, dt = B.step_response(s21, 10e9)
print("dt_ps", dt*1e12, "edge", int(np.searchsorted(s,0.5)))
print("s[0:12]", np.round(s[:12],3))
print("s[20:30]", np.round(s[20:30],3))
print("s[-3:]", np.round(s[-3:],3), "min", round(s.min(),3), "max", round(s.max(),3))
