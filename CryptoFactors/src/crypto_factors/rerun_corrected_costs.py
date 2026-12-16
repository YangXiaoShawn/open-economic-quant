"""Rebuild the published long-short factor table with the corrected per-side cost.

The pre-2026-10-26 books charged ``cost_bps`` on the average of the two legs'
turnover. ``costs.cost_from_traded`` charges the same rate on the traded notional
of both legs. This module reruns the publication window (features through
2026-05-31; the last day's forward return is unknown inside that download) and
writes the comparison. It does not download data and it does not invent rows:
if the panel or a required column is missing, it exits before writing.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from crypto_factors.backtest import ANN, COST_BPS, metrics
from crypto_factors.backtest_perp import BIG_POOL
from crypto_factors.costs import cost_from_traded, leg_traded_notional

PUBLICATION_END = "2026-05-31"
ROLLING_WINDOW = 120
# Printed in the 2026-06-19 table. Retail and the top-trader rounding are checked
# against the rerun; they are not used as inputs.
PUBLISHED_SHARPE = {
    "Funding rate": 1.42,
    "Retail long/short ratio": 1.39,
    "Low-price range": 1.63,
    "Large taker buys": 0.73,
    "Ideal reversal": 0.25,
    "Cross-sectional momentum": -0.38,
    "Top-trader long/short ratio": -1.36,
}
FACTORS = (
    ("FUND_f", "Funding rate", "Perpetual", -1, "big"),
    ("GLS_f", "Retail long/short ratio", "Perpetual", -1, "big"),
    ("AMP_lo_f", "Low-price range", "Price", -1, "wide"),
    ("OFIbig_f", "Large taker buys", "Order flow", 1, "big"),
    ("REV_hi_f", "Ideal reversal", "Price", -1, "wide"),
    ("MOM_f", "Cross-sectional momentum", "Price", 1, "wide"),
    ("TLS_f", "Top-trader long/short ratio", "Perpetual", 1, "big"),
)
PANEL_COLUMNS = ("day", "sym", "close", "fwd_ret")
FACTOR_COLUMNS = tuple(item[0] for item in FACTORS)


def repo_root() -> Path:
    return Path(__file__).resolve().parents[3]


def default_panel_root() -> Path:
    return repo_root() / ".cache" / "hf-crypto-factors" / "legacy" / "crypto_micro"


def default_output_dir() -> Path:
    return repo_root() / "CryptoFactors" / "reports" / "corrected_cost"


def require_columns(frame: pd.DataFrame, columns: tuple[str, ...], label: str) -> None:
    missing = [name for name in columns if name not in frame.columns]
    if missing:
        raise SystemExit(f"{label} is missing columns: {', '.join(missing)}")


def legacy_turnover(prev_long: set[str], cur_long: set[str], prev_short: set[str], cur_short: set[str]) -> float:
    """Pre-2026-10-26 turnover: names that entered or left, divided by the two leg sizes."""
    changed = len(cur_long ^ prev_long) + len(cur_short ^ prev_short)
    return changed / max(len(cur_long) + len(cur_short), 1)


def publication_panel(panel: pd.DataFrame, end: str = PUBLICATION_END) -> pd.DataFrame:
    """Keep feature rows through ``end`` and rebuild the forward return inside that cut.

    The publication download stopped on 2026-05-31, so that session did not have the
    next close. Rebuilding the forward return inside the cut drops that last day.
    """
    require_columns(panel, ("day", "sym", "close"), "panel")
    cut = panel.loc[panel["day"] <= end].copy()
    if cut.empty:
        raise SystemExit(f"panel has no rows on or before {end}")
    cut["fwd_ret"] = cut.groupby("sym", sort=False)["close"].shift(-1) / cut["close"] - 1.0
    return cut


def daily_book(panel: pd.DataFrame, column: str, direction: int, quantile: int = 5) -> pd.DataFrame:
    """One row per day with the gross long-short return and both cost conventions."""
    require_columns(panel, ("day", "sym", column, "fwd_ret"), f"book[{column}]")
    frame = panel.dropna(subset=[column, "fwd_ret"]).copy()
    frame["sig"] = frame[column] * direction
    prev_long: set[str] = set()
    prev_short: set[str] = set()
    rows: list[dict[str, object]] = []
    for day, group in frame.groupby("day", sort=True):
        if group["sym"].nunique() < quantile * 2:
            continue
        group = group.copy()
        group["q"] = pd.qcut(group["sig"].rank(method="first"), quantile, labels=False)
        longs = group[group["q"] == quantile - 1]
        shorts = group[group["q"] == 0]
        cur_long = set(longs["sym"])
        cur_short = set(shorts["sym"])
        traded = leg_traded_notional(prev_long, cur_long) + leg_traded_notional(prev_short, cur_short)
        old_to = legacy_turnover(prev_long, cur_long, prev_short, cur_short)
        gross = float(longs["fwd_ret"].mean() - shorts["fwd_ret"].mean())
        rows.append(
            {
                "day": day,
                "gross": gross,
                "old_net": gross - old_to * COST_BPS / 1e4,
                "corrected_net": gross - cost_from_traded(traded, COST_BPS),
                "turnover_old": old_to,
                "traded_notional": traded,
            }
        )
        prev_long, prev_short = cur_long, cur_short
    if len(rows) < 5:
        raise SystemExit(f"{column} has {len(rows)} return days; refusing to summarize")
    return pd.DataFrame(rows)


def calendar_split(panel: pd.DataFrame) -> pd.Timestamp:
    """Split used by the published half-sample table.

    ``oos_validate.part1_timesplit`` cuts at ``unique_days[len // 2]`` of the
    panel, then scores return days strictly before that timestamp against return
    days on or after it. The cut is not the midpoint of each factor's own
    return days.
    """
    require_columns(panel, ("day",), "panel")
    days = pd.to_datetime(sorted(panel["day"].unique()))
    if len(days) < 2:
        raise SystemExit("panel has fewer than two days")
    return pd.Timestamp(days[len(days) // 2])


def _half_sharpe(book: pd.DataFrame, column: str, split: pd.Timestamp) -> tuple[float, float]:
    days = pd.to_datetime(book["day"])
    values = book.assign(_day=days)
    first = metrics(values.loc[values["_day"] < split, column].to_numpy())
    second = metrics(values.loc[values["_day"] >= split, column].to_numpy())
    if first is None or second is None:
        raise SystemExit(f"{column} half-sample is too short to score")
    return float(first["sharpe"]), float(second["sharpe"])


def _rolling_positive_share(book: pd.DataFrame, column: str, window: int = ROLLING_WINDOW) -> float:
    series = pd.Series(book[column].to_numpy(), index=pd.to_datetime(book["day"]))
    rolling = series.rolling(window).apply(
        lambda sample: (sample.mean() / (sample.std() + 1e-12)) * np.sqrt(ANN),
        raw=True,
    ).dropna()
    if len(rolling) < 10:
        return float("nan")
    return float((rolling > 0).mean())


def summarize_factor(
    book: pd.DataFrame,
    name: str,
    category: str,
    pool: str,
    split: pd.Timestamp,
) -> dict[str, object]:
    old = metrics(book["old_net"].to_numpy())
    corrected = metrics(book["corrected_net"].to_numpy())
    if old is None or corrected is None:
        raise SystemExit(f"{name} could not be summarized")
    h1_old, h2_old = _half_sharpe(book, "old_net", split)
    h1_new, h2_new = _half_sharpe(book, "corrected_net", split)
    days = pd.to_datetime(book["day"])
    split_day = pd.Timestamp(split)
    if split_day.tzinfo is not None:
        split_day = split_day.tz_convert("UTC").tz_localize(None)
    return {
        "factor": name,
        "category": category,
        "pool": pool,
        "n_days": int(len(book)),
        "first_return_day": days.min().strftime("%Y-%m-%d"),
        "last_return_day": days.max().strftime("%Y-%m-%d"),
        "sharpe_published": PUBLISHED_SHARPE[name],
        "sharpe_old_cost": old["sharpe"],
        "sharpe": corrected["sharpe"],
        "nav_old": 1.0 + old["tot"],
        "nav": 1.0 + corrected["tot"],
        "ann_return_old": old["ann"],
        "ann_return": corrected["ann"],
        "volatility_old": old["vol"],
        "volatility": corrected["vol"],
        "max_drawdown_old": old["mdd"],
        "max_drawdown": corrected["mdd"],
        "turnover_old": float(book["turnover_old"].mean()),
        "turnover": float(book["traded_notional"].mean()),
        "half_split": split_day.strftime("%Y-%m-%d"),
        "h1_sharpe_old": h1_old,
        "h2_sharpe_old": h2_old,
        "h1_sharpe": h1_new,
        "h2_sharpe": h2_new,
        "rolling_pos_share_old": _rolling_positive_share(book, "old_net"),
        "rolling_pos_share": _rolling_positive_share(book, "corrected_net"),
    }


def load_panel(panel_root: Path) -> pd.DataFrame:
    """Load the cached daily panel. Paths are the directory layout of the dataset snapshot."""
    kline_dir = panel_root / "data_binance"
    funding_dir = panel_root / "data_perp" / "funding"
    oi_dir = panel_root / "data_perp" / "oi"
    for path in (kline_dir, funding_dir, oi_dir):
        if not path.is_dir() or not any(path.glob("*.parquet")):
            raise SystemExit(
                f"panel directory is missing or empty: {path.name}. "
                "Download the dataset snapshot into the gitignored cache before rerunning."
            )
    import crypto_factors.backtest_perp as backtest_perp

    backtest_perp.KDIR = str(kline_dir)
    backtest_perp.FUNDDIR = str(funding_dir)
    backtest_perp.OIDIR = str(oi_dir)
    panel = backtest_perp.build_panel()
    require_columns(panel, PANEL_COLUMNS + FACTOR_COLUMNS, "built panel")
    panel["day"] = pd.to_datetime(panel["day"], utc=True)
    return panel


def pool_frame(panel: pd.DataFrame, pool: str, mid_pool: list[str] | None = None) -> pd.DataFrame:
    if pool == "wide":
        return panel
    if pool == "big":
        return panel[panel["sym"].isin(BIG_POOL)].copy()
    if pool == "mid":
        if not mid_pool:
            raise SystemExit("mid pool was requested but no symbol list was provided")
        return panel[panel["sym"].isin(mid_pool)].copy()
    raise SystemExit(f"unknown pool {pool}")


def display_path(path: Path) -> str:
    resolved = path.resolve()
    try:
        return resolved.relative_to(repo_root()).as_posix()
    except ValueError:
        return path.name


def write_table(path: Path, rows: list[dict[str, object]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    frame = pd.DataFrame(rows)
    frame.to_csv(path, index=False, lineterminator="\n")


def build_tables(panel: pd.DataFrame, mid_pool: list[str] | None = None) -> tuple[pd.DataFrame, pd.DataFrame]:
    publication = publication_panel(panel)
    split = calendar_split(publication)
    rows = []
    for column, name, category, direction, pool in FACTORS:
        book = daily_book(pool_frame(publication, pool), column, direction)
        rows.append(summarize_factor(book, name, category, pool, split))
    breadth = []
    sweep = (
        ("REV_hi_f", "Ideal reversal", -1),
        ("MOM_f", "Cross-sectional momentum", 1),
        ("AMP_lo_f", "Low-price range", -1),
        ("OFIbig_f", "Large taker buys", 1),
        ("FUND_f", "Funding rate", -1),
    )
    for column, name, direction in sweep:
        record: dict[str, object] = {"factor": name}
        for pool in ("big", "mid", "wide"):
            book = daily_book(pool_frame(publication, pool, mid_pool), column, direction)
            old = metrics(book["old_net"].to_numpy())
            corrected = metrics(book["corrected_net"].to_numpy())
            record[f"sharpe_old_{pool}"] = old["sharpe"]
            record[f"sharpe_{pool}"] = corrected["sharpe"]
        breadth.append(record)
    return pd.DataFrame(rows), pd.DataFrame(breadth)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Rerun CryptoFactors long-short tables at the corrected cost.")
    parser.add_argument("--panel-root", type=Path, default=default_panel_root())
    parser.add_argument("--out", type=Path, default=default_output_dir())
    args = parser.parse_args(argv)
    panel = load_panel(args.panel_root)
    from crypto_factors.binance_pipeline import UNIVERSE

    factors, breadth = build_tables(panel, mid_pool=list(UNIVERSE))
    factor_path = args.out / "factor_transfer_corrected.csv"
    breadth_path = args.out / "pool_breadth_corrected.csv"
    write_table(factor_path, factors.to_dict(orient="records"))
    write_table(breadth_path, breadth.to_dict(orient="records"))
    print(f"wrote {display_path(factor_path)}")
    print(f"wrote {display_path(breadth_path)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
