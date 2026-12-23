"""Offline unit tests for the Polymarket Data API v2 cross-sectional factor evaluator."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from polymarket_factors.update_live_clob_panel import evaluate_live_panel  # noqa: E402


class TestUpdateLiveClobPanel(unittest.TestCase):
    def test_evaluate_live_panel_offline_enforces_artifact_guards(self) -> None:
        rng = np.random.default_rng(20261222)
        dates = pd.date_range("2026-06-01", periods=140, freq="D", tz="UTC")
        mids = [f"M{idx:02d}" for idx in range(24)]
        paths = 0.5 + np.cumsum(rng.normal(0.0, 0.015, size=(len(dates), len(mids))), axis=0)
        paths = np.clip(paths, 0.08, 0.92)
        prices = pd.DataFrame(paths, index=dates, columns=mids)
        meta = pd.DataFrame(
            {
                "market_id": mids,
                "closed": [idx % 4 == 0 for idx in range(len(mids))],
                "est_daily_vol_usd": [5000.0 + 500.0 * idx for idx in range(len(mids))],
                "close_ts": [dates[-1] + pd.Timedelta(days=30) for _ in mids],
            }
        ).set_index("market_id")

        df_fac, df_cap, summary = evaluate_live_panel(prices, meta, step=5, fwd=5, min_xs=10)
        self.assertEqual(len(df_fac), 7)
        self.assertEqual(len(df_cap), 6)
        self.assertGreater(summary["evaluation_periods"], 15)
        self.assertGreater(summary["walkforward_oos_periods"], 3)


if __name__ == "__main__":
    unittest.main()
