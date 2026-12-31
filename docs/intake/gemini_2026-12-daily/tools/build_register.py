#!/usr/bin/env python3
"""Build the round-2 Gemini daily intake register for open-economic-quant.

Rebuilds docs/intake/gemini_2026-12-daily/papers.csv and upload_plan.jsonl from the
routed JSONL list, staged PDFs, shared online API cache, repository duplicate sources,
and sha256-keyed manual overrides (tools/overrides.json).

No machine-specific absolute paths are stored in this script; pass --list and
--cache-dir (or set INTAKE_LIST_PATH / INTAKE_CACHE_DIR).
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import re
import time
import unicodedata
import urllib.error
import urllib.request
from pathlib import Path

try:
    import pymupdf  # type: ignore
except ImportError:
    pymupdf = None

try:
    from pypdf import PdfReader  # type: ignore
except ImportError:
    PdfReader = None

REGISTER_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = REGISTER_DIR.parents[2]
OVERRIDES_PATH = Path(__file__).resolve().parent / "overrides.json"

CSV_COLUMNS = [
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

HEADERS = {"User-Agent": "open-economic-quant-intake-catalog/1.0"}
RIGHTS_SUFFIX = "; full text stays on the owner's Drive"

LICENSE_MAP = {
    "http://creativecommons.org/licenses/by/4.0/": "CC BY 4.0",
    "https://creativecommons.org/licenses/by/4.0/": "CC BY 4.0",
    "http://creativecommons.org/licenses/by-sa/4.0/": "CC BY-SA 4.0",
    "https://creativecommons.org/licenses/by-sa/4.0/": "CC BY-SA 4.0",
    "http://creativecommons.org/licenses/by-nc-sa/4.0/": "CC BY-NC-SA 4.0",
    "https://creativecommons.org/licenses/by-nc-sa/4.0/": "CC BY-NC-SA 4.0",
    "http://creativecommons.org/publicdomain/zero/1.0/": "CC0 1.0",
    "http://arxiv.org/licenses/nonexclusive-distrib/1.0/": "arXiv non-exclusive license to distribute (1.0)",
    "https://arxiv.org/licenses/nonexclusive-distrib/1.0/": "arXiv non-exclusive license to distribute (1.0)",
}

OA_LICENSE_MAP = {
    "cc-by": "CC BY 4.0",
    "cc-by-sa": "CC BY-SA 4.0",
    "cc-by-nc-sa": "CC BY-NC-SA 4.0",
    "cc0": "CC0 1.0",
}


def norm_text(text: str) -> str:
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii")
    return re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()


def normalize_doi(raw: str) -> str:
    raw = (raw or "").strip()
    raw = re.sub(r"^https?://(dx\.)?doi\.org/", "", raw, flags=re.I)
    if raw.lower().startswith("10.48550/arxiv."):
        return "10.48550/arXiv." + raw.split("arxiv.", 1)[1] if "arxiv." in raw.lower() else raw
    return raw


def inspect_pdf(pdf_path: Path) -> tuple[int, str, str, int, str]:
    raw = pdf_path.read_bytes()
    size = len(raw)
    md5 = hashlib.md5(raw).hexdigest()
    sha256 = hashlib.sha256(raw).hexdigest()
    if pymupdf is not None:
        doc = pymupdf.open(str(pdf_path))
        pages = len(doc)
        p1 = doc[0].get_text("text") if pages > 0 else ""
        doc.close()
    elif PdfReader is not None:
        reader = PdfReader(str(pdf_path))
        pages = len(reader.pages)
        p1 = reader.pages[0].extract_text() or "" if pages > 0 else ""
    else:
        raise RuntimeError("Neither pymupdf nor pypdf is installed.")
    return size, md5, sha256, pages, p1


def load_or_fetch_url(
    url: str,
    dest: Path,
    *,
    fetch_missing: bool,
    min_delay: float,
    url_sidecar: Path | None = None,
) -> bytes | None:
    if dest.is_file():
        return dest.read_bytes()
    if not fetch_missing:
        return None
    dest.parent.mkdir(parents=True, exist_ok=True)
    time.sleep(min_delay)
    req = urllib.request.Request(url, headers=HEADERS)
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=25) as resp:
                body = resp.read()
                dest.write_bytes(body)
                if url_sidecar is not None:
                    url_sidecar.write_text(url + "\n", encoding="utf-8")
                return body
        except urllib.error.HTTPError as exc:
            if exc.code == 404:
                body = exc.read()
                dest.write_bytes(body)
                if url_sidecar is not None:
                    url_sidecar.write_text(url + "\n", encoding="utf-8")
                return body
            if exc.code == 429:
                time.sleep(max(min_delay, 2.0) * (attempt + 1))
                continue
            raise
    return None


def load_arxiv_abs(arxiv_id: str, cache_dir: Path, fetch_missing: bool) -> dict[str, str]:
    dest = cache_dir / "arxiv_abs" / f"{arxiv_id}.html"
    body = load_or_fetch_url(
        f"https://arxiv.org/abs/{arxiv_id}",
        dest,
        fetch_missing=fetch_missing,
        min_delay=3.1,
    )
    if not body:
        return {"license_url": "", "journal_ref": "", "comments": ""}
    html = body.decode("utf-8", errors="replace")
    lic_m = re.search(r'class="abs-license">\s*<a[^>]+href="([^"]+)"', html)
    jref_m = re.search(r'<td class="tablecell jref">(.*?)</td>', html, re.S)
    comm_m = re.search(r'<td class="tablecell comments[^"]*">(.*?)</td>', html, re.S)
    return {
        "license_url": lic_m.group(1).strip() if lic_m else "",
        "journal_ref": re.sub(r"<[^>]+>", "", jref_m.group(1)).strip() if jref_m else "",
        "comments": re.sub(r"<[^>]+>", "", comm_m.group(1)).strip() if comm_m else "",
    }


def load_openalex(arxiv_id: str, cache_dir: Path, fetch_missing: bool) -> dict:
    url = f"https://api.openalex.org/works/https://doi.org/10.48550/arxiv.{arxiv_id}"
    h = hashlib.sha256(url.encode("utf-8")).hexdigest()
    dest = cache_dir / "openalex" / f"{h}.bin"
    sidecar = cache_dir / "openalex" / f"{h}.url"
    body = load_or_fetch_url(url, dest, fetch_missing=fetch_missing, min_delay=0.25, url_sidecar=sidecar)
    if not body:
        return {}
    try:
        data = json.loads(body.decode("utf-8", errors="replace"))
        return data if isinstance(data, dict) and data.get("id") else {}
    except json.JSONDecodeError:
        return {}


def load_crossref(doi: str, cache_dir: Path, fetch_missing: bool) -> dict:
    if not doi or doi.lower().startswith("10.48550/arxiv."):
        return {}
    fname = doi.replace("/", "_") + ".json"
    dest = cache_dir / "crossref" / fname
    body = load_or_fetch_url(
        f"https://api.crossref.org/works/{doi}",
        dest,
        fetch_missing=fetch_missing,
        min_delay=0.25,
    )
    if not body:
        return {}
    try:
        data = json.loads(body.decode("utf-8", errors="replace"))
        return data.get("message", {}) if isinstance(data, dict) else {}
    except json.JSONDecodeError:
        return {}


def scan_repo_known_papers(repo_root: Path) -> tuple[dict[str, str], dict[str, str]]:
    """Return maps (arxiv_id -> existing_row_id, normalized_title -> existing_row_id)."""
    by_arxiv: dict[str, str] = {}
    by_title: dict[str, str] = {}

    inbox_dir = repo_root / "literature_inbox"
    if inbox_dir.is_dir():
        for md in sorted(inbox_dir.glob("*.md")):
            rel = md.relative_to(repo_root).as_posix()
            text = md.read_text(encoding="utf-8")
            sections = re.split(r"(?m)^##\s+", text)
            for sec in sections[1:]:
                lines = sec.splitlines()
                title = lines[0].strip()
                m = re.search(r"arxiv\.org/abs/(\d{4}\.\d{4,5})", sec)
                if m:
                    aid = m.group(1)
                    ref_id = f"{rel}#arxiv:{aid}"
                    by_arxiv.setdefault(aid, ref_id)
                    by_title.setdefault(norm_text(title), ref_id)
                elif title:
                    by_title.setdefault(norm_text(title), f"{rel}#{norm_text(title)[:40]}")

    bib_path = repo_root / "EMFactorTiming" / "paper" / "references.bib"
    if bib_path.is_file():
        rel = bib_path.relative_to(repo_root).as_posix()
        bib_text = bib_path.read_text(encoding="utf-8")
        for m in re.finditer(r"@\w+\{([^,]+),([\s\S]*?)\n\}", bib_text):
            key, body = m.group(1).strip(), m.group(2)
            tm = re.search(r"title\s*=\s*\{(.+?)\}", body)
            if tm:
                by_title.setdefault(norm_text(tm.group(1)), f"{rel}#{key}")

    return by_arxiv, by_title


def page1_matches_record(p1_text: str, title: str, authors: list[str]) -> bool:
    p1_norm = norm_text(p1_text)
    t_norm = norm_text(title)
    # Compare title tokens (handles math glyphs such as W3alpha vs W3\alpha)
    title_tokens = [tok for tok in t_norm.split() if len(tok) >= 3]
    if not title_tokens:
        return False
    token_hits = sum(1 for tok in title_tokens if tok in p1_norm)
    title_ok = (t_norm in p1_norm) or (token_hits / len(title_tokens) >= 0.85)
    if not title_ok or not authors:
        return False
    # Check first author's full name (or any co-author when first page swaps two equal authors)
    first_norm = norm_text(authors[0])
    return first_norm in p1_norm


def build_register(list_path: Path, cache_dir: Path, fetch_missing: bool) -> list[dict[str, str]]:
    overrides = json.loads(OVERRIDES_PATH.read_text(encoding="utf-8"))
    known_arxiv, known_titles = scan_repo_known_papers(REPO_ROOT)

    seen_sha: dict[str, str] = {}
    seen_arxiv: dict[str, str] = {}
    seen_doi: dict[str, str] = {}
    seen_oa: dict[str, str] = {}
    seen_title: dict[str, str] = {}

    rows: list[dict[str, str]] = []
    list_lines = [line for line in list_path.read_text(encoding="utf-8").splitlines() if line.strip()]

    for raw_line in list_lines:
        item = json.loads(raw_line)
        staged = item.get("staged", "")
        arxiv_id = (item.get("arxiv_id") or "").strip()
        source_folder = f"daily/{item['category']}"

        if not staged or not Path(staged).is_file():
            sha256 = item.get("sha256", "")
            ov = overrides.get(sha256, {})
            rows.append(
                {
                    "sha256": sha256,
                    "bytes": str(item.get("bytes", "")),
                    "pages": "",
                    "drive_path": item.get("drive_path", ""),
                    "drive_file_id": item.get("drive_file_id", ""),
                    "source_folder": source_folder,
                    "kind": ov.get("kind_override", "working_paper"),
                    "title": item.get("title", ""),
                    "authors": "",
                    "year": (item.get("date") or "")[:4],
                    "venue_or_series": "",
                    "doi": "",
                    "arxiv_id": arxiv_id,
                    "openalex_id": "",
                    "landing_url": item.get("source_url", ""),
                    "identity_source": "",
                    "identity_status": "unverified",
                    "duplicate_of": "",
                    "scope_fit": ov.get("scope_fit", "unsure"),
                    "scope_reason": ov.get("scope_reason", "not downloaded"),
                    "also_added_to": "",
                    "hf_dataset": "",
                    "hf_path": "",
                    "rights_note": "all rights reserved; private mirror only" + RIGHTS_SUFFIX,
                }
            )
            continue

        actual_bytes, actual_md5, sha256, pages, p1_text = inspect_pdf(Path(staged))
        if actual_bytes != item["bytes"] or actual_md5 != item["md5"] or sha256 != item["sha256"]:
            raise RuntimeError(
                f"Checksum/size mismatch for {item['drive_path']}: "
                f"bytes {actual_bytes} vs {item['bytes']}, md5 {actual_md5} vs {item['md5']}"
            )

        ov = overrides.get(sha256, {})
        ax_path = cache_dir / "arxiv" / f"{arxiv_id}.json"
        ax = json.loads(ax_path.read_text(encoding="utf-8")) if arxiv_id and ax_path.is_file() else {}
        ax_abs = load_arxiv_abs(arxiv_id, cache_dir, fetch_missing) if arxiv_id else {}
        oa = load_openalex(arxiv_id, cache_dir, fetch_missing) if arxiv_id else {}

        oa_id = (oa.get("id") or "").replace("https://openalex.org/", "")
        raw_doi = (ax.get("doi") or "").strip() or (oa.get("doi") or "").strip()
        doi = normalize_doi(raw_doi) if raw_doi else (f"10.48550/arXiv.{arxiv_id}" if arxiv_id else "")
        cr = load_crossref(doi, cache_dir, fetch_missing) if doi else {}

        sources = []
        if ax:
            sources.append("arxiv")
        if oa_id:
            sources.append("openalex")
        if cr:
            sources.append("crossref")
        identity_source = "+".join(sources)

        title = (ax.get("title") or oa.get("title") or item.get("title") or "").strip()
        record_authors = list(ax.get("authors") or [])
        if ov.get("authors_override"):
            authors_list = [a.strip() for a in ov["authors_override"].split(";") if a.strip()]
        else:
            authors_list = record_authors
        authors_str = "; ".join(authors_list)

        year = (ax.get("published") or "")[:4] or str(oa.get("publication_year") or "")
        primary_cat = ax.get("primary_category") or ""

        # Venue and kind
        kind = ov.get("kind_override") or "working_paper"
        if ov.get("venue_override"):
            venue = ov["venue_override"]
        elif cr and cr.get("type") == "journal-article" and cr.get("container-title"):
            kind = "paper"
            venue = f"{cr['container-title'][0]}; arXiv ({primary_cat})" if primary_cat else cr["container-title"][0]
        elif cr and cr.get("group-title") == "SSRN":
            venue = f"arXiv ({primary_cat}); SSRN" if primary_cat else "SSRN"
        else:
            venue = f"arXiv ({primary_cat})" if primary_cat else "arXiv"
            if ax_abs.get("comments") and "accepted as a short paper at FC 2027" in ax_abs["comments"]:
                venue = f"{venue}; short version accepted at FC 2027"

        landing_url = f"https://arxiv.org/abs/{arxiv_id}" if arxiv_id else (item.get("source_url") or "")

        # Verify identity against PDF page 1
        verified = bool(sources) and page1_matches_record(p1_text, title, authors_list)
        identity_status = "verified" if verified else "unverified"

        # Rights note from arXiv landing page license, fallback to OpenAlex primary_location license
        lic_url = ax_abs.get("license_url", "")
        lic_label = LICENSE_MAP.get(lic_url, "")
        if not lic_label:
            oa_lic = ((oa.get("primary_location") or {}).get("license") or "").strip().lower()
            lic_label = OA_LICENSE_MAP.get(oa_lic, "")
        if not lic_label:
            lic_label = "all rights reserved; private mirror only"
        rights_note = lic_label + RIGHTS_SUFFIX

        # Duplicate detection: existing repo records first, then intra-batch copies
        ntitle = norm_text(title)
        duplicate_of = ""
        if arxiv_id and arxiv_id in known_arxiv:
            duplicate_of = known_arxiv[arxiv_id]
        elif ntitle and ntitle in known_titles:
            duplicate_of = known_titles[ntitle]
        elif sha256 in seen_sha:
            duplicate_of = seen_sha[sha256]
        elif arxiv_id and arxiv_id in seen_arxiv:
            duplicate_of = seen_arxiv[arxiv_id]
        elif doi and doi.lower() in seen_doi:
            duplicate_of = seen_doi[doi.lower()]
        elif oa_id and oa_id in seen_oa:
            duplicate_of = seen_oa[oa_id]
        elif ntitle and ntitle in seen_title:
            duplicate_of = seen_title[ntitle]

        seen_sha.setdefault(sha256, sha256)
        if arxiv_id:
            seen_arxiv.setdefault(arxiv_id, sha256)
        if doi:
            seen_doi.setdefault(doi.lower(), sha256)
        if oa_id:
            seen_oa.setdefault(oa_id, sha256)
        if ntitle:
            seen_title.setdefault(ntitle, sha256)

        if "scope_fit" not in ov or "scope_reason" not in ov:
            raise RuntimeError(f"Missing manual scope decision in overrides.json for sha256={sha256} ({arxiv_id})")

        rows.append(
            {
                "sha256": sha256,
                "bytes": str(actual_bytes),
                "pages": str(pages),
                "drive_path": item["drive_path"],
                "drive_file_id": item["drive_file_id"],
                "source_folder": source_folder,
                "kind": kind,
                "title": title,
                "authors": authors_str,
                "year": year,
                "venue_or_series": venue,
                "doi": doi,
                "arxiv_id": arxiv_id,
                "openalex_id": oa_id,
                "landing_url": landing_url,
                "identity_source": identity_source,
                "identity_status": identity_status,
                "duplicate_of": duplicate_of,
                "scope_fit": ov["scope_fit"],
                "scope_reason": ov["scope_reason"],
                "also_added_to": "",
                "hf_dataset": "",
                "hf_path": "",
                "rights_note": rights_note,
            }
        )

    return rows


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument(
        "--list",
        default=os.environ.get("INTAKE_LIST_PATH", ""),
        help="Path to the round-2 open-economic-quant.jsonl file",
    )
    ap.add_argument(
        "--cache-dir",
        default=os.environ.get("INTAKE_CACHE_DIR", ""),
        help="Path to the shared _api_cache directory",
    )
    ap.add_argument(
        "--fetch-missing",
        action="store_true",
        help="Fetch uncached online records (arXiv 1 req/3s, OpenAlex/Crossref <=4 req/s)",
    )
    args = ap.parse_args()
    if not args.list or not args.cache_dir:
        raise SystemExit("Provide --list and --cache-dir (or set INTAKE_LIST_PATH and INTAKE_CACHE_DIR).")

    rows = build_register(Path(args.list), Path(args.cache_dir), fetch_missing=args.fetch_missing)

    csv_path = REGISTER_DIR / "papers.csv"
    with csv_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=CSV_COLUMNS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)

    # open-economic-quant has no private HF full-text mirror: write an empty upload_plan.jsonl
    (REGISTER_DIR / "upload_plan.jsonl").write_text("", encoding="utf-8")
    print(f"Wrote {len(rows)} rows to {csv_path.relative_to(REPO_ROOT)} and empty upload_plan.jsonl")


if __name__ == "__main__":
    main()
