import numpy as np
from sip import budget as B
seg = {"z0": 50.0, "eeff": 4.0, "len": 0.1, "w": 0.25e-3, "t": 35e-6}
f = np.linspace(0, 25e9, 2049)
s11, s21 = B.s_params([seg], f)
print("S21 head/tail:", abs(s21[0]), abs(s21[-1]))
h, dt = B.step_response(s21, 25e9)
print("len", len(h), "dt_ps", dt*1e12, "T_ns", len(h)*dt*1e9)
print("h[0:5]", np.round(h[:5],3), "min/max", round(h.min(),4), round(h.max(),4))
s = np.cumsum(h)*dt
print("s raw end", s[-1], "min", s.min())
s = s/s[-1]
print("s @ 0.1/1/10/100ns:", [round(float(s[int(t*1e-9/dt)]),3) for t in (0.1,1,10,100)])
