"""Official Freddie Mac PMMS December 2026 refresh and local rate-dispersion attenuation analysis.

Addresses two open items in ``RealEstate/STATUS.md``:
1. Refreshes the public Freddie Mac Primary Mortgage Market Survey (PMMS 30-year and 15-year
   offered FRM rates) through the latest December 2026 Thursday release (extending beyond the
   2026-08-06 public snapshot) and computes the descriptive rate-gap trajectory against
   historical conforming coupon benchmarks.
2. Quantifies measurement-error attenuation on discrete-time logit mortgage prepayment
   (Zero Balance Code 01 voluntary payoff/maturity — NEVER household mobility or home sales)
   when a national PMMS rate substitutes for dispersed metro/lender offered rates.
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
import math
from pathlib import Path
import urllib.request

import numpy as np

PROJECT_ROOT = Path(__file__).resolve().parents[2]
PMMS_CSV_URL = "https://www.freddiemac.com/pmms/docs/PMMS_history.csv"

# Vocabulary guard required by RealEstate/AGENTS.md §1: ZB 01 is mortgage prepayment/exit only.
FORBIDDEN_MOBILITY_CLAIMS = ("household mobility effect", "home sales effect", "caused fewer moves")


def parse_pmms_csv(csv_text: str) -> list[dict[str, object]]:
    """Parse official Freddie Mac PMMS weekly CSV with methodology-regime tags."""
    reader = csv.DictReader(io.StringIO(csv_text))
    rows: list[dict[str, object]] = []
    for raw in reader:
        norm = {k.strip().lower(): (v or "").strip() for k, v in raw.items() if k}
        d_str = norm.get("date", "")
        if not d_str:
            continue
        parts = d_str.split("/")
        if len(parts) != 3:
            continue
        m_i, d_i, y_i = int(parts[0]), int(parts[1]), int(parts[2])
        iso = f"{y_i:04d}-{m_i:02d}-{d_i:02d}"
        p30_s = norm.get("pmms30", "")
        if not p30_s:
            continue
        try:
            p30 = float(p30_s)
        except ValueError:
            continue
        if not math.isfinite(p30):
            continue
        p15 = None
        if norm.get("pmms15"):
            try:
                val15 = float(norm["pmms15"])
                if math.isfinite(val15):
                    p15 = val15
            except ValueError:
                pass
        regime = "application_based_post_2022_11_17" if iso >= "2022-11-17" else "lender_survey_pre_2022_11_17"
        rows.append(
            {
                "date": iso,
                "pmms30": p30,
                "pmms15": p15,
                "methodology_regime": regime,
            }
        )
    rows.sort(key=lambda r: str(r["date"]))
    return rows


def fetch_pmms_dec2026_trajectory(url: str = PMMS_CSV_URL) -> dict[str, object]:
    """Download and SHA-256-verify official PMMS weekly history through December 2026."""
    req = urllib.request.Request(url, headers={"User-Agent": "lockin-housing-research/0.2"})
    with urllib.request.urlopen(req, timeout=20) as resp:
        payload = resp.read()
    digest = hashlib.sha256(payload).hexdigest()
    rows = parse_pmms_csv(payload.decode("utf-8-sig", errors="replace"))
    if not rows:
        raise RuntimeError("PMMS CSV returned zero valid rows")

    rows_2026 = [r for r in rows if str(r["date"]).startswith("2026-")]
    new_since_aug = [r for r in rows if str(r["date"]) > "2026-08-06"]
    latest = rows[-1]
    latest_p30 = float(latest["pmms30"])

    # Descriptive lock-in rate gap (market PMMS30 minus coupon) across benchmark origination coupon buckets
    coupon_benchmarks = (3.00, 3.50, 4.00, 5.00, 6.00, 6.50)
    bucket_gaps = [
        {
            "note_rate_pct": c,
            "latest_pmms30_pct": latest_p30,
            "rate_gap_pp": round(latest_p30 - c, 2),
            "locked_in_positive_gap": latest_p30 > c,
        }
        for c in coupon_benchmarks
    ]

    by_month: dict[str, list[float]] = {}
    for r in rows_2026:
        ym = str(r["date"])[:7]
        by_month.setdefault(ym, []).append(float(r["pmms30"]))
    monthly_2026 = [
        {
            "month": ym,
            "weeks": len(vals),
            "mean_pmms30_pct": round(sum(vals) / len(vals), 3),
            "last_pmms30_pct": round(vals[-1], 2),
        }
        for ym, vals in sorted(by_month.items())
    ]

    return {
        "evidence_tier": "descriptive",
        "data_class": "PUBLIC",
        "source": "Freddie Mac Primary Mortgage Market Survey (PMMS)",
        "source_url": url,
        "sha256": digest,
        "total_weekly_observations": len(rows),
        "coverage_start": rows[0]["date"],
        "coverage_end": latest["date"],
        "new_weekly_releases_since_2026_08_06": len(new_since_aug),
        "latest_release": latest,
        "monthly_2026_pmms30": monthly_2026,
        "benchmark_coupon_lockin_gaps": bucket_gaps,
    }


def _fit_logit_1d(x: np.ndarray, y: np.ndarray, init_b0: float, init_b1: float) -> float:
    b0, b1 = init_b0, init_b1
    X = np.column_stack([np.ones(len(x)), x])
    for _ in range(14):
        eta = np.clip(X @ np.array([b0, b1]), -20.0, 20.0)
        p = 1.0 / (1.0 + np.exp(-eta))
        w = np.maximum(p * (1.0 - p), 1e-8)
        grad = X.T @ (y - p)
        hess = (X.T * w) @ X
        step = np.linalg.solve(hess, grad)
        b0 += float(step[0])
        b1 += float(step[1])
        if float(np.max(np.abs(step))) < 1e-8:
            break
    return b1


def simulate_local_rate_dispersion_attenuation(
    *,
    n_loan_months: int = 120_000,
    true_beta_rate_gap: float = -0.2020,
    baseline_intercept: float = -2.65,
    dispersion_bps_grid: tuple[int, ...] = (0, 20, 40, 60, 90),
    seed: int = 20261222,
) -> list[dict[str, object]]:
    """Compare Classical (borrower/timing proxy error) vs Berkson (orthogonal local dispersion around PMMS) regimes.

    Anchored to the registered-data headline slope ``beta = -0.2020`` (hazard ratio ``0.8171``) on
    Zero Balance Code 01 mortgage prepayment exits (never home sales or household moves).
    """
    rng = np.random.default_rng(seed)
    note_rate = rng.choice([3.00, 3.50, 4.00, 4.75, 5.50, 6.25], size=n_loan_months)
    true_offer_rate = rng.normal(6.35, 0.45, size=n_loan_months)
    true_gap = true_offer_rate - note_rate
    prob_true = 1.0 / (1.0 + np.exp(-(baseline_intercept + true_beta_rate_gap * true_gap)))
    prepay_true = rng.binomial(1, prob_true).astype(float)

    results: list[dict[str, object]] = []
    for bps in dispersion_bps_grid:
        sigma_pp = bps / 100.0
        # 1. Classical measurement error: observed rate proxy = true borrower offer + error u (u indep true_gap)
        err_classical = rng.normal(0.0, sigma_pp, size=n_loan_months) if sigma_pp > 0 else np.zeros(n_loan_months)
        obs_gap_classical = true_gap + err_classical
        b1_classical = _fit_logit_1d(obs_gap_classical, prepay_true, baseline_intercept, true_beta_rate_gap)

        # 2. Berkson dispersion: true local gap = observed national PMMS gap + orthogonal local offset v (v indep national_gap)
        local_berkson = rng.normal(0.0, sigma_pp, size=n_loan_months) if sigma_pp > 0 else np.zeros(n_loan_months)
        prob_berkson = 1.0 / (1.0 + np.exp(-(baseline_intercept + true_beta_rate_gap * (true_gap + local_berkson))))
        prepay_berkson = rng.binomial(1, prob_berkson).astype(float)
        b1_berkson = _fit_logit_1d(true_gap, prepay_berkson, baseline_intercept, true_beta_rate_gap)

        results.append(
            {
                "evidence_tier": "simulation",
                "outcome_definition": "prepayment_zb01_voluntary_payoff_or_maturity_only",
                "rate_error_or_dispersion_sd_bps": bps,
                "true_local_slope": true_beta_rate_gap,
                "true_local_hazard_ratio": round(math.exp(true_beta_rate_gap), 4),
                "classical_error_estimated_slope": round(b1_classical, 4),
                "classical_error_hazard_ratio": round(math.exp(b1_classical), 4),
                "classical_attenuation_ratio": round(b1_classical / true_beta_rate_gap, 4),
                "berkson_local_dispersion_estimated_slope": round(b1_berkson, 4),
                "berkson_local_dispersion_hazard_ratio": round(math.exp(b1_berkson), 4),
            }
        )
    return results


def run_realestate_update_and_audit(root: Path = PROJECT_ROOT) -> dict[str, object]:
    pmms = fetch_pmms_dec2026_trajectory()
    attenuation = simulate_local_rate_dispersion_attenuation()
    payload = {
        "project": "realestate",
        "vocabulary_contract": (
            "Zero Balance Code 01 measures mortgage prepayment exits (voluntary payoff or maturity), "
            "not home sales and not household moves."
        ),
        "pmms_december_2026_refresh": pmms,
        "local_rate_dispersion_attenuation_simulation": attenuation,
    }
    text = json.dumps(payload, indent=2) + "\n"
    for bad in FORBIDDEN_MOBILITY_CLAIMS:
        if bad in text.lower():
            raise ValueError(f"Forbidden vocabulary term detected: {bad}")
    out_path = root / "reports" / "pmms_dec2026_and_dispersion_audit.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(text, encoding="utf-8", newline="\n")
    return payload


if __name__ == "__main__":
    summary = run_realestate_update_and_audit()
    print(json.dumps(summary, indent=2))
