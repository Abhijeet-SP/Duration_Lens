# G-Sec Portfolio Analyzer

A minimal, clean analyzer for Indian Government Securities portfolios.

**Pick a date. Pick a portfolio. See the numbers.**

---

## What it does

| Output | Detail |
|---|---|
| **Portfolio value** | Total market value + accrued cash (₹ Cr) |
| **Daily P&L** | Mark-to-market vs previous day |
| **Cumulative P&L** | Since portfolio inception |
| **Modified duration** | Portfolio-weighted average |
| **DV01** | ₹ lakh per basis point |
| **Bond-level table** | Face value, clean price, market value, daily P&L, cum P&L, duration, YTM, YTM Δ |
| **Scenario P&L** | Full repricing under parallel shocks: −50 / −25 / +25 / +50 bps |

No charts. No curve fitting. Just the numbers.

---

## Pricing methodology

- **Prices**: sourced from CCIL trade data (real G-Sec market prices)
- **Carry-forward**: if a bond did not trade on the selected date, the last available price is used (flagged as stale)
- **Dirty price**: clean price + accrued interest (30/360 day count, semi-annual coupons)
- **Duration**: Modified duration via full DCF discounting at YTM
- **Scenario P&L**: full repricing at shifted YTM (not a duration approximation)

---

## Quick start

```bash
# 1. Install dependencies
pip install -r requirements.txt

# 2. (First time only) Build portfolio.csv + clients.csv
python src/portfolio.py

# 3. Run the Streamlit app
streamlit run app.py

# 4. Or get a terminal snapshot (latest date)
python snapshot.py

# 5. Snapshot for a specific date
python snapshot.py --date 2026-09-30
```

---

## Project structure

```
gsec-portfolio/
├── src/
│   ├── pricing.py        # Bond math: dirty price, accrued interest, YTM
│   ├── risk.py           # Duration, convexity, DV01
│   ├── portfolio.py      # Holdings valuation engine
│   ├── scenarios.py      # Parallel yield shock P&L
│   └── clean_data.py     # One-time data cleaning from raw CSVs
├── data/
│   ├── clean/
│   │   ├── daily_prices.csv       # ISIN × date prices (CCIL-sourced)
│   │   └── security_master.csv    # ISIN metadata (coupon, maturity)
│   ├── clients.csv                # Portfolio definitions
│   └── portfolio.csv              # Holdings (ISIN, face value, buy date)
├── app.py                # Streamlit app
├── snapshot.py           # Terminal snapshot script
├── requirements.txt
└── README.md
```

---

## Data

- **Prices**: real CCIL trade data (Jan–Oct 2026)
- **Holdings**: synthetic (demo portfolios across 5 client types)
- To use your own holdings: edit `HOLDINGS` in `src/portfolio.py` and re-run `python src/portfolio.py`

---

## Dependencies

```
streamlit
pandas
numpy
scipy       # for YTM solver (brentq)
```
