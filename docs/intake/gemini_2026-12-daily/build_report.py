#!/usr/bin/env python3
"""Validate docs/intake/gemini_2026-12-daily/papers.csv and recompute all counts."""
from __future__ import annotations

import argparse
import csv
import json
import os
from collections import Counter
from pathlib import Path

REGISTER_DIR = Path(__file__).resolve().parent
CSV_PATH = REGISTER_DIR / "papers.csv"
UPLOAD_PLAN_PATH = REGISTER_DIR / "upload_plan.jsonl"
DEFAULT_EXPECTED_COUNT = 27

EXPECTED_COLUMNS = [
    "sha256",
    "bytes",
    "pages",
    "drive_path",
    "drive_file_id",
    "source_folder",
    "kind",
    "title",
    "authors",
    "year",
    "venue_or_series",
    "doi",
    "arxiv_id",
    "openalex_id",
    "landing_url",
    "identity_source",
    "identity_status",
    "duplicate_of",
    "scope_fit",
    "scope_reason",
    "also_added_to",
    "hf_dataset",
    "hf_path",
    "rights_note",
]

REQUIRED_NON_EMPTY = (
    "sha256",
    "bytes",
    "drive_path",
    "drive_file_id",
    "source_folder",
    "kind",
    "title",
    "identity_status",
    "scope_fit",
    "scope_reason",
    "rights_note",
)

VERIFIED_REQUIRED = (
    "pages",
    "authors",
    "year",
    "venue_or_series",
    "landing_url",
    "identity_source",
)

VALID_KINDS = frozenset({"paper", "working_paper", "institutional_report", "broker_report"})
VALID_IDENTITY = frozenset({"verified", "unverified"})
VALID_SCOPE = frozenset({"in_scope", "off_topic", "unsure"})
RIGHTS_SUFFIX = "; full text stays on the owner's Drive"


def validate_and_count(csv_path: Path, expected_count: int, list_path: Path | None) -> dict[str, object]:
    if not csv_path.is_file():
        raise SystemExit(f"Missing register file: {csv_path}")

    with csv_path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames != EXPECTED_COLUMNS:
            raise SystemExit(
                f"Header mismatch in {csv_path.name}:\n  got:      {reader.fieldnames}\n  expected: {EXPECTED_COLUMNS}"
            )
        rows = list(reader)

    errors: list[str] = []
    if list_path is not None:
        list_records = [json.loads(line) for line in list_path.read_text(encoding="utf-8").splitlines() if line.strip()]
        expected_count = len(list_records)
        list_shas = [r["sha256"] for r in list_records]
        csv_shas = [r["sha256"] for r in rows]
        if set(list_shas) != set(csv_shas):
            errors.append(
                f"SHA-256 set differs from list (missing={len(set(list_shas) - set(csv_shas))}, "
                f"extra={len(set(csv_shas) - set(list_shas))})"
            )

    if len(rows) != expected_count:
        errors.append(f"Row count mismatch: got {len(rows)}, expected {expected_count}")

    seen_sha: set[str] = set()
    for idx, row in enumerate(rows, 1):
        sha = row["sha256"].strip()
        if not sha:
            errors.append(f"Row {idx}: missing sha256")
        elif sha in seen_sha:
            errors.append(f"Row {idx}: duplicate sha256 {sha}")
        else:
            seen_sha.add(sha)

        for col in REQUIRED_NON_EMPTY:
            if not row[col].strip():
                errors.append(f"Row {idx} ({sha[:12]}): missing required field '{col}'")

        if row["kind"] not in VALID_KINDS:
            errors.append(f"Row {idx} ({sha[:12]}): invalid kind '{row['kind']}'")
        if row["identity_status"] not in VALID_IDENTITY:
            errors.append(f"Row {idx} ({sha[:12]}): invalid identity_status '{row['identity_status']}'")
        if row["scope_fit"] not in VALID_SCOPE:
            errors.append(f"Row {idx} ({sha[:12]}): invalid scope_fit '{row['scope_fit']}'")

        if row["identity_status"] == "verified":
            for col in VERIFIED_REQUIRED:
                if not row[col].strip():
                    errors.append(f"Row {idx} ({sha[:12]}): verified row missing '{col}'")
            if not (row["doi"].strip() or row["arxiv_id"].strip() or row["openalex_id"].strip()):
                errors.append(f"Row {idx} ({sha[:12]}): verified row lacks doi/arxiv_id/openalex_id")

        if not row["source_folder"].startswith("daily/"):
            errors.append(f"Row {idx} ({sha[:12]}): source_folder must start with 'daily/'")
        if row["hf_dataset"].strip() or row["hf_path"].strip():
            errors.append(f"Row {idx} ({sha[:12]}): hf_dataset and hf_path must be empty for this library")
        if not row["rights_note"].endswith(RIGHTS_SUFFIX):
            errors.append(f"Row {idx} ({sha[:12]}): rights_note must end with {RIGHTS_SUFFIX!r}")

        try:
            if int(row["bytes"]) <= 0:
                errors.append(f"Row {idx} ({sha[:12]}): bytes must be positive")
        except ValueError:
            errors.append(f"Row {idx} ({sha[:12]}): bytes is not an integer")

        if row["pages"].strip():
            try:
                if int(row["pages"]) <= 0:
                    errors.append(f"Row {idx} ({sha[:12]}): pages must be positive")
            except ValueError:
                errors.append(f"Row {idx} ({sha[:12]}): pages is not an integer")

    if not UPLOAD_PLAN_PATH.is_file():
        errors.append(f"Missing {UPLOAD_PLAN_PATH.name}")
    elif UPLOAD_PLAN_PATH.read_text(encoding="utf-8").strip():
        errors.append(f"{UPLOAD_PLAN_PATH.name} must be empty (no private HF full-text mirror)")

    if errors:
        raise SystemExit("Validation failed:\n- " + "\n- ".join(errors))

    by_kind = dict(sorted(Counter(r["kind"] for r in rows).items()))
    by_scope = dict(sorted(Counter(r["scope_fit"] for r in rows).items()))
    by_identity = dict(sorted(Counter(r["identity_status"] for r in rows).items()))
    by_folder = dict(sorted(Counter(r["source_folder"] for r in rows).items()))
    duplicates = [r["arxiv_id"] or r["sha256"][:12] for r in rows if r["duplicate_of"].strip()]
    added = [r["arxiv_id"] or r["sha256"][:12] for r in rows if r["also_added_to"].strip()]
    unverified = [r["arxiv_id"] or r["sha256"][:12] for r in rows if r["identity_status"] != "verified"]

    return {
        "status": "ok",
        "rows": len(rows),
        "expected_count": expected_count,
        "by_kind": by_kind,
        "by_scope_fit": by_scope,
        "by_identity_status": by_identity,
        "by_source_folder": by_folder,
        "duplicates_count": len(duplicates),
        "duplicates": duplicates,
        "also_added_to_count": len(added),
        "unverified_count": len(unverified),
        "unverified": unverified,
        "upload_plan_lines": 0,
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--expected-count", type=int, default=DEFAULT_EXPECTED_COUNT)
    ap.add_argument("--list", default=os.environ.get("INTAKE_LIST_PATH", ""), help="Optional JSONL list path to cross-check")
    args = ap.parse_args()
    list_path = Path(args.list) if args.list else None
    summary = validate_and_count(CSV_PATH, args.expected_count, list_path)
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
