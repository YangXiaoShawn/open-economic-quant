"""Write the root integrator files from committed results.

The outputs are ``.enlightenment/progress.json`` and
``.enlightenment/performance.json``. The generator reads files in this
repository only. It does not use the clock, so the same inputs produce the
same bytes. ``as_of`` is the latest data date in those files.

Net asset value files are not uploaded yet. ``nav_ref`` is the reserved
Hugging Face URI, and ``data_source`` says the object is not uploaded.
"""

from __future__ import annotations

import ast
import csv
import json
import math
import re
import subprocess
import sys
from pathlib import Path


SCHEMA_PROGRESS = "enlightenment.progress.v1"
SCHEMA_PERFORMANCE = "enlightenment.performance.v1"
PROJECT_ID = "open-economic-quant"
REPO = "YangXiaoShawn/open-economic-quant"
PUBLIC_ALIAS = "Open Economic Quant"
NAV_OWNER = "ShawnChamberlain"
NAV_DATASET = "open-economic-quant-nav"
STAGE = "validating"
BASELINE = "shrink_mean:rule"

PUBLIC_FIELDS = [
    "annualized_return",
    "volatility",
    "sharpe",
    "max_drawdown",
    "turnover",
    "benchmark",
    "costs",
]

RESULT_FOLDERS = ("data", "reports", "results", "paper/tables")
ZH_TITLES = {
    "CasualLab": "因果实验与投放分配",
    "Macroeconomics": "宏观实时预测",
    "RealEstate": "房贷锁定与退出风险",
    "TariffIncidence": "关税归宿",
    "Microstructure": "订单流与价格冲击",
    "EMFactorTiming": "新兴市场因子择时",
    "PolymarketFactors": "预测市场因子",
    "CryptoFactors": "加密资产微观结构因子",
}

DATE_RE = re.compile(r"^20\d{2}-\d{2}-\d{2}$")
FILENAME_DATE_RE = re.compile(r"(20\d{2})[_-](\d{2})[_-](\d{2})")
ISO_DATE_RE = re.compile(r"20\d{2}-\d{2}-\d{2}")
SHA_RE = re.compile(r"^[0-9a-f]{40}$")
HEADING_RE = re.compile(r"\((\d{4}-\d{2}) to (\d{4}-\d{2}-\d{2})\)")
COST_RE = re.compile(r"portfolios_2026\.csv[\s\S]{0,800}?(\d+(?:\.\d+)?) bp cost")
CURRENCY_RE = re.compile(r"excess returns in ([A-Z]{3,5})\b")
ERRATUM_DATE_RE = re.compile(r"Cost erratum \((20\d{2}-\d{2}-\d{2})\)")
RERUN_DATE_RE = re.compile(r"Cost correction rerun \((20\d{2}-\d{2}-\d{2})\)")
WALK_FORWARD_DATE_RE = re.compile(r"Walk-forward selection \((20\d{2}-\d{2}-\d{2})\)")
WALK_FORWARD_SPEC = "walk_forward_joint"
COST_BPS_RE = re.compile(r"^COST_BPS\s*=\s*(\d+(?:\.\d+)?)", re.M)
ANN_RE = re.compile(r"^ANN\s*=\s*(\d+)", re.M)
CRYPTO_HEADLINE = "Funding rate"
MONTH_LENGTHS = (0, 31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31)
CRYPTO_HEADER_GROUPS = (
    ("ann_ret", "ann_return", "annualized"),
    ("vol",),
    ("sharpe",),
    ("mdd", "max_dd", "drawdown"),
    ("turnover",),
)
EXTENSION_NEEDLES = (
    "eb_and_long_only_summary.csv",
    "post_2025_oos_2026_10",
    "live_readiness_2026_10",
)


def repo_root() -> Path:
    return Path(__file__).resolve().parents[1]


def render(payload: dict) -> str:
    return json.dumps(payload, ensure_ascii=False, indent=2) + "\n"


def write_if_changed(path: Path, text: str) -> bool:
    """Keep the existing file when the bytes already match. Return whether it was written."""
    data = text.encode("utf-8")
    if path.is_file() and path.read_bytes() == data:
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_bytes(data)
    temporary.replace(path)
    return True


def _load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _finite(value: object, label: str) -> float:
    if isinstance(value, bool) or value is None:
        raise ValueError(f"{label} is not a number")
    number = float(value)
    if not math.isfinite(number):
        raise ValueError(f"{label} is not finite")
    return number


def _plain(number: float) -> str:
    text = f"{number:.10f}".rstrip("0").rstrip(".")
    if text in {"", "-0"}:
        return "0"
    return text


def _valid_date(text: str) -> bool:
    if DATE_RE.fullmatch(text) is None:
        return False
    year, month, day = (int(part) for part in text.split("-"))
    if month < 1 or month > 12:
        return False
    length = MONTH_LENGTHS[month]
    if month == 2 and (year % 400 == 0 or (year % 4 == 0 and year % 100 != 0)):
        length = 29
    return 1 <= day <= length


def _require_date(text: str, label: str) -> str:
    if not _valid_date(text):
        raise SystemExit(f"{label} is not a calendar date: {text}")
    return text


def _month_end(year_month: str) -> str:
    year_text, month_text = year_month.split("-")
    year, month = int(year_text), int(month_text)
    length = MONTH_LENGTHS[month]
    if month == 2 and (year % 400 == 0 or (year % 4 == 0 and year % 100 != 0)):
        length = 29
    return f"{year:04d}-{month:02d}-{length:02d}"


def _inclusive_months(start: str, end: str) -> int:
    return (int(end[:4]) - int(start[:4])) * 12 + (int(end[5:7]) - int(start[5:7])) + 1


def _rel(root: Path, path: Path) -> str:
    return path.relative_to(root).as_posix()


def _bilingual(zh: str, en: str) -> dict:
    if not zh or not en:
        raise ValueError("bilingual text is empty")
    return {"zh": zh, "en": en}


def _action(zh: str, en: str) -> dict:
    if re.search(r"[\u4e00-\u9fff]", en):
        raise ValueError("English action still contains Chinese")
    return {"text": _bilingual(zh, en)}


def makefile_projects(root: Path) -> list[str]:
    text = (root / "Makefile").read_text(encoding="utf-8")
    match = re.search(r"^PROJECTS\s*:=\s*(.+)$", text, re.M)
    if match is None:
        raise SystemExit("Makefile has no PROJECTS list")
    names = []
    for name in match.group(1).split():
        if (root / name / "project.yaml").is_file():
            names.append(name)
    if not names:
        raise SystemExit("Makefile PROJECTS has no project.yaml directories")
    return names


def _yaml_top(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line or line[0] in " \t#-" or ":" not in line:
            continue
        key, raw = line.split(":", 1)
        raw = raw.strip()
        if raw[:1] in {"'", '"'}:
            quote = raw[0]
            end = raw.find(quote, 1)
            if end < 1:
                raise SystemExit(f"{path.name} has an unclosed quote for {key}")
            values[key.strip()] = raw[1:end]
            continue
        if " #" in raw:
            raw = raw.split(" #", 1)[0].strip()
        values[key.strip()] = raw
    return values


def _backtest_association_names(root: Path) -> list[str]:
    source = (root / "scripts" / "verify_monorepo.py").read_text(encoding="utf-8")
    tree = ast.parse(source)
    found: list[str] = []
    for node in tree.body:
        value = None
        if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            if node.target.id == "PROJECTS":
                value = node.value
        elif isinstance(node, ast.Assign) and len(node.targets) == 1:
            target = node.targets[0]
            if isinstance(target, ast.Name) and target.id == "PROJECTS":
                value = node.value
        if not isinstance(value, ast.Dict):
            continue
        for key, inner in zip(value.keys, value.values):
            if not isinstance(key, ast.Constant) or not isinstance(key.value, str):
                continue
            if not isinstance(inner, ast.Dict):
                continue
            for item in inner.values:
                if _is_backtest_grade(item):
                    found.append(key.value)
                    break
    if not found:
        raise SystemExit("no BACKTEST_ASSOCIATION studies were declared")
    return found


def _is_backtest_grade(node: ast.AST) -> bool:
    if not isinstance(node, ast.Tuple) or not node.elts:
        return False
    grade = node.elts[0]
    return (
        isinstance(grade, ast.Attribute)
        and grade.attr == "BACKTEST_ASSOCIATION"
        and isinstance(grade.value, ast.Name)
        and grade.value.id == "EvidenceGrade"
    )


def _csv_row(path: Path, column: str, expected: str) -> dict[str, str]:
    matches = []
    with path.open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            if row.get(column) == expected:
                matches.append(row)
    if len(matches) != 1:
        raise SystemExit(f"{path.name} has {len(matches)} rows for {column}={expected}")
    return matches[0]


def _any_positive(path: Path, columns: tuple[str, ...]) -> bool:
    if not path.is_file():
        return False
    with path.open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            for column in columns:
                raw = (row.get(column) or "").strip()
                if not raw:
                    continue
                try:
                    value = float(raw)
                except ValueError:
                    continue
                if math.isfinite(value) and value > 0:
                    return True
    return False


def _manifest_cost_positive(path: Path) -> bool:
    if not path.is_file():
        return False
    value = _load_json(path).get("cost_bps")
    return isinstance(value, (int, float)) and not isinstance(value, bool) and value > 0


def _positive_cost(root: Path, project: str) -> bool:
    if project == "EMFactorTiming":
        return _manifest_cost_positive(root / "EMFactorTiming" / "reports" / "jkp_em" / "run_manifest.json")
    if project == "CryptoFactors":
        primary = root / "CryptoFactors" / "reports" / "live_readiness_2026_10" / "v2_composite_delay_cost_stress.csv"
        fallback = root / "CryptoFactors" / "reports" / "live_readiness_2026_10" / "cost_and_delay_stress.csv"
        path = primary if primary.is_file() else fallback
        return _any_positive(path, ("cost_bps",))
    if project == "PolymarketFactors":
        path = root / "PolymarketFactors" / "reports" / "walkforward_capacity_summary.csv"
        return _any_positive(path, ("taker_q25_cost_bps", "passive_maker_cost_bps"))
    return False


def post_publication_windows(root: Path) -> int:
    path = root / "CryptoFactors" / "reports" / "postpub_composite_summary.csv"
    if not path.is_file():
        return 0
    count = 0
    with path.open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            if (row.get("window") or "").strip().startswith("Post-publication"):
                count += 1
    return count


def _header_complete(header: str) -> bool:
    columns = [part.strip().lower() for part in header.split(",")]

    def has(tokens: tuple[str, ...]) -> bool:
        return any(any(token in column for token in tokens) for column in columns)

    return all(has(group) for group in CRYPTO_HEADER_GROUPS)


def crypto_metrics_complete(root: Path) -> bool:
    reports = root / "CryptoFactors" / "reports"
    if not reports.is_dir():
        return False
    for path in sorted(reports.rglob("*.csv")):
        if not path.is_file():
            continue
        with path.open(encoding="utf-8", newline="") as handle:
            header = handle.readline()
        if _header_complete(header):
            return True
    return False


def extension_generator_missing(root: Path) -> bool:
    base = root / "EMFactorTiming"
    for path in sorted(base.rglob("*.py")):
        if "tests" in path.parts:
            continue
        text = path.read_text(encoding="utf-8")
        if any(needle in text for needle in EXTENSION_NEEDLES):
            return False
    return True


def result_dirs(root: Path, projects: list[str]) -> list[str]:
    found = []
    for name in projects:
        for folder in RESULT_FOLDERS:
            relative = f"{name}/{folder}"
            if (root / relative).is_dir():
                found.append(relative)
    return found


def data_dates(root: Path, projects: list[str]) -> list[str]:
    """Dates from result filenames, plus ISO dates in the archived monitor files."""
    found = []
    for relative in result_dirs(root, projects):
        base = root / relative
        for path in base.rglob("*"):
            if not path.is_file():
                continue
            for match in FILENAME_DATE_RE.finditer(path.name):
                text = f"{match.group(1)}-{match.group(2)}-{match.group(3)}"
                if _valid_date(text):
                    found.append(text)
            in_monitor = "live_readiness" in path.parts or path.name.startswith("UPDATE")
            if not in_monitor:
                continue
            if path.suffix.lower() not in {".csv", ".md", ".json", ".txt"}:
                continue
            if path.stat().st_size > 1_000_000:
                continue
            text = path.read_text(encoding="utf-8", errors="replace")
            for candidate in ISO_DATE_RE.findall(text):
                if _valid_date(candidate):
                    found.append(candidate)
    return found


def git_data_sha(root: Path, paths: list[str]) -> str | None:
    if not paths:
        return None
    try:
        completed = subprocess.run(
            ["git", "log", "-1", "--format=%H", "--", *paths],
            cwd=root,
            check=False,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
    except OSError:
        return None
    if completed.returncode != 0:
        return None
    sha = completed.stdout.strip().lower()
    if SHA_RE.fullmatch(sha) is None:
        return None
    return sha


def _signal_ids(root: Path) -> int:
    folder = root / ".enlightenment" / "signals"
    if not folder.is_dir():
        return 0
    found = set()
    for path in sorted(folder.rglob("*.json")):
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if isinstance(payload, dict) and isinstance(payload.get("strategy_id"), str):
            found.add(payload["strategy_id"])
    return len(found)


def _strategy_months(path: Path, strategy: str) -> list[str]:
    months = []
    with path.open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            if row.get("strategy") == strategy:
                months.append(row["target_month"])
    if not months:
        raise SystemExit(f"{path.name} has no {strategy} months")
    months.sort()
    return months


def _metrics_from_percent(
    row: dict[str, str],
    return_key: str,
    vol_key: str,
    sharpe_key: str,
    drawdown_percent: float,
    turnover_monthly: float,
) -> dict[str, float]:
    return {
        "annualized_return": _finite(row[return_key], return_key) / 100.0,
        "volatility": _finite(row[vol_key], vol_key) / 100.0,
        "sharpe": _finite(row[sharpe_key], sharpe_key),
        "risk_free_rate": 0.0,
        "max_drawdown": drawdown_percent / 100.0,
        "turnover": 0.5 * turnover_monthly * 12.0,
    }


def _segment(
    strategy_id: str,
    kind: str,
    label: dict,
    start: str,
    end: str,
    costs: dict,
    metrics: dict,
    nav_ref: str,
    data_source: str,
    currency: str,
    benchmark: dict | None = None,
    published_on: str | None = None,
) -> dict:
    if start > end:
        raise SystemExit(f"{strategy_id} interval {start} is after {end}")
    if metrics["volatility"] < 0 or metrics["turnover"] < 0 or metrics["max_drawdown"] > 0:
        raise SystemExit(f"{strategy_id} metrics have the wrong sign")
    if costs["model"] != "stated_bps":
        raise SystemExit(f"{strategy_id} cost model is not stated_bps")
    if max(costs["commission_bps"], costs["slippage_bps"], costs["stamp_duty_bps"]) <= 0:
        raise SystemExit(f"{strategy_id} has no positive stated cost")
    if kind == "oos_post_publication" and not published_on:
        raise SystemExit(f"{strategy_id} is post-publication and has no published_on")
    if published_on is not None and start < published_on:
        raise SystemExit(f"{strategy_id} starts on {start}, before published_on {published_on}")
    if benchmark is None:
        benchmark = {
            "symbol": "static_ew",
            "name": _bilingual("静态等权因子组合", "Static equal-weight factor portfolio"),
        }
    payload = {
        "strategy_id": strategy_id,
        "kind": kind,
        "label": label,
        "interval": {"start": start, "end": end},
        "benchmark": benchmark,
        "costs": costs,
        "metrics": metrics,
        "nav_ref": nav_ref,
        "data_source": data_source,
        "currency": currency,
        "public_fields": list(PUBLIC_FIELDS),
    }
    if published_on is not None:
        payload["published_on"] = published_on
    return payload


def _cost_bundle(bps: float) -> dict:
    return {
        "model": "stated_bps",
        "commission_bps": bps,
        "slippage_bps": 0,
        "stamp_duty_bps": 0,
    }


def _nav_ref(segment_slug: str, strategy_id: str = "em-factor-timing") -> str:
    return (
        f"hf://datasets/{NAV_OWNER}/{NAV_DATASET}/{strategy_id}/{segment_slug}/nav.csv"
    )


def _pending_nav(ref: str) -> str:
    return (
        f"nav_ref 是预定位置 {ref}。净值尚未上传。"
        " This nav_ref is reserved. The NAV object is not uploaded yet."
    )


def _baseline_segment(root: Path, currency: str) -> dict:
    folder = root / "EMFactorTiming" / "reports" / "jkp_em"
    manifest = _load_json(folder / "run_manifest.json")
    cost = _finite(manifest["cost_bps"], "cost_bps")
    kappa = _finite(manifest["kappa"], "kappa")
    portfolio = _csv_row(folder / "portfolios.csv", "strategy", BASELINE)
    summary = _csv_row(folder / "eb_and_long_only_summary.csv", "specification", BASELINE)
    portfolio_sharpe = f"{_finite(portfolio['sharpe_net'], 'sharpe_net'):.4f}"
    summary_sharpe = f"{_finite(summary['sharpe_net_20bp'], 'sharpe_net_20bp'):.4f}"
    if portfolio_sharpe != summary_sharpe:
        raise SystemExit("baseline max drawdown does not join on the 4-decimal net Sharpe")
    months = _strategy_months(folder / "portfolio_monthly.csv", BASELINE)
    start = _require_date(months[0] + "-01", "baseline start")
    end = _require_date(_month_end(months[-1]), "baseline end")
    stated_months = int(portfolio["months"])
    if stated_months != len(months) or stated_months != _inclusive_months(start, end):
        raise SystemExit("baseline month count does not match portfolio_monthly.csv")
    turnover = _finite(portfolio["turnover_monthly"], "turnover_monthly")
    drawdown = _finite(summary["max_dd_pct"], "max_dd_pct")
    ref = _nav_ref("backtest")
    source = (
        "这一段是样本内选择参照，不是前推结果。"
        " This segment is the in-sample selection reference, not the walk-forward result. "
        "来源 EMFactorTiming/reports/jkp_em/portfolios.csv 的 shrink_mean:rule："
        "annualized_return = mean_ann_pct/100，volatility = vol_ann_pct/100，"
        "sharpe = sharpe_net，turnover = 0.5 * turnover_monthly * 12。"
        "mean_ann_pct 与 vol_ann_pct 来自 gross，sharpe_net 来自 net。"
        "evaluate.py 的 sharpe_net 是 sqrt(12)*mean(net)/std(net)，没有减去无风险利率，"
        "所以 risk_free_rate = 0。存储的 turnover 是权重变动绝对值之和；"
        "schema 要年化单边换手，因此乘 0.5 再乘 12，这是单位换算。"
        "max_drawdown = eb_and_long_only_summary.csv 同一策略的 max_dd_pct/100，"
        "只在 sharpe_net 四舍五入到 4 位小数后与 sharpe_net_20bp 一致时采用。"
        f"区间取 portfolio_monthly.csv 的 target_month {months[0]} 至 {months[-1]}，"
        "起始日是该月 1 日，结束日是该月最后一天。"
        f"commission_bps 取 run_manifest.json 的 cost_bps={_plain(cost)}，"
        f"kappa={_plain(kappa)}，weighting={manifest['weighting']}。"
        "slippage_bps 与 stamp_duty_bps 为 0，因为文件没有拆分佣金、滑点和印花税。"
        f"货币来自 README 的 excess returns in {currency}。"
        + _pending_nav(ref)
    )
    return _segment(
        "em-factor-timing",
        "backtest",
        _bilingual(
            f"新兴市场收缩均值因子择时，run_manifest kappa={_plain(kappa)}，{months[0]} 至 {months[-1]}",
            f"Emerging-market shrinkage-mean factor timing, run_manifest kappa={_plain(kappa)}, {months[0]} through {months[-1]}",
        ),
        start,
        end,
        _cost_bundle(cost),
        _metrics_from_percent(
            portfolio,
            "mean_ann_pct",
            "vol_ann_pct",
            "sharpe_net",
            drawdown,
            turnover,
        ),
        ref,
        source,
        currency,
    )


def _walk_forward_segment(root: Path, currency: str) -> dict:
    path = root / "EMFactorTiming" / "reports" / "jkp_em" / "walk_forward_summary.csv"
    if not path.is_file():
        raise SystemExit("walk_forward_summary.csv is missing")
    row = _csv_row(path, "specification", WALK_FORWARD_SPEC)
    if row.get("selection") != "walk-forward":
        raise SystemExit("walk-forward summary is not labeled walk-forward")
    if int(row["min_history"]) != 36:
        raise SystemExit("walk-forward burn-in is not 36 months")
    manifest = _load_json(root / "EMFactorTiming" / "reports" / "jkp_em" / "run_manifest.json")
    cost = _finite(manifest["cost_bps"], "cost_bps")
    start_month = row["window_start"]
    end_month = row["window_end"]
    start = _require_date(start_month + "-01", "walk-forward start")
    end = _require_date(_month_end(end_month), "walk-forward end")
    months = int(row["months"])
    if months != _inclusive_months(start, end):
        raise SystemExit("walk-forward month count does not match its window")
    counts = {name: int(row[name]) for name in ("n_k60", "n_k120", "n_k240", "n_gbrt_rs", "n_blend75")}
    if sum(counts.values()) != months:
        raise SystemExit("walk-forward choice counts do not add up")
    monthly = root / "EMFactorTiming" / "reports" / "jkp_em" / "walk_forward_monthly.csv"
    observed = 0
    with monthly.open(encoding="utf-8", newline="") as handle:
        for item in csv.DictReader(handle):
            if item["strategy"] == WALK_FORWARD_SPEC:
                observed += 1
    if observed != months:
        raise SystemExit("walk-forward monthly rows do not match the summary")
    turnover = _finite(row["turnover_monthly"], "turnover_monthly")
    drawdown = _finite(row["max_dd_pct"], "max_dd_pct")
    ref = _nav_ref("walk-forward")
    count_text = (
        f"n_k60={counts['n_k60']}, n_k120={counts['n_k120']}, n_k240={counts['n_k240']}, "
        f"n_gbrt_rs={counts['n_gbrt_rs']}, n_blend75={counts['n_blend75']}. "
    )
    source = (
        "来源 EMFactorTiming/reports/jkp_em/walk_forward_summary.csv 的 walk_forward_joint。"
        "这一段是前推结果。原表 eb_and_long_only_summary.csv 保留，标注为 in-sample selection，数字没有改写，作为参照。 "
        "This segment is the walk-forward result. "
        "The original eb_and_long_only_summary.csv is unchanged and is the in-sample selection reference. "
        "annualized_return = mean_ann_pct/100, volatility = vol_ann_pct/100, sharpe = sharpe_net, "
        "max_drawdown = max_dd_pct/100, turnover = 0.5 * turnover_monthly * 12. "
        "Mean and volatility are gross. Sharpe is net. risk_free_rate = 0 because evaluate.py does not subtract one. "
        "Each month uses only earlier net returns, on an expanding window, after 36 months of history. "
        "The candidates are kappa=60, kappa=120, and kappa=240, plus blend weights 1, 0.75, and 0 of kappa=240 versus gbrt_rs:own. "
        "0.75 is the published blend weight. Weights 1 and 0 are that blend's two legs. No other weight is added. "
        "The score is the net Sharpe of the earlier months. "
        + count_text
        + "Stored net returns already include 20 bp on the chosen book's own turnover. "
        "Switching books is not charged again, because the committed files do not contain position weights. "
        f"区间是 {start_month} 至 {end_month}，起始日是该月 1 日，结束日是该月最后一天。 "
        f"The interval is {start} through {end}. "
        f"commission_bps is cost_bps={_plain(cost)} from jkp_em/run_manifest.json. "
        "slippage_bps and stamp_duty_bps are 0. "
        f"货币来自 README 的 excess returns in {currency}. "
        "post_2025_oos_2026_10 and live_readiness_2026_10 are not the source of this segment. "
        + _pending_nav(ref)
    )
    return _segment(
        "em-factor-timing",
        "backtest",
        _bilingual(
            f"新兴市场因子择时前推选参，{start_month} 至 {end_month}",
            f"Emerging-market factor timing with walk-forward selection, {start_month} through {end_month}",
        ),
        start,
        end,
        _cost_bundle(cost),
        _metrics_from_percent(row, "mean_ann_pct", "vol_ann_pct", "sharpe_net", drawdown, turnover),
        ref,
        source,
        currency,
    )


def _extension_segment(root: Path, currency: str, as_of: str) -> dict:
    update_path = root / "EMFactorTiming" / "reports" / "UPDATE_2026-10.md"
    update = update_path.read_text(encoding="utf-8")
    heading = update.splitlines()[0]
    match = HEADING_RE.search(heading)
    if match is None:
        raise SystemExit("UPDATE heading has no sample window")
    start = _require_date(match.group(1) + "-01", "2026 start")
    end = _require_date(match.group(2), "2026 end")
    cost_match = COST_RE.search(update)
    if cost_match is None:
        raise SystemExit("UPDATE does not state a bp cost next to portfolios_2026.csv")
    cost = _finite(cost_match.group(1), "2026 cost")
    table = root / "EMFactorTiming" / "reports" / "post_2025_oos_2026_10" / "portfolios_2026.csv"
    row = _csv_row(table, "strategy", BASELINE)
    stated_months = int(row["months"])
    if stated_months != _inclusive_months(start, end):
        raise SystemExit("2026 month count does not match the UPDATE heading")
    readme = (root / "EMFactorTiming" / "README.md").read_text(encoding="utf-8")
    if "paper/draft.pdf" not in readme:
        raise SystemExit("EM README no longer identifies the paper as paper/draft.pdf")
    turnover = _finite(row["turnover_monthly"], "turnover_monthly")
    drawdown = _finite(row["mdd_2026_pct"], "mdd_2026_pct")
    daily_name = "em_day_by_day_comparison_" + as_of.replace("-", "_") + ".csv"
    daily = root / "EMFactorTiming" / "reports" / "live_readiness_2026_10" / daily_name
    if daily.is_file():
        with daily.open(encoding="utf-8") as handle:
            header = handle.readline().lower()
        if "sharpe" in header or "turnover" in header:
            daily_note = f"{_rel(root, daily)} 含有夏普或换手列，但本段仍不使用逐日文件。"
        else:
            daily_note = (
                f"{_rel(root, daily)} 只有逐日百分比，没有波动、夏普、回撤和换手，"
                "所以不是这六项指标的来源。"
            )
    else:
        daily_note = f"没有名为 {daily_name} 的逐日文件。逐日记录不是这六项指标的来源。"
    ref = _nav_ref("oos-2026")
    archive = f"已归档，截至 {as_of}"
    source = (
        "来源 EMFactorTiming/reports/post_2025_oos_2026_10/portfolios_2026.csv 的 "
        "shrink_mean:rule：annualized_return = mean_ann_pct/100，"
        "volatility = vol_ann_pct/100，sharpe = sharpe_net，"
        "max_drawdown = mdd_2026_pct/100，turnover = 0.5 * turnover_monthly * 12。"
        "mean 与 vol 是 gross，sharpe 是 net。不用 cum_gross_2026_pct 或 cum_net_2026_pct "
        "当作年化收益。risk_free_rate = 0，因为 evaluate.py 的夏普不减无风险利率。"
        f"区间来自 {_rel(root, update_path)} 的标题 {heading.strip()}："
        "起始日是标题月份的 1 日，结束日是标题里的日期，不是该月最后一天，也不是归档日。"
        f"commission_bps 取该文件里 portfolios_2026.csv 旁边的 {_plain(cost)} bp cost，"
        "slippage_bps 与 stamp_duty_bps 为 0。"
        "README 指向 paper/draft.pdf，论文仍是草稿，kind 因此是 backtest，不是发表后样本外。"
        f"逐日监控{archive}。{daily_note}"
        "这些逐日记录不是 live，也不是单独的业绩段。"
        f"货币来自 README 的 excess returns in {currency}。"
        + _pending_nav(ref)
    )
    return _segment(
        "em-factor-timing",
        "backtest",
        _bilingual(
            f"新兴市场收缩均值因子择时 2026 年延伸，{archive}",
            f"Emerging-market shrinkage-mean factor timing, 2026 extension, archived as of {as_of}",
        ),
        start,
        end,
        _cost_bundle(cost),
        _metrics_from_percent(row, "mean_ann_pct", "vol_ann_pct", "sharpe_net", drawdown, turnover),
        ref,
        source,
        currency,
    )


def _corrected_factor_table(root: Path) -> Path | None:
    path = root / "CryptoFactors" / "reports" / "corrected_cost" / "factor_transfer_corrected.csv"
    return path if path.is_file() else None


def _crypto_cost_and_periods(root: Path) -> tuple[float, int]:
    text = (root / "CryptoFactors" / "src" / "crypto_factors" / "backtest.py").read_text(encoding="utf-8")
    cost = COST_BPS_RE.search(text)
    periods = ANN_RE.search(text)
    if cost is None or periods is None:
        raise SystemExit("backtest.py does not state COST_BPS and ANN")
    required = (
        "(1 + cum) ** (ANN / len(r)) - 1",
        "r.std() * np.sqrt(ANN)",
        "sharpe = ann_ret / ann_vol",
    )
    if any(snippet not in text for snippet in required):
        raise SystemExit("backtest.metrics formulas changed; refusing to write the crypto segment")
    return _finite(cost.group(1), "COST_BPS"), int(periods.group(1))


def _factor_rows(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    if not rows:
        raise SystemExit(f"{path.name} has no rows")
    return rows


def _crypto_segment(root: Path, currency: str) -> dict | None:
    """One backtest segment from the corrected funding-rate row.

    The row is the pre-specified headline. It is not chosen by taking the
    maximum corrected Sharpe in the file.
    """
    path = _corrected_factor_table(root)
    if path is None:
        return None
    cost, periods = _crypto_cost_and_periods(root)
    rows = _factor_rows(path)
    matches = [row for row in rows if row.get("factor") == CRYPTO_HEADLINE]
    if len(matches) != 1:
        raise SystemExit(f"{path.name} has {len(matches)} {CRYPTO_HEADLINE} rows")
    funding = matches[0]
    required = (
        "ann_return",
        "volatility",
        "sharpe",
        "max_drawdown",
        "turnover",
        "first_return_day",
        "last_return_day",
        "sharpe_old_cost",
        "sharpe_published",
    )
    missing = [name for name in required if name not in funding]
    if missing:
        raise SystemExit(f"{path.name} is missing {', '.join(missing)}")
    best = max(rows, key=lambda row: _finite(row["sharpe"], "sharpe"))
    start = _require_date(funding["first_return_day"], "funding start")
    end = _require_date(funding["last_return_day"], "funding end")
    traded = _finite(funding["turnover"], "turnover")
    old = _finite(funding["sharpe_old_cost"], "sharpe_old_cost")
    best_sharpe = _finite(best["sharpe"], "best sharpe")
    ref = _nav_ref("backtest", "crypto-factors")
    source = (
        f"来源 {_rel(root, path)} 的 {CRYPTO_HEADLINE} 行。"
        "这一行是预先指定的头条因子，不是修正后夏普最高的一行。 "
        "This row is the pre-specified headline, not the row with the highest corrected Sharpe. "
        f"该文件里修正后夏普最高的是 {best['factor']}，sharpe={_plain(best_sharpe)}。"
        "annualized_return = ann_return，volatility = volatility，sharpe = sharpe，"
        "max_drawdown = max_drawdown，都取修正后的列。"
        "backtest.metrics 的夏普是几何年化收益除以总体标准差乘以每年期数的平方根，"
        "没有减去无风险利率，所以 risk_free_rate = 0。"
        f"表中 turnover 是两腿成交名义之和的日均值 {_plain(traded)}，不是单边。"
        f"schema 要年化单边换手，因此 turnover = 0.5 * 该列 * {periods}。"
        f"同一行 sharpe_old_cost={_plain(old)}，sharpe_published={funding['sharpe_published']}。"
        f"commission_bps 取 backtest.py 的 COST_BPS={_plain(cost)}。"
        "slippage_bps 与 stamp_duty_bps 为 0，因为这次重跑没有分开列示滑点和印花税。"
        f"区间是该行 first_return_day {start} 至 last_return_day {end}，即记账收益日。"
        f"USDT 保证金的账面按 {currency} 记录。"
        "已锁定的 reports/factor_transfer_summary.csv 保持发表时的数字，不作为本段来源。"
        "这张表只提供本段。叠加层、OKX、发布后月份、周度篮子和 funding 计提分解在同目录的其他修正表。"
        " This file supplies only this segment. Overlays, OKX, the post-publication months, the weekly baskets, "
        "and the funding-accrual split are in the other corrected tables in the same directory."
        + _pending_nav(ref)
    )
    return _segment(
        "crypto-factors",
        "backtest",
        _bilingual(
            f"加密资产资金费率多空，修正后单边 {_plain(cost)} bp，{start} 至 {end}",
            f"Crypto funding-rate long-short at the corrected {_plain(cost)} bp per side, {start} through {end}",
        ),
        start,
        end,
        _cost_bundle(cost),
        {
            "annualized_return": _finite(funding["ann_return"], "ann_return"),
            "volatility": _finite(funding["volatility"], "volatility"),
            "sharpe": _finite(funding["sharpe"], "sharpe"),
            "risk_free_rate": 0.0,
            "max_drawdown": _finite(funding["max_drawdown"], "max_drawdown"),
            "turnover": 0.5 * traded * periods,
        },
        ref,
        source,
        currency,
        benchmark={
            "symbol": "CASH",
            "name": _bilingual("现金，无风险利率为 0", "Cash, risk-free rate 0"),
        },
    )


def _crypto_postpub_segment(root: Path, currency: str) -> dict | None:
    """Frozen product B hedge from the publication date.

    The row is selected by ``window_id``, not by which window has the
    higher Sharpe. Research tables that start on 2026-06-01 stay in the CSV.
    """
    path = root / "CryptoFactors" / "reports" / "corrected_cost" / "postpub_segment.csv"
    if not path.is_file():
        return None
    _cost, periods = _crypto_cost_and_periods(root)
    rows = _factor_rows(path)
    matches = [
        row
        for row in rows
        if row.get("window_id") == "from_publication_date" and row.get("strategy") == "product_b_hedged"
    ]
    if len(matches) != 1:
        raise SystemExit(f"{path.name} has {len(matches)} product_b_hedged from_publication_date rows")
    chosen = matches[0]
    published = _require_date(chosen["published_on"], "published_on")
    start = _require_date(chosen["first_return_day"], "post-publication start")
    end = _require_date(chosen["last_return_day"], "post-publication end")
    traded = _finite(chosen["turnover"], "turnover")
    cost = _finite(chosen["cost_bps"], "cost_bps")
    if cost != 15.0:
        raise SystemExit(f"product B hedge cost is {cost}, not the frozen 15 bp")
    if start < published:
        raise SystemExit(f"post-publication segment starts on {start}, before {published}")
    ref = _nav_ref("oos-post-publication", "crypto-product-b")
    source = (
        f"来源 {_rel(root, path)} 里 window_id=from_publication_date 且 strategy=product_b_hedged 的一行。"
        "选择规则是窗口标识，不是夏普更高的 from_2026_06_01 研究窗口。"
        " This row is chosen by window_id, not by the higher-Sharpe from_2026_06_01 research window. "
        "配方是冻结的产品 B：大币池上低价位振幅、资金费率、散户多空比的横截面 z 分数，"
        "方向都是 -1，每周（每 7 个收益日）调仓，持有得分最高的 8 个等权。"
        " The recipe is frozen: big-pool z-scores of low-price range, funding, and retail long/short, "
        "each signed -1, top 8 equal weight, rebalanced every 7 return days. "
        "收益是多头篮子减去大币池等权，空头指数不计成本。"
        " The series is the long basket minus the equal-weight big pool, and the short index is not charged. "
        f"表中 turnover 是多头腿成交名义 sum|dw| 的日均值 {_plain(traded)}。"
        f"schema 的年化单边换手按买卖各计一次，所以 turnover = 0.5 * 该列 * {periods}。"
        f" The CSV turnover is the mean long-leg traded notional {_plain(traded)}. "
        f"Annualized one-way turnover is 0.5 * that column * {periods}, because sum|dw| counts both buys and sells. "
        f"commission_bps={_plain(cost)}，是周度篮子冻结的 15 bp，不是 backtest.py 的 COST_BPS。"
        " commission_bps is the frozen weekly-basket 15 bp, not COST_BPS. "
        f"published_on={published}，区间 {start} 至 {end}，起点不早于发表日。"
        " 已锁定的 reports/postpub_composite_summary.csv 不作为本段来源。"
        " The locked reports/postpub_composite_summary.csv is not the source of this segment."
        + _pending_nav(ref)
    )
    return _segment(
        "crypto-product-b",
        "oos_post_publication",
        _bilingual(
            f"加密资产产品 B 对冲，冻结周调仓 {_plain(cost)} bp，{start} 至 {end}",
            f"Crypto product B hedge, frozen weekly rebalance at {_plain(cost)} bp, {start} through {end}",
        ),
        start,
        end,
        _cost_bundle(cost),
        {
            "annualized_return": _finite(chosen["ann_return"], "ann_return"),
            "volatility": _finite(chosen["volatility"], "volatility"),
            "sharpe": _finite(chosen["sharpe"], "sharpe"),
            "risk_free_rate": 0.0,
            "max_drawdown": _finite(chosen["max_drawdown"], "max_drawdown"),
            "turnover": 0.5 * traded * periods,
        },
        ref,
        source,
        currency,
        benchmark={
            "symbol": "big_pool_ew",
            "name": _bilingual("大币池等权，空头不计成本", "Equal-weight big pool, short leg uncharged"),
        },
        published_on=published,
    )


def _currency(root: Path) -> str:
    readme = (root / "EMFactorTiming" / "README.md").read_text(encoding="utf-8")
    match = CURRENCY_RE.search(readme)
    if match is None:
        raise SystemExit("EM README does not name the excess-return currency")
    return match.group(1)


def _require_formulas(root: Path) -> None:
    evaluate = (root / "EMFactorTiming" / "src" / "emft" / "evaluate.py").read_text(encoding="utf-8")
    required = (
        "np.sqrt(12) * nt.mean() / nt.std(ddof=1)",
        "cur.sub(prev, fill_value=0).abs().sum()",
        "1200 * gr.mean()",
        "100 * np.sqrt(12) * gr.std(ddof=1)",
    )
    if any(snippet not in evaluate for snippet in required):
        raise SystemExit("evaluate.py formulas changed; refusing to convert turnover or set a risk-free rate")


def _status_metrics(root: Path, projects: list[str]) -> tuple[list[dict], list[dict], dict[str, int]]:
    metrics = []
    milestones = []
    counts = {"public-live": 0, "public-research-snapshot": 0}
    for name in projects:
        meta = _yaml_top(root / name / "project.yaml")
        slug = meta.get("slug", "")
        status = meta.get("status", "")
        updated = meta.get("last_updated", "")
        title = meta.get("title", "")
        if not re.fullmatch(r"[a-z][a-z0-9-]{0,63}", slug):
            raise SystemExit(f"{name} slug does not fit a milestone id")
        _require_date(updated, f"{name} last_updated")
        if name not in ZH_TITLES or not title:
            raise SystemExit(f"{name} has no public title")
        key = "status_" + slug.replace("-", "_")
        metrics.append(
            {
                "key": key,
                "label": _bilingual(ZH_TITLES[name] + "网站状态", title + " website status"),
                "value": status,
                "unit": "text",
                "note": (
                    f"{name} project.yaml status. public-live is a website flag, not strategy.live."
                ),
            }
        )
        milestones.append(
            {
                "id": slug,
                "title": _bilingual(ZH_TITLES[name], title),
                "status": "done",
                "date": updated,
            }
        )
        if status in counts:
            counts[status] += 1
    return metrics, milestones, counts


def _actions(
    root: Path,
    projects: list[str],
    total: int,
    backtested: int,
    oos: int,
    paper: int,
    live: int,
    as_of: str,
) -> list[dict]:
    n_projects = len(projects)
    count_zh = (
        f"子项目 {n_projects} 个，来自 Makefile 的 PROJECTS，且目录里有 project.yaml。"
        "复现七项计数都是 0：仓库没有复现台账，不把原创研究计为 verified。"
        f"strategy.total={total}，只计 scripts/verify_monorepo.py 里声明为 "
        "BACKTEST_ASSOCIATION 的子项目。"
        f"backtested={backtested}，这些子项目有已提交的正交易成本。"
        f"oos_validated={oos}，只计 CryptoFactors 的 postpub_composite_summary.csv 里"
        "以 Post-publication 开头的窗口；这是计数，不是业绩段。"
        f"paper_trading={paper}。live={live}。"
        f"as_of 与 data_as_of 都是结果文件中的最晚数据日 {as_of}，不是生成日。"
        f"stage={STAGE}。"
    )
    count_en = (
        f"There are {n_projects} subprojects: Makefile PROJECTS entries that contain project.yaml. "
        "All seven replication counts are 0. This repo has no replication ledger, and original research is not counted as verified. "
        f"strategy.total={total} counts only subprojects declared BACKTEST_ASSOCIATION in scripts/verify_monorepo.py. "
        f"backtested={backtested}: those subprojects have a committed positive trading cost. "
        f"oos_validated={oos}: only a CryptoFactors postpub_composite_summary.csv window whose label starts with Post-publication. "
        "That label is a count, not a performance segment. "
        f"paper_trading={paper}. live={live}. "
        f"as_of and data_as_of are the latest data date in the result files, {as_of}, not the generation date. "
        f"stage={STAGE}."
    )
    if _corrected_factor_table(root) is not None and (
        root / "CryptoFactors" / "reports" / "corrected_cost" / "postpub_segment.csv"
    ).is_file():
        crypto_action = _action(
            "CryptoFactors 发表窗口的多空表已按两腿成交名义上的单边成本重跑。"
            "业绩段使用修正后的 Funding rate 行，不是修正后夏普最高的一行。"
            "已锁定的 factor_transfer_summary.csv 保持原样。"
            "叠加层、OKX、发布后月份、周度篮子、funding 计提分解和参数网格已用同一修正成本重跑，"
            "写在 reports/corrected_cost/。发表后业绩段是产品 B 对冲、从发表日开始的那一行，不是夏普更高的研究窗口。"
            "门控和因子仍是样本内选定的。已锁定的 equity_perp.csv 叠加层仍是少计成本的上界。",
            "The CryptoFactors publication-window long-short table has been rerun "
            "with the per-side cost on the traded notional of both legs. "
            "The performance segment uses the corrected Funding rate row, not the row with the highest corrected Sharpe. "
            "The locked factor_transfer_summary.csv is unchanged. "
            "Overlays, the OKX check, the post-publication months, the weekly baskets, "
            "the funding-accrual split, and the parameter grid were rerun at the same corrected cost "
            "into reports/corrected_cost/. "
            "The post-publication performance segment is the product B hedge from the publication date, "
            "not the research window with the higher Sharpe. "
            "The gate and the factors were still chosen in sample. "
            "The locked equity_perp.csv overlay remains an upper bound because its sleeves were under-charged.",
        )
    elif _corrected_factor_table(root) is not None:
        crypto_action = _action(
            "CryptoFactors 发表窗口的多空表已按两腿成交名义上的单边成本重跑。"
            "业绩段使用修正后的 Funding rate 行，不是修正后夏普最高的一行。"
            "已锁定的 factor_transfer_summary.csv 保持原样。"
            "叠加层、OKX、发布后月份和 funding 计提分解没有重跑。",
            "The CryptoFactors publication-window long-short table has been rerun "
            "with the per-side cost on the traded notional of both legs. "
            "The performance segment uses the corrected Funding rate row, not the row with the highest corrected Sharpe. "
            "The locked factor_transfer_summary.csv is unchanged. "
            "Overlays, the OKX check, the post-publication months, and the funding-accrual split were not rerun.",
        )
    else:
        crypto_zh = "已提交的结果里没有修正后的多空表，所以不写业绩段，也不补数字。成本勘误待重跑。"
        crypto_en = (
            "No corrected long-short table is committed, so no performance segment is written and no figure is filled in. "
            "The cost erratum is waiting for that rerun."
        )
        crypto_action = _action(
            "CryptoFactors 要按修正后的单边成本重跑已发表的多空表和叠加表。已发表数字保持原样。"
            + crypto_zh,
            "Rerun the published CryptoFactors long-short and overlay tables with the corrected per-side cost. "
            "The published numbers stay as committed. "
            + crypto_en,
        )
    manifest = _load_json(root / "EMFactorTiming" / "reports" / "jkp_em" / "run_manifest.json")
    other = _load_json(root / "EMFactorTiming" / "reports" / "jkp_em_kappa240" / "run_manifest.json")
    kappa = _plain(_finite(manifest["kappa"], "kappa"))
    other_kappa = _plain(_finite(other["kappa"], "kappa"))
    walk_ready = (root / "EMFactorTiming" / "reports" / "jkp_em" / "walk_forward_summary.csv").is_file()
    if walk_ready:
        em_action = _action(
            "EMFactorTiming 的 312 个月汇总表已有生成脚本。业绩段使用前推路径："
            f"每个月只在此前数据上，从 kappa=60、kappa={kappa} 和 kappa={other_kappa} 里选 κ，"
            f"并从 kappa={other_kappa} 对 gbrt_rs 的权重 1、0.75、0 里选权重。"
            "原表 eb_and_long_only_summary.csv 没有改数字，标注为样本内选择，留作参照。"
            "post_2025_oos_2026_10/ 和 live_readiness_2026_10/ 仍然没有生成脚本。"
            "自适应 κ 那一行没有从已提交的月度收益里复现出来。",
            "EMFactorTiming now has a generator for the 312-month summary. "
            "The performance segment is the walk-forward path. "
            f"Each month chooses kappa from kappa=60, kappa={kappa}, and kappa={other_kappa}, "
            f"and a blend weight from 1, 0.75, and 0 on kappa={other_kappa} versus gbrt_rs, using only prior net returns. "
            "eb_and_long_only_summary.csv is unchanged and is the in-sample selection reference. "
            "post_2025_oos_2026_10/ and live_readiness_2026_10/ still have no generator. "
            "The adaptive-kappa row was not reproduced from the committed monthly returns.",
        )
    else:
        em_action = _action(
            "EMFactorTiming 需要补上扩展表的生成脚本，并停止在评价样本上选择参数。"
            "仓库里没有测试以外的程序写出 eb_and_long_only_summary.csv、"
            "post_2025_oos_2026_10/ 或 live_readiness_2026_10/。"
            f"业绩段使用 jkp_em/run_manifest.json 的 shrink_mean:rule，kappa={kappa}，"
            f"不用 jkp_em_kappa240/run_manifest.json 的 kappa={other_kappa}。",
            "EMFactorTiming still needs the missing generator for the extension tables, "
            "and parameter selection on the evaluation sample has to stop. "
            "No program outside the tests writes eb_and_long_only_summary.csv, "
            "post_2025_oos_2026_10/, or live_readiness_2026_10/. "
            f"The segment uses shrink_mean:rule with kappa={kappa} from jkp_em/run_manifest.json, "
            f"not kappa={other_kappa} from jkp_em_kappa240/run_manifest.json.",
        )
    monitor_action = _action(
        f"每日监控已归档，截至 {as_of}。是否恢复由 Shawn 决定。"
        "这不是 live：.enlightenment/signals/ 里没有信号文件。"
        "逐日文件没有波动、夏普、回撤和换手，所以不是单独的业绩段。",
        f"The daily monitor is archived as of {as_of}. Whether to resume it is Shawn's decision. "
        "It is not live: .enlightenment/signals/ has no signal files. "
        "The day-by-day file has no volatility, Sharpe, drawdown, or turnover, so it is not its own segment.",
    )
    nav_action = _action(
        "净值 URI 预留为 hf://datasets/ShawnChamberlain/open-economic-quant-nav/em-factor-timing/<segment>/nav.csv，尚未上传。",
        "NAV URIs are reserved at hf://datasets/ShawnChamberlain/open-economic-quant-nav/em-factor-timing/<segment>/nav.csv and are not uploaded yet.",
    )
    return [_action(count_zh, count_en), crypto_action, em_action, monitor_action, nav_action]


def documents(root: Path) -> tuple[dict, dict]:
    _require_formulas(root)
    projects = makefile_projects(root)
    association = _backtest_association_names(root)
    strategy_projects = [name for name in projects if name in set(association)]
    backtested_names = [name for name in strategy_projects if _positive_cost(root, name)]
    total = len(strategy_projects)
    backtested = len(backtested_names)
    oos = 1 if post_publication_windows(root) >= 1 and "CryptoFactors" in backtested_names else 0
    paper = 0
    live = _signal_ids(root)
    if not (live <= paper <= oos <= backtested <= total):
        raise SystemExit("strategy counts break the live <= paper <= oos <= backtested <= total funnel")
    dates = data_dates(root, projects)
    if not dates:
        raise SystemExit("result files have no data date")
    as_of = max(dates)
    currency = _currency(root)
    segments = [
        _walk_forward_segment(root, currency),
        _baseline_segment(root, currency),
        _extension_segment(root, currency, as_of),
    ]
    crypto_segment = _crypto_segment(root, currency)
    if crypto_segment is not None:
        segments.append(crypto_segment)
    postpub_segment = _crypto_postpub_segment(root, currency)
    if postpub_segment is not None:
        segments.append(postpub_segment)
    status_metrics, milestones, site_counts = _status_metrics(root, projects)
    status = (root / "CryptoFactors" / "STATUS.md").read_text(encoding="utf-8")
    erratum = ERRATUM_DATE_RE.search(status)
    rerun = RERUN_DATE_RE.search(status)
    if crypto_segment is not None:
        crypto_milestone = {
            "id": "crypto-cost-rerun",
            "title": _bilingual(
                "加密资产多空表已按修正成本重跑",
                "Crypto long-short tables rerun at the corrected cost",
            ),
            "status": "done",
        }
        if rerun is not None:
            crypto_milestone["date"] = _require_date(rerun.group(1), "cost correction rerun date")
        elif erratum is not None:
            crypto_milestone["date"] = _require_date(erratum.group(1), "cost erratum date")
    else:
        crypto_milestone = {
            "id": "crypto-cost-rerun",
            "title": _bilingual(
                "加密资产成本勘误待重跑",
                "Rerun crypto tables after the cost correction",
            ),
            "status": "open",
        }
        if erratum is not None:
            crypto_milestone["date"] = _require_date(erratum.group(1), "cost erratum date")
    em_status = (root / "EMFactorTiming" / "STATUS.md").read_text(encoding="utf-8")
    walk_date = WALK_FORWARD_DATE_RE.search(em_status)
    walk_ready = (root / "EMFactorTiming" / "reports" / "jkp_em" / "walk_forward_summary.csv").is_file()
    if walk_ready:
        if walk_date is None:
            raise SystemExit("EM STATUS has no walk-forward selection date")
        em_milestone = {
            "id": "em-generation-script",
            "title": _bilingual(
                "新兴市场汇总表已有生成脚本，选参改为前推",
                "Emerging-market summary generator added and selection moved to walk-forward",
            ),
            "status": "done",
            "date": _require_date(walk_date.group(1), "walk-forward selection date"),
        }
    else:
        em_milestone = {
            "id": "em-generation-script",
            "title": _bilingual(
                "补上新兴市场扩展表生成脚本并停止样本内选参",
                "Add the emerging-market extension generator and stop in-sample parameter selection",
            ),
            "status": "open",
        }
    milestones.extend(
        [
            crypto_milestone,
            em_milestone,
            {
                "id": "daily-monitor",
                "title": _bilingual(
                    f"每日监控已归档，截至 {as_of}",
                    f"Daily monitor archived as of {as_of}",
                ),
                "status": "open",
                "date": as_of,
            },
        ]
    )
    ratios = []
    for key, numerator, label_zh, label_en in (
        ("backtested_ratio", backtested, "已回测策略占比", "Share of strategies backtested"),
        ("oos_validated_ratio", oos, "发表后样本外占比", "Share with a post-publication window"),
        ("paper_trading_ratio", paper, "模拟跟踪占比", "Share in paper tracking"),
        ("live_ratio", live, "实盘信号占比", "Share with signal files"),
    ):
        ratios.append(
            {
                "key": key,
                "label": _bilingual(label_zh, label_en),
                "value": (numerator / total) if total else 0.0,
                "unit": "ratio",
                "note": f"{numerator}/{total}. The denominator is strategy.total, not the eight subprojects.",
            }
        )
    metrics = [
        {
            "key": "subproject_count",
            "label": _bilingual("子项目数", "Subproject count"),
            "value": len(projects),
            "unit": "count",
            "note": "Makefile PROJECTS entries that contain project.yaml.",
        },
        {
            "key": "site_public_live",
            "label": _bilingual("网站公开上线数", "Website public-live count"),
            "value": site_counts["public-live"],
            "unit": "count",
            "note": "project.yaml status public-live. This is not strategy.live.",
        },
        {
            "key": "site_research_snapshot",
            "label": _bilingual("网站研究快照数", "Website research-snapshot count"),
            "value": site_counts["public-research-snapshot"],
            "unit": "count",
            "note": "project.yaml status public-research-snapshot.",
        },
        *ratios,
        *status_metrics,
    ]
    progress = {
        "schema": SCHEMA_PROGRESS,
        "project_id": PROJECT_ID,
        "repo": REPO,
        "type": "research",
        "title": _bilingual("开放经济量化", "Open Economic Quant"),
        "visibility": "public",
        "public_alias": PUBLIC_ALIAS,
        "section": "individual_research",
        "as_of": as_of,
        "stage": STAGE,
        "counts": {
            "replication": {
                "catalogued": 0,
                "queued": 0,
                "in_progress": 0,
                "reproduced": 0,
                "verified": 0,
                "failed": 0,
                "not_reproducible": 0,
            },
            "strategy": {
                "total": total,
                "backtested": backtested,
                "oos_validated": oos,
                "paper_trading": paper,
                "live": live,
            },
        },
        "metrics": metrics,
        "milestones": milestones,
        "next_actions": _actions(root, projects, total, backtested, oos, paper, live, as_of),
        "health": {
            "ci": "unknown",
            "last_commit": git_data_sha(root, result_dirs(root, projects)),
            "data_as_of": as_of,
        },
    }
    if progress["public_alias"] in {progress["repo"], progress["project_id"]}:
        raise SystemExit("public_alias must not be the repository name")
    performance = {
        "schema": SCHEMA_PERFORMANCE,
        "project_id": PROJECT_ID,
        "as_of": as_of,
        "segments": segments,
        "public_fields": list(PUBLIC_FIELDS),
    }
    rendered = render(progress) + render(performance)
    if "order_size_usd" in rendered:
        raise SystemExit("refusing to write an order-size field")
    return progress, performance


def validate(root: Path, progress: dict, performance: dict) -> None:
    from jsonschema import Draft202012Validator, FormatChecker

    checker = FormatChecker()
    pairs = (
        (progress, root / "tests" / "fixtures" / "progress.schema.v1.json"),
        (performance, root / "tests" / "fixtures" / "performance.schema.v1.json"),
    )
    for payload, path in pairs:
        schema = _load_json(path)
        Draft202012Validator.check_schema(schema)
        Draft202012Validator(schema, format_checker=checker).validate(payload)


def write_documents(root: Path) -> list[str]:
    progress, performance = documents(root)
    validate(root, progress, performance)
    written = []
    for name, payload in (
        ("progress.json", progress),
        ("performance.json", performance),
    ):
        path = root / ".enlightenment" / name
        if write_if_changed(path, render(payload)):
            written.append(path.relative_to(root).as_posix())
            print(f"wrote {written[-1]}")
        else:
            print(f"unchanged {name}")
    return written


def check_documents(root: Path) -> int:
    """Validate the generator output and require the committed files to match it."""
    progress, performance = documents(root)
    validate(root, progress, performance)
    mismatches = []
    for name, payload in (
        ("progress.json", progress),
        ("performance.json", performance),
    ):
        path = root / ".enlightenment" / name
        expected = render(payload)
        if not path.is_file() or path.read_text(encoding="utf-8") != expected:
            mismatches.append(name)
    if mismatches:
        print("check failed: " + ", ".join(mismatches))
        return 1
    print("check passed")
    return 0


def main(argv: list[str] | None = None) -> int:
    import argparse

    parser = argparse.ArgumentParser(description="Write the integrator progress and performance files.")
    parser.add_argument("--check", action="store_true", help="Validate and require the committed files to match.")
    args = parser.parse_args(argv)
    root = repo_root()
    if args.check:
        return check_documents(root)
    write_documents(root)
    return 0


if __name__ == "__main__":
    sys.exit(main())
