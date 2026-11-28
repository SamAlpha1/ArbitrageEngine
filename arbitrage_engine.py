from __future__ import annotations

import json
import math
import os
from dataclasses import dataclass, asdict
from typing import Iterable

import ccxt
from dotenv import load_dotenv

load_dotenv()


@dataclass(frozen=True)
class Opportunity:
    symbol: str
    buy_exchange: str
    sell_exchange: str
    buy_price: float
    sell_price: float
    buy_fee_pct: float
    sell_fee_pct: float
    gross_edge_pct: float
    estimated_net_edge_pct: float


def csv_env(name: str, default: str) -> list[str]:
    return [x.strip() for x in os.getenv(name, default).split(",") if x.strip()]


def finite_env_float(name: str, default: str) -> float:
    raw = os.getenv(name, default)
    try:
        value = float(raw)
    except (TypeError, ValueError) as exc:
        raise SystemExit(f"{name} must be a valid number.") from exc
    if not math.isfinite(value):
        raise SystemExit(f"{name} must be finite.")
    return value


def parse_exchange_fees(raw: str) -> dict[str, float]:
    """Parse per-venue taker fee overrides: exchange=percent,comma-separated."""
    if not isinstance(raw, str):
        raise ValueError("EXCHANGE_FEES_PCT must be a comma-separated string")
    fees: dict[str, float] = {}
    if not raw.strip():
        return fees
    for entry in raw.split(","):
        if "=" not in entry:
            raise ValueError("EXCHANGE_FEES_PCT entries must use exchange=percent")
        name, value = (part.strip() for part in entry.split("=", 1))
        if not name or name in fees:
            raise ValueError("EXCHANGE_FEES_PCT contains an empty or duplicate exchange")
        try:
            fee = float(value)
        except ValueError as exc:
            raise ValueError(f"invalid fee for exchange {name!r}") from exc
        if not math.isfinite(fee) or not 0 <= fee < 100:
            raise ValueError(f"fee for exchange {name!r} must be finite and in [0, 100)")
        fees[name] = fee
    return fees


def load_tickers(exchange_ids: Iterable[str], symbol: str) -> dict[str, dict]:
    out: dict[str, dict] = {}
    for exchange_id in exchange_ids:
        exchange_cls = getattr(ccxt, exchange_id, None)
        if not callable(exchange_cls):
            print(f"warning: unsupported exchange: {exchange_id}")
            continue
        exchange = None
        try:
            exchange = exchange_cls({"enableRateLimit": True, "timeout": 15000})
            ticker = exchange.fetch_ticker(symbol)
            bid = float(ticker.get("bid") or 0)
            ask = float(ticker.get("ask") or 0)
            if math.isfinite(bid) and math.isfinite(ask) and 0 < bid <= ask:
                out[exchange_id] = {"bid": bid, "ask": ask}
            else:
                print(f"warning: {exchange_id}: invalid bid/ask for {symbol}")
        except Exception as exc:
            print(f"warning: {exchange_id}: {exc}")
        finally:
            close = getattr(exchange, "close", None) if exchange is not None else None
            if callable(close):
                try:
                    close()
                except Exception:
                    pass
    return out


def find_opportunities(symbol: str, tickers: dict[str, dict], fee_pct: float, min_net_pct: float, fee_by_exchange: dict[str, float] | None = None) -> list[Opportunity]:
    if not isinstance(symbol, str) or not symbol.strip():
        raise ValueError("symbol must be a non-empty string")
    if isinstance(fee_pct, bool) or not isinstance(fee_pct, (int, float)) or not math.isfinite(fee_pct) or not 0 <= fee_pct < 100:
        raise ValueError("fee_pct must be finite and in [0, 100)")
    if isinstance(min_net_pct, bool) or not isinstance(min_net_pct, (int, float)) or not math.isfinite(min_net_pct) or min_net_pct < 0:
        raise ValueError("min_net_pct must be finite and non-negative")

    if fee_by_exchange is None:
        fee_by_exchange = {}
    if not isinstance(fee_by_exchange, dict):
        raise ValueError("fee_by_exchange must be a mapping")
    for exchange_name, exchange_fee in fee_by_exchange.items():
        if not isinstance(exchange_name, str) or not exchange_name.strip():
            raise ValueError("fee_by_exchange keys must be non-empty exchange names")
        if isinstance(exchange_fee, bool) or not isinstance(exchange_fee, (int, float)) or not math.isfinite(exchange_fee) or not 0 <= exchange_fee < 100:
            raise ValueError(f"fee for {exchange_name!r} must be finite and in [0, 100)")

    if not isinstance(tickers, dict):
        raise ValueError("tickers must be a mapping of exchange names to ticker data")
    valid: dict[str, tuple[float, float]] = {}
    for name, ticker in tickers.items():
        if not isinstance(name, str) or not name.strip():
            continue
        if not isinstance(ticker, dict):
            continue
        try:
            bid, ask = float(ticker["bid"]), float(ticker["ask"])
        except (KeyError, TypeError, ValueError):
            continue
        if math.isfinite(bid) and math.isfinite(ask) and 0 < bid <= ask:
            valid[name] = (bid, ask)

    results: list[Opportunity] = []
    names = list(valid)
    for buy_name in names:
        for sell_name in names:
            if buy_name == sell_name:
                continue
            bid, _ = valid[sell_name]
            _, ask = valid[buy_name]
            if bid <= ask:
                continue
            gross = ((bid - ask) / ask) * 100
            buy_fee = float(fee_by_exchange.get(buy_name, fee_pct))
            sell_fee = float(fee_by_exchange.get(sell_name, fee_pct))
            net = gross - buy_fee - sell_fee
            if net >= min_net_pct:
                results.append(Opportunity(symbol, buy_name, sell_name, ask, bid, buy_fee, sell_fee, gross, net))
    return sorted(results, key=lambda x: x.estimated_net_edge_pct, reverse=True)


def main() -> None:
    exchanges = csv_env("EXCHANGES", "kraken,coinbase,okx")
    symbols = csv_env("SYMBOLS", "BTC/USDT,ETH/USDT")
    fee_pct = finite_env_float("ESTIMATED_FEE_PCT", "0.10")
    min_net_pct = finite_env_float("MIN_NET_EDGE_PCT", "0.20")
    try:
        fee_by_exchange = parse_exchange_fees(os.getenv("EXCHANGE_FEES_PCT", ""))
    except ValueError as exc:
        raise SystemExit(str(exc)) from exc
    if not 0 <= fee_pct < 100:
        raise SystemExit("ESTIMATED_FEE_PCT must be in [0, 100).")
    if min_net_pct < 0:
        raise SystemExit("MIN_NET_EDGE_PCT must be non-negative.")
    if not exchanges or not symbols:
        raise SystemExit("EXCHANGES and SYMBOLS must each contain at least one value.")
    json_output = os.getenv("JSON_OUTPUT", "0") == "1"

    all_results: list[Opportunity] = []
    for symbol in symbols:
        tickers = load_tickers(exchanges, symbol)
        all_results.extend(find_opportunities(symbol, tickers, fee_pct, min_net_pct, fee_by_exchange))

    if json_output:
        print(json.dumps([asdict(x) for x in all_results], indent=2))
        return

    if not all_results:
        print("No qualifying opportunities found.")
        return

    for item in all_results:
        print(
            f"{item.symbol}: buy {item.buy_exchange} @ {item.buy_price:.8f} -> "
            f"sell {item.sell_exchange} @ {item.sell_price:.8f} | "
            f"net≈{item.estimated_net_edge_pct:.3f}%"
        )


if __name__ == "__main__":
    main()
