"""Offline checks for the corrected-cost rerun. Synthetic panels only."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from crypto_factors.backtest import metrics
from crypto_factors.rerun_corrected_costs import (
    calendar_split,
    daily_book,
    load_panel,
    publication_panel,
    summarize_factor,
)

class TestPublicationWindow(unittest.TestCase):
    def test_forward_return_stops_inside_the_cutoff(self) -> None:
        panel = pd.DataFrame(
            {
                "day": ["2026-05-30", "2026-05-30", "2026-05-31", "2026-05-31", "2026-06-01", "2026-06-01"],
                "sym": ["AAA", "BBB", "AAA", "BBB", "AAA", "BBB"],
                "close": [100.0, 50.0, 110.0, 40.0, 121.0, 40.0],
            }
        )
        cut = publication_panel(panel)
        self.assertNotIn("2026-06-01", set(cut["day"]))
        may30 = cut[cut["day"] == "2026-05-30"].set_index("sym")
        self.assertAlmostEqual(float(may30.loc["AAA", "fwd_ret"]), 0.10)
        self.assertTrue(cut.loc[cut["day"] == "2026-05-31", "fwd_ret"].isna().all())

    def test_empty_window_refuses_to_continue(self) -> None:
        panel = pd.DataFrame({"day": ["2026-08-01"], "sym": ["AAA"], "close": [1.0]})
        with self.assertRaises(SystemExit):
            publication_panel(panel)


class TestCorrectedBook(unittest.TestCase):
    def _panel(self, periods: int = 12) -> pd.DataFrame:
        days = pd.date_range("2024-01-01", periods=periods, freq="D")
        symbols = [f"S{index:02d}" for index in range(10)]
        rows = []
        for day in days:
            for index, symbol in enumerate(symbols):
                rows.append(
                    {
                        "day": day,
                        "sym": symbol,
                        "sig": float(index),
                        "fwd_ret": 0.001 * (index - 4),
                    }
                )
        return pd.DataFrame(rows)

    def test_missing_signal_stops(self) -> None:
        frame = pd.DataFrame({"day": ["2024-01-01"], "sym": ["AAA"], "fwd_ret": [0.01]})
        with self.assertRaises(SystemExit):
            daily_book(frame, "FUND_f", -1)

    def test_missing_panel_stops(self) -> None:
        with self.assertRaises(SystemExit):
            load_panel(ROOT / "reports" / "corrected_cost" / "not-a-panel")

    def test_first_day_charges_both_legs_and_later_days_match_when_flat(self) -> None:
        book = daily_book(self._panel(), "sig", 1)
        self.assertEqual(len(book), 12)
        self.assertLess(float(book.loc[0, "corrected_net"]), float(book.loc[0, "old_net"]))
        self.assertAlmostEqual(float(book.loc[1, "corrected_net"]), float(book.loc[1, "old_net"]))
        self.assertGreater(float(book.loc[0, "traded_notional"]), float(book.loc[0, "turnover_old"]))

    def test_summary_uses_the_corrected_sharpe_and_the_calendar_split(self) -> None:
        panel = self._panel(periods=30)
        # Drop the first five days so the book's own midpoint is not the
        # panel calendar midpoint, while both calendar halves stay long enough.
        book = daily_book(panel[panel["day"] >= panel["day"].min() + pd.Timedelta(days=5)], "sig", 1)
        split = calendar_split(panel)
        own_days = pd.to_datetime(book["day"]).sort_values()
        self.assertNotEqual(pd.Timestamp(split), pd.Timestamp(own_days.iloc[len(own_days) // 2]))
        row = summarize_factor(book, "Funding rate", "Perpetual", "big", split)
        for key in ("ann_return", "volatility", "sharpe", "max_drawdown", "turnover"):
            self.assertIn(key, row)
        corrected = metrics(book["corrected_net"].to_numpy())
        self.assertAlmostEqual(row["sharpe"], corrected["sharpe"])
        self.assertGreater(row["sharpe_old_cost"], row["sharpe"])
        self.assertEqual(row["half_split"], pd.Timestamp(split).strftime("%Y-%m-%d"))


if __name__ == "__main__":
    unittest.main()
