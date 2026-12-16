"""Offline checks for walk-forward selection. Synthetic series only."""

from __future__ import annotations

import random
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "src"
CORE = ROOT.parent / "packages" / "oeq-core" / "src"
for path in (SRC, CORE):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from emft.rebuild_summary import (  # noqa: E402
    Series,
    compare_published,
    max_abs_diff,
    mix,
    read_published_summary,
    walk_forward,
)


def _months(n: int, year: int = 2000) -> list[str]:
    labels = []
    month = 1
    for _ in range(n):
        labels.append(f"{year:04d}-{month:02d}")
        month += 1
        if month == 13:
            month = 1
            year += 1
    return labels


def _book(name: str, net: list[float], gross: list[float] | None = None, turnover: float = 0.1) -> Series:
    labels = _months(len(net))
    return Series(
        name,
        labels,
        list(net if gross is None else gross),
        list(net),
        [turnover] * len(net),
    )


class WalkForwardSelectionTest(unittest.TestCase):
    def test_burn_in_is_excluded_and_the_dominant_book_is_chosen(self) -> None:
        calm = _book("calm", [0.02] * 40)
        weak = _book("weak", [0.0] * 40)
        rows = walk_forward([calm, weak], min_history=12)
        self.assertEqual(len(rows), 28)
        self.assertEqual(rows[0]["target_month"], "2001-01")
        self.assertTrue(all(row["chosen"] == "calm" for row in rows))
        self.assertEqual(rows[0]["net"], 0.02)

    def test_choice_uses_only_months_before_the_decision(self) -> None:
        rng = random.Random(7)
        base_a = [rng.uniform(-0.01, 0.02) for _ in range(60)]
        base_b = [rng.uniform(-0.01, 0.02) for _ in range(60)]
        original = walk_forward([_book("a", base_a), _book("b", base_b)], min_history=10)
        for index in range(10, 60):
            shocked_a = base_a.copy()
            shocked_b = base_b.copy()
            shocked_a[index:] = [0.5] * (60 - index)
            shocked_b[index:] = [-0.5] * (60 - index)
            shocked = walk_forward([_book("a", shocked_a), _book("b", shocked_b)], min_history=10)
            self.assertEqual(shocked[index - 10]["chosen"], original[index - 10]["chosen"])

    def test_a_later_winner_does_not_change_the_earlier_choice(self) -> None:
        early = _book("early", [0.03] * 20 + [0.0] * 20)
        late = _book("late", [-0.02] * 20 + [0.08] * 20)
        rows = walk_forward([early, late], min_history=12)
        self.assertEqual(rows[0]["chosen"], "early")
        self.assertEqual(rows[8]["chosen"], "early")

    def test_ties_keep_the_earlier_candidate(self) -> None:
        shared = [0.01, -0.002, 0.004, 0.006, 0.003, 0.008]
        rows = walk_forward([_book("first", shared), _book("second", shared)], min_history=4)
        self.assertTrue(all(row["chosen"] == "first" for row in rows))

    def test_blend_is_a_constant_weight_of_the_two_legs(self) -> None:
        left = _book("left", [0.02, 0.0, -0.01, 0.04], turnover=0.2)
        right = _book("right", [0.0, 0.02, 0.01, -0.02], turnover=0.4)
        blended = mix(left, right, 0.75, "blend")
        self.assertEqual(blended.net[0], 0.015)
        self.assertEqual(blended.turnover[1], 0.75 * 0.2 + 0.25 * 0.4)

    def test_mismatched_months_are_rejected(self) -> None:
        left = _book("left", [0.01, 0.02, 0.03, 0.04])
        right = _book("right", [0.01, 0.02, 0.03, 0.04])
        right.months[0] = "1999-01"
        with self.assertRaises(SystemExit):
            mix(left, right, 0.5, "blend")

    def test_cell_comparison_separates_rounding_gaps_and_blanks(self) -> None:
        published = [
            {
                "specification": "demo",
                "sharpe_gross": "1.2346",
                "sharpe_net_20bp": "1.0000",
                "monthly_turnover": "0.1000",
                "max_dd_pct": "-1.00",
                "nw_t_net": "2.00",
                "r2_vs_hist_pct": "0.5000",
                "r2_vs_shrink_pct": "0.1000",
                "cw_t_vs_hist": "3.00",
            }
        ]
        rebuilt = {
            "demo": {
                "sharpe_gross": 1.23459,
                "sharpe_net_20bp": 1.1,
                "monthly_turnover": 0.1,
                "max_dd_pct": -1.004,
                "nw_t_net": 2.0,
                "r2_vs_hist_pct": 0.5,
                "r2_vs_shrink_pct": None,
                "cw_t_vs_hist": 3.0,
            }
        }
        notes = {("demo", "r2_vs_shrink_pct"): "missing on purpose"}
        diffs = compare_published(published, rebuilt, notes)
        by_column = {row["column"]: row for row in diffs}
        self.assertEqual(by_column["sharpe_gross"]["status"], "reproduced")
        self.assertEqual(by_column["sharpe_net_20bp"]["status"], "gap")
        self.assertEqual(by_column["max_dd_pct"]["status"], "reproduced")
        self.assertEqual(by_column["r2_vs_shrink_pct"]["status"], "not_rebuilt")
        self.assertEqual(by_column["r2_vs_shrink_pct"]["note"], "missing on purpose")
        summary = max_abs_diff(diffs)
        self.assertEqual(summary["not_rebuilt"]["n_cells"], "1")
        self.assertEqual(summary["not_rebuilt"]["max_abs_diff"], "")
        self.assertEqual(summary["printed_precision_mismatch"]["n_cells"], "1")
        self.assertGreater(float(summary["all_rebuilt"]["max_abs_diff"]), 0.0)

    def test_unquoted_commas_in_the_kappa_label_do_not_shift_numbers(self) -> None:
        header = (
            "specification,kappa_specification,portfolio_constraint,"
            "r2_vs_hist_pct,r2_vs_shrink_pct,cw_t_vs_hist,sharpe_gross,"
            "sharpe_net_20bp,monthly_turnover,max_dd_pct,nw_t_net"
        )
        row = (
            "eb_shrink_mean:rule,36m rolling inverse-vol adaptive kappa in {60,120,240},"
            "Unconstrained proportional,1.2116,0.0091,9.09,2.0113,1.9186,0.0605,-3.43,8.81"
        )
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "summary.csv"
            path.write_text(header + "\n" + row + "\n", encoding="utf-8", newline="\n")
            parsed = read_published_summary(path)
        self.assertEqual(len(parsed), 1)
        self.assertEqual(parsed[0]["kappa_specification"], "36m rolling inverse-vol adaptive kappa in {60,120,240}")
        self.assertEqual(parsed[0]["sharpe_net_20bp"], "1.9186")
        self.assertEqual(parsed[0]["r2_vs_hist_pct"], "1.2116")


if __name__ == "__main__":
    unittest.main()
