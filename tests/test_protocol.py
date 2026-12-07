import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sip import protocol as P  # noqa: E402


def test_registry_is_sane():
    assert len(P.PROTOCOLS) >= 10
    keys = list(P.PROTOCOLS)
    assert len(keys) == len(set(keys))
    for p in P.PROTOCOLS.values():
        assert p.rate > 0 and p.z > 0
        assert 0 < p.z_tol < 0.5
        assert p.eye_min > 0


def test_every_judge_row_has_verdict():
    p = P.get("sdio")
    m = {"z_mean": 100.0, "s11_db": -20.0, "il_nyq_db": 1.0, "eye": 0.9, "eye_width_ui": 0.8}
    rows = P.judge(p, m, False)
    assert rows and all("ok" in r and r["ok"] is not None for r in rows)


def test_bad_board_fails_the_right_items():
    p = P.get("sdio")
    bad = {"z_mean": 79.9, "s11_db": -7.3, "il_nyq_db": 0.07, "eye": 0.987, "eye_width_ui": 0.9}
    rows = {r["item"]: r["ok"] for r in P.judge(p, bad, False)}
    assert rows["阻抗"] is False
    assert rows["回损"] is False
    assert rows["插损"] is True
    good = {"z_mean": 50.0, "s11_db": -20.0, "il_nyq_db": 0.07, "eye": 0.987, "eye_width_ui": 0.9}
    assert all(r["ok"] for r in P.judge(p, good, False))


def test_diff_protocol_does_not_claim_impedance():
    """差分阻抗这个版本测不了，就不该给结论——宁可留空也不要糊弄。"""
    p = P.get("pcie2")
    m = {"z_mean": 80.0, "s11_db": -13.0, "il_nyq_db": 0.5, "eye": 0.95, "eye_width_ui": 0.9}
    rows = {r["item"]: r["ok"] for r in P.judge(p, m, True)}
    assert rows["阻抗"] is None


def test_unknown_key_raises():
    try:
        P.get("no_such_protocol")
    except KeyError:
        return
    raise AssertionError("应当 KeyError")


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
