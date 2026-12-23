"""Offline unit tests for HonestDiD pre-trend breakdown bounds and two-tier Armington bounds."""
from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from tariff_incidence.econ.honest_pretrend_and_armington_bounds import (  # noqa: E402
    compute_honest_pretrend_breakdown,
    two_tier_armington_domestic_bounds,
)
from tariff_incidence.provenance import DataProvenance  # noqa: E402
from tariff_incidence.reporting.render import guard_language  # noqa: E402


class TestHonestPretrendAndArmingtonBounds(unittest.TestCase):
    def setUp(self) -> None:
        self.checks = json.loads((ROOT / "data" / "results" / "identification_checks.json").read_text(encoding="utf-8"))
        self.window = json.loads((ROOT / "data" / "results" / "window_sensitivity.json").read_text(encoding="utf-8"))
        self.structural = json.loads((ROOT / "data" / "results" / "structural_summary.json").read_text(encoding="utf-8"))

    def test_landed_passthrough_has_high_breakdown_m_bar_while_customs_stays_bounded_null(self) -> None:
        rows = compute_honest_pretrend_breakdown(self.checks, self.window)
        by_key = {(r["outcome"], r["control_definition"]): r for r in rows}

        landed = by_key[("log_landed_unit_value", "never_treated_products")]
        customs = by_key[("log_customs_unit_value", "never_treated_products")]

        # Landed unit value pass-through (+0.1544 vs 0.0387 max pre-coef) survives past M_bar = 3.0!
        self.assertGreater(float(landed["breakdown_m_bar_zero_effect"]), 3.0)
        m1_landed = next(item for item in landed["relative_magnitudes_frontier"] if item["m_bar"] == 1.0)
        self.assertTrue(m1_landed["excludes_zero"])
        self.assertTrue(m1_landed["includes_complete_passthrough_log1p_tau"])

        # Customs unit value (+0.0253) includes 0 already at M_bar >= 0.5 (bounded null, no exporter absorption)
        self.assertLess(float(customs["breakdown_m_bar_zero_effect"]), 0.5)

    def test_two_tier_armington_bounds_cobb_douglas_and_monotonicity(self) -> None:
        res = two_tier_armington_domestic_bounds(self.structural, self.checks)
        guard_language(str(res["scope_and_caveat"]), DataProvenance.OFFICIAL)
        grid = res["grid"]
        self.assertEqual(len(grid), 15)

        # At upper Cobb-Douglas (eta = 1.0), expenditure shares on imports do not move
        cd_rows = [r for r in grid if r["calibrated_upper_eta"] == 1.0]
        for r in cd_rows:
            self.assertAlmostEqual(r["domestic_expenditure_share_gain_pp"], 0.0, places=5)

        # Higher pre-treatment domestic share strictly dampens composite buyer log price change
        eta2 = sorted([r for r in grid if r["calibrated_upper_eta"] == 2.0], key=lambda x: x["calibrated_domestic_share_pre"])
        self.assertGreater(eta2[0]["composite_buyer_log_price_change"], eta2[-1]["composite_buyer_log_price_change"])


if __name__ == "__main__":
    unittest.main()
