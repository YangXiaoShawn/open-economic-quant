"""Rebuild the published EM summary and a walk-forward selection.

The published file ``reports/jkp_em/eb_and_long_only_summary.csv`` is read
and left unchanged. It is the in-sample selection table: kappa and the
75/25 blend weight were chosen on the same 312 months the table evaluates.

This module rebuilds every cell it can from the committed monthly portfolio
files and the committed out-of-sample R^2 tables. A cell with no source in
those files is left blank. It is not filled from the published number.

The walk-forward rules use an expanding window. At each month the choice
uses only returns before that month. The candidate set is the one stated
in the published table:

- kappa in {60, 120, 240}
- blend weights {1, 0.75, 0} on kappa=240 versus ``gbrt_rs:own``

0.75 is the only blend weight the table publishes. Weights 1 and 0 are the
two legs of that blend, which are also rows in the table. No other weight
is added. The score is the net Sharpe of those prior months, the same
Sharpe the published table ranks on. The first 36 months are a burn-in,
the window length named on the adaptive-kappa row. They are not scored.

Stored net returns already charge 20 bp on that book's own turnover.
Switching from one book to another is not charged again: the committed
files do not contain position weights, and the public research dataset
does not contain the forecast panel.
"""

from __future__ import annotations

import csv
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CORE = ROOT.parent / "packages" / "oeq-core" / "src"
if CORE.is_dir() and str(CORE) not in sys.path:
    sys.path.insert(0, str(CORE))

from oeq_core.factors import newey_west_tstat  # noqa: E402

PUBLISHED_NAME = "eb_and_long_only_summary.csv"
MIN_HISTORY = 36
BLEND_WEIGHT_ON_KAPPA240 = 0.75
NW_LAG = 6
SELECTION_IN_SAMPLE = "in-sample selection"
SELECTION_WALK = "walk-forward"
SELECTION_FIXED_WINDOW = "fixed rule on the walk-forward window"
CRITERION = "expanding prior net Sharpe"

NUMERIC_COLUMNS = (
    "r2_vs_hist_pct",
    "r2_vs_shrink_pct",
    "cw_t_vs_hist",
    "sharpe_gross",
    "sharpe_net_20bp",
    "monthly_turnover",
    "max_dd_pct",
    "nw_t_net",
)
PRINT_DIGITS = {
    "r2_vs_hist_pct": 4,
    "r2_vs_shrink_pct": 4,
    "cw_t_vs_hist": 2,
    "sharpe_gross": 4,
    "sharpe_net_20bp": 4,
    "monthly_turnover": 4,
    "max_dd_pct": 2,
    "nw_t_net": 2,
}
TEXT_COLUMNS = ("kappa_specification", "portfolio_constraint")

SERIES_FOR_SPEC = {
    "static_ew": "static",
    "hist_mean:rule": "hist",
    "shrink_mean:rule_kappa60": "k60",
    "shrink_mean:rule": "k120",
    "shrink_mean:rule_kappa240": "k240",
    "enet:pooled": "enet",
    "gbrt_rs:own": "gbrt",
    "turnover_damped_blend:75_k240_25_gbrt_rs": "blend",
}
KAPPA_SPECS = (
    "shrink_mean:rule_kappa60",
    "shrink_mean:rule",
    "shrink_mean:rule_kappa240",
)
BLEND_SPEC = "turnover_damped_blend:75_k240_25_gbrt_rs"
GBRT_SPEC = "gbrt_rs:own"


class Series:
    def __init__(self, name: str, months: list[str], gross: list[float], net: list[float], turnover: list[float]) -> None:
        if not (len(months) == len(gross) == len(net) == len(turnover)):
            raise SystemExit(f"{name} columns have different lengths")
        if len(months) < 3:
            raise SystemExit(f"{name} has fewer than 3 months")
        self.name = name
        self.months = months
        self.gross = gross
        self.net = net
        self.turnover = turnover

    def __len__(self) -> int:
        return len(self.months)


def mix(left: Series, right: Series, weight_on_left: float, name: str) -> Series:
    """Constant-weight mix of two monthly books.

    Turnover is the same weight applied to the stored monthly turnovers.
    That is the identity that matches the published blend row. It is not
    the turnover of a position-level mix.
    """
    _require_same_months(left, right)
    w = float(weight_on_left)
    return Series(
        name,
        list(left.months),
        [w * a + (1.0 - w) * b for a, b in zip(left.gross, right.gross)],
        [w * a + (1.0 - w) * b for a, b in zip(left.net, right.net)],
        [w * a + (1.0 - w) * b for a, b in zip(left.turnover, right.turnover)],
    )


def _require_same_months(left: Series, right: Series) -> None:
    if left.months != right.months:
        raise SystemExit(f"{left.name} and {right.name} do not share target months")


def _mean(values: list[float]) -> float:
    return sum(values) / len(values)


def _std(values: list[float]) -> float:
    mean = _mean(values)
    var = sum((value - mean) ** 2 for value in values) / (len(values) - 1)
    return math.sqrt(var)


def sharpe(values: list[float]) -> float:
    scale = _std(values)
    if scale == 0.0:
        raise SystemExit("Sharpe is undefined for a zero-volatility series")
    return math.sqrt(12.0) * _mean(values) / scale


def max_drawdown_pct(values: list[float]) -> float:
    """Most negative wealth drawdown, in percent, on the monthly net series."""
    wealth = 1.0
    peak = 1.0
    worst = 0.0
    for value in values:
        wealth *= 1.0 + value
        if wealth > peak:
            peak = wealth
        drawdown = wealth / peak - 1.0
        if drawdown < worst:
            worst = drawdown
    return 100.0 * worst


def performance(series: Series, start: int = 0, end: int | None = None) -> dict[str, float]:
    stop = len(series) if end is None else end
    gross = series.gross[start:stop]
    net = series.net[start:stop]
    turnover = series.turnover[start:stop]
    if len(net) < 3:
        raise SystemExit(f"{series.name} evaluation window has fewer than 3 months")
    return {
        "sharpe_gross": sharpe(gross),
        "sharpe_net_20bp": sharpe(net),
        "monthly_turnover": _mean(turnover),
        "max_dd_pct": max_drawdown_pct(net),
        "nw_t_net": newey_west_tstat(net, max_lag=NW_LAG),
        "mean_ann_pct": 1200.0 * _mean(gross),
        "vol_ann_pct": 100.0 * math.sqrt(12.0) * _std(gross),
        "months": float(len(net)),
    }


def _score(values: list[float]) -> float:
    if len(values) < 3:
        return -math.inf
    scale = _std(values)
    if scale == 0.0:
        return -math.inf
    return math.sqrt(12.0) * _mean(values) / scale


def walk_forward(candidates: list[Series], min_history: int = MIN_HISTORY) -> list[dict[str, object]]:
    """Pick one candidate each month from returns strictly before that month.

    Ties go to the earlier candidate in ``candidates``. Months before
    ``min_history`` are omitted.
    """
    if min_history < 3:
        raise SystemExit("walk-forward history must cover at least 3 months")
    if not candidates:
        raise SystemExit("walk-forward has no candidates")
    first = candidates[0]
    for other in candidates[1:]:
        _require_same_months(first, other)
    if len(first) <= min_history:
        raise SystemExit("walk-forward sample is shorter than the burn-in")
    rows: list[dict[str, object]] = []
    for index in range(min_history, len(first)):
        best_at = 0
        best_score = -math.inf
        for at, candidate in enumerate(candidates):
            score = _score(candidate.net[:index])
            if score > best_score:
                best_score = score
                best_at = at
        chosen = candidates[best_at]
        rows.append(
            {
                "target_month": chosen.months[index],
                "gross": chosen.gross[index],
                "net": chosen.net[index],
                "turnover": chosen.turnover[index],
                "chosen": chosen.name,
            }
        )
    return rows


def counts(rows: list[dict[str, object]], names: list[str]) -> dict[str, int]:
    found = {name: 0 for name in names}
    for row in rows:
        name = str(row["chosen"])
        if name not in found:
            raise SystemExit(f"unexpected walk-forward choice {name}")
        found[name] += 1
    return found


def matches_printed(rebuilt: float, published: str, digits: int) -> bool:
    return f"{rebuilt:.{digits}f}" == f"{float(published):.{digits}f}"


def compare_published(published_rows: list[dict[str, str]], rebuilt: dict[str, dict[str, float | None]], notes: dict[tuple[str, str], str]) -> list[dict[str, str]]:
    diffs: list[dict[str, str]] = []
    for row in published_rows:
        spec = row["specification"]
        values = rebuilt.get(spec, {})
        for column in NUMERIC_COLUMNS:
            raw = values.get(column)
            published = row[column]
            note = notes.get((spec, column), "")
            if raw is None:
                diffs.append(
                    {
                        "specification": spec,
                        "column": column,
                        "published": published,
                        "rebuilt": "",
                        "abs_diff": "",
                        "status": "not_rebuilt",
                        "note": note,
                    }
                )
                continue
            difference = abs(float(raw) - float(published))
            status = "reproduced" if matches_printed(float(raw), published, PRINT_DIGITS[column]) else "gap"
            diffs.append(
                {
                    "specification": spec,
                    "column": column,
                    "published": published,
                    "rebuilt": _num(float(raw)),
                    "abs_diff": _num(difference),
                    "status": status,
                    "note": note,
                }
            )
    return diffs


def max_abs_diff(diffs: list[dict[str, str]]) -> dict[str, dict[str, str]]:
    groups = {
        "all_rebuilt": [row for row in diffs if row["status"] in {"reproduced", "gap"}],
        "reproduced_at_printed_precision": [row for row in diffs if row["status"] == "reproduced"],
        "printed_precision_mismatch": [row for row in diffs if row["status"] == "gap"],
        "not_rebuilt": [row for row in diffs if row["status"] == "not_rebuilt"],
    }
    summary: dict[str, dict[str, str]] = {}
    for name, rows in groups.items():
        numbers = [float(row["abs_diff"]) for row in rows if row["abs_diff"] != ""]
        summary[name] = {
            "scope": name,
            "max_abs_diff": _num(max(numbers)) if numbers else "",
            "n_cells": str(len(rows)),
        }
    return summary


def _num(value: float) -> str:
    return format(value, ".12g")


def _blank_number(text: str) -> float | None:
    stripped = text.strip()
    if stripped == "":
        return None
    return float(stripped)


def _read_csv(path: Path) -> list[dict[str, str]]:
    if not path.is_file():
        raise SystemExit(f"missing {path.name}")
    with path.open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    if not rows:
        raise SystemExit(f"{path.name} has no rows")
    return rows


def read_published_summary(path: Path) -> list[dict[str, str]]:
    """Read the published summary, including its unquoted adaptive-kappa label.

    The adaptive-kappa label contains commas and is not quoted. A normal
    CSV reader shifts that row. The eight numeric fields are always the
    last eight fields, and the portfolio label is the field just before them.
    """
    if not path.is_file():
        raise SystemExit(f"missing {path.name}")
    with path.open(encoding="utf-8", newline="") as handle:
        lines = [line.strip("\n\r") for line in handle if line.strip()]
    header = lines[0].split(",")
    if header[-len(NUMERIC_COLUMNS) :] != list(NUMERIC_COLUMNS):
        raise SystemExit(f"{path.name} numeric columns are not at the end")
    rows: list[dict[str, str]] = []
    for line in lines[1:]:
        parts = line.split(",")
        if len(parts) < 3 + len(NUMERIC_COLUMNS):
            raise SystemExit(f"{path.name} has a short row")
        numerics = parts[-len(NUMERIC_COLUMNS) :]
        portfolio = parts[-len(NUMERIC_COLUMNS) - 1]
        specification = parts[0]
        kappa = ",".join(parts[1 : -len(NUMERIC_COLUMNS) - 1])
        for value in numerics:
            float(value)
        row = {
            "specification": specification,
            "kappa_specification": kappa,
            "portfolio_constraint": portfolio,
        }
        row.update(dict(zip(NUMERIC_COLUMNS, numerics)))
        rows.append(row)
    return rows


def _series_from_rows(name: str, rows: list[dict[str, str]]) -> Series:
    return Series(
        name,
        [row["target_month"] for row in rows],
        [float(row["gross"]) for row in rows],
        [float(row["net"]) for row in rows],
        [float(row["turnover"]) for row in rows],
    )


def load_strategy(report_dir: Path, strategy: str) -> Series:
    rows = [row for row in _read_csv(report_dir / "portfolio_monthly.csv") if row["strategy"] == strategy]
    rows.sort(key=lambda row: row["target_month"])
    if not rows:
        raise SystemExit(f"{report_dir.name} has no {strategy} rows")
    return _series_from_rows(strategy, rows)


def load_r2(path: Path, model: str, scope: str) -> dict[str, float | None]:
    for row in _read_csv(path):
        if row["model"] == model and row["scope"] == scope:
            return {
                "r2_vs_hist_pct": _blank_number(row["r2_vs_hist_pct"]),
                "r2_vs_shrink_pct": _blank_number(row["r2_vs_shrink_pct"]),
                "cw_t_vs_hist": _blank_number(row["cw_t_hist"]),
            }
    raise SystemExit(f"{path.name} has no {model}/{scope} row")


def load_inputs(reports: Path) -> tuple[dict[str, Series], dict[str, dict[str, float | None]]]:
    k120 = load_strategy(reports / "jkp_em", "shrink_mean:rule")
    k60 = load_strategy(reports / "jkp_em_kappa60", "shrink_mean:rule")
    k240 = load_strategy(reports / "jkp_em_kappa240", "shrink_mean:rule")
    gbrt = load_strategy(reports / "jkp_em_rs", "gbrt_rs:own")
    _require_same_months(k120, k60)
    _require_same_months(k120, k240)
    _require_same_months(k120, gbrt)
    series = {
        "static": load_strategy(reports / "jkp_em", "static_ew"),
        "hist": load_strategy(reports / "jkp_em", "hist_mean:rule"),
        "k60": k60,
        "k120": k120,
        "k240": k240,
        "enet": load_strategy(reports / "jkp_em", "enet:pooled"),
        "gbrt": gbrt,
    }
    for name in ("static", "hist", "enet"):
        _require_same_months(k120, series[name])
    series["blend"] = mix(k240, gbrt, BLEND_WEIGHT_ON_KAPPA240, BLEND_SPEC)
    # Give the selection candidates the specification names used in the published table.
    series["k60"].name = "shrink_mean:rule_kappa60"
    series["k120"].name = "shrink_mean:rule"
    series["k240"].name = "shrink_mean:rule_kappa240"
    series["gbrt"].name = GBRT_SPEC
    r2 = {
        "k60": load_r2(reports / "jkp_em_kappa60" / "r2_oos.csv", "shrink_mean", "rule"),
        "k120": load_r2(reports / "jkp_em" / "r2_oos.csv", "shrink_mean", "rule"),
        "k240": load_r2(reports / "jkp_em_kappa240" / "r2_oos.csv", "shrink_mean", "rule"),
        "hist": load_r2(reports / "jkp_em" / "r2_oos.csv", "hist_mean", "rule"),
        "enet": load_r2(reports / "jkp_em" / "r2_oos.csv", "enet", "pooled"),
        "gbrt": load_r2(reports / "jkp_em_rs" / "r2_oos.csv", "gbrt_rs", "own"),
    }
    return series, r2


def _relative_r2(alt_vs_hist: float, base_vs_hist: float) -> float:
    """R^2 identity that would hold if both forecasts were scored on one denominator.

    It does not hold for these files. Callers record it as a check, not as a cell.
    """
    return 100.0 * (1.0 - (1.0 - alt_vs_hist / 100.0) / (1.0 - base_vs_hist / 100.0))


def rebuilt_cells(series: dict[str, Series], r2: dict[str, dict[str, float | None]]) -> tuple[dict[str, dict[str, float | None]], dict[tuple[str, str], str]]:
    baseline_r2 = r2["k120"]["r2_vs_hist_pct"]
    if baseline_r2 is None:
        raise SystemExit("baseline r2_vs_hist is blank")
    hist_own = r2["hist"]["r2_vs_shrink_pct"]
    notes: dict[tuple[str, str], str] = {}
    cells: dict[str, dict[str, float | None]] = {}

    def take_perf(spec: str) -> dict[str, float | None]:
        key = SERIES_FOR_SPEC[spec]
        stats = performance(series[key])
        return {column: stats[column] for column in ("sharpe_gross", "sharpe_net_20bp", "monthly_turnover", "max_dd_pct", "nw_t_net")}

    benchmark_note = (
        "Benchmark rows store the negative of the kappa=120 shrinkage R^2 against the own mean. "
        f"hist_mean's own r2_vs_shrink in r2_oos.csv is {_num(float(hist_own))}, which is a different cell and is not used."
    )
    for spec in ("static_ew", "hist_mean:rule"):
        row = take_perf(spec)
        row["r2_vs_hist_pct"] = 0.0
        row["r2_vs_shrink_pct"] = -float(baseline_r2)
        row["cw_t_vs_hist"] = 0.0
        notes[(spec, "r2_vs_shrink_pct")] = benchmark_note
        cells[spec] = row

    for spec, key in (
        ("shrink_mean:rule_kappa60", "k60"),
        ("shrink_mean:rule", "k120"),
        ("shrink_mean:rule_kappa240", "k240"),
    ):
        row = take_perf(spec)
        row["r2_vs_hist_pct"] = r2[key]["r2_vs_hist_pct"]
        row["cw_t_vs_hist"] = r2[key]["cw_t_vs_hist"]
        if key == "k120":
            row["r2_vs_shrink_pct"] = 0.0
            notes[(spec, "r2_vs_shrink_pct")] = "The baseline shrinkage forecast is the shrink benchmark, so this R^2 is zero."
        else:
            row["r2_vs_shrink_pct"] = None
            alternative = _relative_r2(float(r2[key]["r2_vs_hist_pct"]), float(baseline_r2))
            notes[(spec, "r2_vs_shrink_pct")] = (
                "This run's own r2_vs_shrink is zero because its shrink_mean is its own benchmark. "
                "The published cell is a comparison with the kappa=120 forecast. "
                "The paired forecasts are not in the committed files, and the public dataset has no forecast panel. "
                f"Rescaling the two r2_vs_hist figures as if they shared a denominator gives {_num(alternative)}. "
                "That rescaling is not used as the rebuilt cell."
            )
        cells[spec] = row

    for spec, key in (("enet:pooled", "enet"), ("gbrt_rs:own", "gbrt")):
        row = take_perf(spec)
        row["r2_vs_hist_pct"] = r2[key]["r2_vs_hist_pct"]
        row["r2_vs_shrink_pct"] = r2[key]["r2_vs_shrink_pct"]
        row["cw_t_vs_hist"] = r2[key]["cw_t_vs_hist"]
        notes[(spec, "r2_vs_shrink_pct")] = "Taken from that run's r2_oos.csv. It is not overwritten with the published summary cell."
        cells[spec] = row

    blend = take_perf(BLEND_SPEC)
    blend["r2_vs_hist_pct"] = BLEND_WEIGHT_ON_KAPPA240 * float(r2["k240"]["r2_vs_hist_pct"]) + (1.0 - BLEND_WEIGHT_ON_KAPPA240) * float(r2["gbrt"]["r2_vs_hist_pct"])
    blend["cw_t_vs_hist"] = BLEND_WEIGHT_ON_KAPPA240 * float(r2["k240"]["cw_t_vs_hist"]) + (1.0 - BLEND_WEIGHT_ON_KAPPA240) * float(r2["gbrt"]["cw_t_vs_hist"])
    blend["r2_vs_shrink_pct"] = None
    notes[(BLEND_SPEC, "r2_vs_hist_pct")] = "0.75/0.25 average of the two legs' r2_vs_hist. The same weights reproduce the published Sharpe from the monthly returns."
    notes[(BLEND_SPEC, "cw_t_vs_hist")] = "0.75/0.25 average of the two legs' Clark-West statistics."
    notes[(BLEND_SPEC, "r2_vs_shrink_pct")] = (
        "The published blend cell equals a 0.75/0.25 average of the published component cells, "
        "but the kappa=240 component is not rebuilt from the R^2 files. The cell is left blank."
    )
    notes[(BLEND_SPEC, "monthly_turnover")] = (
        "Turnover is the 0.75/0.25 average of the stored monthly turnovers. "
        "Position-level turnover of the mix is not in the committed files."
    )
    cells[BLEND_SPEC] = blend

    cells["eb_shrink_mean:rule"] = {column: None for column in NUMERIC_COLUMNS}
    eb_note = (
        "No committed monthly path matches this row. "
        "A 36-month rolling or expanding choice among kappa 60, 120, and 240, "
        "scored by volatility, Sharpe, or mean, does not reproduce the published Sharpe, turnover, drawdown, and t-statistic together. "
        "Inverse-volatility weights on those three return series do not either. "
        "The committed eb_shrink_mean feature uses a continuous kappa clipped to [12, 600], not this discrete rule. "
        "The forecast panel that would identify the rule is not in the repository and is not in the public dataset."
    )
    for column in NUMERIC_COLUMNS:
        notes[("eb_shrink_mean:rule", column)] = eb_note
    return cells, notes


def _write_csv(path: Path, fieldnames: list[str], rows: list[dict[str, object]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, lineterminator="\n", extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow({key: row.get(key, "") for key in fieldnames})


def _row_status(diffs: list[dict[str, str]], spec: str) -> str:
    statuses = [row["status"] for row in diffs if row["specification"] == spec]
    if statuses and all(status == "reproduced" for status in statuses):
        return "reproduced"
    if statuses and all(status == "not_rebuilt" for status in statuses):
        return "not_reproduced"
    return "partial"


def rebuilt_table(published_rows: list[dict[str, str]], cells: dict[str, dict[str, float | None]], diffs: list[dict[str, str]]) -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    for published in published_rows:
        spec = published["specification"]
        out: dict[str, str] = {"specification": spec, "selection": SELECTION_IN_SAMPLE}
        for column in TEXT_COLUMNS:
            out[column] = published[column]
        for column in NUMERIC_COLUMNS:
            raw = cells.get(spec, {}).get(column)
            out[column] = "" if raw is None else _num(float(raw))
        out["reproduction"] = _row_status(diffs, spec)
        rows.append(out)
    return rows


def _summary_row(
    specification: str,
    selection: str,
    series_or_rows: Series | list[dict[str, object]],
    start_index: int,
    source: Series | None,
    criterion: str,
    chosen_counts: dict[str, int],
    note: str,
) -> dict[str, object]:
    if isinstance(series_or_rows, Series):
        stats = performance(series_or_rows, start_index)
        first = series_or_rows.months[start_index]
        last = series_or_rows.months[-1]
    else:
        gross = [float(row["gross"]) for row in series_or_rows]
        net = [float(row["net"]) for row in series_or_rows]
        turnover = [float(row["turnover"]) for row in series_or_rows]
        built = Series(specification, [str(row["target_month"]) for row in series_or_rows], gross, net, turnover)
        stats = performance(built)
        first = built.months[0]
        last = built.months[-1]
    row: dict[str, object] = {
        "specification": specification,
        "selection": selection,
        "window_start": first,
        "window_end": last,
        "months": int(stats["months"]),
        "mean_ann_pct": _num(stats["mean_ann_pct"]),
        "vol_ann_pct": _num(stats["vol_ann_pct"]),
        "sharpe_gross": _num(stats["sharpe_gross"]),
        "sharpe_net": _num(stats["sharpe_net_20bp"]),
        "turnover_monthly": _num(stats["monthly_turnover"]),
        "max_dd_pct": _num(stats["max_dd_pct"]),
        "nw_t_net": _num(stats["nw_t_net"]),
        "min_history": MIN_HISTORY if selection == SELECTION_WALK else 0,
        "criterion": criterion,
        "note": note,
    }
    for name in (KAPPA_SPECS[0], KAPPA_SPECS[1], KAPPA_SPECS[2], GBRT_SPEC, BLEND_SPEC):
        row["n_" + _count_key(name)] = chosen_counts.get(name, 0)
    return row


def _count_key(name: str) -> str:
    return {
        "shrink_mean:rule_kappa60": "k60",
        "shrink_mean:rule": "k120",
        "shrink_mean:rule_kappa240": "k240",
        GBRT_SPEC: "gbrt_rs",
        BLEND_SPEC: "blend75",
    }[name]


def _one_choice(name: str, n_months: int) -> dict[str, int]:
    return {name: n_months}


def build_walk_forward(series: dict[str, Series]) -> tuple[list[dict[str, object]], list[dict[str, object]]]:
    kappas = [series["k60"], series["k120"], series["k240"]]
    weights = [series["k240"], series["blend"], series["gbrt"]]
    joint = [series["k60"], series["k120"], series["k240"], series["gbrt"], series["blend"]]
    paths = {
        "walk_forward_kappa": walk_forward(kappas, MIN_HISTORY),
        "walk_forward_blend_weight": walk_forward(weights, MIN_HISTORY),
        "walk_forward_joint": walk_forward(joint, MIN_HISTORY),
    }
    names = [item.name for item in joint]
    monthly: list[dict[str, object]] = []
    for specification, rows in paths.items():
        for row in rows:
            monthly.append(
                {
                    "target_month": row["target_month"],
                    "gross": _num(float(row["gross"])),
                    "net": _num(float(row["net"])),
                    "turnover": _num(float(row["turnover"])),
                    "strategy": specification,
                    "chosen": row["chosen"],
                }
            )
    note = (
        "Choice at month t uses net returns in months strictly before t. "
        "Burn-in is 36 months. "
        "Net returns already include 20 bp on the chosen book's own turnover. "
        "A switch between books is not charged, because position weights are not stored."
    )
    summary = [
        _summary_row(
            "walk_forward_kappa",
            SELECTION_WALK,
            paths["walk_forward_kappa"],
            0,
            None,
            CRITERION + " among kappa in {60, 120, 240}",
            counts(paths["walk_forward_kappa"], names),
            note,
        ),
        _summary_row(
            "walk_forward_blend_weight",
            SELECTION_WALK,
            paths["walk_forward_blend_weight"],
            0,
            None,
            CRITERION + " among blend weights {1, 0.75, 0} on kappa=240 versus gbrt_rs:own",
            counts(paths["walk_forward_blend_weight"], names),
            note,
        ),
        _summary_row(
            "walk_forward_joint",
            SELECTION_WALK,
            paths["walk_forward_joint"],
            0,
            None,
            CRITERION + " among the three kappas, gbrt_rs:own, and the published 0.75 blend",
            counts(paths["walk_forward_joint"], names),
            note,
        ),
    ]
    fixed_note = "Same months as the walk-forward evaluation. The rule is fixed; it is not reselected."
    fixed_specs = (
        ("fixed_kappa60_on_walk_forward_window", series["k60"]),
        ("fixed_kappa120_on_walk_forward_window", series["k120"]),
        ("fixed_kappa240_on_walk_forward_window", series["k240"]),
        ("fixed_gbrt_rs_on_walk_forward_window", series["gbrt"]),
        ("fixed_blend75_on_walk_forward_window", series["blend"]),
    )
    for specification, book in fixed_specs:
        n_months = len(book) - MIN_HISTORY
        summary.append(
            _summary_row(
                specification,
                SELECTION_FIXED_WINDOW,
                book,
                MIN_HISTORY,
                book,
                "fixed",
                _one_choice(book.name, n_months),
                fixed_note,
            )
        )
    return monthly, summary


def _display(path: Path) -> str:
    try:
        return path.resolve().relative_to(ROOT.parent.resolve()).as_posix()
    except ValueError:
        return path.name


def write_outputs(reports: Path) -> dict[str, dict[str, str]]:
    published_path = reports / "jkp_em" / PUBLISHED_NAME
    published_rows = read_published_summary(published_path)
    series, r2 = load_inputs(reports)
    cells, notes = rebuilt_cells(series, r2)
    diffs = compare_published(published_rows, cells, notes)
    gap_summary = max_abs_diff(diffs)
    out_dir = reports / "jkp_em"
    _write_csv(
        out_dir / "eb_and_long_only_rebuilt.csv",
        ["specification", *TEXT_COLUMNS, *NUMERIC_COLUMNS, "selection", "reproduction"],
        rebuilt_table(published_rows, cells, diffs),
    )
    _write_csv(
        out_dir / "eb_summary_reproduction.csv",
        ["specification", "column", "published", "rebuilt", "abs_diff", "status", "note"],
        diffs,
    )
    _write_csv(
        out_dir / "eb_summary_max_abs_diff.csv",
        ["scope", "max_abs_diff", "n_cells"],
        list(gap_summary.values()),
    )
    monthly, summary = build_walk_forward(series)
    _write_csv(
        out_dir / "walk_forward_monthly.csv",
        ["target_month", "gross", "net", "turnover", "strategy", "chosen"],
        monthly,
    )
    count_fields = ["n_k60", "n_k120", "n_k240", "n_gbrt_rs", "n_blend75"]
    _write_csv(
        out_dir / "walk_forward_summary.csv",
        [
            "specification",
            "selection",
            "window_start",
            "window_end",
            "months",
            "mean_ann_pct",
            "vol_ann_pct",
            "sharpe_gross",
            "sharpe_net",
            "turnover_monthly",
            "max_dd_pct",
            "nw_t_net",
            "min_history",
            "criterion",
            *count_fields,
            "note",
        ],
        summary,
    )
    return gap_summary


def main() -> None:
    reports = ROOT / "reports"
    summary = write_outputs(reports)
    print("published table kept unchanged and labeled in-sample selection")
    for scope, row in summary.items():
        value = row["max_abs_diff"] if row["max_abs_diff"] != "" else "blank"
        print(f"{scope}: max_abs_diff={value} n_cells={row['n_cells']}")
    written = [
        "eb_and_long_only_rebuilt.csv",
        "eb_summary_reproduction.csv",
        "eb_summary_max_abs_diff.csv",
        "walk_forward_monthly.csv",
        "walk_forward_summary.csv",
    ]
    for name in written:
        print(_display(reports / "jkp_em" / name))


if __name__ == "__main__":
    main()
