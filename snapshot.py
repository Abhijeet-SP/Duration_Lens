"""
snapshot.py — Terminal snapshot of all portfolios on the latest trading date.

Usage:
    python snapshot.py
    python snapshot.py --date 2026-09-30
"""

import argparse
import sys

import pandas as pd

sys.path.insert(0, "src")
from portfolio import CLIENTS, bond_analytics, value_clients, value_holdings
from scenarios import SCENARIOS, run_scenarios

CLEAN = "data/clean"


def cr(x):
    sign = "−" if x < 0 else " "
    return f"{sign}₹{abs(x):>9,.2f} Cr"


def run(date=None):
    master    = pd.read_csv(f"{CLEAN}/security_master.csv")
    daily     = pd.read_csv(f"{CLEAN}/daily_prices.csv")
    portfolio = pd.read_csv("data/portfolio.csv")
    clients   = pd.read_csv("data/clients.csv")

    analytics = bond_analytics(portfolio["isin"].unique(), master, daily)
    h_all     = value_holdings(portfolio, analytics)
    p_all     = value_clients(h_all)

    if date is None:
        date = p_all["trade_date"].max()

    p_day = p_all[p_all["trade_date"] == date]
    if p_day.empty:
        print(f"No data for date {date}.")
        return

    print(f"\n{'='*70}")
    print(f"  G-Sec Portfolio Snapshot — {date}")
    print(f"{'='*70}\n")

    # ---------- Client summary ----------
    header = f"{'Client':<25} {'Total Value':>16} {'Daily P&L':>16} {'Cum P&L':>16} {'Return':>8} {'Dur':>6}"
    print(header)
    print("-" * len(header))

    for row in p_day.sort_values("client_id").itertuples():
        info = clients[clients["client_id"] == row.client_id].iloc[0]
        label = f"{row.client_id} {info['client_name']}"
        stale = f"  [{row.stale_pct:.0f}% stale]" if row.stale_pct > 0 else ""
        print(
            f"{label:<25} {cr(row.total_value_cr):>16} {cr(row.daily_pnl_cr):>16}"
            f" {cr(row.cum_pnl_cr):>16} {row.return_pct:>+7.2f}% {row.duration:>5.2f}{stale}"
        )

    # ---------- Bond detail per client ----------
    for client_id in sorted(p_day["client_id"].unique()):
        info  = clients[clients["client_id"] == client_id].iloc[0]
        bonds = h_all[(h_all["client_id"] == client_id) & (h_all["trade_date"] == date)]

        print(f"\n  {client_id} — {info['client_name']}")
        print(f"  {'Bond':<22} {'Face':>8} {'Price':>8} {'Mkt Val':>13} {'Daily P&L':>13} {'Cum P&L':>13} {'Dur':>6} {'YTM':>7} {'ΔYTM':>7}")
        print(f"  {'-'*100}")

        for b in bonds.sort_values("market_value_cr", ascending=False).itertuples():
            traded_flag = "" if b.traded == 1 else "*"
            print(
                f"  {b.name:<22} {b.face_value_cr:>7.1f}  {b.price:>7.3f}"
                f" {cr(b.market_value_cr):>13} {cr(b.daily_pnl_cr):>13} {cr(b.cum_pnl_cr):>13}"
                f" {b.duration:>5.2f}  {b.ytm:>6.3f}% {b.ytm_change_bps:>+6.1f}bp{traded_flag}"
            )

        # Scenario P&L for this client
        scen_results = run_scenarios(bonds, master, date)
        scen_totals  = (
            scen_results.groupby("scenario")["pnl_cr"]
            .sum()
            .reindex(list(SCENARIOS))
        )
        print(f"\n  Scenarios ({date}):")
        for scenario, pnl in scen_totals.items():
            bar_len = int(abs(pnl) * 2)
            bar = ("▼" if pnl < 0 else "▲") * min(bar_len, 30)
            print(f"    {scenario:<18}  {cr(pnl):>13}  {bar}")

    print(f"\n  * = carried-forward price (no CCIL trade on {date})\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="G-Sec Portfolio Snapshot")
    parser.add_argument("--date", default=None, help="Trade date (YYYY-MM-DD). Defaults to latest.")
    args = parser.parse_args()
    run(args.date)
