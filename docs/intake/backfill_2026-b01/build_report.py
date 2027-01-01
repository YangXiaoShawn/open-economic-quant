"""Recomputes the counts of this batch from papers.csv and fails when the register is not well formed. usage: python build_report.py [LIST]"""
import collections, csv, json, os, sys
D = os.path.dirname(os.path.abspath(__file__)); R = list(csv.DictReader(open(D + "/papers.csv", encoding="utf-8")))
U = [json.loads(l) for l in open(D + "/upload_plan.jsonl", encoding="utf-8")]; bad = []
need = "sha256 bytes pages drive_path drive_file_id source_folder kind title year landing_url identity_status scope_fit scope_reason rights_note".split()
for r in R:
    m = [k for k in need if not r[k].strip()] + (["authors"] if r["identity_status"] == "verified" and r["kind"] != "institutional_report" and not r["authors"] else [])
    if m: bad.append(f"{r['sha256'][:12]} lacks {m}")
    if r["kind"] not in ("paper", "working_paper", "institutional_report", "broker_report") or r["identity_status"] not in ("verified", "unverified") or r["scope_fit"] not in ("in_scope", "off_topic", "unsure"): bad.append(r["sha256"][:12] + " has a value outside the vocabulary")
    if r["identity_status"] == "verified" and not r["identity_source"]: bad.append(r["sha256"][:12] + " is verified without a source")
    if r["also_added_to"] and (r["scope_fit"] != "in_scope" or r["identity_status"] != "verified" or r["duplicate_of"]): bad.append(r["sha256"][:12] + " may not feed the library's work")
if len({r["sha256"] for r in R}) != len(R): bad.append("a sha256 appears twice")
same = [k for k, n in collections.Counter(r["scope_reason"].strip() for r in R).items() if n > 1]
if same: bad.append(f"{len(same)} scope reasons are used more than once (no templates)")
if {u["sha256"]: u["path_in_repo"] for u in U} != {r["sha256"]: r["hf_path"] for r in R if r["hf_path"]}: bad.append("upload plan and hf_path differ")
for p in [D + "/papers.csv", D + "/upload_plan.jsonl", D + "/README.md", D + "/tools/scope.json", D + "/tools/overrides.json"]:
    if os.path.exists(p) and "/Users/" in open(p, encoding="utf-8").read(): bad.append("a path of this Mac in " + os.path.basename(p))
if len(sys.argv) > 1:
    L = [json.loads(l)["sha256"] for l in open(sys.argv[1], encoding="utf-8")]
    if sorted(L) != sorted(r["sha256"] for r in R): bad.append(f"rows and list differ ({len(R)} against {len(L)})")
c = lambda k: " ".join(f"{a}={n}" for a, n in sorted(collections.Counter(r[k] for r in R).items()))
print(f"rows={len(R)} {c('kind')}\n{c('scope_fit')}\n{c('identity_status')}\nduplicates={sum(bool(r['duplicate_of']) for r in R)} also_added={sum(bool(r['also_added_to']) for r in R)} to_upload={len(U)} bytes={sum(u['bytes'] for u in U)}")
for b in bad[:40]: print("FAIL", b)
sys.exit(1 if bad else 0)
