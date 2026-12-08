"""偏移带状线闭式解：与场解同量级，且明显优于"按总厚当居中线"。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sip import engine, fdm, jlc
from sip.core import stripline


def test_offset_matches_fdm_better_than_centered():
    st = jlc.get("JLC04161H-7628")
    sec = engine.make_section(st, 1, "stripline", 0.2, 0.0, [1, 3])
    assert sec.h_below() / sec.h_above() > 3.0, (sec.h_below(), sec.h_above())
    z = fdm.solve_section(sec, refine=2, use_cache=False)["z0"]
    new = engine.analytic(sec)
    old = stripline(0.2, sec.h_below() + sec.trace.t + sec.h_above(),
                    engine.er_series(sec.below + sec.above), sec.trace.t)
    assert abs(new - z) / z < 0.06, (new, z)
    assert abs(old - z) / z > 0.10, (old, z)     # 老口径确实偏 20%+
    print(f"ok offset      新 {new:.1f}Ω（差 {abs(new-z)/z*100:.1f}%） vs 旧 {old:.1f}Ω（差 {abs(old-z)/z*100:.1f}%） 场解 {z:.1f}Ω")


if __name__ == "__main__":
    test_offset_matches_fdm_better_than_centered()
