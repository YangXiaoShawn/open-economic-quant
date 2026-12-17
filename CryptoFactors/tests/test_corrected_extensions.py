"""Offline checks for the corrected-cost extension rerun. Synthetic panels only."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
CORE = ROOT.parent / "packages" / "oeq-core" / "src"
sys.path.insert(0, str(CORE))
sys.path.insert(0, str(ROOT / "src"))

import crypto_factors.backtest as backtest  # noqa: E402
from crypto_factors.costs import cost_from_traded, leg_traded_notional  # noqa: E402
from crypto_factors.rerun_corrected_extensions import (  # noqa: E402
    BASKET_COST_BPS,
    GATE_LEVEL,
    GATE_SCALE,
    PUBLICATION_DATE,
    align_overlay,
    basket_book,
    books_by_gap,
    contiguous_starts,
    frozen_overlay,
    sweep_rows,
)


class TestOverlayRecipe(unittest.TestCase):
    def test_gate_constants_match_the_published_recipe(self) -> None:
        self.assertEqual(GATE_LEVEL, -0.015)
        self.assertEqual(GATE_SCALE, 0.25)

    def test_gaps_after_the_first_real_day_are_dropped_and_the_prefix_is_zero(self) -> None:
        index = pd.date_range("2024-06-03", periods=6, freq="D", tz="UTC")
        published = pd.DatetimeIndex(index[:4])
        returns = pd.DataFrame(
            {
                "低价位振幅": [0.01, 0.01, None, 0.01, 0.01, 0.01],
                "资金费率": [None, None, 0.02, 0.02, 0.02, 0.02],
                "散户多空比": [0.0, 0.0, 0.0, None, 0.0, 0.0],
            },
            index=index,
        )
        aligned, dropped = align_overlay(returns, published)
        self.assertGreater(dropped, 0)
        self.assertNotIn(index[3], aligned.index)
        self.assertEqual(float(aligned.loc[index[0], "资金费率"]), 0.0)
        self.assertAlmostEqual(float(aligned.loc[index[0], "低价位振幅"]), 0.01)

    def test_funding_squeeze_scales_only_that_sleeve(self) -> None:
        index = pd.date_range("2024-06-01", periods=21, freq="D", tz="UTC")
        history = [-0.004] * 20 + [0.02]
        flat = [-0.004] * 20 + [0.0]
        frame = pd.DataFrame({"低价位振幅": flat, "资金费率": history, "散户多空比": flat}, index=index)
        gated, _turnover = frozen_overlay(frame)["inv_vol_funding_squeeze_gated"]
        gross = (1.0 / 9.0) * 0.02
        traded = (4.0 / 9.0) * 2.0
        expected = gross - cost_from_traded(traded, 5.0)
        self.assertAlmostEqual(float(gated.iloc[20]), expected, places=10)


class TestBasketsAndGaps(unittest.TestCase):
    def test_basket_cost_matches_traded_notional(self) -> None:
        days = pd.date_range("2026-06-01", periods=8, freq="D", tz="UTC")
        rows = []
        for index, day in enumerate(days):
            high = {"A", "B"} if index < 7 else {"C", "D"}
            for symbol in ("A", "B", "C", "D"):
                rows.append(
                    {
                        "day": day,
                        "sym": symbol,
                        "SCORE": 2.0 if symbol in high else 0.0,
                        "fwd_ret": 0.01 if symbol in {"A", "B"} else -0.01,
                    }
                )
        gross, traded = basket_book(pd.DataFrame(rows), top_k=2, rebalance=7, cost_bps=BASKET_COST_BPS)
        first = cost_from_traded(leg_traded_notional(set(), {"A", "B"}), BASKET_COST_BPS)
        second = cost_from_traded(leg_traded_notional({"A", "B"}, {"C", "D"}), BASKET_COST_BPS)
        self.assertAlmostEqual(float(gross.iloc[0]), 0.01 - first)
        self.assertAlmostEqual(float(traded.iloc[0]), leg_traded_notional(set(), {"A", "B"}))
        self.assertAlmostEqual(float(gross.iloc[7]), -0.01 - second)
        self.assertEqual(float(traded.iloc[1:7].sum()), 0.0)

    def test_a_hole_resets_holdings(self) -> None:
        days = list(pd.date_range("2024-06-01", periods=5, freq="D", tz="UTC"))
        days += list(pd.date_range("2024-07-01", periods=5, freq="D", tz="UTC"))
        rows = []
        for day in days:
            for index, symbol in enumerate([f"S{item:02d}" for item in range(10)]):
                rows.append({"day": day, "sym": symbol, "sig": float(index), "fwd_ret": 0.001 * index})
        books = books_by_gap(pd.DataFrame(rows), "sig", 1, gap=3)
        self.assertEqual(len(books), 2)
        self.assertAlmostEqual(float(books[0].iloc[0]["traded"]), float(books[1].iloc[0]["traded"]))
        self.assertAlmostEqual(float(books[1].iloc[0]["traded"]), 2.0)

    def test_contiguous_starts_follow_a_multi_day_hole(self) -> None:
        days = pd.DatetimeIndex(["2026-06-01", "2026-06-02", "2026-06-20"])
        starts = contiguous_starts(pd.to_datetime(days, utc=True))
        self.assertEqual([item.strftime("%Y-%m-%d") for item in starts], ["2026-06-01", "2026-06-20"])


class TestSweepRestore(unittest.TestCase):
    def test_quantile_is_restored_and_the_default_is_not_reselected(self) -> None:
        days = pd.date_range("2024-01-01", periods=12, freq="D", tz="UTC")
        rows = []
        for day in days:
            for index, symbol in enumerate([f"S{item:02d}" for item in range(10)]):
                rows.append(
                    {
                        "day": day,
                        "sym": symbol,
                        "close": 100.0 + index,
                        "REV_hi": float(index),
                        "AMP_lo": float(index),
                        "OFI_big": float(index),
                        "REV_hi_f": float(index),
                        "AMP_lo_f": float(index),
                        "MOM_f": float(index),
                        "OFIbig_f": float(index),
                        "FUND_f": float(index),
                        "GLS_f": float(index),
                        "fwd_ret": 0.001 * (index - 4),
                    }
                )
        backtest.QUANTILE = 3
        try:
            swept, missing = sweep_rows(pd.DataFrame(rows))
        finally:
            self.assertEqual(backtest.QUANTILE, 3)
            backtest.QUANTILE = 5
        self.assertEqual(missing, [])
        defaults = [row for row in swept if row["published_default"]]
        self.assertTrue(defaults)
        self.assertTrue(all(row["value"] in {5} for row in defaults))
        self.assertIn(PUBLICATION_DATE, "2026-06-19")

    def test_smoothing_grid_stays_on_the_published_quantile(self) -> None:
        from crypto_factors.backtest_perp import pool_panel
        from crypto_factors.oos_validate import resmooth
        from crypto_factors.rerun_corrected_costs import publication_panel

        days = pd.date_range("2024-01-01", periods=8, freq="D", tz="UTC")
        rows = []
        for step, day in enumerate(days):
            for index in range(20):
                growth = 1.0 + 0.002 * (index - 10)
                rows.append(
                    {
                        "day": day,
                        "sym": f"S{index:02d}",
                        "close": 100.0 * (growth**step),
                        "REV_hi": float(index),
                        "REV_hi_f": float(index),
                    }
                )
        panel = pd.DataFrame(rows)
        backtest.QUANTILE = 10
        try:
            swept, missing = sweep_rows(panel)
            self.assertEqual(backtest.QUANTILE, 10)
        finally:
            backtest.QUANTILE = 5
        self.assertFalse(any(item.startswith("Ideal reversal") for item in missing))
        smooth = next(
            row
            for row in swept
            if row["factor"] == "Ideal reversal" and row["axis"] == "smoothing_window" and row["value"] == 5
        )
        smoothed = resmooth(publication_panel(panel), "REV_hi", 5, "sum")
        pooled = pool_panel(smoothed, "wide")
        backtest.QUANTILE = 5
        at_default = backtest.metrics(backtest.backtest_factor(pooled, "_tmp", -1)["ls"].to_numpy(float))
        backtest.QUANTILE = 10
        at_leaked = backtest.metrics(backtest.backtest_factor(pooled, "_tmp", -1)["ls"].to_numpy(float))
        backtest.QUANTILE = 5
        self.assertIsNotNone(at_default)
        self.assertIsNotNone(at_leaked)
        self.assertAlmostEqual(smooth["sharpe"], at_default["sharpe"])
        self.assertNotAlmostEqual(smooth["sharpe"], at_leaked["sharpe"])


if __name__ == "__main__":
    unittest.main()
