"""Offline unit tests for PMMS parser, vocabulary contract, and local rate-dispersion attenuation."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from lockin.rate_dispersion_and_pmms_update import (  # noqa: E402
    FORBIDDEN_MOBILITY_CLAIMS,
    parse_pmms_csv,
    simulate_local_rate_dispersion_attenuation,
)


class TestRateDispersionAndPmmsUpdate(unittest.TestCase):
    def test_parse_pmms_csv_tags_methodology_regimes(self) -> None:
        csv_sample = (
            "date,pmms30,pmms15\n"
            "11/10/2022,7.08,6.38\n"
            "12/17/2026,6.18,5.52\n"
        )
        rows = parse_pmms_csv(csv_sample)
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["methodology_regime"], "lender_survey_pre_2022_11_17")
        self.assertEqual(rows[1]["methodology_regime"], "application_based_post_2022_11_17")
        self.assertEqual(rows[1]["date"], "2026-12-17")
        self.assertAlmostEqual(float(rows[1]["pmms30"]), 6.18, places=2)

    def test_rate_dispersion_attenuates_slope_toward_zero_and_respects_zb01_vocabulary(self) -> None:
        rows = simulate_local_rate_dispersion_attenuation(
            n_loan_months=100_000,
            dispersion_bps_grid=(0, 90),
            seed=20261222,
        )
        clean, dispersed = rows[0], rows[1]
        self.assertEqual(clean["evidence_tier"], "simulation")
        self.assertIn("prepayment_zb01", str(clean["outcome_definition"]))
        for row in rows:
            for bad in FORBIDDEN_MOBILITY_CLAIMS:
                self.assertNotIn(bad, str(row).lower())
        # Classical proxy error attenuates |slope| significantly toward zero, whereas Berkson dispersion stays near true slope
        self.assertLess(abs(float(dispersed["classical_error_estimated_slope"])), abs(float(clean["classical_error_estimated_slope"])) * 0.85)
        self.assertGreater(abs(float(dispersed["berkson_local_dispersion_estimated_slope"])), abs(float(dispersed["classical_error_estimated_slope"])))


if __name__ == "__main__":
    unittest.main()
