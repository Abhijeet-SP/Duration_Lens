import pandas as pd

from pricing import accrued_interest, coupon_schedule, settlement_date
from risk import convexity, dv01_per_100, modified_duration

CLEAN = "data/clean"
START = "2026-01-05"

CLIENTS = pd.DataFrame([
    ("C1", "Liquid fund",      "2029-2031",          3.3,  3.5,  50),
    ("C2", "Life insurance",   "2053-2065",          12.0, 13.0, 150),
    ("C3", "Pension fund",     "any, leaning long",  8.5,  9.5,  100),
    ("C4", "Barbell",          "2029-2030 + 2052-2065", 7.0, 8.0, 75),
    ("C5", "Bullet",           "2034-2037",          7.0,  8.0,  75),
], columns=["client_id", "client_name", "core_range", "target_duration", "max_duration", "size_cr"])

# (client_id, bond name, holding_type, face value ₹ Cr, buy date)
HOLDINGS = [
    ("C1", "7.10% GS 2029", "core",       14,   START),
    ("C1", "7.04% GS 2029", "core",       14,   START),
    ("C1", "6.01% GS 2030", "core",        8,   START),
    ("C1", "7.02% GS 2031", "core",        6.5, START),
    ("C1", "7.26% GS 2029", "illiquid",    4,   START),
    ("C1", "6.36% GS 2031", "later_buy",   3.5, "2026-02-13"),

    ("C2", "7.30% GS 2053", "core",       30,   START),
    ("C2", "7.24% GS 2055", "core",       35,   START),
    ("C2", "7.34% GS 2064", "core",       30,   START),
    ("C2", "6.90% GS 2065", "core",       30,   START),
    ("C2", "7.09% GS 2074", "off_range",  15,   START),
    ("C2", "7.40% GS 2062", "illiquid",   10,   START),

    ("C3", "6.54% GS 2032", "core",       20,   START),
    ("C3", "7.18% GS 2037", "core",       20,   START),
    ("C3", "6.68% GS 2040", "core",       20,   START),
    ("C3", "7.09% GS 2054", "core",       15,   START),
    ("C3", "7.25% GS 2063", "core",       10,   START),
    ("C3", "9.23% GS 2043", "illiquid",    8,   START),
    ("C3", "7.06% GS 2041", "later_buy",   7,   "2026-07-27"),

    ("C4", "7.04% GS 2029", "core",       16,   START),
    ("C4", "6.01% GS 2030", "core",       12,   START),
    ("C4", "7.36% GS 2052", "core",       15,   START),
    ("C4", "7.24% GS 2055", "core",       17,   START),
    ("C4", "6.48% GS 2035", "off_range",   7,   START),
    ("C4", "7.06% GS 2028", "later_buy",   8,   "2026-01-06"),

    ("C5", "6.79% GS 2034", "core",       10,   START),
    ("C5", "6.33% GS 2035", "core",       12,   START),
    ("C5", "7.54% GS 2036", "core",       14,   START),
    ("C5", "7.41% GS 2036", "core",       14,   START),
    ("C5", "7.18% GS 2037", "core",       13,   START),
    ("C5", "7.26% GS 2032", "off_range",   5,   START),
    ("C5", "6.67% GS 2035", "illiquid",    7,   START),
]


# ---------------------------------------------------------------------------
# Bond analytics (one row per isin × trade_date)
# ---------------------------------------------------------------------------

def bond_analytics(isins, master, daily):
    """Compute duration, convexity, dirty price and coupon events for every
    (isin, trade_date) pair that appears in `daily`."""
    df = daily[daily["isin"].isin(isins)].merge(
        master[["isin", "name", "coupon", "maturity_date"]], on="isin"
    )
    df = df.sort_values(["isin", "trade_date"]).reset_index(drop=True)

    rows = []
    for r in df.itertuples():
        settle = settlement_date(r.trade_date)
        last_coupon, _ = coupon_schedule(r.maturity_date, settle)
        dirty = r.price + accrued_interest(r.coupon, r.maturity_date, settle)
        rows.append((
            last_coupon,
            dirty,
            modified_duration(r.coupon, r.maturity_date, settle, r.ytm),
            convexity(r.coupon, r.maturity_date, settle, r.ytm),
        ))
    df["last_coupon"], df["dirty_price"], df["duration"], df["convexity"] = zip(*rows)

    # Detect coupon payment: settlement crosses a new coupon date
    new_coupon = df["last_coupon"] != df.groupby("isin")["last_coupon"].shift()
    first_row  = df["isin"] != df["isin"].shift()
    df["coupon_paid"] = (df["coupon"] / 2).where(new_coupon & ~first_row, 0.0)
    df["dv01_per_100"] = dv01_per_100(df["duration"], df["dirty_price"])
    return df.drop(columns="last_coupon")


# ---------------------------------------------------------------------------
# Holdings valuation (one row per client × isin × trade_date)
# ---------------------------------------------------------------------------

def value_holdings(portfolio, analytics):
    """Join portfolio positions with daily analytics, then compute P&L."""
    h = portfolio.drop(columns="buy_price").merge(analytics, on="isin")
    h = (h[h["trade_date"] >= h["buy_date"]]
         .sort_values(["client_id", "isin", "trade_date"])
         .reset_index(drop=True))

    on_buy_date  = h["trade_date"] == h["buy_date"]
    by_holding   = h.groupby(["client_id", "isin"])

    h["market_value_cr"] = h["face_value_cr"] * h["dirty_price"] / 100
    h["coupon_cash_cr"]  = (h["face_value_cr"] * h["coupon_paid"] / 100).where(~on_buy_date, 0.0)
    h["daily_pnl_cr"]    = (
        h["market_value_cr"]
        - by_holding["market_value_cr"].shift()
        + h["coupon_cash_cr"]
    ).fillna(0.0)
    h["cum_pnl_cr"]      = h.groupby(["client_id", "isin"])["daily_pnl_cr"].cumsum()
    h["ytm_change_bps"]  = ((h["ytm"] - by_holding["ytm"].shift()) * 100).fillna(0.0)
    h["dv01_rs"]         = h["dv01_per_100"] * h["face_value_cr"] * 1e7 / 100
    h["cost_cr"]         = h["market_value_cr"].where(on_buy_date, 0.0)
    return h


# ---------------------------------------------------------------------------
# Client-level daily summary
# ---------------------------------------------------------------------------

def value_clients(h):
    """Aggregate bond-level rows to one row per (client_id, trade_date)."""
    h = h.assign(
        dur_x_mv  = h["duration"]   * h["market_value_cr"],
        stale_mv  = h["market_value_cr"].where(h["traded"] == 0, 0.0),
    )
    p = h.groupby(["client_id", "trade_date"]).agg(
        holdings        = ("isin", "size"),
        market_value_cr = ("market_value_cr", "sum"),
        coupon_cash_cr  = ("coupon_cash_cr",  "sum"),
        daily_pnl_cr    = ("daily_pnl_cr",    "sum"),
        dv01_rs         = ("dv01_rs",         "sum"),
        cost_cr         = ("cost_cr",         "sum"),
        dur_x_mv        = ("dur_x_mv",        "sum"),
        stale_mv        = ("stale_mv",        "sum"),
    ).reset_index()

    by_client = p.groupby("client_id")
    p["cash_cr"]       = by_client["coupon_cash_cr"].cumsum()
    p["invested_cr"]   = by_client["cost_cr"].cumsum()
    p["cum_pnl_cr"]    = by_client["daily_pnl_cr"].cumsum()
    p["total_value_cr"]= p["market_value_cr"] + p["cash_cr"]
    p["return_pct"]    = 100 * p["cum_pnl_cr"] / p["invested_cr"]
    p["duration"]      = p["dur_x_mv"] / p["market_value_cr"]
    p["stale_pct"]     = 100 * p["stale_mv"] / p["market_value_cr"]

    # Sanity check
    gap = (p["total_value_cr"] - p["invested_cr"] - p["cum_pnl_cr"]).abs().max()
    if gap > 1e-9:
        raise ValueError(f"Value does not reconcile: total - invested - cum P&L = {gap:.6f}")

    return p[[
        "client_id", "trade_date", "holdings",
        "invested_cr", "market_value_cr", "cash_cr", "total_value_cr",
        "daily_pnl_cr", "cum_pnl_cr", "return_pct",
        "duration", "dv01_rs", "stale_pct",
    ]]


# ---------------------------------------------------------------------------
# One-time portfolio setup (run once to produce portfolio.csv + clients.csv)
# ---------------------------------------------------------------------------

def build_portfolio():
    """Read raw data, validate holdings against security master and CCIL prices,
    write data/portfolio.csv and data/clients.csv."""
    from pricing import accrued_interest as ai  # local import to avoid circular on import

    master  = pd.read_csv(f"{CLEAN}/security_master.csv")
    daily   = pd.read_csv(f"{CLEAN}/daily_prices.csv")
    holdings = pd.DataFrame(HOLDINGS, columns=["client_id", "name", "holding_type", "face_value_cr", "buy_date"])

    df = holdings.merge(master[["isin", "name", "coupon", "maturity_date"]], on="name", how="left")
    missing = df[df["isin"].isna()]
    if len(missing):
        raise ValueError(f"Bonds not in security master: {missing['name'].tolist()}")

    traded = daily[daily["traded"] == 1][["isin", "trade_date", "price", "ytm"]]
    df = df.merge(traded, left_on=["isin", "buy_date"], right_on=["isin", "trade_date"], how="left")
    no_trade = df[df["price"].isna()]
    if len(no_trade):
        raise ValueError(f"No CCIL trade on buy date: {no_trade[['client_id', 'name', 'buy_date']].values.tolist()}")

    CLIENTS.to_csv("data/clients.csv", index=False)
    df[["client_id", "isin", "holding_type", "face_value_cr", "buy_date", "price"]].rename(
        columns={"price": "buy_price"}
    ).to_csv("data/portfolio.csv", index=False)
    print(f"Saved {len(CLIENTS)} clients → data/clients.csv")
    print(f"Saved {len(df)} holdings → data/portfolio.csv")


if __name__ == "__main__":
    build_portfolio()

    master    = pd.read_csv(f"{CLEAN}/security_master.csv")
    daily     = pd.read_csv(f"{CLEAN}/daily_prices.csv")
    portfolio = pd.read_csv("data/portfolio.csv")

    analytics = bond_analytics(portfolio["isin"].unique(), master, daily)
    h = value_holdings(portfolio, analytics)
    p = value_clients(h)

    date = p["trade_date"].max()
    print(f"\nSummary on {date}")
    print(p[p["trade_date"] == date]
          [["client_id", "total_value_cr", "daily_pnl_cr", "cum_pnl_cr", "return_pct", "duration"]]
          .round(3).to_string(index=False))
