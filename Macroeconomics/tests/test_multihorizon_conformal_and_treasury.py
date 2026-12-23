"""Offline unit tests for Treasury 2026 CSV parser and multi-horizon split-conformal calibration."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from macro_nowcast.multihorizon_conformal_and_treasury import (  # noqa: E402
    evaluate_multihorizon_conformal,
    parse_treasury_daily_csv,
)


class TestMultihorizonConformalAndTreasury(unittest.TestCase):
    def test_parse_treasury_daily_csv_enforces_ny_eod_and_term_spreads(self) -> None:
        sample_csv = (
            "Date,1 Mo,3 Mo,2 Yr,10 Yr,30 Yr\n"
            "12/21/2026,4.20,4.15,4.05,4.35,4.60\n"
            "12/22/2026,4.18,4.12,4.02,4.38,4.63\n"
        )
        rows = parse_treasury_daily_csv(sample_csv)
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[-1]["observation_date"], "2026-12-22")
        self.assertAlmostEqual(float(rows[-1]["spread_10y_minus_3m"]), 0.26, places=4)
        self.assertAlmostEqual(float(rows[-1]["spread_10y_minus_2y"]), 0.36, places=4)
        # Dec 22 NY EOD (23:59:59 EST = UTC-5) falls on Dec 23 04:59:59 UTC
        self.assertTrue(str(rows[-1]["availability_utc"]).startswith("2026-12-23T04:59:59"))

    def test_multihorizon_conformal_has_zero_leakage_across_four_horizons(self) -> None:
        res = evaluate_multihorizon_conformal(root=ROOT, horizons=(0, 1, 2, 3), alpha=0.10)
        self.assertEqual(res["strict_timing_violations"], 0)
        self.assertEqual(len(res["results"]), 4)
        for row in res["results"]:
            self.assertEqual(row["provenance"], "synthetic_fixture")
            self.assertGreater(row["oos_forecasts"], 15)
            # Finite-sample conformal interval is wider and achieves higher OOS coverage than uncalibrated in-sample Gaussian SD
            self.assertGreaterEqual(row["conformal_empirical_coverage"], row["gaussian_in_sample_empirical_coverage"])


if __name__ == "__main__":
    unittest.main()
