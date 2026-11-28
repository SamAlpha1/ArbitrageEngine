# ArbitrageEngine

A lightweight cross-exchange arbitrage scanner written in Python.

## Features
- Pulls public spot tickers through `ccxt`
- Compares bid/ask spreads across configured exchanges
- Estimates net edge after configurable two-sided trading fees, with optional per-exchange fee overrides
- Rejects malformed/non-finite and crossed bid/ask markets, plus invalid fee/threshold configuration
- Dry-run only: no order placement or private API keys required
- JSON output option for automation

## Quick start
```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
python arbitrage_engine.py
```

This project is a research/monitoring tool. It does not guarantee profitable trades and does not place orders. By default, the net-edge estimate subtracts `ESTIMATED_FEE_PCT` for both sides. Set `EXCHANGE_FEES_PCT=kraken=0.26,okx=0.10` to override the fee estimate for specific venues; unspecified venues use the global fallback. The estimate does not model order-book depth, slippage, withdrawal/transfer costs, funding, latency, or execution risk. Treat every result as a candidate for further validation, not an executable arbitrage signal.

---

## More from SamAlpha1

Before running unfamiliar GitHub or Web3 code, scan the account and its public repositories with **[GitHub Trust Auditor](https://samalpha1.github.io/GitHubTrustAuditor/)**.

Maintained by **[SamAlpha1](https://github.com/SamAlpha1)** · Follow **[@samalpha_ on X](https://x.com/samalpha_)**
