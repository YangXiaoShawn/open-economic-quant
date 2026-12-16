"""Path resolution and dry-run guards for the monorepo maintenance scripts."""
from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts"))

import sync_ecosystem  # noqa: E402
import update_daily_trading_results as daily  # noqa: E402


class TestPortalResolution(unittest.TestCase):
    def test_cli_beats_env_and_sibling_default(self) -> None:
        mono = Path("workspace") / "open-economic-quant"
        env = {"OEQ_PORTAL_DIR": "from-env"}
        for resolve in (sync_ecosystem.resolve_portal, daily.resolve_portal):
            self.assertEqual(resolve("from-cli", env=env, mono=mono), Path("from-cli"))
            self.assertEqual(resolve(None, env=env, mono=mono), Path("from-env"))
            self.assertEqual(resolve(None, env={}, mono=mono), mono.parent / "YangXiaoShawn.github.io")
            self.assertEqual(resolve("  ", env={"OEQ_PORTAL_DIR": "  "}, mono=mono), mono.parent / "YangXiaoShawn.github.io")

    def test_missing_portal_names_the_override(self) -> None:
        with self.assertRaises(FileNotFoundError) as caught:
            sync_ecosystem.require_portal(Path("missing-portal-checkout"))
        self.assertIn("--portal", str(caught.exception))
        self.assertIn("OEQ_PORTAL_DIR", str(caught.exception))


class TestDailyPaths(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_cache_cli_beats_env_and_repo_default(self) -> None:
        mono = Path("workspace") / "repo"
        env = {"OEQ_CACHE_DIR": "from-env"}
        self.assertEqual(daily.resolve_cache_dir("from-cli", env=env, mono=mono), Path("from-cli"))
        self.assertEqual(daily.resolve_cache_dir(None, env=env, mono=mono), Path("from-env"))
        self.assertEqual(daily.resolve_cache_dir(None, env={}, mono=mono), mono / ".cache" / "daily_trading")

    def test_venv_uses_current_interpreter_unless_a_real_env_is_given(self) -> None:
        venv = self.tmp / "venv"
        (venv / "bin").mkdir(parents=True)
        py = venv / "bin" / "python"
        py.write_text("", encoding="utf-8")
        win = self.tmp / "win"
        (win / "Scripts").mkdir(parents=True)
        exe = win / "Scripts" / "python.exe"
        exe.write_text("", encoding="utf-8")
        direct = self.tmp / "python-bin"
        direct.write_text("", encoding="utf-8")

        self.assertIsNone(daily.resolve_venv_python(None, env={}))
        self.assertEqual(daily.resolve_venv_python(None, env={"OEQ_VENV_DIR": str(venv)}), py)
        self.assertEqual(daily.resolve_venv_python(str(win), env={"OEQ_VENV_DIR": str(venv)}), exe)
        self.assertEqual(daily.resolve_venv_python(str(direct), env={}), direct)
        with self.assertRaises(FileNotFoundError):
            daily.resolve_venv_python(str(self.tmp / "missing"), env={})

    def test_same_interpreter_does_not_reexec(self) -> None:
        with patch.object(daily.subprocess, "run", side_effect=AssertionError("reexec")):
            daily.maybe_reexec(Path(sys.executable))

    def test_dry_run_does_not_write_or_fetch(self) -> None:
        portal = self.tmp / "portal"
        cache = self.tmp / "cache"
        with patch.object(daily.urllib.request, "urlopen", side_effect=AssertionError("network")):
            daily.main(
                [
                    "--dry-run",
                    "--portal",
                    str(portal),
                    "--cache-dir",
                    str(cache),
                    "--venv",
                    str(self.tmp / "no-such-venv"),
                ]
            )
        self.assertFalse(portal.exists())
        self.assertFalse(cache.exists())
        text = "\n".join(daily.dry_run_lines(portal, cache, str(self.tmp / "no-such-venv")))
        self.assertIn("writes: no", text)
        self.assertIn("network: no", text)
        self.assertIn("push: no", text)
        self.assertIn("NOT executed", text)
        self.assertIn("okx_oct_funding_2026_10.parquet", text)
        self.assertIn("yahoo_em_dm_fac_2016_2026_10.parquet", text)
        self.assertIn("daily_trading_monitor.json", text)


class TestSyncDryRun(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_dry_run_with_push_all_does_not_push_or_write(self) -> None:
        portal = self.tmp / "portal"
        with (
            patch.object(sync_ecosystem.subprocess, "run", side_effect=AssertionError("subprocess")),
            patch.object(sync_ecosystem, "fast_forward_and_push", side_effect=AssertionError("push")),
            patch.object(sync_ecosystem.shutil, "copy2", side_effect=AssertionError("copy")),
        ):
            sync_ecosystem.main(["--dry-run", "--sync-local", "--push-all", "--portal", str(portal)])
        text = "\n".join(sync_ecosystem.dry_run_lines(portal, sync_local=True, push_all_requested=True))
        self.assertIn("fast_forward_and_push(monorepo) NOT executed", text)
        self.assertIn("fast_forward_and_push(portal) NOT executed", text)
        self.assertIn("huggingface dataset upload NOT executed", text)
        self.assertIn("huggingface space upload NOT executed", text)
        self.assertIn("writes: no", text)
        self.assertIn("network: no", text)
        self.assertFalse(portal.exists())

    def test_help_and_dry_run_exit_zero(self) -> None:
        for script in ("sync_ecosystem.py", "update_daily_trading_results.py"):
            help_run = subprocess.run(
                [sys.executable, str(ROOT / "scripts" / script), "--help"],
                check=False,
                capture_output=True,
                text=True,
            )
            self.assertEqual(help_run.returncode, 0, help_run.stderr)
            self.assertIn("--dry-run", help_run.stdout)
            self.assertIn("--portal", help_run.stdout)
        dry = subprocess.run(
            [
                sys.executable,
                str(ROOT / "scripts" / "sync_ecosystem.py"),
                "--dry-run",
                "--push-all",
                "--portal",
                str(self.tmp / "missing-portal"),
            ],
            check=False,
            capture_output=True,
            text=True,
        )
        self.assertEqual(dry.returncode, 0, dry.stderr)
        self.assertIn("NOT executed", dry.stdout)
        self.assertNotIn("push-all-ok", dry.stdout)

    def test_sources_have_no_hardcoded_machine_paths(self) -> None:
        for name in ("sync_ecosystem.py", "update_daily_trading_results.py"):
            source = (ROOT / "scripts" / name).read_text(encoding="utf-8")
            self.assertNotIn("/Users/", source)
            self.assertNotIn("/tmp/", source)
            self.assertNotIn("YangXiaoShawn.github.io*", source)


if __name__ == "__main__":
    unittest.main()
