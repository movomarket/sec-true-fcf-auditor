# SEC True FCF Auditor (`sec-true-fcf-auditor`)

Zero-dependency Python CLI for auditing **Headline Free Cash Flow vs. SBC-Adjusted True Free Cash Flow (ex-SBC)** and **10-Year Reverse DCF Implied Growth** directly from official **SEC EDGAR XBRL** (`10-K` / `10-Q`) filings.

Built and maintained by **[Movo Market](https://movo.market)** — a free, zero-login quantitative terminal and fundamental valuation workbench.

## Why Subtract Stock-Based Compensation (SBC) from Free Cash Flow?

Under US GAAP, Stock-Based Compensation (SBC) is added back as a non-cash line item inside **Operating Cash Flow**. On high-SBC software and tech companies, SBC can consume **20%–60%+** of reported Free Cash Flow—meaning headline P/FCF multiples significantly understate the true economic multiple paid by outside shareholders.

```text
Headline FCF           = Operating Cash Flow (TTM) − Capital Expenditures (TTM)
SBC-Adjusted True FCF  = Headline FCF − Stock-Based Compensation (TTM)
SBC Drag (%)           = SBC ÷ Headline FCF
```

## Quick Start (Python 3.9+, Zero Third-Party Dependencies)

```bash
python3 true_fcf_auditor.py NVDA MSFT META ADBE
```

### Run With 10-Year Reverse DCF Implied Growth

Pass `--ev` (Enterprise Value in `$B`) and `--wacc` to see the exact 10-year CAGR the market is pricing into Headline FCF vs. SBC-Adjusted True FCF:

```bash
python3 true_fcf_auditor.py ADBE --ev 165 --wacc 9.5
```

### JSON Output for Quantitative Pipelines

```bash
python3 true_fcf_auditor.py NVDA GOOGL --json
```

> **Note on SEC EDGAR Rate Limits**: Per SEC fair-access guidelines, pass a descriptive `--user-agent "YourName/1.0 (your@email.com)"` when running batch queries.

## Free Browser Tools & Live SEC Screener (No Login)

Prefer an interactive browser interface with instant presets, live Buy Strike Zones, and 1-click PNG share cards?

- **[Free SBC-Adjusted True FCF Calculator](https://movo.market/tools/true-fcf-calculator)** — Auto-fills live SEC EDGAR 10-K/10-Q filings for US stocks.
- **[Free Reverse DCF Calculator (Headline vs. True FCF)](https://movo.market/tools/reverse-dcf-calculator)** — Solves 10-year implied FCF CAGR in real time.
- **[Live Big Tech SBC Dilution Leaderboard](https://movo.market/guides/big-tech-sbc-dilution-true-fcf-leaderboard)** — Auto-updating SEC EDGAR comparison across US compounders.
- **[45-Stock US SEC Value Desk & Buy Zones](https://movo.market/value)** — Full ROIC, EV/EBIT, CapEx cycle, and free cloud price alerts.
- **[Free Crypto Perp Orderflow & Calculators](https://movo.market/tools)** — Hyperliquid L2 whale walls, position sizing, funding APR, and liquidation safety matrix.

## Disclaimer & License

Released under the **MIT License**. Data is fetched directly from public SEC EDGAR XBRL filings (`data.sec.gov`) for informational and educational research only—not investment advice.
