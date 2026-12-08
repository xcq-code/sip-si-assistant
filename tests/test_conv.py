"""网格收敛：同一截面逐级加密，阻抗应稳定，外推值应可复现。

这是对 FDM 解算器的自检：不是测“数对不对”（没有解析真值可比），
而是测“网格变细时答案还在原地”。默认 refine=1 若偏 2%，说明这个截面
需要 refine>=4 才进入 0.5% 以内。
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sip import engine, jlc


def test_microstrip_converges():
    st = jlc.get("JLC04161H-7628")
    z2 = engine.solve(st, 0, "microstrip", 0.338, refine=2, with_analytic=False)["z0"]
    z5 = engine.solve(st, 0, "microstrip", 0.338, refine=5, with_analytic=False)["z0"]
    # 加密后应落在 45~60Ω 的合理区间
    assert 45 < z5 < 60, z5
    # 两级之间不应出现 >3% 的漂移（否则说明网格还没进入渐近区）
    assert abs(z5 - z2) / z5 < 0.03, (z2, z5)
    print(f"ok microstrip  Z(2)={z2:.2f}  Z(5)={z5:.2f}  Δ={abs(z5-z2)/z5*100:.2f}%")


def test_stripline_converges():
    st = jlc.get("JLC04161H-7628")
    z1 = engine.solve(st, 1, "stripline", 0.2, gap=0.0, refine=1,
                      with_analytic=False, planes=[1, 3])["z0"]
    z4 = engine.solve(st, 1, "stripline", 0.2, gap=0.0, refine=4,
                      with_analytic=False, planes=[1, 3])["z0"]
    assert 45 < z4 < 75, z4
    # 带状线收敛慢：默认 1 级与 4 级相差 1~4%，但必须单调向真值靠
    assert 0.005 < abs(z1 - z4) / z4 < 0.05, (z1, z4)
    print(f"ok stripline   Z(1)={z1:.2f}  Z(4)={z4:.2f}  Δ={abs(z1-z4)/z4*100:.2f}%")
    assert z1 > z4, (z1, z4)          # 粗网格偏高


def test_nodes_scale_with_refine():
    st = jlc.get("JLC04161H-7628")
    n1 = engine.solve(st, 0, "microstrip", 0.3, refine=1, with_analytic=False)["nodes"]
    n2 = engine.solve(st, 0, "microstrip", 0.3, refine=2, with_analytic=False)["nodes"]
    assert n2 > n1 * 2, (n1, n2)      # 两个方向都加密，节点数应 > 2 倍
    print(f"ok nodes       {n1} → {n2}")


def test_auto_refine_from_copper_thickness():
    """auto 按铜厚定级：微带铜厚相对介质大 → 1 级；厚介质里的薄铜 → 加密。"""
    from sip import fdm
    st = jlc.get("JLC04161H-7628")
    ms = engine.make_section(st, 0, "microstrip", 0.338, 0.0, None)
    sp = engine.make_section(st, 1, "stripline", 0.2, 0.0, [1, 3])
    assert fdm.auto_refine(ms) == 1, fdm.auto_refine(ms)
    lv = fdm.auto_refine(sp)
    assert 2 <= lv <= 6, lv

    z1 = fdm.solve_section(sp, refine=1)["z0"]
    z_auto = fdm.solve_section(sp, refine="auto")["z0"]
    z6 = fdm.solve_section(sp, refine=6)["z0"]
    # 粗网格偏高 2% 以上，auto 应把误差压到 0.5% 以内（以 6 级为参照）
    assert abs(z1 - z6) / z6 > 0.015, (z1, z6)
    assert abs(z_auto - z6) / z6 < 0.005, (z_auto, z6)
    print(f"ok auto        lv={lv}  Z1={z1:.2f}  Zauto={z_auto:.2f}  Z6={z6:.2f}")


if __name__ == "__main__":
    test_microstrip_converges()
    test_stripline_converges()
    test_nodes_scale_with_refine()
    test_auto_refine_from_copper_thickness()
