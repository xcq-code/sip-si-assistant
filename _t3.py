import numpy as np
from sip import budget as B
seg = {"z0": 50.0, "eeff": 4.0, "len": 0.1, "w": 0.25e-3, "t": 35e-6}
f = np.linspace(0, 25e9, 2049)
s11, s21 = B.s_params([seg], f)
s, dt = B.step_response(s21, 25e9)
n = int(round(1/5e9/dt))
print("n_ui", n, "dt_ps", dt*1e12)
print("s[0:8]", np.round(s[:8],4))
print("s around edge:", np.round(s[n-3:n+6],3))
print("s tail:", np.round(s[-5:],4))
idx = 5*n + (np.arange(64)*(n/64)).astype(int)
p0 = s[idx]-s[idx-n]
print("p0 min/max", p0.min().round(3), p0.max().round(3))
for k in (1,2,5,10,40,80):
    a = np.clip(idx+k*n,0,len(s)-2); b = np.clip(idx+(k-1)*n,0,len(s)-2)
    c = np.clip(idx-k*n,0,len(s)-2); d = np.clip(idx-(k+1)*n,0,len(s)-2)
    print(f"k={k:3d} fwd {np.abs(s[a]-s[b]).max():.4f}  bwd {np.abs(s[c]-s[d]).max():.4f}")
