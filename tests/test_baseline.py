import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tools import baseline as BL  # noqa: E402


def _t(net, length):
    return {"net": net, "x1": 0, "y1": 0, "x2": length, "y2": 0}


def test_pick_prefers_data_over_power():
    b = {"tracks": [_t("GND", 1000), _t("BVIN", 900), _t("USB-EN", 800),
                    _t("PCIE_TX0_P", 50), _t("LPDDR5_DQ0_A", 40)]}
    assert BL._pick_net(b) == "PCIE_TX0_P"


def test_pick_skips_control_and_reset():
    b = {"tracks": [_t("PCIE0_REFCLKN", 90), _t("RESET_MIPI_CSI0", 80),
                    _t("SWCLK", 70), _t("USB_D-", 10)]}
    assert BL._pick_net(b) == "USB_D-"


def test_pick_fallback_uart():
    b = {"tracks": [_t("PWM4", 200), _t("USART1_TX", 50)]}
    assert BL._pick_net(b) == "USART1_TX"


def test_pick_none_without_signal():
    b = {"tracks": [_t("GND", 100), _t("VCC+3.3V", 90)]}
    assert BL._pick_net(b) is None


def test_regressions_thresholds():
    old = {"ddr_fail": "0", "dq_spread_max": "1.0", "stub_max": "0.5",
           "via_risk": "0", "eye_h": "0.80", "eye_w_ui": "0.90",
           "dj_ps": "2.0", "tj_ps": "20.0", "eye_net": "PCIE_TX"}
    same = dict(old)
    assert BL._regressions(same, old) == ([], [])

    worse = dict(old, eye_h="0.77")           # 掉 0.03 > 0.02
    diffs, _ = BL._regressions(worse, old)
    assert any("eye_h" in d for d in diffs)

    noise = dict(old, eye_h="0.79")           # 掉 0.01，不报
    assert BL._regressions(noise, old)[0] == []

    tj = dict(old, tj_ps="21.5")              # 升 1.5ps > 1.0
    assert any("tj_ps" in d for d in BL._regressions(tj, old)[0])

    net = dict(old, eye_net="LPDDR5_DQ0_A")
    assert BL._regressions(net, old)[1]


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
