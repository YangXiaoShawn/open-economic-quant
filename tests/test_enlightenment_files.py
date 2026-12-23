"""Offline checks for the integrator files. No network."""

from __future__ import annotations

import ast
import csv
import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from jsonschema import Draft202012Validator, FormatChecker
from jsonschema.exceptions import ValidationError


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import write_enlightenment as writer  # noqa: E402


FIXTURES = ROOT / "tests" / "fixtures"
FORMAT = FormatChecker()
RESULT_FOLDERS = ("data", "reports", "results", "paper/tables")
FILENAME_DATE_RE = re.compile(r"(20\d{2})[_-](\d{2})[_-](\d{2})")
HEADING_RE = re.compile(r"\((\d{4}-\d{2}) to (\d{4}-\d{2}-\d{2})\)")
COST_RE = re.compile(r"portfolios_2026\.csv[\s\S]{0,800}?(\d+(?:\.\d+)?) bp cost")


def _validator(name: str) -> Draft202012Validator:
    schema = json.loads((FIXTURES / name).read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    return Draft202012Validator(schema, format_checker=FORMAT)


def _projects() -> list[str]:
    text = (ROOT / "Makefile").read_text(encoding="utf-8")
    names = re.search(r"^PROJECTS\s*:=\s*(.+)$", text, re.M).group(1).split()
    return [name for name in names if (ROOT / name / "project.yaml").is_file()]


def _backtest_names() -> list[str]:
    tree = ast.parse((ROOT / "scripts" / "verify_monorepo.py").read_text(encoding="utf-8"))
    found = []
    for node in tree.body:
        value = None
        if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name) and node.target.id == "PROJECTS":
            value = node.value
        if not isinstance(value, ast.Dict):
            continue
        for key, inner in zip(value.keys, value.values):
            if not isinstance(key, ast.Constant) or not isinstance(inner, ast.Dict):
                continue
            for item in inner.values:
                grade = item.elts[0] if isinstance(item, ast.Tuple) and item.elts else None
                if (
                    isinstance(grade, ast.Attribute)
                    and grade.attr == "BACKTEST_ASSOCIATION"
                    and isinstance(grade.value, ast.Name)
                    and grade.value.id == "EvidenceGrade"
                ):
                    found.append(key.value)
                    break
    return found


def _positive(path: Path, columns: tuple[str, ...]) -> bool:
    with path.open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            for column in columns:
                raw = (row.get(column) or "").strip()
                if raw and float(raw) > 0:
                    return True
    return False


def _row(path: Path, column: str, expected: str) -> dict[str, str]:
    with path.open(encoding="utf-8", newline="") as handle:
        matches = [row for row in csv.DictReader(handle) if row.get(column) == expected]
    if len(matches) != 1:
        raise AssertionError(f"{path.name} rows for {expected}: {len(matches)}")
    return matches[0]


class TestEnlightenmentFiles(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        writer.write_documents(ROOT)
        cls.progress, cls.performance = writer.documents(ROOT)

    def test_schema_and_two_runs_match(self) -> None:
        first = writer.documents(ROOT)
        second = writer.documents(ROOT)
        self.assertEqual(writer.render(first[0]), writer.render(second[0]))
        self.assertEqual(writer.render(first[1]), writer.render(second[1]))
        _validator("progress.schema.v1.json").validate(first[0])
        _validator("performance.schema.v1.json").validate(first[1])
        progress_path = ROOT / ".enlightenment" / "progress.json"
        performance_path = ROOT / ".enlightenment" / "performance.json"
        self.assertEqual(progress_path.read_text(encoding="utf-8"), writer.render(first[0]))
        self.assertEqual(performance_path.read_text(encoding="utf-8"), writer.render(first[1]))
        self.assertFalse(progress_path.read_bytes().count(b"\r"))
        self.assertFalse(performance_path.read_bytes().count(b"\r"))
        before = progress_path.read_bytes()
        self.assertEqual(writer.write_documents(ROOT), [])
        self.assertEqual(progress_path.read_bytes(), before)

    def test_write_if_changed_keeps_bytes(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "progress.json"
            text = writer.render(self.progress)
            self.assertTrue(writer.write_if_changed(path, text))
            stamp = path.stat().st_mtime_ns
            self.assertFalse(writer.write_if_changed(path, text))
            self.assertEqual(path.read_bytes(), text.encode("utf-8"))
            self.assertEqual(path.stat().st_mtime_ns, stamp)

    def test_format_checker_rejects_a_bad_date(self) -> None:
        payload = json.loads(writer.render(self.progress))
        payload["as_of"] = "2026-13-40"
        with self.assertRaises(ValidationError):
            _validator("progress.schema.v1.json").validate(payload)

    def test_counts_come_from_committed_files(self) -> None:
        projects = _projects()
        association = [name for name in projects if name in set(_backtest_names())]
        manifest = json.loads(
            (ROOT / "EMFactorTiming" / "reports" / "jkp_em" / "run_manifest.json").read_text(encoding="utf-8")
        )
        crypto_cost = ROOT / "CryptoFactors" / "reports" / "live_readiness_2026_10" / "v2_composite_delay_cost_stress.csv"
        polymarket_cost = ROOT / "PolymarketFactors" / "reports" / "walkforward_capacity_summary.csv"
        cost_ok = {
            "EMFactorTiming": manifest["cost_bps"] > 0,
            "CryptoFactors": _positive(crypto_cost, ("cost_bps",)),
            "PolymarketFactors": _positive(
                polymarket_cost, ("taker_q25_cost_bps", "passive_maker_cost_bps")
            ),
        }
        costed = [name for name in association if cost_ok[name]]
        windows = 0
        with (ROOT / "CryptoFactors" / "reports" / "postpub_composite_summary.csv").open(
            encoding="utf-8", newline=""
        ) as handle:
            windows = sum(
                1
                for row in csv.DictReader(handle)
                if (row.get("window") or "").startswith("Post-publication")
            )
        counts = self.progress["counts"]
        self.assertEqual(projects, [
            "CasualLab",
            "Macroeconomics",
            "RealEstate",
            "TariffIncidence",
            "Microstructure",
            "EMFactorTiming",
            "PolymarketFactors",
            "CryptoFactors",
        ])
        self.assertEqual(len(projects), 8)
        self.assertEqual(association, ["EMFactorTiming", "PolymarketFactors", "CryptoFactors"])
        self.assertEqual(costed, association)
        self.assertEqual(windows, 1)
        self.assertEqual(self.progress["project_id"], "open-economic-quant")
        self.assertEqual(self.progress["repo"], "YangXiaoShawn/open-economic-quant")
        self.assertEqual(self.progress["type"], "research")
        self.assertEqual(self.progress["visibility"], "public")
        self.assertEqual(self.progress["section"], "individual_research")
        self.assertEqual(self.progress["public_alias"], "Open Economic Quant")
        self.assertEqual(self.progress["title"], {"zh": "开放经济量化", "en": "Open Economic Quant"})
        self.assertEqual(self.progress["stage"], "validating")
        self.assertTrue(all(value == 0 for value in counts["replication"].values()))
        self.assertEqual(counts["strategy"]["total"], 3)
        self.assertEqual(counts["strategy"]["backtested"], 3)
        self.assertEqual(counts["strategy"]["oos_validated"], 1)
        self.assertEqual(counts["strategy"]["paper_trading"], 0)
        self.assertEqual(counts["strategy"]["live"], 0)
        strategy = counts["strategy"]
        self.assertLessEqual(strategy["live"], strategy["paper_trading"])
        self.assertLessEqual(strategy["paper_trading"], strategy["oos_validated"])
        self.assertLessEqual(strategy["oos_validated"], strategy["backtested"])
        self.assertLessEqual(strategy["backtested"], strategy["total"])
        by_key = {item["key"]: item for item in self.progress["metrics"]}
        self.assertEqual(by_key["subproject_count"]["value"], 8)
        self.assertEqual(by_key["site_public_live"]["value"], 6)
        self.assertEqual(by_key["site_research_snapshot"]["value"], 2)
        self.assertIn("not strategy.live", by_key["site_public_live"]["note"])
        self.assertEqual(by_key["status_crypto_factors"]["value"], "public-research-snapshot")
        self.assertEqual(by_key["status_em_factor_timing"]["value"], "public-live")

    def test_as_of_is_the_latest_result_date_and_last_commit_is_result_paths(self) -> None:
        dates = []
        log_paths = []
        for name in _projects():
            for folder in RESULT_FOLDERS:
                base = ROOT / name / folder
                if not base.is_dir():
                    continue
                log_paths.append(f"{name}/{folder}")
                for path in base.rglob("*"):
                    if not path.is_file():
                        continue
                    for match in FILENAME_DATE_RE.finditer(path.name):
                        dates.append(f"{match.group(1)}-{match.group(2)}-{match.group(3)}")
        self.assertEqual(max(dates), "2026-12-22")
        self.assertEqual(self.progress["as_of"], "2026-12-22")
        self.assertEqual(self.progress["health"]["data_as_of"], "2026-12-22")
        self.assertEqual(self.performance["as_of"], "2026-12-22")
        self.assertEqual(self.progress["health"]["ci"], "unknown")
        self.assertNotIn(".enlightenment", " ".join(log_paths))
        self.assertNotIn("project.yaml", " ".join(log_paths))
        sha = subprocess.check_output(
            ["git", "log", "-1", "--format=%H", "--", *log_paths],
            cwd=ROOT,
            text=True,
            encoding="utf-8",
        ).strip()
        self.assertEqual(self.progress["health"]["last_commit"], sha)
        self.assertRegex(sha, r"^[0-9a-f]{40}$")
        filenames = " ".join(
            path.name
            for path in (ROOT / "EMFactorTiming" / "reports").rglob("*2026_10_28*")
        )
        self.assertIn("2026_10_28", filenames)

    def test_performance_uses_committed_em_columns_only(self) -> None:
        segments = self.performance["segments"]
        self.assertEqual(
            [item["strategy_id"] for item in segments],
            [
                "em-factor-timing",
                "em-factor-timing",
                "em-factor-timing",
                "crypto-factors",
                "crypto-product-b",
            ],
        )
        self.assertEqual(
            [item["kind"] for item in segments],
            ["backtest", "backtest", "backtest", "backtest", "oos_post_publication"],
        )
        walk = _row(
            ROOT / "EMFactorTiming" / "reports" / "jkp_em" / "walk_forward_summary.csv",
            "specification",
            "walk_forward_joint",
        )
        primary = segments[0]
        self.assertEqual(primary["interval"]["start"], walk["window_start"] + "-01")
        self.assertEqual(primary["interval"]["end"], "2025-12-31")
        self.assertEqual(walk["window_end"], "2025-12")
        self.assertEqual(walk["selection"], "walk-forward")
        primary_metrics = primary["metrics"]
        self.assertEqual(primary_metrics["annualized_return"], float(walk["mean_ann_pct"]) / 100)
        self.assertEqual(primary_metrics["volatility"], float(walk["vol_ann_pct"]) / 100)
        self.assertEqual(primary_metrics["sharpe"], float(walk["sharpe_net"]))
        self.assertEqual(primary_metrics["max_drawdown"], float(walk["max_dd_pct"]) / 100)
        self.assertEqual(primary_metrics["turnover"], 0.5 * float(walk["turnover_monthly"]) * 12)
        self.assertEqual(primary_metrics["risk_free_rate"], 0.0)
        self.assertIn("in-sample selection", primary["data_source"])
        self.assertIn("walk-forward", primary["data_source"])
        self.assertEqual(
            primary["nav_ref"],
            "hf://datasets/ShawnChamberlain/open-economic-quant-nav/em-factor-timing/walk-forward/nav.csv",
        )
        self.assertTrue(all("published_on" not in item for item in segments[:4]))
        portfolio = _row(
            ROOT / "EMFactorTiming" / "reports" / "jkp_em" / "portfolios.csv",
            "strategy",
            "shrink_mean:rule",
        )
        summary = _row(
            ROOT / "EMFactorTiming" / "reports" / "jkp_em" / "eb_and_long_only_summary.csv",
            "specification",
            "shrink_mean:rule",
        )
        self.assertEqual(f"{float(portfolio['sharpe_net']):.4f}", f"{float(summary['sharpe_net_20bp']):.4f}")
        months = []
        with (ROOT / "EMFactorTiming" / "reports" / "jkp_em" / "portfolio_monthly.csv").open(
            encoding="utf-8", newline=""
        ) as handle:
            months = sorted(
                row["target_month"]
                for row in csv.DictReader(handle)
                if row["strategy"] == "shrink_mean:rule"
            )
        baseline = segments[1]
        self.assertEqual(baseline["interval"], {"start": months[0] + "-01", "end": "2025-12-31"})
        self.assertEqual(months[0], "2000-01")
        self.assertEqual(months[-1], "2025-12")
        self.assertEqual(len(months), int(portfolio["months"]))
        metrics = baseline["metrics"]
        self.assertEqual(metrics["annualized_return"], float(portfolio["mean_ann_pct"]) / 100)
        self.assertEqual(metrics["volatility"], float(portfolio["vol_ann_pct"]) / 100)
        self.assertEqual(metrics["sharpe"], float(portfolio["sharpe_net"]))
        self.assertNotEqual(metrics["sharpe"], float(portfolio["sharpe_gross"]))
        self.assertEqual(metrics["risk_free_rate"], 0.0)
        self.assertEqual(metrics["max_drawdown"], float(summary["max_dd_pct"]) / 100)
        self.assertEqual(metrics["turnover"], 0.5 * float(portfolio["turnover_monthly"]) * 12)
        manifest = json.loads(
            (ROOT / "EMFactorTiming" / "reports" / "jkp_em" / "run_manifest.json").read_text(encoding="utf-8")
        )
        self.assertEqual(baseline["costs"]["commission_bps"], manifest["cost_bps"])
        self.assertEqual(manifest["cost_bps"], 20.0)
        self.assertEqual(manifest["kappa"], 120.0)
        self.assertEqual(baseline["costs"]["slippage_bps"], 0)
        self.assertEqual(baseline["costs"]["stamp_duty_bps"], 0)
        self.assertEqual(baseline["costs"]["model"], "stated_bps")
        self.assertEqual(baseline["currency"], "USD")
        self.assertEqual(baseline["benchmark"]["symbol"], "static_ew")
        self.assertIn("尚未上传", baseline["data_source"])
        self.assertEqual(
            baseline["nav_ref"],
            "hf://datasets/ShawnChamberlain/open-economic-quant-nav/em-factor-timing/backtest/nav.csv",
        )

        update = (ROOT / "EMFactorTiming" / "reports" / "UPDATE_2026-10.md").read_text(encoding="utf-8")
        heading = HEADING_RE.search(update.splitlines()[0])
        extension_row = _row(
            ROOT / "EMFactorTiming" / "reports" / "post_2025_oos_2026_10" / "portfolios_2026.csv",
            "strategy",
            "shrink_mean:rule",
        )
        extension = segments[2]
        self.assertEqual(extension["interval"]["start"], heading.group(1) + "-01")
        self.assertEqual(extension["interval"]["end"], heading.group(2))
        self.assertEqual(heading.group(2), "2026-10-21")
        extension_metrics = extension["metrics"]
        self.assertEqual(extension_metrics["annualized_return"], float(extension_row["mean_ann_pct"]) / 100)
        self.assertEqual(extension_metrics["volatility"], float(extension_row["vol_ann_pct"]) / 100)
        self.assertEqual(extension_metrics["sharpe"], float(extension_row["sharpe_net"]))
        self.assertEqual(extension_metrics["max_drawdown"], float(extension_row["mdd_2026_pct"]) / 100)
        self.assertEqual(
            extension_metrics["turnover"],
            0.5 * float(extension_row["turnover_monthly"]) * 12,
        )
        self.assertEqual(extension["costs"]["commission_bps"], float(COST_RE.search(update).group(1)))
        self.assertEqual(extension["costs"]["commission_bps"], 20.0)
        self.assertIn("已归档，截至 2026-12-22", extension["label"]["zh"])
        self.assertIn("已归档，截至 2026-12-22", extension["data_source"])
        self.assertIn("尚未上传", extension["data_source"])
        self.assertIn("paper/draft.pdf", extension["data_source"])
        self.assertNotIn("live", extension["kind"])
        self.assertEqual(
            extension["nav_ref"],
            "hf://datasets/ShawnChamberlain/open-economic-quant-nav/em-factor-timing/oos-2026/nav.csv",
        )
        self.assertEqual(self.performance["public_fields"], writer.PUBLIC_FIELDS)
        for segment in segments:
            self.assertEqual(segment["public_fields"], writer.PUBLIC_FIELDS)
        crypto = segments[3]
        corrected = _row(
            ROOT / "CryptoFactors" / "reports" / "corrected_cost" / "factor_transfer_corrected.csv",
            "factor",
            "Funding rate",
        )
        crypto_metrics = crypto["metrics"]
        self.assertEqual(crypto_metrics["annualized_return"], float(corrected["ann_return"]))
        self.assertEqual(crypto_metrics["volatility"], float(corrected["volatility"]))
        self.assertEqual(crypto_metrics["sharpe"], float(corrected["sharpe"]))
        self.assertEqual(crypto_metrics["max_drawdown"], float(corrected["max_drawdown"]))
        self.assertEqual(crypto_metrics["turnover"], 0.5 * float(corrected["turnover"]) * 365.0)
        self.assertEqual(crypto_metrics["risk_free_rate"], 0.0)
        self.assertEqual(crypto["interval"]["start"], corrected["first_return_day"])
        self.assertEqual(crypto["interval"]["end"], corrected["last_return_day"])
        self.assertEqual(crypto["costs"]["commission_bps"], 5.0)
        self.assertEqual(crypto["benchmark"]["symbol"], "CASH")
        self.assertIn("not the row with the highest corrected Sharpe", crypto["data_source"])
        self.assertIn("not uploaded", crypto["data_source"].lower())
        product = segments[4]
        postpub = _row(
            ROOT / "CryptoFactors" / "reports" / "corrected_cost" / "postpub_segment.csv",
            "window_id",
            "from_publication_date",
        )
        self.assertEqual(postpub["strategy"], "product_b_hedged")
        self.assertEqual(product["strategy_id"], "crypto-product-b")
        self.assertEqual(product["kind"], "oos_post_publication")
        self.assertEqual(product["published_on"], "2026-06-19")
        self.assertGreaterEqual(product["interval"]["start"], product["published_on"])
        self.assertEqual(product["interval"]["start"], postpub["first_return_day"])
        self.assertEqual(product["interval"]["end"], postpub["last_return_day"])
        product_metrics = product["metrics"]
        self.assertEqual(product_metrics["annualized_return"], float(postpub["ann_return"]))
        self.assertEqual(product_metrics["volatility"], float(postpub["volatility"]))
        self.assertEqual(product_metrics["sharpe"], float(postpub["sharpe"]))
        self.assertEqual(product_metrics["max_drawdown"], float(postpub["max_drawdown"]))
        self.assertEqual(product_metrics["turnover"], 0.5 * float(postpub["turnover"]) * 365.0)
        self.assertEqual(product["costs"]["commission_bps"], 15.0)
        self.assertEqual(product["benchmark"]["symbol"], "big_pool_ew")
        self.assertIn("from_publication_date", product["data_source"])
        self.assertIn("from_2026_06_01", product["data_source"])
        self.assertIn("not uploaded", product["data_source"].lower())
        self.assertNotIn("postpub_composite_summary.csv is the source", product["data_source"])

    def test_gaps_and_forbidden_fields_are_explicit(self) -> None:
        rendered = writer.render(self.progress) + writer.render(self.performance)
        self.assertNotIn("order_size_usd", rendered)
        self.assertNotIn("158.73", rendered)
        rendered_performance = writer.render(self.performance)
        self.assertIn("crypto-factors", rendered_performance)
        joined_zh = "\n".join(item["text"]["zh"] for item in self.progress["next_actions"])
        joined_en = "\n".join(item["text"]["en"] for item in self.progress["next_actions"])
        self.assertNotIn("成本勘误待重跑", joined_zh)
        self.assertIn("Funding rate", joined_zh)
        self.assertIn("已归档，截至 2026-12-22", joined_zh)
        self.assertNotRegex(joined_en, r"[\u4e00-\u9fff]")
        self.assertIn("kappa=120", joined_en)
        self.assertIn("kappa=240", joined_en)
        self.assertIn("Funding rate", joined_en)
        self.assertIn("not uploaded", joined_en.lower())
        titles = [item["title"]["zh"] for item in self.progress["milestones"]]
        self.assertFalse(any("成本勘误待重跑" in title for title in titles))
        crypto_milestone = next(item for item in self.progress["milestones"] if item["id"] == "crypto-cost-rerun")
        self.assertEqual(crypto_milestone["status"], "done")
        self.assertEqual(crypto_milestone["date"], "2026-12-16")
        daily = next(item for item in self.progress["milestones"] if item["id"] == "daily-monitor")
        self.assertEqual(daily["status"], "open")
        self.assertEqual(daily["date"], "2026-12-22")
        em_milestone = next(item for item in self.progress["milestones"] if item["id"] == "em-generation-script")
        self.assertEqual(em_milestone["status"], "done")
        self.assertEqual(em_milestone["date"], "2026-12-16")
        done = [item["id"] for item in self.progress["milestones"] if item["status"] == "done"]
        self.assertEqual(len(done), 10)

    def test_writer_does_not_read_the_clock_or_credential_files(self) -> None:
        source = (ROOT / "tools" / "write_enlightenment.py").read_text(encoding="utf-8")
        for banned in (
            "datetime.now",
            "date.today",
            "time.time",
            "os.environ",
            "dotenv",
            ".env",
            "credentials",
            "C:\\",
            "/Users/",
        ):
            self.assertNotIn(banned, source)

    def test_fixtures_are_lf_and_name_this_repo(self) -> None:
        for name, schema_name in (
            ("progress.schema.v1.json", "enlightenment.progress.v1"),
            ("performance.schema.v1.json", "enlightenment.performance.v1"),
        ):
            raw = (FIXTURES / name).read_bytes()
            self.assertNotIn(b"\r", raw)
            payload = json.loads(raw.decode("utf-8"))
            self.assertEqual(
                payload["$id"],
                f"https://github.com/YangXiaoShawn/open-economic-quant/tests/fixtures/{name}",
            )
            self.assertEqual(payload["properties"]["schema"]["const"], schema_name)


if __name__ == "__main__":
    unittest.main()
