#!/usr/bin/env python3
"""Reopen staged PDFs in random order to confirm title, authors, and year against papers.csv."""
from __future__ import annotations

import argparse
import csv
import json
import os
import random
import re
import unicodedata
from pathlib import Path

import pymupdf

REGISTER_DIR = Path(__file__).resolve().parents[1]
CSV_PATH = REGISTER_DIR / "papers.csv"


def norm(text: str) -> str:
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii")
    return re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--list", default=os.environ.get("INTAKE_LIST_PATH", ""), required=False)
    ap.add_argument("--sample-size", type=int, default=30)
    ap.add_argument("--seed", type=int, default=20261231)
    args = ap.parse_args()
    if not args.list:
        raise SystemExit("Provide --list or set INTAKE_LIST_PATH.")

    list_by_sha = {}
    for line in Path(args.list).read_text(encoding="utf-8").splitlines():
        if line.strip():
            rec = json.loads(line)
            list_by_sha[rec["sha256"]] = rec

    with CSV_PATH.open("r", encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))

    k = min(args.sample_size, len(rows))
    rng = random.Random(args.seed)
    sample = rng.sample(rows, k)

    failures = []
    for i, row in enumerate(sample, 1):
        sha = row["sha256"]
        staged = Path(list_by_sha[sha]["staged"])
        doc = pymupdf.open(str(staged))
        pages = len(doc)
        p1 = doc[0].get_text("text") if pages > 0 else ""
        doc.close()

        p1_norm = norm(p1)
        t_tokens = [tok for tok in norm(row["title"]).split() if len(tok) >= 3]
        t_ok = (norm(row["title"]) in p1_norm) or (sum(1 for t in t_tokens if t in p1_norm) / max(len(t_tokens), 1) >= 0.85)
        authors = [a.strip() for a in row["authors"].split(";") if a.strip()]
        positions = [p1_norm.find(norm(a)) for a in authors]
        authors_present = all(pos >= 0 for pos in positions)
        authors_order = positions == sorted(positions)
        pages_ok = str(pages) == row["pages"]

        # Check year: either printed on page 1 or matches arXiv 2612.xxxxx -> 2026
        year_on_p1 = row["year"] in p1
        year_matches_arxiv = row["arxiv_id"].startswith("26") and row["year"] == "2026"
        year_ok = year_on_p1 or year_matches_arxiv

        ok = t_ok and authors_present and authors_order and pages_ok and year_ok
        status = "PASS" if ok else "FAIL"
        print(
            f"[{i:02d}/{k}] {status} | {row['arxiv_id']} | pages={pages} | "
            f"title={t_ok} | authors={len(authors)} (present={authors_present}, order={authors_order}) | "
            f"year={row['year']} (p1={year_on_p1}, arxiv26={year_matches_arxiv})"
        )
        if not ok:
            failures.append(row["arxiv_id"])

    print(f"\nAudit complete: {k - len(failures)}/{k} passed, {len(failures)} failed (seed={args.seed})")
    if failures:
        raise SystemExit(f"Audit failed on: {failures}")


if __name__ == "__main__":
    main()
