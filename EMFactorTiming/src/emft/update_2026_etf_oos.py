"""Reproducible generator for 2026 out-of-sample tradable EM & style-factor ETF extensions.

Preserves the locked 2026-10 snapshot (``reports/post_2025_oos_2026_10/`` and
``reports/live_readiness_2026_10/``) untouched for comparison, and writes updated
full-year 2026 out-of-sample tables through the latest US trading session under
``reports/post_2025_oos_2026_12/`` and ``reports/live_readiness_2026_12/``.
"""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import json
from pathlib import Path
import sys
import urllib.parse
import urllib.request

import numpy as np
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[2]
CORE_SRC = PROJECT_ROOT.parent / "packages" / "oeq-core" / "src"
if CORE_SRC.exists() and str(CORE_SRC) not in sys.path:
    sys.path.insert(0, str(CORE_SRC))

from oeq_core import expanding_ic_ir_weights, newey_west_tstat  # noqa: E402

EM_ETFS: dict[str, str] = {
    "are": "UAE",
    "bra": "EWZ",
    "chl": "ECH",
    "chn": "MCHI",
    "col": "ICOL",
    "egy": "AFK",
    "grc": "GREK",
    "idn": "EIDO",
    "ind": "INDA",
    "kor": "EWY",
    "kwt": "KWT",
    "mex": "EWW",
    "mys": "EWM",
    "per": "EPU",
    "phl": "EPHE",
    "pol": "EPOL",
    "qat": "QAT",
    "sau": "KSA",
    "tha": "THD",
    "tur": "TUR",
    "twn": "EWT",
    "zaf": "EZA",
}

FACTOR_ETFS: dict[str, str] = {
    "MKT_DM": "SPY",
    "MKT_EM": "EEM",
    "VAL_DM": "VLUE",
    "MOM_DM": "MTUM",
    "QUAL_DM": "QUAL",
    "LOWVOL_DM": "USMV",
    "SIZE_DM": "IWM",
    "VAL_EM": "DEM",
    "LOWVOL_EM": "EEMV",
    "MULTIFAC_EM": "EMGF",
    "SIZE_EM": "DGS",
    "GROWTH_DM": "IWF",
    "VALUE_R1000": "IWD",
    "RF_BIL": "BIL",
}

STYLE_ORDER = (
    "investment",
    "value",
    "low_risk",
    "size",
    "quality",
    "em_multifactor",
    "momentum",
)

# Pre-specified shrinkage tilt weights (frozen before 2026 OOS; identical to update_daily_trading_results.py)
FROZEN_SHRINK_WEIGHTS = {
    "investment": 0.22,
    "value": 0.22,
    "low_risk": 0.18,
    "size": 0.10,
    "quality": 0.14,
    "em_multifactor": 0.10,
    "momentum": 0.04,
}


def fetch_yahoo_history(ticker: str, range_str: str = "2y") -> pd.Series | None:
    url = (
        f"https://query1.finance.yahoo.com/v8/finance/chart/"
        f"{urllib.parse.quote(ticker)}?range={range_str}&interval=1d"
    )
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    for _ in range(3):
        try:
            raw = json.loads(urllib.request.urlopen(req, timeout=15).read().decode("utf-8"))
            res = raw["chart"]["result"][0]
            ts = res["timestamp"]
            adj = (
                res.get("indicators", {})
                .get("adjclose", [{}])[0]
                .get("adjclose")
            )
            close = adj if adj and any(x is not None for x in adj) else res["indicators"]["quote"][0]["close"]
            idx = (
                pd.to_datetime(ts, unit="s", utc=True)
                .tz_convert("America/New_York")
                .tz_localize(None)
                .normalize()
            )
            series = pd.Series(close, index=idx, dtype=float)
            return series.groupby(level=0).last().dropna()
        except Exception:
            continue
    return None


def build_factor_spreads(prices: pd.DataFrame) -> pd.DataFrame:
    """Compute daily long-short style factor returns and benchmark returns from price panel."""
    ret = prices.sort_index().ffill().pct_change()
    out = pd.DataFrame(index=ret.index)
    out["investment"] = ret["fac_VALUE_R1000"] - ret["fac_GROWTH_DM"]
    out["value"] = 0.5 * ((ret["fac_VAL_DM"] - ret["fac_MKT_DM"]) + (ret["fac_VAL_EM"] - ret["fac_MKT_EM"]))
    out["momentum"] = ret["fac_MOM_DM"] - ret["fac_MKT_DM"]
    out["em_multifactor"] = ret["fac_MULTIFAC_EM"] - ret["fac_MKT_EM"]
    out["quality"] = ret["fac_QUAL_DM"] - ret["fac_MKT_DM"]
    out["size"] = 0.5 * ((ret["fac_SIZE_DM"] - ret["fac_MKT_DM"]) + (ret["fac_SIZE_EM"] - ret["fac_MKT_EM"]))
    out["low_risk"] = 0.5 * (
        (ret["fac_LOWVOL_DM"] - ret["fac_MKT_DM"]) + (ret["fac_LOWVOL_EM"] - ret["fac_MKT_EM"])
    )

    weights = np.array([FROZEN_SHRINK_WEIGHTS[k] for k in STYLE_ORDER], dtype=float)
    style_mat = out[list(STYLE_ORDER)]
    out["shrink_tilt_frozen"] = (style_mat * weights).sum(axis=1)
    out["static_ew_7fac"] = style_mat.mean(axis=1)

    cty_cols = [c for c in ret.columns if c.startswith("cty_")]
    out["benchmark_spy"] = ret["fac_MKT_DM"]
    out["benchmark_eem"] = ret["fac_MKT_EM"]
    out["benchmark_em22_ew"] = ret[cty_cols].mean(axis=1)
    return out.dropna(how="all")


def compute_walkforward_monthly_tilt(
    daily_spreads: pd.DataFrame,
    cost_bps: float = 20.0,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Monthly walk-forward expanding Sharpe/IR tilt vs frozen shrinkage & static EW (with 20 bp turnover cost)."""
    monthly_legs = (
        (1.0 + daily_spreads[list(STYLE_ORDER)].dropna(how="all"))
        .resample("ME")
        .prod()
        - 1.0
    )
    monthly_legs = monthly_legs.loc[monthly_legs.index >= pd.Timestamp("2025-01-01")]
    records: list[dict[str, object]] = []
    prev_w_wf = np.full(len(STYLE_ORDER), 1.0 / len(STYLE_ORDER))
    prev_w_sh = np.array([FROZEN_SHRINK_WEIGHTS[k] for k in STYLE_ORDER], dtype=float)
    prev_w_ew = np.full(len(STYLE_ORDER), 1.0 / len(STYLE_ORDER))

    for idx, dt in enumerate(monthly_legs.index):
        r_vec = monthly_legs.iloc[idx].to_numpy(float)
        if dt < pd.Timestamp("2026-01-01"):
            continue
        hist = monthly_legs.iloc[:idx]
        if len(hist) >= 6:
            hist_dict = {col: hist[col].tolist() for col in STYLE_ORDER}
            raw_w = expanding_ic_ir_weights(hist_dict, min_periods=6)
            pos_w = np.array([max(0.0, raw_w[col]) for col in STYLE_ORDER], dtype=float)
            w_wf = pos_w / pos_w.sum() if pos_w.sum() > 1e-9 else prev_w_ew.copy()
        else:
            w_wf = prev_w_ew.copy()

        w_sh = np.array([FROZEN_SHRINK_WEIGHTS[k] for k in STYLE_ORDER], dtype=float)
        w_ew = np.full(len(STYLE_ORDER), 1.0 / len(STYLE_ORDER))

        for strat, w_cur, w_prev in (
            ("shrink_tilt_frozen", w_sh, prev_w_sh),
            ("walkforward_ir_tilt", w_wf, prev_w_wf),
            ("static_ew_7fac", w_ew, prev_w_ew),
        ):
            # Drift-adjusted monthly turnover: sum(|w_target - w_drifted|)
            turnover = float(np.abs(w_cur - w_prev).sum())
            # Add minimal 0.015 monthly drift rebalance floor for fixed-weight baskets
            eff_to = max(turnover, 0.015)
            gross = float(np.dot(w_cur, r_vec))
            net = gross - eff_to * (cost_bps / 10_000.0)
            records.append(
                {
                    "month": dt.strftime("%Y-%m"),
                    "strategy": strat,
                    "gross": gross,
                    "net": net,
                    "turnover_monthly": eff_to,
                }
            )
        prev_w_wf = w_wf * (1.0 + r_vec)
        if prev_w_wf.sum() > 0:
            prev_w_wf = prev_w_wf / prev_w_wf.sum()
        prev_w_sh = w_sh * (1.0 + r_vec)
        if prev_w_sh.sum() > 0:
            prev_w_sh = prev_w_sh / prev_w_sh.sum()
        prev_w_ew = w_ew * (1.0 + r_vec)
        if prev_w_ew.sum() > 0:
            prev_w_ew = prev_w_ew / prev_w_ew.sum()

    m_df = pd.DataFrame(records)
    summaries = []
    for strat, grp in m_df.groupby("strategy", sort=False):
        g = grp["gross"].to_numpy(float)
        n = grp["net"].to_numpy(float)
        cum_nav = np.cumprod(1.0 + n)
        peaks = np.maximum.accumulate(np.insert(cum_nav, 0, 1.0))[1:]
        mdd = float(np.min(cum_nav / peaks - 1.0))
        sh_g = float(np.sqrt(12.0) * g.mean() / g.std(ddof=1)) if len(g) > 1 and g.std(ddof=1) > 0 else 0.0
        sh_n = float(np.sqrt(12.0) * n.mean() / n.std(ddof=1)) if len(n) > 1 and n.std(ddof=1) > 0 else 0.0
        summaries.append(
            {
                "strategy": strat,
                "months": int(len(grp)),
                "window_start": str(grp["month"].min()),
                "window_end": str(grp["month"].max()),
                "cum_gross_2026_pct": round(float((np.prod(1.0 + g) - 1.0) * 100.0), 4),
                "cum_net_2026_pct": round(float((np.prod(1.0 + n) - 1.0) * 100.0), 4),
                "mean_ann_pct": round(float(1200.0 * g.mean()), 4),
                "vol_ann_pct": round(float(100.0 * np.sqrt(12.0) * g.std(ddof=1)), 4),
                "sharpe_gross": round(sh_g, 4),
                "sharpe_net_20bp": round(sh_n, 4),
                "nw_t_net": round(float(newey_west_tstat(n.tolist(), max_lag=3)), 2),
                "turnover_monthly": round(float(grp["turnover_monthly"].mean()), 4),
                "mdd_2026_pct": round(mdd * 100.0, 4),
                "win_months": int((n > 0).sum()),
                "cost_bps": cost_bps,
            }
        )
    return m_df, pd.DataFrame(summaries)


def summarize_daily_series(series: pd.Series, post_oct_cutoff: str = "2026-10-22") -> dict[str, object]:
    s2026 = series.loc[series.index >= pd.Timestamp("2026-01-01")].dropna()
    s_post_oct = s2026.loc[s2026.index >= pd.Timestamp(post_oct_cutoff)]
    s_dec = s2026.loc[s2026.index >= pd.Timestamp("2026-12-01")]

    def _stats(sub: pd.Series) -> tuple[int, float, float, float]:
        if len(sub) < 2:
            return len(sub), 0.0, 0.0, 0.0
        arr = sub.to_numpy(float)
        cum = float((np.prod(1.0 + arr) - 1.0) * 100.0)
        vol = float(arr.std(ddof=1))
        sharpe = float((arr.mean() / vol) * np.sqrt(252.0)) if vol > 0 else 0.0
        nav = np.cumprod(1.0 + arr)
        peaks = np.maximum.accumulate(np.insert(nav, 0, 1.0))[1:]
        mdd = float(np.min(nav / peaks - 1.0) * 100.0)
        return len(sub), round(cum, 2), round(sharpe, 2), round(mdd, 2)

    n_ytd, cum_ytd, sh_ytd, mdd_ytd = _stats(s2026)
    n_po, cum_po, sh_po, _ = _stats(s_post_oct)
    n_dec, cum_dec, _, _ = _stats(s_dec)
    return {
        "ytd_2026_days": n_ytd,
        "first_day": s2026.index.min().strftime("%Y-%m-%d") if len(s2026) else "",
        "last_day": s2026.index.max().strftime("%Y-%m-%d") if len(s2026) else "",
        "ytd_2026_cum_pct": cum_ytd,
        "ytd_2026_sharpe": sh_ytd,
        "ytd_2026_mdd_pct": mdd_ytd,
        "post_oct21_days": n_po,
        "post_oct21_cum_pct": cum_po,
        "post_oct21_sharpe": sh_po,
        "dec_2026_mtd_days": n_dec,
        "dec_2026_mtd_cum_pct": cum_dec,
    }


def run_live_update(root: Path = PROJECT_ROOT) -> dict[str, object]:
    all_tickers = {f"cty_{k}": v for k, v in EM_ETFS.items()}
    all_tickers.update({f"fac_{k}": v for k, v in FACTOR_ETFS.items()})

    fetched: dict[str, pd.Series] = {}
    with ThreadPoolExecutor(max_workers=12) as pool:
        futs = {pool.submit(fetch_yahoo_history, ticker, "2y"): key for key, ticker in all_tickers.items()}
        for fut in as_completed(futs):
            key = futs[fut]
            res = fut.result()
            if res is not None and len(res):
                fetched[key] = res

    missing_fac = sorted(k for k in all_tickers if k.startswith("fac_") and k not in fetched)
    missing_cty = sorted(all_tickers[k] for k in all_tickers if k.startswith("cty_") and k not in fetched)
    if missing_fac or len([k for k in fetched if k.startswith("cty_")]) < 20:
        raise RuntimeError(f"Missing required ETF price histories: fac={missing_fac}, cty_missing={missing_cty}")

    prices = pd.DataFrame(fetched).sort_index().ffill()
    latest_day = prices.index.max()
    as_of_slug = latest_day.strftime("%Y_%m_%d")

    spreads = build_factor_spreads(prices)
    out_oos = root / "reports" / "post_2025_oos_2026_12"
    out_live = root / "reports" / "live_readiness_2026_12"
    out_oos.mkdir(parents=True, exist_ok=True)
    out_live.mkdir(parents=True, exist_ok=True)

    # 1. Direct factor & portfolio summary across 2026 YTD, post-Oct-21, and Dec MTD
    factor_rows = []
    for col in (*STYLE_ORDER, "shrink_tilt_frozen", "static_ew_7fac", "benchmark_spy", "benchmark_eem", "benchmark_em22_ew"):
        row = {"factor_or_portfolio": col, **summarize_daily_series(spreads[col])}
        factor_rows.append(row)
    df_fac_summary = pd.DataFrame(factor_rows)
    df_fac_summary.to_csv(out_oos / "direct_factor_etf_daily_2026_12.csv", index=False, lineterminator="\n")

    # 2. Monthly 12-month matrix (2026-01 through 2026-12)
    s2026 = spreads.loc[spreads.index >= pd.Timestamp("2026-01-01")]
    monthly_mat = ((1.0 + s2026).resample("ME").prod() - 1.0) * 100.0
    monthly_mat.index = monthly_mat.index.strftime("%Y-%m")
    monthly_T = monthly_mat.T.round(2)
    monthly_T["ytd_2026_cum_pct"] = (((1.0 + s2026).prod(axis=0) - 1.0) * 100.0).round(2)
    monthly_T.reset_index(names="factor_or_portfolio").to_csv(
        out_oos / "monthly_factor_matrix_2026_12_pct.csv", index=False, lineterminator="\n"
    )

    # 3. Walk-forward vs frozen shrinkage monthly portfolio table (with 20 bp turnover cost)
    wf_monthly, wf_summary = compute_walkforward_monthly_tilt(spreads, cost_bps=20.0)
    wf_monthly.to_csv(out_oos / "etf_timing_monthly_2026_12.csv", index=False, lineterminator="\n")
    wf_summary.to_csv(out_oos / "etf_timing_portfolios_2026_12.csv", index=False, lineterminator="\n")

    # 4. 22 MSCI EM Country ETFs full-year 2026 & December table
    ret_all = prices.pct_change()
    cty_rows = []
    for k, ticker in sorted(EM_ETFS.items()):
        col = f"cty_{k}"
        if col not in ret_all.columns:
            continue
        cty_rows.append({"country": k.upper(), "etf": ticker, **summarize_daily_series(ret_all[col])})
    df_cty = pd.DataFrame(cty_rows).sort_values("ytd_2026_cum_pct", ascending=False)
    df_cty.to_csv(out_oos / "em_countries_2026_12.csv", index=False, lineterminator="\n")

    # 5. Latest 15-trading-day day-by-day monitor CSVs in live_readiness_2026_12
    recent_days = list(s2026.index[-15:])
    day_matrix = pd.DataFrame(index=s2026.columns)
    for d in recent_days:
        day_matrix[d.strftime("%m-%d")] = (s2026.loc[d] * 100.0).round(2)
    day_matrix["dec_2026_mtd_pct"] = (
        ((1.0 + s2026.loc[s2026.index >= pd.Timestamp("2026-12-01")]).prod(axis=0) - 1.0) * 100.0
    ).round(2)
    day_matrix["post_oct21_pct"] = (
        ((1.0 + s2026.loc[s2026.index >= pd.Timestamp("2026-10-22")]).prod(axis=0) - 1.0) * 100.0
    ).round(2)
    day_matrix["ytd_2026_pct"] = (((1.0 + s2026).prod(axis=0) - 1.0) * 100.0).round(2)
    day_matrix.reset_index(names="factor_or_portfolio").to_csv(
        out_live / f"em_day_by_day_comparison_{as_of_slug}.csv", index=False, lineterminator="\n"
    )
    df_cty.to_csv(out_live / f"em_countries_day_by_day_{as_of_slug}.csv", index=False, lineterminator="\n")

    return {
        "latest_trading_day": latest_day.strftime("%Y-%m-%d"),
        "trading_days_2026": int(len(s2026)),
        "etfs_fetched": len(fetched),
        "delisted_or_unavailable_country_etfs": missing_cty,
        "out_oos_dir": str(out_oos.relative_to(root)),
        "out_live_dir": str(out_live.relative_to(root)),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Update 2026 OOS tradable EM & factor ETF tables through latest session.")
    parser.add_argument("--root", type=Path, default=PROJECT_ROOT)
    args = parser.parse_args(argv)
    summary = run_live_update(args.root)
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
