import sys
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))
from pricing import accrued_interest, clean_price, settlement_date, yield_from_price


def test_par_bond_on_coupon_date_prices_at_100():
    settle = pd.Timestamp("2026-08-22")
    assert accrued_interest(7.26, "2036-08-22", settle) == 0
    assert clean_price(7.26, "2036-08-22", settle, 7.26) == pytest.approx(100, abs=1e-9)


def test_price_falls_when_yield_rises():
    settle = pd.Timestamp("2026-10-02")
    low = clean_price(6.36, "2031-02-16", settle, 6.5)
    high = clean_price(6.36, "2031-02-16", settle, 7.0)
    assert high < low


def test_accrued_interest_30_360():
    # Last coupon 16-Aug-2026, settle 2-Oct-2026 = 46 days on 30/360.
    assert accrued_interest(6.36, "2031-02-16", pd.Timestamp("2026-10-02")) == pytest.approx(3.18 * 46 / 180)


def test_settlement_skips_weekend():
    assert settlement_date("2026-10-01") == pd.Timestamp("2026-10-02")
    assert settlement_date("2026-10-02") == pd.Timestamp("2026-10-05")


def test_yield_from_price_round_trip():
    settle = pd.Timestamp("2026-10-02")
    price = clean_price(6.36, "2031-02-16", settle, 6.9365)
    assert yield_from_price(6.36, "2031-02-16", settle, price) == pytest.approx(6.9365, abs=1e-8)


# Real NRML trades from data/raw/ccil_trades_jul_oct_2026.csv
CCIL_TRADES = [
    # trade date, ISIN, coupon, maturity, traded price, traded yield
    ("2026-10-01", "IN0020250141", 6.36, "2031-02-16", 97.85, 6.9365),
    ("2026-09-15", "IN0020260025", 6.94, "2036-05-11", 99.07, 7.0727),
    ("2026-08-05", "IN0020180454", 7.26, "2029-01-14", 102.51, 6.1337),
    ("2026-07-24", "IN0020240142", 7.09, "2074-11-25", 93.50, 7.5964),
    ("2026-09-04", "IN0020250018", 6.90, "2065-04-15", 90.48, 7.6717),
]


@pytest.mark.parametrize("trade_date, isin, coupon, maturity, price, ytm", CCIL_TRADES)
def test_price_matches_ccil_trade(trade_date, isin, coupon, maturity, price, ytm):
    settle = settlement_date(trade_date)
    assert clean_price(coupon, maturity, settle, ytm) == pytest.approx(price, abs=0.02)
