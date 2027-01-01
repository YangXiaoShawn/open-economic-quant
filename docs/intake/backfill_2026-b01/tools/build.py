"""Builds papers.csv and upload_plan.jsonl of one backfill batch from the list, the arXiv records and two hand-written files.

usage: uv run --no-project --with pymupdf python tools/build.py LIST RECORDS LIBRARY_DIR [--draft]
tools/scope.json      {sha256: {"fit": "in_scope|off_topic|unsure", "reason": "<one sentence from the abstract>"}}
tools/overrides.json  {sha256: {"<column>": "<value>", ..., "why": "<source read and what was seen there>"}}
Identity: a row is "verified" only when the record's title and first author stand on the PDF's first two pages, or when an
override says so and names the record. --draft lists what is still missing in .cache/identity_todo.jsonl and does not fail.
"""
import csv, hashlib, json, os, re, sys, unicodedata
import pymupdf
HERE = os.path.dirname(os.path.abspath(__file__)); OUT = os.path.dirname(HERE)
COLS = ("sha256,bytes,pages,drive_path,drive_file_id,source_folder,kind,title,authors,year,venue_or_series,doi,arxiv_id,openalex_id,landing_url,"
        "identity_source,identity_status,duplicate_of,scope_fit,scope_reason,also_added_to,hf_dataset,hf_path,rights_note").split(",")
SERIES = {"ECB_WP": "ECB Working Paper", "Fed_FEDS": "Finance and Economics Discussion Series", "Fed_IFDP": "International Finance Discussion Papers", "BIS": "BIS", "Eastmoney": "", "Fed_FOMC": "FOMC"}
norm = lambda t: re.sub(r"[^a-z0-9]+", "", unicodedata.normalize("NFKD", (t or "").replace("ß", "ss").replace("ø", "o").replace("ł", "l").replace("ı", "i")).lower())
J = lambda p: [json.loads(l) for l in open(p, encoding="utf-8")]
def load(n):
    p = os.path.join(HERE, n); return json.load(open(p, encoding="utf-8")) if os.path.exists(p) else {}

lst, rec, lib = J(sys.argv[1]), {r["arxiv_id"]: r for r in J(sys.argv[2])}, sys.argv[3]
draft = "--draft" in sys.argv; scope, over = load("scope.json"), load("overrides.json")
repo = lst[0]["target_library"]; rows, todo, noscope = [], [], []
for x in lst:
    data = open(os.path.join(lib, x["file"]), "rb").read()
    if hashlib.sha256(data).hexdigest() != x["sha256"] or len(data) != int(x["bytes"]): sys.exit("file differs from the list: " + x["file"])
    doc = pymupdf.open(stream=data, filetype="pdf"); first = "\n".join(doc[i].get_text() for i in range(min(2, doc.page_count)))
    page = norm(first); a = rec.get(x["id"]) if x["source"] == "arXiv" else None; why = []
    row = dict.fromkeys(COLS, "")
    row.update(sha256=x["sha256"], bytes=x["bytes"], pages=doc.page_count, drive_path=x["drive_path"], drive_file_id=x["drive_file_id"], source_folder="backfill/" + x["file"].split("/")[0],
               kind=x["kind"], title=x["title"], year=x["year"], landing_url=x["source_url"], duplicate_of=x["duplicate_of"], identity_status="unverified", venue_or_series=SERIES.get(x["source"], "arXiv"))
    if x["id"].startswith("10."): row["doi"] = x["id"]
    if x["source"] in ("ECB_WP", "BIS"): row["venue_or_series"] = (row["venue_or_series"] + " " + x["id"].split("-", 2)[-1].replace("WP-", "")).strip()
    if a:
        surname = norm(a["authors"][0].split()[-1]) if a["authors"] else ""
        row.update(title=a["title"], authors="; ".join(a["authors"]), doi=a["doi"], arxiv_id=x["id"], landing_url="https://arxiv.org/abs/" + x["id"], venue_or_series="arXiv" + (f" ({a['primary']})" if a["primary"] else ""),
                   identity_source="arXiv API record " + x["id"] + "; PDF p.1")
        if norm(a["title"]) not in page: why.append("title of the record not found on the first two pages")
        if not surname or surname not in page: why.append("first author of the record not found on the first two pages")
        if not why: row["identity_status"] = "verified"
    else: why.append("no arXiv record: read the title page and the publisher's record")
    lic = x["licence"]
    row["rights_note"] = ("arXiv non-exclusive licence; private mirror only" if "nonexclusive" in lic else lic) or "all rights reserved; private mirror only"
    if not x["hf_path"]: row["rights_note"] = row["rights_note"].replace("private mirror only", "full text stays on owner's Drive")  # this library has no mirror
    if x["owner_note"]: row["rights_note"] = "not uploaded, listed for the owner: " + x["owner_note"]
    if x["hf_path"]: row["hf_dataset"], row["hf_path"] = "ShawnChamberlain/" + repo, x["hf_path"]
    o = dict(over.get(x["sha256"], {}))
    if o:
        if not o.pop("why", "").strip(): sys.exit("override without a reason: " + x["sha256"])
        bad = set(o) - (set(COLS) - {"sha256", "bytes", "pages", "hf_dataset", "drive_path", "drive_file_id"})
        if bad: sys.exit(f"override may not set {bad}")
        if o.get("hf_path"): sys.exit("an override may only clear hf_path")
        row.update(o)
        if "hf_path" in o: row["hf_dataset"] = ""
    elif why: todo.append({"sha256": x["sha256"], "id": x["id"], "title": x["title"], "why": why, "file": x["file"]})
    s = scope.get(x["sha256"])
    if s: row["scope_fit"], row["scope_reason"] = s["fit"], s["reason"].strip()
    else: noscope.append(x["sha256"])
    rows.append(row)
unknown = (set(scope) | set(over)) - {x["sha256"] for x in lst}
if unknown: sys.exit(f"{len(unknown)} keys of scope.json or overrides.json are not in the list")
os.makedirs(".cache", exist_ok=True)
with open(".cache/identity_todo.jsonl", "w", encoding="utf-8") as f: f.writelines(json.dumps(t, ensure_ascii=False) + "\n" for t in todo)
with open(OUT + "/papers.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, COLS, lineterminator="\n"); w.writeheader(); w.writerows(rows)
with open(OUT + "/upload_plan.jsonl", "w", encoding="utf-8") as f:
    for x, r in zip(lst, rows):
        if r["hf_path"]: f.write(json.dumps({"local": x["file"], "dataset": r["hf_dataset"], "path_in_repo": r["hf_path"], "sha256": x["sha256"], "bytes": int(x["bytes"])}, ensure_ascii=False) + "\n")
print(f"rows {len(rows)}; identity to look at by hand {len(todo)} (.cache/identity_todo.jsonl); without a scope decision {len(noscope)}")
if noscope and not draft: sys.exit("scope.json is not complete")
