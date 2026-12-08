"""磁盘缓存：同一截面第二次求解应命中，且数值与本算一致。"""
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sip import engine, jlc


def test_cache_hit_same_value():
    os.environ["SIP_CACHE_DIR"] = tempfile.mkdtemp(prefix="sipcache_")
    os.environ.pop("SIP_NO_CACHE", None)
    st = jlc.get("JLC04161H-7628")
    a = engine.solve(st, 0, "microstrip", 0.338, refine=2, with_analytic=False)
    b = engine.solve(st, 0, "microstrip", 0.338, refine=2, with_analytic=False)
    assert abs(a["z0"] - b["z0"]) < 1e-9, (a["z0"], b["z0"])
    assert not a.get("cached"), a          # 第一次必须真算
    assert b.get("cached"), b              # 第二次必须命中
    assert b["ms"] == 0.0, b["ms"]
    print(f"ok cache       {a['z0']:.3f}Ω 第一次 {a['ms']:.0f}ms → 第二次命中")


def test_cache_key_separates_refine():
    from sip import cache, engine
    st = jlc.get("JLC04161H-7628")
    s1 = engine.make_section(st, 0, "microstrip", 0.338, 0.0, None)
    assert cache.key_of(s1, 1) != cache.key_of(s1, 2)
    s2 = engine.make_section(st, 1, "stripline", 0.338, 0.0, [1, 3])
    assert cache.key_of(s1, 2) != cache.key_of(s2, 2)
    print("ok cache key   级数/截面不同 → 键不同")


def test_offset_stripline_degenerates():
    from sip.core import offset_stripline, stripline
    h = 0.21
    t = 0.035
    z_off = offset_stripline(0.2, h, h, 4.2, t)
    z_sym = stripline(0.2, 2 * h + t, 4.2, t)
    assert abs(z_off - z_sym) < 1e-6, (z_off, z_sym)
    print(f"ok offset      两侧等厚时 {z_off:.2f} = 对称式 {z_sym:.2f}")


if __name__ == "__main__":
    test_cache_hit_same_value()
    test_cache_key_separates_refine()
    test_offset_stripline_degenerates()
