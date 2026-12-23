"""Generate December 2026 MTD corrected-cost factor summary and day-by-day tracking through latest bar.

Reads the extended local panel (Binance Vision daily klines and OI metrics through 2026-12-21;
OKX daily UTC candles and 8h funding rates through 2026-12-22) without forward-filling Binance
Vision's monthly-only funding dump. Writes:
- ``CryptoFactors/reports/corrected_cost/december_2026_mtd_corrected.csv``
- ``CryptoFactors/reports/live_readiness_2026_12/crypto_day_by_day_comparison_2026_12_22.csv``
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from crypto_factors.backtest import COST_BPS, backtest_factor, metrics
from crypto_factors.backtest_perp import BIG_POOL, FACTORS, pool_panel
from crypto_factors.oos_okx import build as build_okx
from crypto_factors.rerun_corrected_costs import default_output_dir, default_panel_root, load_panel, write_table
from crypto_factors.rerun_corrected_extensions import NAME_EN, OKX_FACTORS, as_utc, books_by_gap, series_from_book


def repo_root() -> Path:
    return Path(__file__).resolve().parents[3]


def build_december_update(
    panel_root: Path | None = None,
    output_dir: Path | None = None,
) -> dict[str, object]:
    p_root = panel_root or default_panel_root()
    out_corr = output_dir or default_output_dir()
    root = repo_root()
    out_live = root / "CryptoFactors" / "reports" / "live_readiness_2026_12"
    out_live.mkdir(parents=True, exist_ok=True)

    panel = load_panel(p_root)
    panel["day"] = as_utc(panel["day"])

    daily_series: dict[str, pd.Series] = {}
    meta_rows: list[dict[str, object]] = []

    wide_valid = panel.dropna(subset=["fwd_ret"])
    for b_name, sub in (
        ("Benchmark: BTCUSDT", wide_valid[wide_valid["sym"] == "BTCUSDT"]),
        ("Benchmark: ETHUSDT", wide_valid[wide_valid["sym"] == "ETHUSDT"]),
        ("Benchmark: Big-24 Equal-Weight", wide_valid[wide_valid["sym"].isin(BIG_POOL)]),
        ("Benchmark: Wide-105 Equal-Weight", wide_valid),
    ):
        s = sub.groupby("day")["fwd_ret"].mean()
        s.index = as_utc(s.index)
        daily_series[b_name] = s

    # Binance Vision daily-updated corrected-cost long-short books (5 bp per side on both legs)
    for col, cn_name, direction, pool, _kind in FACTORS:
        if col not in panel.columns:
            continue
        en_name = NAME_EN.get(cn_name, cn_name)
        book = backtest_factor(pool_panel(panel, col_filter := pool), col, direction)
        s = series_from_book(book, "ls")
        key = f"Binance L/S: {en_name} ({col_filter})"
        daily_series[key] = s

    # OKX cross-exchange daily candles + 8h realized funding through 2026-12-22
    okx_path = p_root / "data_okx" / "okx_panel.parquet"
    okx_max_day = ""
    if okx_path.is_file():
        okx_raw = pd.read_parquet(okx_path)
        okx_built = build_okx(okx_raw)
        okx_built["day"] = as_utc(okx_built["day"])
        okx_max_day = okx_built["day"].max().strftime("%Y-%m-%d")
        btc_okx = okx_built.loc[okx_built["sym"] == "BTC"].dropna(subset=["fwd_ret"]).set_index("day")["fwd_ret"]
        daily_series["OKX Benchmark: BTC-USDT"] = btc_okx
        for col, name, direction, _b_ref in OKX_FACTORS:
            if col not in okx_built.columns:
                continue
            books = books_by_gap(okx_built, col, direction)
            if books:
                latest_book = books[-1]
                daily_series[f"OKX L/S: {name}"] = series_from_book(latest_book, "ls")

    dec_start = pd.Timestamp("2026-12-01", tz="UTC")
    post_pub = pd.Timestamp("2026-06-19", tz="UTC")

    for label, ser in daily_series.items():
        clean = ser.dropna().sort_index()
        dec_sub = clean.loc[clean.index >= dec_start]
        pp_sub = clean.loc[clean.index >= post_pub]
        dec_cum = float(np.prod(1.0 + dec_sub.to_numpy(float)) - 1.0) if len(dec_sub) else float("nan")
        pp_scored = metrics(pp_sub.to_numpy(float)) if len(pp_sub) >= 5 else None
        meta_rows.append(
            {
                "series": label,
                "cost_bps_per_side": 0.0 if "Benchmark" in label else float(COST_BPS),
                "dec_2026_return_days": int(len(dec_sub)),
                "dec_first_signal_day": dec_sub.index.min().strftime("%Y-%m-%d") if len(dec_sub) else "",
                "dec_last_signal_day": dec_sub.index.max().strftime("%Y-%m-%d") if len(dec_sub) else "",
                "dec_last_realized_close_day": (
                    (dec_sub.index.max() + pd.Timedelta(days=1)).strftime("%Y-%m-%d") if len(dec_sub) else ""
                ),
                "dec_2026_mtd_return_pct": round(dec_cum * 100.0, 3) if not np.isnan(dec_cum) else None,
                "postpub_from_2026_06_19_days": int(len(pp_sub)),
                "postpub_cum_return_pct": round(pp_scored["tot"] * 100.0, 3) if pp_scored else None,
                "postpub_sharpe": round(pp_scored["sharpe"], 4) if pp_scored else None,
                "postpub_max_dd_pct": round(pp_scored["mdd"] * 100.0, 3) if pp_scored else None,
            }
        )

    write_table(out_corr / "december_2026_mtd_corrected.csv", meta_rows)

    # Day-by-day matrix across December 2026 signal dates -> realized close dates (up to 2026-12-22)
    df_all = pd.DataFrame(daily_series).sort_index()
    dec_df = df_all.loc[df_all.index >= pd.Timestamp("2026-12-08", tz="UTC")]
    day_cols: dict[str, pd.Series] = {}
    for sig_d in dec_df.index:
        real_d = sig_d + pd.Timedelta(days=1)
        day_cols[f"{real_d.strftime('%Y-%m-%d')}(sig_{sig_d.strftime('%m-%d')})"] = (df_all.loc[sig_d] * 100.0).round(2)
    day_mat = pd.DataFrame(day_cols)
    dec_full = df_all.loc[df_all.index >= dec_start]
    day_mat["dec_2026_mtd_pct"] = (((1.0 + dec_full.fillna(0.0)).prod(axis=0) - 1.0) * 100.0).round(2)
    # Mark Binance monthly-only funding row explicitly as NA in December rather than 0.0
    for idx_name in day_mat.index:
        if idx_name == "Binance L/S: Funding rate (big)":
            day_mat.loc[idx_name, "dec_2026_mtd_pct"] = np.nan

    as_of_slug = okx_max_day.replace("-", "_") if okx_max_day else "2026_12_21"
    day_mat.reset_index(names="strategy_or_factor").to_csv(
        out_live / f"crypto_day_by_day_comparison_{as_of_slug}.csv",
        index=False,
        lineterminator="\n",
    )
    return {
        "binance_panel_last_day": panel["day"].max().strftime("%Y-%m-%d"),
        "okx_panel_last_day": okx_max_day,
        "series_summarized": len(meta_rows),
    }


if __name__ == "__main__":
    print(json.dumps(build_december_update(), indent=2))
