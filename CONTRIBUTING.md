# Contributing

ArbitrageEngine is an educational opportunity-analysis tool, not an execution or profitability guarantee.

## Correctness requirements

- Keep fee, spread, and minimum-profit calculations explicit and testable.
- Use decimal-safe arithmetic for monetary values; avoid binary floating-point for financial decisions.
- Reject non-finite, negative, or structurally invalid market inputs.
- Treat crossed or inverted books as invalid data, not as opportunities.
- Add deterministic tests for edge cases and boundary conditions.
- Do not add live order execution or custody of funds without a separately reviewed design.

## Local checks

Run the repository's complete test suite before submitting. Include the exact command and result in your pull request. Tests should not depend on live exchange APIs or real credentials.

## Pull requests

Explain the market-data assumptions, fee model, slippage limitations, and tests. Do not claim an opportunity is executable or profitable unless execution costs, liquidity, transfer delays, and venue constraints have actually been modeled.

Never commit API keys, private keys, wallet seed phrases, or account data. Use [SECURITY.md](SECURITY.md) for sensitive reports.
