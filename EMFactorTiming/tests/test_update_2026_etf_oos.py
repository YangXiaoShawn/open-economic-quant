"""Offline unit tests for the 2026 out-of-sample ETF factor spread & walk-forward generator."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from emft.update_2026_etf_oos import (  # noqa: E402
    EM_ETFS,
    FACTOR_ETFS,
    build_factor_spreads,
    compute_walkforward_monthly_tilt,
)


class TestUpdate2026EtfOos(unittest.TestCase):
    def test_factor_spreads_and_walkforward_tilt_offline(self) -> None:
        rng = np.random.default_rng(20261222)
        dates = pd.bdate_range("2025-01-02", "2026-12-21")
        cols = [f"cty_{k}" for k in EM_ETFS if k != "col"] + [f"fac_{k}" for k in FACTOR_ETFS]
        rets = rng.normal(0.0003, 0.008, size=(len(dates), len(cols)))
        prices = pd.DataFrame(100.0 * np.cumprod(1.0 + rets, axis=0), index=dates, columns=cols)

        spreads = build_factor_spreads(prices)
        self.assertIn("shrink_tilt_frozen", spreads.columns)
        self.assertIn("benchmark_em22_ew", spreads.columns)

        m_df, s_df = compute_walkforward_monthly_tilt(spreads, cost_bps=20.0)
        self.assertEqual(set(s_df["strategy"]), {"shrink_tilt_frozen", "walkforward_ir_tilt", "static_ew_7fac"})
        for _, row in s_df.iterrows():
            self.assertEqual(int(row["months"]), 12)
            self.assertLess(float(row["cum_net_2026_pct"]), float(row["cum_gross_2026_pct"]))


if __name__ == "__main__":
    unittest.main()
