"""Offline checks for the public-archive panel extender. No network."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from crypto_factors.extend_panel import (  # noqa: E402
    daily_kline_url,
    latest_complete_month,
    latest_daily_archive,
    months_covering,
    parse_checksum,
    write_manifest,
)


class StubClient:
    def __init__(self, present: set[str]) -> None:
        self.present = present

    def exists(self, url: str) -> bool:
        return any(token in url for token in self.present)


class TestExtendPanel(unittest.TestCase):
    def test_months_cover_a_partial_start_through_the_end(self) -> None:
        covered = months_covering(date(2026, 8, 16), date(2026, 11, 30))
        self.assertEqual(covered, [(2026, 8), (2026, 9), (2026, 10), (2026, 11)])
        self.assertEqual(months_covering(date(2026, 12, 2), date(2026, 12, 1)), [])

    def test_checksum_parser_reads_the_first_sha256(self) -> None:
        text = "note\n" + ("ab" * 32) + "  BTCUSDT-1m-2026-11.zip\n"
        self.assertEqual(parse_checksum(text), "ab" * 32)
        self.assertIsNone(parse_checksum("no hash here"))

    def test_latest_complete_month_stops_before_a_missing_archive(self) -> None:
        client = StubClient({"2026-08", "2026-09", "2026-10", "2026-11"})
        self.assertEqual(latest_complete_month(client, date(2026, 8, 15)), date(2026, 11, 30))

    def test_latest_daily_archive_advances_day_by_day(self) -> None:
        client = StubClient({"2026-12-01", "2026-12-02"})
        self.assertEqual(latest_daily_archive(client, date(2026, 11, 30)), date(2026, 12, 2))
        self.assertIn("/daily/klines/BTCUSDT/1m/BTCUSDT-1m-2026-12-02.zip", daily_kline_url("BTCUSDT", date(2026, 12, 2)))

    def test_manifest_rejects_a_local_path_and_writes_relative_names(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            panel = root / "panel"
            (panel / "data_binance").mkdir(parents=True)
            frame = pd.DataFrame({"day": [pd.Timestamp("2026-11-30", tz="UTC")], "sym": ["BTCUSDT"]})
            frame.to_parquet(panel / "data_binance" / "BTCUSDT.parquet")
            target = root / "panel_manifest.json"
            with self.assertRaises(SystemExit):
                write_manifest(
                    target,
                    date(2026, 11, 30),
                    [{"url": "https://example.invalid/file", "sha256": "ab" * 32, "bytes": 1, "role": "binance_kline"}],
                    panel,
                    ["cached under C:\\Users\\example"],
                )
            self.assertFalse(target.exists())
            write_manifest(
                target,
                date(2026, 11, 30),
                [{"url": "https://data.binance.vision/data/spot/monthly/klines/BTCUSDT/1m/BTCUSDT-1m-2026-11.zip",
                  "sha256": "cd" * 32, "bytes": 4, "role": "binance_kline"}],
                panel,
                ["OKX missing days were left empty."],
            )
            payload = json.loads(target.read_text(encoding="utf-8"))
        self.assertEqual(payload["data_end_date"], "2026-11-30")
        self.assertEqual(payload["panel_files"][0]["name"], "data_binance/BTCUSDT.parquet")
        self.assertNotIn("Users", json.dumps(payload))
        self.assertTrue(payload["sources"][0]["url"].startswith("https://data.binance.vision/"))


if __name__ == "__main__":
    unittest.main()
