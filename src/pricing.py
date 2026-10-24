import pandas as pd
from scipy.optimize import brentq

# Yields are in percent (6.9365 means 6.9365%), prices per ₹100 face value.


def settlement_date(trade_date):
    # T+1 business day; holidays are ignored.
    return pd.Timestamp(trade_date) + pd.offsets.BDay(1)


def days_30_360(start, end):
    d1 = min(start.day, 30)
    d2 = end.day
    if d1 == 30 and d2 == 31:
        d2 = 30
    return 360 * (end.year - start.year) + 30 * (end.month - start.month) + (d2 - d1)


def coupon_schedule(maturity, settle):
    """Return (last coupon on or before settle, list of coupon dates after settle)."""
    maturity, settle = pd.Timestamp(maturity), pd.Timestamp(settle)
    upcoming = []
    k = 0
    while True:
        date = maturity - pd.DateOffset(months=6 * k)
        if date <= settle:
            return date, upcoming[::-1]
        upcoming.append(date)
        k += 1


def accrued_interest(coupon, maturity, settle):
    last, _ = coupon_schedule(maturity, settle)
    return coupon / 2 * days_30_360(last, pd.Timestamp(settle)) / 180


def cash_flows(coupon, maturity, settle):
    """Return (times in half-years from settle, cash amounts) per ₹100 face value."""
    last, upcoming = coupon_schedule(maturity, settle)
    first = 1 - days_30_360(last, pd.Timestamp(settle)) / 180
    times = [first + i for i in range(len(upcoming))]
    amounts = [coupon / 2] * len(upcoming)
    amounts[-1] += 100
    return times, amounts


def dirty_price(coupon, maturity, settle, ytm):
    times, amounts = cash_flows(coupon, maturity, settle)
    discount = 1 + ytm / 200
    return sum(cf / discount ** t for t, cf in zip(times, amounts))


def clean_price(coupon, maturity, settle, ytm):
    return dirty_price(coupon, maturity, settle, ytm) - accrued_interest(coupon, maturity, settle)


def yield_from_price(coupon, maturity, settle, price):
    return brentq(lambda y: clean_price(coupon, maturity, settle, y) - price, -5, 50)
