import numpy as np
import pandas as pd

from pricing import dirty_price, settlement_date

CLEAN = "data/clean"

# Parallel yield shocks only (bps). Applied uniformly across all maturities.
SCENARIOS = {
    "parallel -50": -50,
    "parallel -25": -25,
    "parallel +25": +25,
    "parallel +50": +50,
}


def run_scenarios(holdings, master, date):
    """
    For each bond held on `date`, reprice under each scenario shock and
    return the P&L in ₹ Cr.

    holdings : DataFrame with columns [client_id, isin, name, face_value_cr,
                                        dirty_price, duration, ytm, market_value_cr,
                                        coupon, maturity_date]
               (one row per bond, already filtered to `date`)
    master   : security_master with [isin, coupon, maturity_date] — used only
               if coupon/maturity_date are not already present in holdings.
    date     : str trade date (YYYY-MM-DD)
    """
    # Avoid duplicate columns if holdings already carries coupon/maturity_date
    # (e.g. when called from snapshot.py with the full analytics DataFrame).
    extra_cols = [c for c in ["coupon", "maturity_date"] if c not in holdings.columns]
    if extra_cols:
        h = holdings.merge(master[["isin"] + extra_cols], on="isin")
    else:
        h = holdings.copy()
    settle = settlement_date(date)

    rows = []
    for scenario, shock_bps in SCENARIOS.items():
        dy = shock_bps / 10000          # shock in decimal yield
        for r in h.itertuples():
            new_dirty = dirty_price(r.coupon, r.maturity_date, settle, r.ytm + shock_bps / 100)
            pnl_cr = r.face_value_cr * (new_dirty - r.dirty_price) / 100
            rows.append({
                "scenario": scenario,
                "client_id": r.client_id,
                "isin": r.isin,
                "name": r.name,
                "shock_bps": shock_bps,
                "market_value_cr": r.market_value_cr,
                "pnl_cr": pnl_cr,
                # Duration approximation for reference
                "duration_pnl_cr": -r.market_value_cr * r.duration * dy,
            })

    out = pd.DataFrame(rows)
    out.insert(0, "base_date", date)
    return out


def scenario_summary(results, client_id):
    """Pivot table: bond × scenario → P&L ₹ Cr, with a Total row."""
    c = results[results["client_id"] == client_id]
    pivot = c.pivot_table(index="name", columns="scenario", values="pnl_cr")[list(SCENARIOS)]
    total = pivot.sum().rename("TOTAL")
    return pd.concat([pivot, total.to_frame().T]).round(3)
