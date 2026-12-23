"""Offline unit tests for Empirical Bayes CATE shrinkage and exposure-map misspecification audit."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from casuallab.eb_policy_and_interference_audit import (  # noqa: E402
    audit_exposure_map_misspecification,
    empirical_bayes_cate_shrinkage,
    evaluate_eb_policy_vs_baselines,
)


class TestEbPolicyAndInterferenceAudit(unittest.TestCase):
    def test_eb_shrinkage_collapses_under_pure_noise_and_preserves_clean_signal(self) -> None:
        rng = np.random.default_rng(42)
        # Pure noise around constant 0.5 with huge replicate dispersion -> collapses toward grand mean
        noisy_reps = 0.5 + rng.normal(0.0, 2.0, size=(12, 60))
        shrunk_noisy, _, w_noisy = empirical_bayes_cate_shrinkage(noisy_reps)
        self.assertLess(w_noisy, 0.25)
        self.assertLess(float(np.std(shrunk_noisy)), float(np.std(noisy_reps.mean(axis=0))))

        # High signal, tiny replicate dispersion -> weight near 1
        true_signal = np.linspace(0.1, 2.0, 60)
        clean_reps = true_signal[None, :] + rng.normal(0.0, 0.01, size=(12, 60))
        shrunk_clean, _, w_clean = empirical_bayes_cate_shrinkage(clean_reps)
        self.assertGreater(w_clean, 0.98)
        self.assertLess(float(np.max(np.abs(shrunk_clean - true_signal))), 0.03)

    def test_eb_policy_reduces_rmse_in_low_snr_regime(self) -> None:
        rows = evaluate_eb_policy_vs_baselines(
            n_train=300,
            n_holdout=120,
            n_holdout_markets=4,
            noise_grid=(0.20, 1.20),
            n_replicates=6,
            seed=202612,
        )
        self.assertEqual(len(rows), 2)
        high_noise = rows[1]
        self.assertEqual(high_noise["evidence_type"], "semi_synthetic")
        self.assertLess(high_noise["eb_shrunk_cate_rmse"], high_noise["unshrunk_cate_rmse"])
        self.assertLess(high_noise["mean_eb_shrinkage_weight"], rows[0]["mean_eb_shrinkage_weight"])

    def test_exposure_map_misspecification_recovers_truth_at_zero_and_attenuates(self) -> None:
        rows = audit_exposure_map_misspecification(
            n_zones=16,
            n_periods=12,
            perturbation_levels=(0.0, 0.75),
            n_replications=6,
            seed=202612,
        )
        clean, noisy = rows[0], rows[1]
        self.assertAlmostEqual(clean["mean_own_estimate"], 2.0, delta=0.15)
        self.assertAlmostEqual(clean["mean_neighbor_estimate"], 1.5, delta=0.20)
        self.assertGreater(noisy["neighbor_rmse"], clean["neighbor_rmse"])


if __name__ == "__main__":
    unittest.main()
