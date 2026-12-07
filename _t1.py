import math, numpy as np
from sip import budget as B

def seg(l_mm, z=50.0, eeff=4.0, w=0.25e-3, t=35e-6):
    return {"z0": z, "eeff": eeff, "len": l_mm*1e-3, "w": w, "t": t}

print("--- 50Ω 理想线 100mm")
r = B.analyze_segs([seg(100)], 5.0)
print({k: (round(v,3) if isinstance(v,float) else v) for k,v in r.items()})

f = np.linspace(0, 25e9, 2049)
segs=[seg(100)]
s11, s21 = B.s_params(segs, f)
g, zc = B.per_length(segs[0], f)
alpha = g.real
for i in (100, 1000, 2000):
    an = 8.686*alpha[i]*0.1
    got = -20*math.log10(abs(s21[i]))
    print(f"f={f[i]/1e9:5.1f}GHz  IL 数值 {got:.4f}dB  解析 2αl {an:.4f}dB")
print("|S11| max", 20*math.log10(np.max(np.abs(s11))+1e-12), "dB")

print("--- 长线 400mm，更宽的眼")
for L in (50, 200, 400, 800):
    r = B.analyze_segs([seg(L)], 5.0)
    print(f"L={L}mm  ILnyq={r['il_nyq_db']:.2f}dB  eye={r['eye']:.3f}  w={r['eye_width_ui']:.2f}")

print("--- 眼高 vs 阻抗偏差（100mm, 5Gbps）")
for d in (-0.4,-0.2,-0.1,0,0.1,0.2,0.4):
    r = B.analyze_segs([seg(100, z=50*(1+d))], 5.0)
    print(f"Δ{d*100:+5.0f}%  Z={50*(1+d):5.1f}  S11worst={r['s11_db']:7.2f}  eye={r['eye']:.3f}")
