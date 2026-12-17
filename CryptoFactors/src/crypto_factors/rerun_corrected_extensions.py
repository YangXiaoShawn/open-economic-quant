"""Rerun the CryptoFactors tables that were still on the pre-correction books.

The gate, lookback, quantile, basket membership and rebalance interval are the
published constants. Nothing here is chosen on the post-publication sample.
Locked published files are read and not written. New tables go under
``reports/corrected_cost/``.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from crypto_factors.backtest import COST_BPS, backtest_factor, metrics
from crypto_factors.backtest_perp import BIG_POOL, FACTORS, pool_panel
from crypto_factors.backtest_real import backtest_real
from crypto_factors.costs import cost_from_traded, leg_traded_notional, overlay_rebalance_costs
from crypto_factors.deploy_spot import bench, zc
from crypto_factors.oos_validate import resmooth
from crypto_factors.rerun_corrected_costs import (
    default_output_dir,
    default_panel_root,
    display_path,
    load_panel,
    publication_panel,
    write_table,
)
from oeq_core.factors import inverse_volatility_weights, volatility_target_weights

PUBLICATION_DATE = "2026-06-19"
POST_CUTOFF = "2026-06-01"
LOOKBACK = 20
GATE_DAYS = 5
GATE_LEVEL = -0.015
GATE_SCALE = 0.25
TARGET_VOL = 0.15
MAX_LEVERAGE = 1.5
BASKET_COST_BPS = 15.0
BASKET_REBAL = 7
SLEEVES = (
    ("低价位振幅", "AMP_lo_f", -1, "wide"),
    ("资金费率", "FUND_f", -1, "big"),
    ("散户多空比", "GLS_f", -1, "big"),
)
PRODUCTS = (
    ("product_a", "wide", (("AMP_lo_f", -1), ("FUND_f", -1)), 15),
    ("product_b", "big", (("AMP_lo_f", -1), ("FUND_f", -1), ("GLS_f", -1)), 8),
)
SWEEP_FACTORS = (
    ("REV_hi_f", "Ideal reversal", -1, "wide", "REV_hi", "sum"),
    ("AMP_lo_f", "Low-price range", -1, "wide", "AMP_lo", "mean"),
    ("MOM_f", "Cross-sectional momentum", 1, "wide", None, None),
    ("OFIbig_f", "Large taker buys", 1, "big", "OFI_big", "mean"),
    ("FUND_f", "Funding rate", -1, "big", None, None),
    ("GLS_f", "Retail long/short ratio", -1, "big", None, None),
)
OKX_FACTORS = (
    ("FUND_f", "Funding rate", -1, "Funding rate"),
    ("AMP_f", "OKX daily range", -1, "Low-price range"),
    ("REV_f", "OKX 5-day reversal", -1, "Ideal reversal"),
    ("MOM_f", "OKX 10-day momentum", 1, "Cross-sectional momentum"),
)
NAME_EN = {
    "理想反转": "Ideal reversal",
    "截面动量": "Cross-sectional momentum",
    "低价位振幅": "Low-price range",
    "主动买入率": "Taker buy ratio",
    "大额主动买": "Large taker buys",
    "资金费率": "Funding rate",
    "持仓量变化": "Open-interest change",
    "散户多空比": "Retail long/short ratio",
    "大户多空比": "Top-trader long/short ratio",
}


def as_utc(values) -> pd.DatetimeIndex:
    stamps = pd.to_datetime(values, utc=True)
    if isinstance(stamps, pd.Series):
        stamps = pd.DatetimeIndex(stamps)
    return pd.DatetimeIndex(stamps)


def series_from_book(book: pd.DataFrame, column: str) -> pd.Series:
    return pd.Series(book[column].to_numpy(float), index=as_utc(book["day"]))


def arithmetic_sharpe(values: pd.Series) -> float:
    """Pipeline overlay Sharpe: mean over sample standard deviation, times sqrt(365)."""
    sample = values.dropna().to_numpy(float)
    if len(sample) < 5:
        return float("nan")
    deviation = float(sample.std(ddof=1))
    if deviation == 0.0:
        return float("nan")
    return float(sample.mean() / deviation * np.sqrt(365.0))


def metric_row(name: str, window: str, values: pd.Series, turnover: float, cost_bps: float) -> dict[str, object]:
    clean = values.dropna()
    scored = metrics(clean.to_numpy(float))
    if scored is None:
        raise SystemExit(f"{name} {window} has too few days to score")
    return {
        "strategy": name,
        "window": window,
        "n_days": int(len(clean)),
        "first_return_day": clean.index.min().strftime("%Y-%m-%d"),
        "last_return_day": clean.index.max().strftime("%Y-%m-%d"),
        "ann_return": scored["ann"],
        "volatility": scored["vol"],
        "sharpe": scored["sharpe"],
        "max_drawdown": scored["mdd"],
        "nav": 1.0 + scored["tot"],
        "turnover": float(turnover),
        "cost_bps": float(cost_bps),
    }


def slice_from(series: pd.Series, start: str) -> pd.Series:
    return series.loc[series.index >= pd.Timestamp(start, tz="UTC")].dropna()


def published_return_dates(root: Path) -> pd.DatetimeIndex:
    path = root / "CryptoFactors" / "data" / "results" / "equity_perp.csv"
    nav = pd.read_csv(path, index_col=0)
    dates = as_utc(nav.index)
    if len(dates) < 3:
        raise SystemExit("equity_perp.csv does not have a return window")
    return dates[1:]


def sleeve_returns(panel: pd.DataFrame) -> pd.DataFrame:
    columns = {}
    for name, column, direction, pool in SLEEVES:
        book = backtest_factor(pool_panel(panel, pool), column, direction)
        columns[name] = series_from_book(book, "ls")
    return pd.DataFrame(columns)


def align_overlay(returns: pd.DataFrame, published: pd.DatetimeIndex) -> tuple[pd.DataFrame, int]:
    """Line the corrected sleeves up with the published overlay dates.

    Days before a sleeve's first real return are zero, which is what the
    published NAV does while that sleeve is flat. Gaps after a sleeve has
    started are dropped rather than filled.
    """
    later = returns.dropna().index
    extra = later[later > published.max()] if len(later) else later
    index = published.union(pd.DatetimeIndex(extra)).sort_values()
    aligned = returns.reindex(index)
    for column in aligned.columns:
        first = returns[column].first_valid_index()
        if first is None:
            continue
        aligned.loc[aligned.index < first, column] = 0.0
    dropped = int(aligned.isna().any(axis=1).sum())
    return aligned.dropna(), dropped


def _mean_notional(exposures: list[dict[str, float]]) -> float:
    previous: dict[str, float] | None = None
    traded: list[float] = []
    for current in exposures:
        if previous is None:
            traded.append(0.0)
        else:
            names = set(previous) | set(current)
            change = sum(abs(float(current.get(name, 0.0)) - float(previous.get(name, 0.0))) for name in names)
            traded.append(change * 2.0)
        previous = current
    return float(np.mean(traded)) if traded else 0.0


def frozen_overlay(frame: pd.DataFrame) -> dict[str, tuple[pd.Series, float]]:
    """Published overlay recipe at ``COST_BPS`` per side. Constants are not tuned."""
    names = [name for name, *_ in SLEEVES]
    missing = [name for name in names if name not in frame.columns]
    if missing:
        raise SystemExit(f"overlay is missing sleeves: {', '.join(missing)}")
    rets = {name: frame[name].to_numpy(float) for name in names}
    count = len(frame)
    index = frame.index
    equal = [sum(rets[name][day] for name in names) / 3.0 for day in range(count)]
    equal_scale = volatility_target_weights(
        equal, target_vol=TARGET_VOL, lookback=LOOKBACK, max_leverage=MAX_LEVERAGE, annualization=365.0
    )
    equal_exposures = [{name: equal_scale[day] / 3.0 for name in names} for day in range(count)]
    equal_cost = overlay_rebalance_costs(equal_exposures, COST_BPS)
    targeted = [equal[day] * equal_scale[day] - equal_cost[day] for day in range(count)]

    inverse_gross: list[float] = []
    inverse_weights: list[dict[str, float]] = []
    for day in range(count):
        if day < LOOKBACK:
            weights = {name: 1.0 / 3.0 for name in names}
        else:
            history = {name: list(rets[name][day - LOOKBACK : day]) for name in names}
            weights = inverse_volatility_weights(history, min_periods=LOOKBACK)
            if sum(rets["资金费率"][day - GATE_DAYS : day]) < GATE_LEVEL:
                weights["资金费率"] *= GATE_SCALE
                scale = sum(weights.values())
                weights = {name: weights[name] / scale for name in names}
        inverse_weights.append(weights)
        inverse_gross.append(sum(weights[name] * rets[name][day] for name in names))
    inverse_scale = volatility_target_weights(
        inverse_gross, target_vol=TARGET_VOL, lookback=LOOKBACK, max_leverage=MAX_LEVERAGE, annualization=365.0
    )
    inverse_cost = overlay_rebalance_costs(inverse_weights, COST_BPS)
    scaled_exposures = [
        {name: inverse_scale[day] * inverse_weights[day][name] for name in names} for day in range(count)
    ]
    scaled_cost = overlay_rebalance_costs(scaled_exposures, COST_BPS)
    gated = [inverse_gross[day] - inverse_cost[day] for day in range(count)]
    gated_targeted = [inverse_gross[day] * inverse_scale[day] - scaled_cost[day] for day in range(count)]
    static_weights = [{name: 1.0 / 3.0 for name in names} for _ in range(count)]
    built = {
        "static_equal_weight": (equal, _mean_notional(static_weights)),
        "volatility_targeted_15pct": (targeted, _mean_notional(equal_exposures)),
        "inv_vol_funding_squeeze_gated": (gated, _mean_notional(inverse_weights)),
        "inv_vol_funding_gated_voltarget_15pct": (gated_targeted, _mean_notional(scaled_exposures)),
    }
    return {
        name: (pd.Series(values, index=index), turnover)
        for name, (values, turnover) in built.items()
    }


def overlay_table(panel: pd.DataFrame, root: Path) -> list[dict[str, object]]:
    aligned, dropped = align_overlay(sleeve_returns(panel), published_return_dates(root))
    books = frozen_overlay(aligned)
    published_end = published_return_dates(root).max()
    rows = []
    windows = {
        "published_nav_dates": aligned.index <= published_end,
        "extended_panel": pd.Series(True, index=aligned.index),
        "post_cutoff_2026_06_01": aligned.index >= pd.Timestamp(POST_CUTOFF, tz="UTC"),
    }
    for strategy, (series, turnover) in books.items():
        for window, mask in windows.items():
            sample = series.loc[mask]
            if len(sample.dropna()) < 5:
                continue
            row = metric_row(strategy, window, sample, turnover, COST_BPS)
            row["sharpe_arithmetic"] = arithmetic_sharpe(sample)
            row["dropped_gap_days"] = dropped
            row["gate_level"] = GATE_LEVEL
            row["gate_scale"] = GATE_SCALE
            row["lookback"] = LOOKBACK
            rows.append(row)
    return rows


def contiguous_starts(days: pd.DatetimeIndex, gap: int = 3) -> list[pd.Timestamp]:
    """First day of each run. A hole longer than ``gap`` days starts a new run."""
    if len(days) == 0:
        return []
    ordered = pd.DatetimeIndex(sorted(days.unique()))
    starts = [ordered[0]]
    for previous, current in zip(ordered[:-1], ordered[1:]):
        if (current - previous) > pd.Timedelta(days=gap):
            starts.append(current)
    return starts


def day_runs(days: pd.DatetimeIndex, gap: int = 3) -> list[tuple[pd.Timestamp, pd.Timestamp | None]]:
    starts = contiguous_starts(days, gap)
    return [(start, starts[index + 1] if index + 1 < len(starts) else None) for index, start in enumerate(starts)]


def books_by_gap(frame: pd.DataFrame, column: str, direction: int, gap: int = 3) -> list[pd.DataFrame]:
    """Backtest each contiguous run on its own so holdings do not cross a hole."""
    usable = frame.dropna(subset=[column, "fwd_ret"]).copy()
    if usable.empty:
        return []
    usable["_day"] = as_utc(usable["day"])
    books = []
    for start, stop in day_runs(pd.DatetimeIndex(sorted(usable["_day"].unique())), gap):
        chosen = usable.loc[usable["_day"] >= start]
        if stop is not None:
            chosen = chosen.loc[chosen["_day"] < stop]
        book = backtest_factor(chosen.drop(columns="_day"), column, direction)
        if len(book):
            books.append(book)
    return books


def okx_table(panel_root: Path, output_dir: Path) -> list[dict[str, object]]:
    from crypto_factors.oos_okx import build

    path = panel_root / "data_okx" / "okx_panel.parquet"
    if not path.is_file():
        raise SystemExit("OKX panel is missing")
    panel = build(pd.read_parquet(path))
    panel["day"] = as_utc(panel["day"])
    reference = {}
    corrected = output_dir / "factor_transfer_corrected.csv"
    if corrected.is_file():
        table = pd.read_csv(corrected)
        reference = dict(zip(table["factor"], table["sharpe"]))
    rows = []
    for column, name, direction, binance_name in OKX_FACTORS:
        if column not in panel.columns:
            continue
        for book in books_by_gap(panel, column, direction):
            series = series_from_book(book, "ls")
            if len(series) < 5:
                continue
            start = series.index.min()
            row = metric_row(name, f"from_{start.strftime('%Y-%m-%d')}", series, float(book["traded"].mean()), COST_BPS)
            binance = reference.get(binance_name)
            row["binance_publication_sharpe"] = binance
            row["same_sign_as_publication"] = (
                None if binance is None else bool((row["sharpe"] > 0) == (float(binance) > 0))
            )
            row["run_first_day"] = start.strftime("%Y-%m-%d")
            row["run_last_day"] = series.index.max().strftime("%Y-%m-%d")
            rows.append(row)
    if not rows:
        raise SystemExit("OKX panel produced no return rows")
    return rows


def _scored(panel: pd.DataFrame, product: tuple) -> pd.DataFrame:
    name, pool, factors, count = product
    frame = pool_panel(panel, pool).copy()
    frame["SCORE"] = sum(zc(frame, column, sign) for column, sign in factors)
    return frame.dropna(subset=["SCORE"])


def basket_book(frame: pd.DataFrame, top_k: int, rebalance: int, cost_bps: float) -> tuple[pd.Series, pd.Series]:
    """Equal-weight long-only basket. Cost uses traded notional, including reweighting."""
    usable = frame.dropna(subset=["fwd_ret"]).copy()
    days = list(usable["day"].drop_duplicates().sort_values())
    by_day = {day: group for day, group in usable.groupby("day", sort=False)}
    held: set[str] = set()
    returns: list[float] = []
    traded: list[float] = []
    for index, day in enumerate(days):
        group = by_day[day]
        if index % rebalance == 0:
            ranked = group.dropna(subset=["SCORE"])
            if ranked["sym"].nunique() >= top_k:
                target = set(ranked.nlargest(top_k, "SCORE")["sym"])
                turnover = leg_traded_notional(held, target)
                held = target
            else:
                turnover = 0.0
        else:
            turnover = 0.0
        owned = group[group["sym"].isin(held)]
        gross = float(owned["fwd_ret"].mean()) if len(owned) else 0.0
        if np.isnan(gross):
            gross = 0.0
        returns.append(gross - cost_from_traded(turnover, cost_bps))
        traded.append(turnover)
    index = as_utc(days)
    return pd.Series(returns, index=index), pd.Series(traded, index=index)


def product_books(panel: pd.DataFrame) -> dict[str, tuple[pd.Series, pd.Series]]:
    books = {}
    for product in PRODUCTS:
        name, pool, _factors, count = product
        frame = _scored(panel, product)
        gross, traded = basket_book(frame, count, BASKET_REBAL, BASKET_COST_BPS)
        market = bench(frame)
        market.index = as_utc(market.index)
        hedged = (gross - market.reindex(gross.index)).dropna()
        books[f"{name}_long_only"] = (gross, traded)
        books[f"{name}_hedged"] = (hedged, traded.reindex(hedged.index))
    return books


def month_labels(index: pd.DatetimeIndex) -> list[str]:
    months = sorted({stamp.strftime("%Y-%m") for stamp in index if stamp.strftime("%Y-%m") >= "2026-06"})
    complete = []
    for month in months:
        year, month_number = (int(part) for part in month.split("-"))
        last = pd.Timestamp(year=year, month=month_number, day=1, tz="UTC") + pd.offsets.MonthEnd(0)
        if index.max() >= last:
            complete.append(month)
    return complete


def _month_stats(series: pd.Series, month: str) -> tuple[float, int] | None:
    sample = series.loc[series.index.strftime("%Y-%m") == month].dropna()
    if len(sample) < 5:
        return None
    return float(np.prod(1.0 + sample.to_numpy(float)) - 1.0), int(len(sample))


def published_month_map(root: Path) -> dict[str, float]:
    path = root / "CryptoFactors" / "reports" / "postpub_composite_summary.csv"
    found: dict[str, float] = {}
    if not path.is_file():
        return found
    table = pd.read_csv(path)
    labels = {
        "June 2026": "2026-06",
        "July 2026": "2026-07",
        "August 2026": "2026-08",
        "Post-publication cumulative (Jun-Aug 2026)": "2026-06_to_2026-08",
    }
    for _, row in table.iterrows():
        for prefix, key in labels.items():
            if str(row["window"]).startswith(prefix):
                found[key] = float(row["market_neutral_return_pct"]) / 100.0
    return found


def postpub_tables(panel: pd.DataFrame, root: Path) -> tuple[list[dict[str, object]], list[dict[str, object]]]:
    monthly: list[dict[str, object]] = []
    windows: list[dict[str, object]] = []
    published = published_month_map(root)
    books: dict[str, tuple[pd.Series, float]] = {}
    wide = panel.dropna(subset=["fwd_ret"])
    for label, frame in (
        ("benchmark_wide_equal_weight", wide),
        ("benchmark_big_equal_weight", wide[wide["sym"].isin(BIG_POOL)]),
    ):
        grouped = frame.groupby("day")["fwd_ret"].mean()
        books[label] = (pd.Series(grouped.to_numpy(float), index=as_utc(grouped.index)), 0.0)
    btc = wide[wide["sym"] == "BTCUSDT"].set_index("day")["fwd_ret"]
    books["benchmark_btc"] = (pd.Series(btc.to_numpy(float), index=as_utc(btc.index)), 0.0)
    for column, name, direction, pool, _kind in FACTORS:
        if column not in panel.columns:
            continue
        label = NAME_EN.get(name, name)
        book = backtest_factor(pool_panel(panel, pool), column, direction)
        books[f"long_short_{label}"] = (series_from_book(book, "ls"), float(book["traded"].mean()))
        real = backtest_real(panel, column, direction, pool)
        if len(real):
            books[f"funding_accrual_{label}"] = (series_from_book(real, "ls_real"), float("nan"))
            books[f"long_only_excess_{label}"] = (series_from_book(real, "long_only"), float("nan"))
    for name, (series, turnover) in product_books(panel).items():
        books[name] = (series, float(turnover.mean()))

    months = month_labels(as_utc(panel["day"]))
    for name, (series, turnover) in books.items():
        cost = BASKET_COST_BPS if name.startswith("product_") else (0.0 if name.startswith("benchmark_") else COST_BPS)
        for month in months:
            stats = _month_stats(series, month)
            if stats is None:
                continue
            compounded, days = stats
            row = {
                "strategy": name,
                "month": month,
                "n_days": days,
                "return": compounded,
                "cost_bps": cost,
                "published_product_b_hedged_return": published.get(month) if name == "product_b_hedged" else None,
            }
            monthly.append(row)
        for window, start in (("from_2026_06_01", POST_CUTOFF), ("from_publication_date", PUBLICATION_DATE)):
            sample = slice_from(series, start)
            if len(sample) < 5:
                continue
            row = metric_row(name, window, sample, turnover, cost)
            if name == "product_b_hedged" and window == "from_2026_06_01":
                row["published_jun_aug_return"] = published.get("2026-06_to_2026-08")
            windows.append(row)
    return monthly, windows


def segment_row(panel: pd.DataFrame) -> dict[str, object]:
    """Frozen product B hedge from the publication date, not from the better window."""
    series, traded = product_books(panel)["product_b_hedged"]
    sample = slice_from(series, PUBLICATION_DATE)
    turnover = traded.reindex(sample.index)
    row = metric_row("product_b_hedged", "from_publication_date", sample, float(turnover.mean()), BASKET_COST_BPS)
    if row["first_return_day"] < PUBLICATION_DATE:
        raise SystemExit("post-publication segment starts before the publication date")
    row["window_id"] = "from_publication_date"
    row["published_on"] = PUBLICATION_DATE
    return row


def funding_rows(panel: pd.DataFrame) -> list[dict[str, object]]:
    rows = []
    for window, frame in (("publication_cut", publication_panel(panel)), ("extended_panel", panel)):
        book = backtest_real(frame, "FUND_f", -1, "big")
        if len(book) < 5:
            continue
        denominator = float(book["price"].sum() + book["fund_pnl"].sum())
        share = float(book["fund_pnl"].sum() / denominator) if denominator else float("nan")
        for column in ("price", "fund_pnl", "ls_price", "ls_real", "long_only"):
            scored = metrics(book[column].to_numpy(float))
            if scored is None:
                continue
            rows.append(
                {
                    "window": window,
                    "component": column,
                    "n_days": int(len(book)),
                    "first_return_day": as_utc(book["day"]).min().strftime("%Y-%m-%d"),
                    "last_return_day": as_utc(book["day"]).max().strftime("%Y-%m-%d"),
                    "sharpe": scored["sharpe"],
                    "ann_return": scored["ann"],
                    "nav": 1.0 + scored["tot"],
                    "max_drawdown": scored["mdd"],
                    "carry_share_of_price_plus_carry": share,
                    "includes_turnover_cost": column in {"ls_price", "ls_real", "long_only"},
                    "cost_bps": COST_BPS,
                }
            )
    return rows


def sweep_rows(panel: pd.DataFrame) -> tuple[list[dict[str, object]], list[str]]:
    """Parameter grid on the publication cut. The default is not re-selected."""
    import crypto_factors.backtest as backtest

    cut = publication_panel(panel)
    rows: list[dict[str, object]] = []
    missing: list[str] = []
    original = backtest.QUANTILE
    try:
        for column, name, direction, pool, raw, how in SWEEP_FACTORS:
            if raw is not None:
                if raw not in cut.columns:
                    missing.append(f"{name} smoothing window: column {raw} is not on the panel")
                else:
                    backtest.QUANTILE = 5
                    for window in (2, 3, 5, 8, 13):
                        smoothed = resmooth(cut, raw, window, how)
                        book = backtest_factor(pool_panel(smoothed, pool), "_tmp", direction)
                        scored = metrics(book["ls"].to_numpy(float))
                        if scored is None:
                            continue
                        rows.append(
                            {
                                "factor": name,
                                "axis": "smoothing_window",
                                "value": window,
                                "published_default": window == 5,
                                "sharpe": scored["sharpe"],
                                "n_days": int(len(book)),
                            }
                        )
            if column not in cut.columns:
                missing.append(f"{name} quantile sweep: column {column} is not on the panel")
                continue
            for quantile in (3, 4, 5, 8, 10):
                backtest.QUANTILE = quantile
                book = backtest_factor(pool_panel(cut, pool), column, direction)
                scored = metrics(book["ls"].to_numpy(float))
                if scored is None:
                    continue
                rows.append(
                    {
                        "factor": name,
                        "axis": "quantile",
                        "value": quantile,
                        "published_default": quantile == 5,
                        "sharpe": scored["sharpe"],
                        "n_days": int(len(book)),
                    }
                )
    finally:
        backtest.QUANTILE = original
    return rows, missing


def write_figure(panel: pd.DataFrame, output_dir: Path) -> Path | None:
    try:
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except Exception:
        return None
    books = product_books(panel)
    hedged, _traded = books["product_b_hedged"]
    hedged = slice_from(hedged, POST_CUTOFF)
    if hedged.empty:
        return None
    figure, axis = plt.subplots(figsize=(8, 4.5))
    axis.plot(hedged.index, (1.0 + hedged).cumprod() - 1.0, color="black", label="Product B hedged")
    sleeves = sleeve_returns(panel)
    for column, label, color in (
        ("资金费率", "Funding rate", "#eb6834"),
        ("散户多空比", "Retail long/short ratio", "#1baf7a"),
        ("低价位振幅", "Low-price range", "#2a78d6"),
    ):
        series = slice_from(sleeves[column], POST_CUTOFF)
        axis.plot(series.index, (1.0 + series).cumprod() - 1.0, color=color, label=label)
    axis.axhline(0.0, color="#bbbbbb", linewidth=0.8)
    axis.set_ylabel("Cumulative return since 2026-06-01")
    axis.legend(frameon=False)
    figure.tight_layout()
    path = output_dir / "equity_postpub_corrected.png"
    figure.savefig(path, dpi=120)
    plt.close(figure)
    return path


def run_command(command: str, panel: pd.DataFrame, panel_root: Path, output_dir: Path, root: Path) -> list[tuple[str, str]]:
    notes: list[tuple[str, str]] = []
    if command in {"overlays", "all"}:
        write_table(output_dir / "overlay_corrected.csv", overlay_table(panel, root))
    if command in {"okx", "all"}:
        try:
            write_table(output_dir / "okx_replication_corrected.csv", okx_table(panel_root, output_dir))
        except SystemExit as exc:
            notes.append(("okx_replication", str(exc)))
    if command in {"postpub", "all"}:
        monthly, windows = postpub_tables(panel, root)
        write_table(output_dir / "postpub_monthly_corrected.csv", monthly)
        write_table(output_dir / "postpub_windows_corrected.csv", windows)
        write_table(output_dir / "postpub_segment.csv", [segment_row(panel)])
    if command in {"baskets", "all"}:
        rows = []
        for name, (series, traded) in product_books(panel).items():
            rows.append(metric_row(name, "extended_panel", series, float(traded.mean()), BASKET_COST_BPS))
            publication = slice_from(series, "2024-06-01")
            publication = publication.loc[publication.index <= pd.Timestamp("2026-05-30", tz="UTC")]
            if len(publication) >= 5:
                rows.append(
                    metric_row(
                        name,
                        "through_2026_05_30",
                        publication,
                        float(traded.reindex(publication.index).mean()),
                        BASKET_COST_BPS,
                    )
                )
        write_table(output_dir / "weekly_basket_corrected.csv", rows)
    if command in {"funding", "all"}:
        write_table(output_dir / "funding_accrual_corrected.csv", funding_rows(panel))
    if command in {"sweep", "all"}:
        swept, missing = sweep_rows(panel)
        write_table(output_dir / "param_sweep_corrected.csv", swept)
        for reason in missing:
            notes.append(("param_sweep", reason))
    if command in {"figures", "all"}:
        figure = write_figure(panel, output_dir)
        if figure is None:
            notes.append(("equity_postpub_corrected", "matplotlib could not draw the corrected post-publication figure"))
    return notes


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Rerun the remaining CryptoFactors tables at the corrected cost.")
    parser.add_argument(
        "command",
        nargs="?",
        default="all",
        choices=("all", "overlays", "okx", "postpub", "baskets", "funding", "sweep", "figures"),
    )
    parser.add_argument("--panel-root", type=Path, default=default_panel_root())
    parser.add_argument("--out", type=Path, default=default_output_dir())
    args = parser.parse_args(argv)
    panel = load_panel(args.panel_root)
    notes = run_command(args.command, panel, args.panel_root, args.out, repo_root())
    reason_path = args.out / "not_rebuilt.csv"
    if notes:
        write_table(reason_path, [{"item": item, "reason": reason} for item, reason in notes])
    elif reason_path.is_file() and args.command == "all":
        reason_path.unlink()
    print(f"panel last day {as_utc(panel['day']).max().strftime('%Y-%m-%d')}")
    for item, reason in notes:
        print(f"{item}: {reason}")
    print(f"wrote tables under {display_path(args.out)}")
    return 0


def repo_root() -> Path:
    return Path(__file__).resolve().parents[3]


if __name__ == "__main__":
    sys.exit(main())
