import numpy as np, math
from sip import budget as B
seg = {"z0": 50.0, "eeff": 4.0, "len": 0.1, "w": 0.25e-3, "t": 35e-6}
f = np.linspace(0, 25e9, 2049)
s11, s21 = B.s_params([seg], f)
tau = 0.1/(3e8/math.sqrt(4.0))
for i in (10, 100, 1000):
    print(f"f={f[i]/1e9:.2f}GHz  phase={np.angle(s21[i]):+.3f}  expect {-2*np.pi*f[i]*tau:+.3f}")
h = np.fft.irfft(s21, n=4096)
print("argmax h:", int(np.argmax(h)), "expected", tau/(1/(2*25e9)))
print("h[argmax]", h.max())
