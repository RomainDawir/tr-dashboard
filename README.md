# tr-portfolio

A local dashboard to analyse your [Trade Republic](https://traderepublic.com) portfolio from your transaction export CSV.

Built with Python, Streamlit, and Yahoo Finance.

![Python](https://img.shields.io/badge/python-3.10+-blue)
![License](https://img.shields.io/badge/license-MIT-green)

## Why?

Trade Republic shows you your positions and P&L — but not much else. This tool gives you what the app doesn't:

- **Net worth at a glance** — investments + cash, broken down
- **Value vs invested capital over time** — one honest curve, shaded green when you're in profit and red when under water, with 1M / 3M / 6M / YTD / 1Y / All period zoom. Sold positions are tracked too, so the line has no fake jumps on rebalancing days
- **Two honest return figures** — MWR (money-weighted, the Trade Republic number) and TWR (time-weighted, your pure market return isolated from deposits)
- **Performance over time** vs MSCI World benchmark (base 100 chart), plus a DCA-vs-lump-sum comparison
- **Risk metrics** — volatility, Sharpe ratio, Sortino ratio, max drawdown, beta, alpha
- **Cash flow history** — deposits vs expenses, monthly investment, dividends/interest, Saveback rewards, fees/taxes, with cumulative totals
- **Diversification** — allocation over time, per-asset risk/return, correlation heatmap
- **Drawdown chart** — visualise the dips

All calculations run locally. Your data never leaves your machine.

## Screenshots

_Coming soon_

## Quick start

You need **Python 3.10 or newer**. Check with `python3 --version`; if it prints
a version number you're good, otherwise install it from [python.org](https://www.python.org/downloads/).

### 1. Export your transactions from Trade Republic

In the Trade Republic app: **Profile → Activity → Export → CSV**

### 2. Get the project

Either clone it with Git…

```bash
git clone https://github.com/YOUR_USERNAME/tr-portfolio.git
cd tr-portfolio
```

…or download the ZIP from GitHub (green **Code** button → **Download ZIP**),
unzip it, and open a terminal in the resulting folder.

### 3. Install the dependencies

A virtual environment keeps this project's packages isolated from the rest of
your system (recommended, but optional):

```bash
python3 -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements.txt
```

Prefer the quick way? Just run `pip install -r requirements.txt` on its own.

### 4. Run

```bash
streamlit run app.py
```

The dashboard opens in your browser at `http://localhost:8501`. Drop your
export into the sidebar uploader — that's it. The file name doesn't matter:
both the English `transactions_export.csv` and the French
`Exportation de transactions.csv` are recognised, and the CSV separator
(`,` or `;`) is detected automatically. (Alternatively, place the file in the
project folder and it loads on startup — the most recent transactions CSV is
picked up.)

## Project structure

```
tr-portfolio/
    app.py                ← Streamlit dashboard (entry point)
    parser.py             ← Read and clean the CSV
    portfolio.py          ← Holdings, cash flow, cash balance, monthly history
    market.py             ← Resolve tickers, fetch prices, FX conversion
    metrics.py            ← MWR, TWR, performance, Sharpe, drawdown, correlation
    theme.py              ← Plotly colour palette and dark template
    ticker_map.py         ← ISIN → Yahoo Finance ticker database
    audit.py              ← Independent cross-check of every displayed number
    requirements.txt      ← Python dependencies
    README.md
```

## Ticker resolution

The tool automatically converts ISINs from the CSV to Yahoo Finance tickers using a three-step strategy:

1. **Local database** (`ticker_map.py`) — covers 130+ common European ETFs and stocks
2. **Yahoo Finance search by ISIN** — fallback for unlisted ISINs
3. **Yahoo Finance search by name** — last resort with cleaned-up name

If an asset is not found, the tool will tell you exactly what to do:

```
✗ My Obscure ETF (IE00BXXX1234) → not found
  → Add "IE00BXXX1234": "TICKER" to ticker_map.py
```

To find the right ticker, search your ISIN on [finance.yahoo.com](https://finance.yahoo.com).

## Metrics explained

| Metric | What it means |
|--------|--------------|
| MWR | Money-Weighted Return — the number Trade Republic shows you: capital gain ÷ net invested. Sensitive to when you put money in |
| TWR | Time-Weighted Return — your portfolio's pure market return, unaffected by deposits/withdrawals |
| Volatility | Annualised standard deviation of daily returns — how much the portfolio swings |
| Sharpe ratio | Risk-adjusted return: (return - risk-free rate) / volatility. Higher is better, >1 is good |
| Sortino ratio | Like Sharpe, but only penalises downside volatility. Higher is better |
| Max drawdown | Largest peak-to-trough decline — the worst dip you experienced |
| Beta | How much the portfolio moves with the benchmark. 1 = moves in lockstep, <1 = calmer |
| Alpha | Return earned above what beta alone would predict — the value added vs the benchmark |

## Limitations

- **Cash balance**: computed from the full transaction history, so it's only accurate if your export covers the account since it was opened. A partial export understates or overstates the cash figure (and therefore net worth).
- **Price source**: Yahoo Finance is free but not always reliable — a resolved ISIN can point to the wrong security, or a day can come back as a bad tick. As a safety net, each ticker's price is cross-checked against the price you actually paid (from the CSV): a position whose price doesn't match is **excluded and flagged** rather than shown with a wrong value, and a single aberrant daily move can't blow up the time-weighted return. An unusual asset may still need its ISIN added to `ticker_map.py`.
- **Currencies**: foreign-currency prices (USD, GBP, HKD, …) are converted to EUR, including **pence quotes (GBp/GBX, common on the London exchange)** which are correctly scaled — a frequent source of ×100 errors in other tools. Slight FX discrepancies with Trade Republic are normal (different rate sources/timing).
- **Mergers & splits**: fund mergers / share consolidations are handled automatically, but only if Trade Republic records them as a `MERGER` transaction. A plain stock split not exported as a transaction isn't reconstructed.
- **Saveback**: card-cashback rewards (`BENEFITS_SAVEBACK`) are cash credits — already counted in your cash balance and net worth, and shown as a reward line in the Cash flow tab. They aren't double-counted as capital you invested.
- **Not financial advice**: This is a personal analysis tool. Don't make investment decisions based solely on these metrics.

## Contributing

Found a bug? Missing an ISIN in `ticker_map.py`? Open an issue or a PR.

The easiest way to contribute is to add ISINs to `ticker_map.py` — the more we cover, the fewer users need to configure manually.

## License

MIT
