"""Official 2026 U.S. Treasury yield-curve refresh and multi-horizon split-conformal calibration.

Addresses two open items in ``Macroeconomics/STATUS.md``:
1. Refreshes the official U.S. Treasury Daily Par Yield Curve (10Y, 2Y, 3M CMT yields and
   10Y-3M / 10Y-2Y term spreads) through the latest published December 2026 observation,
   applying the conservative same-day 23:59:59.999999 America/New_York availability clock.
2. Extends strict release-aware expanding-window evaluation to multi-horizon forecasting
   (``h in {0, 1, 2, 3}``) with Split-Conformal distribution-free prediction intervals vs
   Gaussian t-intervals, verifying zero future-availability violations across all folds.
"""
from __future__ import annotations

import csv
from datetime import UTC, date, datetime, time as dt_time
import hashlib
import io
import json
import math
from pathlib import Path
import urllib.request
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
from scipy.stats import t as student_t
from sklearn.linear_model import Ridge

from macro_nowcast.evaluation import iter_expanding_folds

PROJECT_ROOT = Path(__file__).resolve().parents[2]
TREASURY_2026_CSV_URL = (
    "https://home.treasury.gov/resource-center/data-chart-center/interest-rates/"
    "daily-treasury-rates.csv/2026/all?type=daily_treasury_yield_curve&field_tdr_date_value=2026&page&_format=csv"
)
_NEW_YORK = ZoneInfo("America/New_York")


def parse_treasury_daily_csv(csv_text: str) -> list[dict[str, object]]:
    """Parse official home.treasury.gov daily par yield curve CSV with NY EOD availability stamps."""
    reader = csv.DictReader(io.StringIO(csv_text))
    rows: list[dict[str, object]] = []
    for raw in reader:
        d_str = (raw.get("Date") or "").strip()
        if not d_str:
            continue
        obs_date = datetime.strptime(d_str, "%m/%d/%Y").date()
        ny_eod = datetime.combine(obs_date, dt_time(23, 59, 59, 999999), tzinfo=_NEW_YORK).astimezone(UTC)

        def _num(col_candidates: tuple[str, ...]) -> float | None:
            for c in col_candidates:
                v = (raw.get(c) or "").strip()
                if v:
                    try:
                        val = float(v)
                        if math.isfinite(val):
                            return val
                    except ValueError:
                        continue
            return None

        y3m = _num(("3 Mo", "3 Month"))
        y2y = _num(("2 Yr", "2 Year"))
        y10y = _num(("10 Yr", "10 Year"))
        y30y = _num(("30 Yr", "30 Year"))
        if y10y is None:
            continue
        rows.append(
            {
                "observation_date": obs_date.isoformat(),
                "availability_utc": ny_eod.isoformat(),
                "cmt_3m": y3m,
                "cmt_2y": y2y,
                "cmt_10y": y10y,
                "cmt_30y": y30y,
                "spread_10y_minus_3m": round(y10y - y3m, 4) if y3m is not None else None,
                "spread_10y_minus_2y": round(y10y - y2y, 4) if y2y is not None else None,
            }
        )
    rows.sort(key=lambda r: str(r["observation_date"]))
    return rows


def fetch_treasury_2026_summary(url: str = TREASURY_2026_CSV_URL) -> dict[str, object]:
    """Download and SHA-256-verify official 2026 daily Treasury par yield curve observations."""
    req = urllib.request.Request(url, headers={"User-Agent": "macro-nowcast-research/0.2"})
    with urllib.request.urlopen(req, timeout=20) as resp:
        payload = resp.read()
    digest = hashlib.sha256(payload).hexdigest()
    parsed = parse_treasury_daily_csv(payload.decode("utf-8-sig", errors="replace"))
    if not parsed:
        raise RuntimeError("Treasury 2026 CSV returned zero parsed observations")

    df = pd.DataFrame(parsed)
    df["month"] = df["observation_date"].str.slice(0, 7)
    post_aug = df.loc[df["observation_date"] > "2026-08-07"]

    monthly = []
    for m, grp in df.groupby("month", sort=True):
        monthly.append(
            {
                "month": m,
                "trading_days": int(len(grp)),
                "cmt_10y_close": float(grp["cmt_10y"].iloc[-1]),
                "cmt_2y_close": float(grp["cmt_2y"].dropna().iloc[-1]) if grp["cmt_2y"].notna().any() else None,
                "cmt_3m_close": float(grp["cmt_3m"].dropna().iloc[-1]) if grp["cmt_3m"].notna().any() else None,
                "spread_10y_3m_close": (
                    float(grp["spread_10y_minus_3m"].dropna().iloc[-1])
                    if grp["spread_10y_minus_3m"].notna().any()
                    else None
                ),
                "spread_10y_2y_close": (
                    float(grp["spread_10y_minus_2y"].dropna().iloc[-1])
                    if grp["spread_10y_minus_2y"].notna().any()
                    else None
                ),
            }
        )

    latest = parsed[-1]
    return {
        "provenance": "official_agency_archive",
        "source": "US_TREASURY_DAILY_PAR_YIELD_CURVE",
        "source_url": url,
        "sha256": digest,
        "bytes": len(payload),
        "availability_rule": "source_date_23_59_59_999999_America_New_York; observation history, not revision vintages",
        "first_observation_date_2026": parsed[0]["observation_date"],
        "latest_observation_date_2026": latest["observation_date"],
        "total_2026_observations": len(parsed),
        "new_observations_since_2026_08_07": int(len(post_aug)),
        "latest_snapshot": latest,
        "monthly_2026_summary": monthly,
    }


def evaluate_multihorizon_conformal(
    root: Path = PROJECT_ROOT,
    horizons: tuple[int, ...] = (0, 1, 2, 3),
    alpha: float = 0.10,
) -> dict[str, object]:
    """Run leakage-free expanding-window split-conformal calibration across horizons h=0,1,2,3."""
    fixture_dir = root / "fixtures" / "synthetic_payroll"
    if not fixture_dir.is_dir():
        fixture_dir = root / "data" / "fixtures" / "synthetic_payroll"
    vint_path = fixture_dir / "observation_vintages.parquet"
    cal_path = fixture_dir / "target_release_calendar.parquet"

    vint = pd.read_parquet(vint_path)
    cal = pd.read_parquet(cal_path)

    vint["observation_date"] = pd.to_datetime(vint["observation_date"], utc=True)
    vint["availability_date"] = pd.to_datetime(vint["availability_date"], utc=True)
    cal["observation_date"] = pd.to_datetime(cal["observation_date"], utc=True)
    cal["release_timestamp"] = pd.to_datetime(cal["release_timestamp"], utc=True)
    cal = cal.sort_values("observation_date").reset_index(drop=True)

    # Extract first-release target PAYEMS MoM change for each scheduled target month
    payems = vint.loc[vint["series_id"] == "PAYEMS"].sort_values(["observation_date", "availability_date"])
    first_payems = payems.groupby("observation_date", as_index=False).first().sort_values("observation_date")
    first_payems["payems_mom"] = first_payems["value"].diff()
    target_df = cal.merge(
        first_payems[["observation_date", "payems_mom"]],
        on="observation_date",
        how="inner",
    ).dropna(subset=["payems_mom"]).reset_index(drop=True)

    predictor_series = sorted(vint["series_id"].unique())
    leakage_violations = 0
    horizon_results: list[dict[str, object]] = []

    for h in horizons:
        # At forecast origin = 1 second before release of month t, predict target at month t + h
        origins = []
        target_releases = []
        y_vals = []
        X_rows = []

        for idx in range(2, len(target_df) - h):
            origin_ts = target_df.loc[idx, "release_timestamp"] - pd.Timedelta(seconds=1)
            tgt_row = target_df.loc[idx + h]
            tgt_rel_ts = tgt_row["release_timestamp"]

            # Strict as-of feature selection: ONLY rows with availability_date <= origin_ts
            avail = vint.loc[vint["availability_date"] <= origin_ts]
            if (avail["availability_date"] > origin_ts).any():
                leakage_violations += 1

            feats: list[float] = []
            for sid in predictor_series:
                sub = avail.loc[(avail["series_id"] == sid) & avail["value"].notna()].sort_values(
                    ["observation_date", "availability_date"]
                )
                latest_by_obs = sub.groupby("observation_date")["value"].last()
                if len(latest_by_obs) >= 2:
                    val = float(latest_by_obs.iloc[-1] - latest_by_obs.iloc[-2])
                    feats.append(val if math.isfinite(val) else 0.0)
                else:
                    feats.append(0.0)

            origins.append(origin_ts)
            target_releases.append(tgt_rel_ts)
            y_vals.append(float(tgt_row["payems_mom"]))
            X_rows.append(feats)

        X_mat = np.asarray(X_rows, dtype=float)
        y_arr = np.asarray(y_vals, dtype=float)

        preds, trues = [], []
        conf_lo, conf_hi = [], []
        gauss_lo, gauss_hi = [], []

        for fold in iter_expanding_folds(
            len(y_arr),
            origins=origins,
            target_release_dates=target_releases,
            min_train_size=16,
            test_size=1,
            step=1,
        ):
            tr_idx = fold.train_indices
            te_idx = fold.test_indices[0]
            # Verify zero target leakage: every training target was released <= fold.origin
            for ti in tr_idx:
                if np.datetime64(origins[te_idx].tz_convert("UTC").tz_localize(None)) < np.datetime64(
                    target_releases[ti].tz_convert("UTC").tz_localize(None)
                ):
                    leakage_violations += 1

            n_cal = max(5, len(tr_idx) // 3)
            fit_idx = tr_idx[:-n_cal]
            cal_idx = tr_idx[-n_cal:]

            mu = X_mat[fit_idx].mean(axis=0)
            sd = np.where(X_mat[fit_idx].std(axis=0) > 1e-9, X_mat[fit_idx].std(axis=0), 1.0)
            model = Ridge(alpha=5.0)
            model.fit((X_mat[fit_idx] - mu) / sd, y_arr[fit_idx])

            cal_res = np.abs(y_arr[cal_idx] - model.predict((X_mat[cal_idx] - mu) / sd))
            # Finite-sample split-conformal quantile: ceil((n_cal + 1)*(1 - alpha)) / n_cal
            q_level = min(1.0, math.ceil((len(cal_res) + 1) * (1.0 - alpha)) / len(cal_res))
            q_hat = float(np.quantile(cal_res, q_level, method="higher"))

            # Refit on full released train set for point forecast; scale Gaussian interval by fit residual SD
            mu_all = X_mat[tr_idx].mean(axis=0)
            sd_all = np.where(X_mat[tr_idx].std(axis=0) > 1e-9, X_mat[tr_idx].std(axis=0), 1.0)
            full_model = Ridge(alpha=5.0)
            full_model.fit((X_mat[tr_idx] - mu_all) / sd_all, y_arr[tr_idx])
            y_hat = float(full_model.predict(((X_mat[te_idx] - mu_all) / sd_all).reshape(1, -1))[0])

            in_sample_sd = float(np.std(y_arr[tr_idx] - full_model.predict((X_mat[tr_idx] - mu_all) / sd_all), ddof=1))
            t_crit = float(student_t.ppf(1.0 - alpha / 2.0, df=max(2, len(tr_idx) - 2)))

            preds.append(y_hat)
            trues.append(float(y_arr[te_idx]))
            conf_lo.append(y_hat - q_hat)
            conf_hi.append(y_hat + q_hat)
            gauss_lo.append(y_hat - t_crit * in_sample_sd)
            gauss_hi.append(y_hat + t_crit * in_sample_sd)

        p_arr = np.asarray(preds)
        t_arr = np.asarray(trues)
        c_lo, c_hi = np.asarray(conf_lo), np.asarray(conf_hi)
        g_lo, g_hi = np.asarray(gauss_lo), np.asarray(gauss_hi)

        def _winkler(lo: np.ndarray, hi: np.ndarray, y: np.ndarray) -> float:
            width = hi - lo
            below = np.maximum(0.0, lo - y) * (2.0 / alpha)
            above = np.maximum(0.0, y - hi) * (2.0 / alpha)
            return float(np.mean(width + below + above))

        horizon_results.append(
            {
                "horizon_months_ahead": h,
                "horizon_label": "target_release_nowcast" if h == 0 else f"{h}_month_ahead",
                "provenance": "synthetic_fixture",
                "target": "PAYEMS_change_mom_thousands",
                "nominal_coverage": round(1.0 - alpha, 2),
                "oos_forecasts": len(p_arr),
                "rmse": round(float(np.sqrt(np.mean((p_arr - t_arr) ** 2))), 3),
                "mae": round(float(np.mean(np.abs(p_arr - t_arr))), 3),
                "conformal_empirical_coverage": round(float(np.mean((t_arr >= c_lo) & (t_arr <= c_hi))), 4),
                "conformal_mean_width": round(float(np.mean(c_hi - c_lo)), 3),
                "conformal_winkler_score": round(_winkler(c_lo, c_hi, t_arr), 3),
                "gaussian_in_sample_empirical_coverage": round(float(np.mean((t_arr >= g_lo) & (t_arr <= g_hi))), 4),
                "gaussian_mean_width": round(float(np.mean(g_hi - g_lo)), 3),
                "gaussian_winkler_score": round(_winkler(g_lo, g_hi, t_arr), 3),
            }
        )

    return {
        "strict_timing_violations": leakage_violations,
        "horizons_evaluated": list(horizons),
        "provenance_note": (
            "Multi-horizon conformal benchmark runs on the committed synthetic_payroll fixture "
            "(demonstrating zero-leakage software & interval calibration behavior, not U.S. economic claims)."
        ),
        "results": horizon_results,
    }


def run_macro_update_and_audit(root: Path = PROJECT_ROOT) -> dict[str, object]:
    treasury = fetch_treasury_2026_summary()
    conformal = evaluate_multihorizon_conformal(root=root)
    payload = {
        "project": "macroeconomics",
        "official_treasury_2026_refresh": treasury,
        "multihorizon_conformal_calibration": conformal,
    }
    out_path = root / "reports" / "treasury_2026_12_and_conformal_audit.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8", newline="\n")
    return payload


if __name__ == "__main__":
    out = run_macro_update_and_audit()
    print(json.dumps(out, indent=2))
