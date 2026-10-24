"""
G-Sec Portfolio Analyzer — Streamlit app
=========================================
Sidebar : pick a trading date + a portfolio (client)
Main    : portfolio metrics → bond-level table → scenario P&L table
"""

import sys

import pandas as pd
import streamlit as st

sys.path.insert(0, "src")
from portfolio import CLIENTS, bond_analytics, value_clients, value_holdings
from scenarios import SCENARIOS, run_scenarios, scenario_summary

# ---------------------------------------------------------------------------
# Page config
# ---------------------------------------------------------------------------
st.set_page_config(page_title="G-Sec Portfolio Analyzer", layout="wide")
st.title("G-Sec Portfolio Analyzer")

# ---------------------------------------------------------------------------
# Data loading (cached)
# ---------------------------------------------------------------------------
CLEAN = "data/clean"


@st.cache_data
def load_data():
    import pandas as pd
    master    = pd.read_csv(f"{CLEAN}/security_master.csv")
    daily     = pd.read_csv(f"{CLEAN}/daily_prices.csv")
    portfolio = pd.read_csv("data/portfolio.csv")
    clients   = pd.read_csv("data/clients.csv")

    analytics = bond_analytics(portfolio["isin"].unique(), master, daily)
    h = value_holdings(portfolio, analytics)
    p = value_clients(h)
    return h, p, portfolio, master, clients


h_all, p_all, portfolio, master, clients = load_data()

# ---------------------------------------------------------------------------
# Sidebar — date + client
# ---------------------------------------------------------------------------
trading_dates = sorted(p_all["trade_date"].unique(), reverse=True)
date = st.sidebar.selectbox("Date", trading_dates)

client_labels = {r.client_id: f"{r.client_id} — {r.client_name}" for r in clients.itertuples()}
client_id     = st.sidebar.selectbox("Portfolio", list(client_labels), format_func=client_labels.get)

st.sidebar.caption("Prices: CCIL trades (real market data). Portfolios: synthetic.")

# ---------------------------------------------------------------------------
# Filter to selected date + client
# ---------------------------------------------------------------------------
now = p_all[(p_all["trade_date"] == date) & (p_all["client_id"] == client_id)]
if now.empty:
    st.warning(f"No data for {client_id} on {date}. The portfolio may not have started yet.")
    st.stop()

now = now.iloc[0]
bonds_today = h_all[(h_all["trade_date"] == date) & (h_all["client_id"] == client_id)].copy()

# ---------------------------------------------------------------------------
# Helper: format ₹ Cr
# ---------------------------------------------------------------------------
def cr(x):
    sign = "−" if x < 0 else ""
    return f"{sign}₹{abs(x):,.2f} Cr"


# ---------------------------------------------------------------------------
# Section 1 — Portfolio metrics
# ---------------------------------------------------------------------------
st.subheader(f"{client_labels[client_id]}  ·  {date}")

c1, c2, c3, c4, c5 = st.columns(5)
c1.metric("Total Value",      cr(now["total_value_cr"]),  f"of which cash {cr(now['cash_cr'])}", delta_color="off")
c2.metric("Daily P&L",        cr(now["daily_pnl_cr"]))
c3.metric("P&L since Jan",    cr(now["cum_pnl_cr"]),      f"{now['return_pct']:+.2f}%")
c4.metric("Duration",         f"{now['duration']:.2f}")
c5.metric("DV01 (₹ lakh/bp)", f"{now['dv01_rs'] / 1e5:,.2f}")

# Stale price warning
if now["stale_pct"] > 0:
    st.warning(f"⚠️  {now['stale_pct']:.1f}% of portfolio by market value is on carried-forward prices (no CCIL trade today).")

# ---------------------------------------------------------------------------
# Section 2 — Bond-level table
# ---------------------------------------------------------------------------
st.subheader("Bond-level breakdown")

bond_cols = {
    "name":            "Bond",
    "holding_type":    "Type",
    "face_value_cr":   "Face Value (₹ Cr)",
    "price":           "Clean Price",
    "market_value_cr": "Market Value (₹ Cr)",
    "daily_pnl_cr":    "Daily P&L (₹ Cr)",
    "cum_pnl_cr":      "Cum P&L (₹ Cr)",
    "duration":        "Duration",
    "ytm":             "YTM (%)",
    "ytm_change_bps":  "YTM Δ (bps)",
}

bond_table = (
    bonds_today[list(bond_cols)]
    .rename(columns=bond_cols)
    .sort_values("Market Value (₹ Cr)", ascending=False)
    .round(3)
    .reset_index(drop=True)
)
st.dataframe(bond_table, hide_index=True, use_container_width=True)

# ---------------------------------------------------------------------------
# Section 3 — Scenario P&L
# ---------------------------------------------------------------------------
st.subheader("Scenario P&L (parallel yield shocks)")
st.caption("Each bond's YTM is shifted by the shock; full repricing is used. P&L in ₹ Cr.")

scenario_results = run_scenarios(bonds_today, master, date)
scen_table = scenario_summary(scenario_results, client_id)
st.dataframe(scen_table, use_container_width=True)
