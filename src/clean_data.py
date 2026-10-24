import pandas as pd

RAW = "data/raw"
CLEAN = "data/clean"
CCIL_FILES = ["ccil_trades_jan_june_2026.csv", "ccil_trades_jun_oct.csv"]
GS_NAME = r"^\d+\.\d+% GS \d{4}$" # regex pattern for 07.86% GS 2024


def to_iso(dates):
    return pd.to_datetime(dates.str.strip(), format="%d-%b-%Y").dt.strftime("%Y-%m-%d")


def clean_security_master():
    df = pd.read_csv(f"{RAW}/rbi_gsec_outstanding.csv", header=2, dtype=str)
    df.columns = df.columns.str.strip()
    df = df.dropna(subset=["ISIN"])
    df["Nomenclature"] = df["Nomenclature"].str.strip()

    keep = df["Nomenclature"].str.match(GS_NAME)
    print(f"Dropped {(~keep).sum()} bonds not in 'xx.xx% GS YYYY' format:")
    print(df.loc[~keep, ["ISIN", "Nomenclature"]].to_string(index=False))
    df = df[keep]

    master = pd.DataFrame({
        "isin": df["ISIN"].str.strip(),
        "name": df["Nomenclature"],
        "coupon": df["Nomenclature"].str.extract(r"^([\d.]+)%")[0].astype(float),
        "issue_date": to_iso(df["Date of issue"]),
        "maturity_date": to_iso(df["Date of maturity"]),
        "outstanding_cr": df["Outstanding Stock (₹ Crore)#"].str.replace(",", "").str.strip().astype(float),
    })
    master.to_csv(f"{CLEAN}/security_master.csv", index=False)
    print(f"Saved {len(master)} bonds to {CLEAN}/security_master.csv")
    return master


def read_ccil():
    # Files overlap on boundary dates; take each date from the first file that has it.
    frames = []
    seen_dates = set()
    for name in CCIL_FILES:
        df = pd.read_csv(f"{RAW}/{name}")
        overlap = df["Trade"].isin(seen_dates)
        print(f"{name}: {len(df)} trades, skipped {overlap.sum()} on dates already loaded")
        df = df[~overlap]
        seen_dates |= set(df["Trade"])
        frames.append(df)
    return pd.concat(frames, ignore_index=True)


def clean_trades(master):
    df = read_ccil()
    print(f"CCIL trades loaded: {len(df)}")

    in_master = df["ISIN"].isin(set(master["isin"]))
    print(f"Dropped {(~in_master).sum()} trades with ISIN not in security master")
    df = df[in_master]

    nrml = df["Trade Indicator"] == "NRML"
    print(f"Dropped {(~nrml).sum()} trades with Trade Indicator != NRML")
    df = df[nrml]

    # Pre-issue "NI GOVT. STOCK" trades carry the yield in the price column and ytm = 0.
    zero_ytm = df["YTM/Yield"] == 0
    print(f"Dropped {zero_ytm.sum()} trades with YTM = 0:")
    summary = df[zero_ytm].groupby(["ISIN", "Security Description"]).agg(
        trades=("Trade", "size"),
        days=("Trade", "nunique"),
        min_price=("Trade Price", "min"),
        max_price=("Trade Price", "max"),
    )
    print(summary.to_string())
    df = df[~zero_ytm]

    trades = pd.DataFrame({
        "trade_date": pd.to_datetime(df["Trade"], format="%d-%m-%Y").dt.strftime("%Y-%m-%d"),
        "trade_time": df["Trade Time"],
        "isin": df["ISIN"],
        "face_value": df["Face Value"],
        "price": df["Trade Price"],
        "ytm": df["YTM/Yield"],
    })
    trades = trades.sort_values(["trade_date", "trade_time", "isin"])
    trades.to_csv(f"{CLEAN}/trades.csv", index=False)
    print(f"Saved {len(trades)} trades ({trades['isin'].nunique()} bonds, "
          f"{trades['trade_date'].nunique()} days) to {CLEAN}/trades.csv")
    return trades


def build_daily_prices(trades, master):
    trades = trades.assign(pv=trades["price"] * trades["face_value"], yv=trades["ytm"] * trades["face_value"])
    daily = trades.groupby(["isin", "trade_date"]).agg(
        pv=("pv", "sum"),
        yv=("yv", "sum"),
        face_value_traded=("face_value", "sum"),
        num_trades=("price", "size"),
    ).reset_index()
    daily["price"] = (daily["pv"] / daily["face_value_traded"]).round(4)
    daily["ytm"] = (daily["yv"] / daily["face_value_traded"]).round(4)
    daily = daily.drop(columns=["pv", "yv"])

    # Every bond on every trading day, so untraded days show up as gaps.
    days = sorted(trades["trade_date"].unique())
    grid = pd.MultiIndex.from_product([master["isin"], days], names=["isin", "trade_date"]).to_frame(index=False)
    df = grid.merge(daily, on=["isin", "trade_date"], how="left")

    df["traded"] = df["num_trades"].notna().astype(int)
    df[["face_value_traded", "num_trades"]] = df[["face_value_traded", "num_trades"]].fillna(0)
    df["num_trades"] = df["num_trades"].astype(int)
    df = df.sort_values(["isin", "trade_date"])
    df[["price", "ytm"]] = df.groupby("isin")[["price", "ytm"]].ffill()

    # No price before a bond's first trade, and no rows after it matures.
    df = df.merge(master[["isin", "maturity_date"]], on="isin")
    df = df[df["price"].notna() & (df["trade_date"] < df["maturity_date"])].drop(columns="maturity_date")

    df = df[["isin", "trade_date", "price", "ytm", "face_value_traded", "num_trades", "traded"]]
    df.to_csv(f"{CLEAN}/daily_prices.csv", index=False)
    print(f"Saved {len(df)} rows to {CLEAN}/daily_prices.csv: "
          f"{df['traded'].sum()} traded, {(df['traded'] == 0).sum()} carried forward")
    return df


def build_liquidity(daily, master):
    total_days = daily["trade_date"].nunique()
    liq = daily.groupby("isin").agg(
        first_trade_date=("trade_date", "min"),
        days_available=("trade_date", "size"),
        days_traded=("traded", "sum"),
        num_trades=("num_trades", "sum"),
        face_value_traded=("face_value_traded", "sum"),
    ).reset_index()
    liq["pct_all_days"] = (100 * liq["days_traded"] / total_days).round(1)
    liq["pct_since_first_trade"] = (100 * liq["days_traded"] / liq["days_available"]).round(1)
    liq["total_face_value_cr"] = (liq["face_value_traded"] / 1e7).round(1)
    liq["avg_trades_per_day"] = (liq["num_trades"] / liq["days_traded"]).round(1)

    liq = liq.merge(master[["isin", "name", "maturity_date"]], on="isin")
    liq = liq[["isin", "name", "maturity_date", "first_trade_date", "days_available", "days_traded",
               "pct_all_days", "pct_since_first_trade", "num_trades", "total_face_value_cr", "avg_trades_per_day"]]
    liq = liq.sort_values(["pct_all_days", "total_face_value_cr"], ascending=False)
    liq.to_csv(f"{CLEAN}/liquidity.csv", index=False)
    print(f"Saved {len(liq)} bonds to {CLEAN}/liquidity.csv (out of {total_days} trading days)")
    return liq


if __name__ == "__main__":
    master = clean_security_master()
    trades = clean_trades(master)
    daily = build_daily_prices(trades, master)
    build_liquidity(daily, master)
