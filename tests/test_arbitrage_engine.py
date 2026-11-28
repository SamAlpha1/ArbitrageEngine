import math
import unittest

from arbitrage_engine import find_opportunities


class FindOpportunitiesTests(unittest.TestCase):

    def test_finite_env_float_rejects_malformed_and_non_finite_values(self):
        import os
        from unittest.mock import patch
        from arbitrage_engine import finite_env_float
        for raw in ("bad", "NaN", "Infinity", "-Infinity"):
            with patch.dict(os.environ, {"TEST_NUMBER": raw}):
                with self.subTest(raw=raw), self.assertRaisesRegex(SystemExit, "TEST_NUMBER"):
                    finite_env_float("TEST_NUMBER", "1")

    def test_finite_env_float_accepts_valid_value(self):
        import os
        from unittest.mock import patch
        from arbitrage_engine import finite_env_float
        with patch.dict(os.environ, {"TEST_NUMBER": "0.25"}):
            self.assertEqual(finite_env_float("TEST_NUMBER", "1"), 0.25)

    def test_load_tickers_skips_non_callable_exchange_attributes(self):
        from types import SimpleNamespace
        from unittest.mock import patch
        from arbitrage_engine import load_tickers
        with patch("arbitrage_engine.ccxt", SimpleNamespace(not_an_exchange={})):
            self.assertEqual(load_tickers(["not_an_exchange"], "BTC/USDT"), {})

    def test_load_tickers_handles_exchange_constructor_failure(self):
        from types import SimpleNamespace
        from unittest.mock import patch
        from arbitrage_engine import load_tickers
        def broken_constructor(_config):
            raise RuntimeError("constructor failed")
        with patch("arbitrage_engine.ccxt", SimpleNamespace(broken=broken_constructor)):
            self.assertEqual(load_tickers(["broken"], "BTC/USDT"), {})

    def test_rejects_boolean_or_non_numeric_fee_and_threshold(self):
        for fee in (True, "0.1", None):
            with self.subTest(fee=fee), self.assertRaises(ValueError):
                find_opportunities("BTC/USDT", {}, fee, 0)
        for threshold in (True, "0.1", None):
            with self.subTest(threshold=threshold), self.assertRaises(ValueError):
                find_opportunities("BTC/USDT", {}, 0.1, threshold)

    def test_rejects_invalid_symbol_and_ticker_container(self):
        with self.assertRaisesRegex(ValueError, "symbol"):
            find_opportunities(" ", {}, 0.1, 0)
        with self.assertRaisesRegex(ValueError, "tickers"):
            find_opportunities("BTC/USDT", [], 0.1, 0)

    def test_ignores_empty_exchange_names(self):
        results = find_opportunities(
            "BTC/USDT",
            {"": {"bid": 110, "ask": 111}, "buy": {"bid": 99, "ask": 100}, "sell": {"bid": 102, "ask": 103}},
            0.1,
            0,
        )
        self.assertTrue(all(x.buy_exchange and x.sell_exchange for x in results))

    def test_ranks_net_edge_after_two_sided_fees(self):
        tickers = {
            "buy": {"bid": 99.0, "ask": 100.0},
            "sell": {"bid": 102.0, "ask": 103.0},
            "better_sell": {"bid": 104.0, "ask": 105.0},
        }
        results = find_opportunities("ETH/USDT", tickers, fee_pct=0.1, min_net_pct=0)
        self.assertEqual(results[0].sell_exchange, "better_sell")
        self.assertAlmostEqual(results[0].estimated_net_edge_pct, 3.8)

    def test_ignores_malformed_and_non_finite_tickers(self):
        tickers = {
            "buy": {"bid": 99, "ask": 100},
            "bad": {"bid": math.nan, "ask": 101},
            "missing": {"bid": 110},
            "not_a_mapping": None,
            "sell": {"bid": 102, "ask": 103},
        }
        results = find_opportunities("BTC/USDT", tickers, 0.1, 0)
        self.assertTrue(all(x.buy_exchange != "bad" and x.sell_exchange != "bad" for x in results))
        self.assertTrue(all(x.buy_exchange != "missing" and x.sell_exchange != "missing" for x in results))

    def test_rejects_negative_or_non_finite_fees(self):
        for fee in (-0.1, math.nan, math.inf, 100):
            with self.subTest(fee=fee), self.assertRaises(ValueError):
                find_opportunities("BTC/USDT", {}, fee, 0)

    def test_rejects_negative_or_non_finite_threshold(self):
        for threshold in (-0.1, math.nan, math.inf):
            with self.subTest(threshold=threshold), self.assertRaises(ValueError):
                find_opportunities("BTC/USDT", {}, 0.1, threshold)

    def test_ignores_crossed_or_inverted_market_quotes(self):
        tickers = {
            "valid_buy": {"bid": 99.0, "ask": 100.0},
            "crossed": {"bid": 120.0, "ask": 110.0},
            "valid_sell": {"bid": 102.0, "ask": 103.0},
        }
        results = find_opportunities("BTC/USDT", tickers, 0.1, 0)
        self.assertTrue(results)
        self.assertTrue(all(x.buy_exchange != "crossed" and x.sell_exchange != "crossed" for x in results))

    def test_no_opportunity_when_spread_does_not_cover_fees(self):
        tickers = {"a": {"bid": 100.0, "ask": 100.0}, "b": {"bid": 100.1, "ask": 100.1}}
        self.assertEqual(find_opportunities("BTC/USDT", tickers, 0.1, 0), [])


    def test_per_exchange_fees_are_used_for_net_edge(self):
        tickers = {
            "low_fee_buy": {"bid": 99.0, "ask": 100.0},
            "high_fee_sell": {"bid": 103.0, "ask": 104.0},
        }
        results = find_opportunities(
            "BTC/USDT", tickers, fee_pct=0.1, min_net_pct=0,
            fee_by_exchange={"low_fee_buy": 0.05, "high_fee_sell": 0.25},
        )
        opportunity = next(x for x in results if x.buy_exchange == "low_fee_buy")
        self.assertAlmostEqual(opportunity.buy_fee_pct, 0.05)
        self.assertAlmostEqual(opportunity.sell_fee_pct, 0.25)
        self.assertAlmostEqual(opportunity.estimated_net_edge_pct, 2.7)

    def test_per_exchange_fee_overrides_are_validated(self):
        from arbitrage_engine import parse_exchange_fees
        for fees in ("not-a-mapping", "exchange=NaN", "exchange=100",
                     "exchange=-0.1", "exchange=0.1,exchange=0.2", "=0.1"):
            with self.subTest(fees=fees), self.assertRaises(ValueError):
                parse_exchange_fees(fees)

    def test_per_exchange_fee_parser_accepts_valid_overrides(self):
        from arbitrage_engine import parse_exchange_fees
        self.assertEqual(parse_exchange_fees("kraken=0.26, okx=0.10"),
                         {"kraken": 0.26, "okx": 0.10})

if __name__ == "__main__":
    unittest.main()
