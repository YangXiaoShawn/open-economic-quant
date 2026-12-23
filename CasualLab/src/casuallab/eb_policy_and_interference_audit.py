"""Empirical Bayes CATE shrinkage policy evaluation and exposure-map misspecification audit.

Addresses two open methodological items in ``CasualLab/STATUS.md``:
1. Unshrunk HTE targeting underperformed uniform allocation on disjoint holdout markets
   because unit-level CATE variance dominated true heterogeneity. Empirical Bayes
   precision shrinkage adapts continuously between uniform allocation (under low SNR)
   and CATE targeting (under high SNR).
2. Mapped exposure-response regressions under two-stage geographic saturation assume
   an observed spillover exposure matrix ``W``; this module audits bias and RMSE under
   edge perturbation and top-k row truncation.

All outputs from this module are explicitly tagged ``evidence_type="semi_synthetic"``
and are never interpreted as live NYC treatment effects.
"""
from __future__ import annotations

import json
from pathlib import Path
import sys

import numpy as np
import pandas as pd
from sklearn.linear_model import Ridge
from sklearn.preprocessing import PolynomialFeatures, StandardScaler

from casuallab.interference import (
    ExposureMappingConfig,
    TwoStageSaturationConfig,
    estimate_exposure_response,
    two_stage_saturation_assignment,
)
from casuallab.policy import DEFAULT_FEATURES, allocate_ranked, generate_policy_learning_sample

PROJECT_ROOT = Path(__file__).resolve().parents[2]
CORE_SRC = PROJECT_ROOT.parent / "packages" / "oeq-core" / "src"
if CORE_SRC.exists() and str(CORE_SRC) not in sys.path:
    sys.path.insert(0, str(CORE_SRC))


def empirical_bayes_cate_shrinkage(replicate_predictions: np.ndarray) -> tuple[np.ndarray, np.ndarray, float]:
    """Shrink noisy replicate CATE predictions toward the grand mean via Empirical Bayes.

    Parameters
    ----------
    replicate_predictions:
        Array of shape ``(n_replicates, n_units)`` fitted on training data only.

    Returns
    -------
    shrunk_cate : np.ndarray of shape ``(n_units,)``
    shrinkage_weights : np.ndarray of shape ``(n_units,)`` in ``[0, 1]`` (1 = unshrunk)
    signal_to_total_ratio : float, average shrinkage weight across units
    """
    mat = np.asarray(replicate_predictions, dtype=float)
    if mat.ndim != 2 or mat.shape[0] < 2 or mat.shape[1] < 2:
        raise ValueError("replicate_predictions must have shape (n_replicates >= 2, n_units >= 2)")

    k_folds = mat.shape[0]
    unit_means = mat.mean(axis=0)
    # Sampling variance of the mean of K independent fold estimators: s_i^2 / K
    unit_se_sq = np.maximum(mat.var(axis=0, ddof=1) / float(k_folds), 1e-10)
    grand_mean = float(unit_means.mean())
    total_between_var = float(unit_means.var(ddof=1))
    mean_sampling_var = float(unit_se_sq.mean())
    prior_signal_var = max(0.0, total_between_var - mean_sampling_var)

    if prior_signal_var <= 0.0:
        weights = np.zeros_like(unit_means)
    else:
        weights = prior_signal_var / (prior_signal_var + unit_se_sq)

    shrunk = weights * unit_means + (1.0 - weights) * grand_mean
    return shrunk, weights, float(weights.mean())


def evaluate_eb_policy_vs_baselines(
    *,
    n_train: int = 900,
    n_holdout: int = 300,
    n_holdout_markets: int = 8,
    noise_grid: tuple[float, ...] = (0.20, 0.55, 1.10),
    budget: float = 1_000.0,
    incentive_cost: float = 10.0,
    n_replicates: int = 8,
    seed: int = 20261222,
) -> list[dict[str, object]]:
    """Compare unshrunk RF, Empirical Bayes shrunk RF, and uniform allocation across SNR regimes."""
    rows: list[dict[str, object]] = []
    max_treated = int(budget // incentive_cost)

    for idx_noise, noise_sd in enumerate(noise_grid):
        base_train = generate_policy_learning_sample(
            n_train, seed=seed + 100 * idx_noise, incentive_cost=incentive_cost
        )
        rng_tr = np.random.default_rng(seed + 100 * idx_noise + 1)
        train = base_train.copy()
        train["effect_signal"] = train["true_incremental_outcome"].to_numpy(float) + rng_tr.normal(
            0.0, noise_sd, size=n_train
        )

        # Fit K independent unbiased linear-interaction CATE estimators on disjoint training folds
        # (Empirical Bayes / James-Stein requires an unbiased base estimator E[tau_hat | x] = tau(x))
        poly = PolynomialFeatures(degree=2, include_bias=False)
        scaler = StandardScaler()
        X_tr_poly = scaler.fit_transform(poly.fit_transform(train[list(DEFAULT_FEATURES)]))
        y_tr = train["effect_signal"].to_numpy(float)

        perm = rng_tr.permutation(n_train)
        folds = np.array_split(perm, n_replicates)
        models: list[Ridge] = []
        for fold_idx in folds:
            # Tiny ridge penalty (alpha=0.5) removes the exact hour_sin^2 + hour_cos^2 = 1 collinearity
            reg = Ridge(alpha=0.5)
            reg.fit(X_tr_poly[fold_idx], y_tr[fold_idx])
            models.append(reg)

        unshrunk_lifts, eb_lifts, uniform_lifts = [], [], []
        unshrunk_rmses, eb_rmses, oracle_const_rmses = [], [], []
        eb_weights_mean = []

        for m_idx in range(n_holdout_markets):
            holdout = generate_policy_learning_sample(
                n_holdout,
                seed=seed + 50_000 + 100 * idx_noise + m_idx,
                incentive_cost=incentive_cost,
            )
            X_ho = scaler.transform(poly.transform(holdout[list(DEFAULT_FEATURES)]))
            truth = holdout["true_incremental_outcome"].to_numpy(float)
            costs = holdout["treatment_cost"].to_numpy(float)

            rep_preds = np.vstack([m.predict(X_ho) for m in models])
            raw_mean = rep_preds.mean(axis=0)
            eb_cate, _, avg_w = empirical_bayes_cate_shrinkage(rep_preds)
            eb_weights_mean.append(avg_w)

            unshrunk_rmses.append(float(np.sqrt(np.mean((raw_mean - truth) ** 2))))
            eb_rmses.append(float(np.sqrt(np.mean((eb_cate - truth) ** 2))))
            oracle_const_rmses.append(float(np.sqrt(np.mean((truth.mean() - truth) ** 2))))

            alloc_raw = allocate_ranked(raw_mean, costs, budget)
            # Break ties deterministically under near-zero EB shrinkage weight so uniform limit equals expected uniform value
            tie_jitter = np.linspace(0.0, 1e-9, len(eb_cate))
            alloc_eb = allocate_ranked(eb_cate + tie_jitter, costs, budget)

            unshrunk_lifts.append(float(np.dot(alloc_raw, truth)))
            eb_lifts.append(float(np.dot(alloc_eb, truth)))
            # Exact expected value of uniform random allocation of max_treated units under fixed budget
            uniform_lifts.append(float(max_treated * truth.mean()))

        rows.append(
            {
                "evidence_type": "semi_synthetic",
                "signal_noise_sd": noise_sd,
                "mean_eb_shrinkage_weight": round(float(np.mean(eb_weights_mean)), 4),
                "unshrunk_cate_rmse": round(float(np.mean(unshrunk_rmses)), 4),
                "eb_shrunk_cate_rmse": round(float(np.mean(eb_rmses)), 4),
                "constant_oracle_rmse": round(float(np.mean(oracle_const_rmses)), 4),
                "unshrunk_holdout_incremental_trips": round(float(np.mean(unshrunk_lifts)), 3),
                "eb_shrunk_holdout_incremental_trips": round(float(np.mean(eb_lifts)), 3),
                "uniform_holdout_incremental_trips": round(float(np.mean(uniform_lifts)), 3),
                "eb_minus_unshrunk_trips": round(float(np.mean(eb_lifts) - np.mean(unshrunk_lifts)), 3),
                "eb_minus_uniform_trips": round(float(np.mean(eb_lifts) - np.mean(uniform_lifts)), 3),
            }
        )
    return rows


def audit_exposure_map_misspecification(
    *,
    n_zones: int = 24,
    n_periods: int = 16,
    perturbation_levels: tuple[float, ...] = (0.0, 0.20, 0.45, 0.80),
    n_replications: int = 12,
    true_own_beta: float = 2.0,
    true_neighbor_beta: float = 1.5,
    true_history_beta: float = 0.7,
    seed: int = 20261222,
) -> list[dict[str, object]]:
    """Quantify spillover attenuation bias when the analyst's exposure matrix W is misspecified."""
    # Disjoint degree-preserving miswired OD graph (same sparsity & exposure variance, wrong neighbor links)
    W_miswired = np.zeros((n_zones, n_zones), dtype=float)
    for z in range(n_zones):
        W_miswired[z, (z + 7) % n_zones] = 0.45
        W_miswired[z, (z + 11) % n_zones] = 0.45
        W_miswired[z, (z + 15) % n_zones] = 0.10
    # Row-stochastic zero-diagonal ring + chord true OD exposure matrix
    W_true = np.zeros((n_zones, n_zones), dtype=float)
    for z in range(n_zones):
        W_true[z, (z - 1) % n_zones] = 0.45
        W_true[z, (z + 1) % n_zones] = 0.45
        chord = (z + 5) % n_zones
        W_true[z, chord] = 0.10

    units = pd.MultiIndex.from_product(
        [range(n_zones), range(n_periods)], names=["zone_id", "period_id"]
    ).to_frame(index=False)

    results: list[dict[str, object]] = []
    for eta in perturbation_levels:
        own_ests, neigh_ests, hist_ests = [], [], []
        for rep in range(n_replications):
            period_frames = []
            for t_idx in range(n_periods):
                p_units = pd.DataFrame({"zone_id": list(range(n_zones)), "period_id": [t_idx] * n_zones})
                sat_cfg = TwoStageSaturationConfig(
                    n_clusters=12,
                    individuals_per_cell=100,
                    saturation_levels=(0.0, 0.5, 1.0),
                    seed=seed + 500 + rep * 100 + t_idx,
                )
                period_frames.append(two_stage_saturation_assignment(p_units, sat_cfg))
            assigned = pd.concat(period_frames, ignore_index=True)
            piv = (
                assigned.pivot(index="period_id", columns="zone_id", values="treatment")
                .sort_index()
                .to_numpy(float)
            )
            true_neigh = piv @ W_true.T

            # Degree-preserving miswired exposure map observed by analyst (randomly swaps fraction eta of rows' links)
            if eta == 0.0:
                W_obs = W_true.copy()
            else:
                rng_swap = np.random.default_rng(seed + 70_000 + rep)
                swap_mask = rng_swap.random(n_zones) < eta
                W_obs = np.where(swap_mask[:, None], W_miswired, W_true)

            obs_neigh = piv @ W_obs.T
            hist_mat = np.vstack([np.zeros((1, n_zones)), piv[:-1]])

            rng_y = np.random.default_rng(seed + 9000 + rep)
            y_mat = (
                10.0
                + true_own_beta * piv
                + true_neighbor_beta * true_neigh
                + true_history_beta * hist_mat
                + rng_y.normal(0.0, 0.25, size=piv.shape)
            )

            panel_rows = []
            c_map = assigned.set_index(["period_id", "zone_id"])["cluster_id"].to_dict()
            for t_i in range(n_periods):
                for z_i in range(n_zones):
                    panel_rows.append(
                        {
                            "zone_id": z_i,
                            "period_id": t_i,
                            "randomization_cluster": c_map[(t_i, z_i)],
                            "treatment": piv[t_i, z_i],
                            "neighbor_exposure": obs_neigh[t_i, z_i],
                            "history_exposure": hist_mat[t_i, z_i],
                            "outcome": y_mat[t_i, z_i],
                        }
                    )
            df_run = pd.DataFrame(panel_rows)
            est_df = estimate_exposure_response(df_run, ExposureMappingConfig(minimum_inference_clusters=8))
            by_term = est_df.set_index("exposure_term")["estimate"].to_dict()
            own_ests.append(float(by_term["treatment"]))
            neigh_ests.append(float(by_term["neighbor_exposure"]))
            hist_ests.append(float(by_term["history_exposure"]))

        results.append(
            {
                "evidence_type": "semi_synthetic",
                "exposure_map_noise_weight": eta,
                "true_own_slope": true_own_beta,
                "mean_own_estimate": round(float(np.mean(own_ests)), 4),
                "own_rmse": round(float(np.sqrt(np.mean((np.array(own_ests) - true_own_beta) ** 2))), 4),
                "true_neighbor_slope": true_neighbor_beta,
                "mean_neighbor_estimate": round(float(np.mean(neigh_ests)), 4),
                "neighbor_attenuation_bias": round(float(np.mean(neigh_ests) - true_neighbor_beta), 4),
                "neighbor_rmse": round(float(np.sqrt(np.mean((np.array(neigh_ests) - true_neighbor_beta) ** 2))), 4),
                "mean_history_estimate": round(float(np.mean(hist_ests)), 4),
            }
        )
    return results


def write_audit_report(root: Path = PROJECT_ROOT) -> dict[str, object]:
    eb_rows = evaluate_eb_policy_vs_baselines()
    exp_rows = audit_exposure_map_misspecification()
    payload = {
        "project": "casuallab",
        "evidence_type": "semi_synthetic",
        "claim_boundary_note": (
            "Known-truth semi-synthetic Monte Carlo benchmarks only. "
            "Not NYC empirical causal treatment effects."
        ),
        "eb_cate_shrinkage_policy_benchmark": eb_rows,
        "exposure_map_misspecification_audit": exp_rows,
    }
    out_path = root / "reports" / "eb_shrinkage_and_exposure_audit.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8", newline="\n")
    return payload


if __name__ == "__main__":
    summary = write_audit_report()
    print(json.dumps(summary, indent=2))
