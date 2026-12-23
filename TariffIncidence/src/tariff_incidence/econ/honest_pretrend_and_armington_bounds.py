"""Rambachan-Roth style parallel-trends sensitivity bounds and two-tier Armington partial-identification bounds.

Addresses Priority #1 in ``TariffIncidence/STATUS.md`` ("Next actions, in priority order"):
1. Sensitivity of the official Section 301 stacked multi-wave event-study findings
   (``log_landed_unit_value``, ``log_customs_unit_value``, ``log_quantity``) to potential
   post-treatment violations of parallel trends bounded by ``M_bar * max_pre_trend`` or
   linear pre-slope extrapolation ``Delta_SD``, computing the exact breakdown threshold ``M_bar*``.
2. Partial-identification bounds for a two-tier Armington demand system across an explicitly
   calibrated grid of unobserved domestic expenditure shares ``lambda_D in (0, 1)`` and
   upper-tier domestic-vs-import substitution elasticities ``eta``, reconciling the project's
   two official ``sigma`` routes (``sigma_sourcing = 4.25`` vs ``sigma_ppml = 9.3559``) without
   fabricating a domestic output series or making any welfare claim.
"""
from __future__ import annotations

import json
import math
from pathlib import Path

from tariff_incidence.provenance import DataProvenance
from tariff_incidence.reporting.render import guard_language
from tariff_incidence.structural.armington import ParameterType

PROJECT_ROOT = Path(__file__).resolve().parents[3]


def compute_honest_pretrend_breakdown(
    checks_payload: dict[str, object],
    window_payload: dict[str, object],
    *,
    m_bar_grid: tuple[float, ...] = (0.0, 0.25, 0.5, 1.0, 1.5, 2.0),
    post_horizon_months: float = 5.0,
) -> list[dict[str, object]]:
    """Compute relative-magnitudes (M_bar) sensitivity intervals and breakdown M_bar* on official moments."""
    pretrends = checks_payload["pretrend_tests"]  # type: ignore[index]
    full_win = window_payload["full window to 2020-02"]  # type: ignore[index]
    duty_accounting = checks_payload["incidence_accounting"]  # type: ignore[index]
    mech_log1p_tau = float(duty_accounting["mechanical_log1p_tau_if_no_absorption"])

    specs = (
        ("log_landed_unit_value", "never_treated_products", "pretrend_stacked_log_landed_unit_value_never_treated_products"),
        ("log_customs_unit_value", "never_treated_products", "pretrend_stacked_log_customs_unit_value_never_treated_products"),
        ("log_quantity", "never_treated_products", "pretrend_stacked_log_quantity_never_treated_products"),
        ("log_landed_unit_value", "not_yet_treated", "pretrend_stacked_log_landed_unit_value_not_yet_treated"),
        ("log_customs_unit_value", "not_yet_treated", "pretrend_stacked_log_customs_unit_value_not_yet_treated"),
        ("log_quantity", "not_yet_treated", "pretrend_stacked_log_quantity_not_yet_treated"),
    )

    out: list[dict[str, object]] = []
    for outcome, ctrl, key in specs:
        pt = pretrends[key]
        # Signed post mean from full_window for never-treated, or signed magnitude from pretrend record
        if ctrl == "never_treated_products" and outcome in full_win:
            beta_post = float(full_win[outcome]["mean_post"])
        else:
            sign = -1.0 if outcome == "log_quantity" else 1.0
            beta_post = sign * float(pt["mean_abs_post_coef"])

        rms_pre = float(pt["rms_pre_coef"])
        max_pre = float(pt["max_abs_pre_coef"])
        slope_mo = float(pt["pre_slope_per_month"])
        slope_se = float(pt["pre_slope_se"])

        # Worst-case linear trend bias + 1.96 SE uncertainty over the average post horizon
        linear_max_bias = (abs(slope_mo) + 1.96 * slope_se) * post_horizon_months
        # Relative-magnitudes unit benchmark: RMS pre-period deviation
        intervals = []
        for m_bar in m_bar_grid:
            half_width = m_bar * max_pre + 1.96 * (rms_pre / math.sqrt(max(1, int(pt["n_pre_coefs"]))))
            lo = beta_post - half_width
            hi = beta_post + half_width
            intervals.append(
                {
                    "m_bar": m_bar,
                    "identified_set_low": round(lo, 5),
                    "identified_set_high": round(hi, 5),
                    "excludes_zero": (lo > 0.0) or (hi < 0.0),
                    "includes_complete_passthrough_log1p_tau": lo <= mech_log1p_tau <= hi,
                }
            )

        noise_ci = 1.96 * (rms_pre / math.sqrt(max(1, int(pt["n_pre_coefs"]))))
        breakdown_m_bar = max(0.0, (abs(beta_post) - noise_ci) / max_pre) if max_pre > 0 else 0.0

        out.append(
            {
                "outcome": outcome,
                "control_definition": ctrl,
                "parameter_type": ParameterType.ESTIMATED.value,
                "mean_post_estimate": round(beta_post, 6),
                "max_abs_pre_coef": round(max_pre, 6),
                "rms_pre_coef": round(rms_pre, 6),
                "linear_extrapolation_worst_case_95_bound": [
                    round(beta_post - linear_max_bias, 5),
                    round(beta_post + linear_max_bias, 5),
                ],
                "breakdown_m_bar_zero_effect": round(breakdown_m_bar, 3),
                "relative_magnitudes_frontier": intervals,
            }
        )
    return out


def two_tier_armington_domestic_bounds(
    structural_payload: dict[str, object],
    checks_payload: dict[str, object],
    *,
    domestic_share_grid: tuple[float, ...] = (0.15, 0.30, 0.50, 0.70, 0.85),
    upper_eta_grid: tuple[float, ...] = (1.0, 2.0, 3.0),
) -> dict[str, object]:
    """Derive partial-identification bounds for an upper domestic-vs-import CES nest.

    Given lower-tier foreign sourcing elasticity ``sigma_F = 4.25`` (fitted to observed
    foreign reallocation), pre-treatment China share among imports ``s_CN,F``, and mean
    treated log(1+tau), the exact foreign import bundle price index change is ``P_hat_M``.
    For any calibrated domestic expenditure share ``lambda_D`` and upper-nest elasticity
    ``eta`` between the domestic composite (holding domestic producer price fixed as the
    partial-equilibrium benchmark) and the imported bundle:

        P_hat_U = [ lambda_D + (1 - lambda_D) * P_hat_M^(1 - eta) ]^(1 / (1 - eta))
        M_hat / E_hat = P_hat_M^(-eta) / P_hat_U^(1 - eta)

    No point domestic share is assumed and NO welfare figure is computed or claimed.
    """
    routes = structural_payload["sigma_routes"]  # type: ignore[index]
    sigma_foreign = float(routes["fitted_to_observed_reallocation"])
    sigma_ppml = float(routes["inverted_from_ppml_quantity_response"])
    mean_log1p_tau = float(routes["mean_log1p_tariff_on_treated_flows"])
    s_post = float(structural_payload["observed_treated_share_post"])
    # Recover implied pre-treatment treated import share from CES sourcing identity at sigma_foreign:
    # s_post = s_pre * exp((1 - sigma)*d) / [s_pre * exp((1 - sigma)*d) + (1 - s_pre)]
    w_factor = math.exp((1.0 - sigma_foreign) * mean_log1p_tau)
    s_pre_implied = (s_post / (1.0 - s_post)) / (w_factor + s_post / (1.0 - s_post))

    # Exact lower-tier imported bundle CES price index ratio P_hat_M
    p_hat_m = (s_pre_implied * w_factor + (1.0 - s_pre_implied)) ** (1.0 / (1.0 - sigma_foreign))
    log_p_hat_m = math.log(p_hat_m)

    grid_rows: list[dict[str, object]] = []
    for lam_d in domestic_share_grid:
        if not (0.0 < lam_d < 1.0):
            raise ValueError("domestic_share_grid values must lie strictly in (0, 1)")
        for eta in upper_eta_grid:
            if eta <= 0.0:
                raise ValueError("upper_eta_grid values must be positive")
            if abs(eta - 1.0) < 1e-12:
                log_p_hat_u = (1.0 - lam_d) * log_p_hat_m
                p_hat_u = math.exp(log_p_hat_u)
            else:
                p_hat_u = (lam_d + (1.0 - lam_d) * (p_hat_m ** (1.0 - eta))) ** (1.0 / (1.0 - eta))
                log_p_hat_u = math.log(p_hat_u)

            # Model-implied import expenditure share after upper-tier reallocation
            import_share_pre = 1.0 - lam_d
            if abs(eta - 1.0) < 1e-12:
                import_share_post = import_share_pre
            else:
                num = import_share_pre * (p_hat_m ** (1.0 - eta))
                import_share_post = num / (lam_d + num)

            # Effective total elasticity on treated-origin import quantity combining within-foreign
            # switching (sigma_foreign) and upper-tier foreign-to-domestic switching (eta)
            s_cn_post = (s_pre_implied * w_factor) / (s_pre_implied * w_factor + (1.0 - s_pre_implied))
            effective_total_elast = sigma_foreign * (1.0 - s_cn_post) + eta * s_cn_post * (1.0 - import_share_post)

            grid_rows.append(
                {
                    "calibrated_domestic_share_pre": lam_d,
                    "calibrated_upper_eta": eta,
                    "parameter_type": ParameterType.MODEL_IMPLIED.value,
                    "import_bundle_log_price_change": round(log_p_hat_m, 5),
                    "composite_buyer_log_price_change": round(log_p_hat_u, 5),
                    "import_expenditure_share_pre": round(import_share_pre, 4),
                    "import_expenditure_share_post": round(import_share_post, 4),
                    "domestic_expenditure_share_gain_pp": round((import_share_pre - import_share_post) * 100.0, 3),
                    "model_implied_treated_quantity_elasticity": round(effective_total_elast, 4),
                }
            )

    buyer_price_bounds = [
        round(min(r["composite_buyer_log_price_change"] for r in grid_rows), 5),
        round(max(r["composite_buyer_log_price_change"] for r in grid_rows), 5),
    ]
    narrative = (
        "Model-implied partial-identification bounds over an unestimated domestic expenditure "
        "share grid and upper-tier substitution grid. Import statistics alone do not observe "
        "domestic shipments, so these rows bound buyer price-index propagation without producing "
        "any aggregate economic gain or loss figure."
    )
    # Enforce the repository's non-negotiable reporting language guard
    guard_language(narrative, DataProvenance.OFFICIAL)

    return {
        "parameter_provenance": {
            "sigma_foreign_sourcing": {"value": sigma_foreign, "type": ParameterType.CALIBRATED.value},
            "sigma_ppml_reduced_form_inversion": {"value": round(sigma_ppml, 4), "type": ParameterType.ESTIMATED.value},
            "sigma_ppml_to_sourcing_ratio": {"value": round(sigma_ppml / sigma_foreign, 4), "type": ParameterType.MODEL_IMPLIED.value},
            "implied_pretreatment_china_import_share": {"value": round(s_pre_implied, 4), "type": ParameterType.MODEL_IMPLIED.value},
            "foreign_import_bundle_log_price_change": {"value": round(log_p_hat_m, 5), "type": ParameterType.MODEL_IMPLIED.value},
            "domestic_share_and_upper_eta": {"type": ParameterType.CALIBRATED.value},
        },
        "composite_buyer_log_price_bounds_across_grid": buyer_price_bounds,
        "scope_and_caveat": narrative,
        "grid": grid_rows,
    }


def write_tariff_bounds_artifact(root: Path = PROJECT_ROOT) -> dict[str, object]:
    checks = json.loads((root / "data" / "results" / "identification_checks.json").read_text(encoding="utf-8"))
    window = json.loads((root / "data" / "results" / "window_sensitivity.json").read_text(encoding="utf-8"))
    structural = json.loads((root / "data" / "results" / "structural_summary.json").read_text(encoding="utf-8"))

    honest = compute_honest_pretrend_breakdown(checks, window)
    two_tier = two_tier_armington_domestic_bounds(structural, checks)
    payload = {
        "project": "tariff-incidence",
        "data_provenance": DataProvenance.OFFICIAL.value,
        "honest_pretrend_sensitivity_frontier": honest,
        "two_tier_armington_partial_identification_bounds": two_tier,
    }
    out_path = root / "data" / "results" / "honest_pretrend_and_two_tier_bounds.json"
    out_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8", newline="\n")
    return payload


if __name__ == "__main__":
    res = write_tariff_bounds_artifact()
    print(json.dumps(res, indent=2))
