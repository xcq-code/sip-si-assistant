import sys
sys.path.insert(0,".")
from sip import budget as B
from tests.test_budget import seg
for d in (-0.4,-0.3,-0.2,-0.1,0,0.1,0.15,0.2,0.3,0.4):
    r = B.analyze_segs([seg(200, z=50*(1+d))], 5.0)
    print(f"{d:+.2f}  Z={50*(1+d):5.1f}  eye={r['eye']:.4f}  S11={r['s11_db']:6.2f}")
