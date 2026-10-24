from pricing import cash_flows


def present_values(coupon, maturity, settle, ytm):
    times, amounts = cash_flows(coupon, maturity, settle)
    discount = 1 + ytm / 200
    return times, [cf / discount ** t for t, cf in zip(times, amounts)]


def modified_duration(coupon, maturity, settle, ytm):
    times, pvs = present_values(coupon, maturity, settle, ytm)
    macaulay_years = sum(t * pv for t, pv in zip(times, pvs)) / sum(pvs) / 2
    return macaulay_years / (1 + ytm / 200)


def convexity(coupon, maturity, settle, ytm):
    # Times are in half-years, so divide by 4 to get years squared.
    times, pvs = present_values(coupon, maturity, settle, ytm)
    discount = 1 + ytm / 200
    return sum(t * (t + 1) * pv for t, pv in zip(times, pvs)) / sum(pvs) / discount ** 2 / 4


def dv01_per_100(duration, dirty_price):
    return duration * dirty_price * 0.0001
