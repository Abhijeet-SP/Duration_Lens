import sys
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))
from pricing import dirty_price
from risk import convexity, dv01_per_100, modified_duration

SETTLE = pd.Timestamp("2026-01-06")


def test_duration_matches_price_change_for_1bp():
    # Modified duration = % price change for a 1% yield move.
    coupon, maturity, ytm = 6.48, "2035-10-06", 6.642
    up = dirty_price(coupon, maturity, SETTLE, ytm + 0.01)
    down = dirty_price(coupon, maturity, SETTLE, ytm - 0.01)
    numeric = (down - up) / (2 * dirty_price(coupon, maturity, SETTLE, ytm) * 0.0001)
    assert modified_duration(coupon, maturity, SETTLE, ytm) == pytest.approx(numeric, abs=1e-4)


def test_longer_bond_has_higher_duration():
    short = modified_duration(7.04, "2029-06-03", SETTLE, 6.08)
    long = modified_duration(7.24, "2055-08-18", SETTLE, 7.33)
    assert short < long


def test_one_cash_flow_left():
    # Only the final coupon + principal left, 3 months away: Macaulay = 0.25 years.
    md = modified_duration(7.0, "2026-04-06", SETTLE, 7.0)
    assert md == pytest.approx(0.25 / 1.035, abs=1e-9)


def test_convexity_matches_price_curvature():
    coupon, maturity, ytm = 7.24, "2055-08-18", 7.325
    h = 0.01
    p0 = dirty_price(coupon, maturity, SETTLE, ytm)
    up = dirty_price(coupon, maturity, SETTLE, ytm + h)
    down = dirty_price(coupon, maturity, SETTLE, ytm - h)
    numeric = (up + down - 2 * p0) / (p0 * (h / 100) ** 2)
    assert convexity(coupon, maturity, SETTLE, ytm) == pytest.approx(numeric, rel=1e-3)


def test_duration_plus_convexity_predicts_50bp_move():
    coupon, maturity, ytm = 6.90, "2065-04-15", 7.375
    p0 = dirty_price(coupon, maturity, SETTLE, ytm)
    actual = dirty_price(coupon, maturity, SETTLE, ytm + 0.5) / p0 - 1
    md = modified_duration(coupon, maturity, SETTLE, ytm)
    c = convexity(coupon, maturity, SETTLE, ytm)
    predicted = -md * 0.005 + 0.5 * c * 0.005 ** 2
    assert predicted == pytest.approx(actual, abs=5e-4)


def test_dv01_per_100():
    assert dv01_per_100(7.0, 100.0) == pytest.approx(0.07)
