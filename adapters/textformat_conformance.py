"""textformat-conformance: CSV (RFC 4180) and ISO 8601 / RFC 3339 parsers vs exact reference parsers.

Sources:
  results/<impl>.summary.json  tested counts and per-category counts keyed 'CATEGORY|severity'
                               (severity in serious / minor / info / -)
  results/SUMMARY.md           'Candidate bugs' table: library | finding | status (NEW / KNOWN ...)
  findings/<lib>.md            evidence files (matched to a library by name)
  OUTREACH.md                  '| # | Target | Title | Evidence |' table + '## Log' rows with filed URLs
"""
import json
import re

import common as C

PROJECT = "textformat-conformance"
REPO = "textformat-conformance"
KIND = "conformance"

ECO = {"py": "Python", "python": "Python", "pandas": "Python", "polars": "Python", "clevercsv": "Python",
       "dateutil": "Python", "ciso8601": "Python", "iso8601": "Python", "arrow": "Python", "pendulum": "Python",
       "numpy": "Python", "duckdb": "C/C++", "sqlite3": "C/C++", "gnu": "C/C++", "js": "JavaScript",
       "go": "Go", "rust": "Rust", "java": "Java", "dotnet": ".NET", "ruby": "Ruby", "php": "PHP"}

GENERIC = {"data", "csv", "time", "parse", "parsers", "date"}


def stem_score(stem, cell):
    norm = re.sub(r"[./@ ()]+", "-", cell.lower()).replace("-net-", "-dotnet-")
    norm = "-" + norm + "-"
    if ".net" in cell.lower():
        norm += "dotnet-"
    parts = [p for p in stem.split("-") if p]
    exact = [p for p in parts if f"-{p}-" in norm]
    sub = [p for p in parts if p not in exact and len(p) > 4 and p in norm]
    if not (exact or sub) or all(h in GENERIC for h in exact + sub):
        return 0.0
    return (len(exact) + 0.5 * len(sub)) / len(parts)


def collect(fetch):
    rec = C.empty_record(fetch, PROJECT, KIND)
    tree = fetch.tree()
    for p in sorted(p for p in tree if re.fullmatch(r"results/[^/]+\.summary\.json", p)):
        d = json.loads(fetch(p))
        name = d.get("impl") or p.split("/")[1].split(".summary")[0]
        tested = sum(v for v in (d.get("tested") or {}).values() if isinstance(v, int))
        cnt = d.get("counts") or {}
        serious = sum(v for k, v in cnt.items() if k.endswith("|serious"))
        bycat = ", ".join(f"{k.split('|')[0]} {v}" for k, v in cnt.items() if k.endswith("|serious"))
        rec["subjects"].append(C.subject(
            name, ECO.get(re.split(r"[-_]", name)[0]), 1 - serious / tested if tested else None,
            "share of corpus documents/inputs with no 'serious' result (misparse, wrong instant, valid input "
            "rejected); documented dialect choices are not separated here, see findings/CLASSIFICATION.md",
            tested, (d.get("version") or "")[:120] + (f"; serious: {bycat}" if bycat else "")))

    summary = fetch("results/SUMMARY.md")
    outreach = fetch.try_fetch("OUTREACH.md") or ""
    by_path, _, _ = C.filed_by_evidence(outreach)
    stems = [p[9:-3] for p in tree if re.fullmatch(r"findings/[^/]+\.md", p) and "CLASSIFICATION" not in p]
    tab = C.find_table(summary, "library", "finding", "status")
    for i, row in enumerate(C.table_dicts(tab), 1):
        lib = C.strip_md(row["library"])
        best = max(stems, key=lambda s: stem_score(s, lib), default=None)
        path = f"findings/{best}.md" if best and stem_score(best, lib) >= 0.25 else None
        st_text = row["status"]
        lead = re.match(r"\W*(NEW|KNOWN|FIXED)", C.strip_md(st_text))
        label = lead.group(1).lower() if lead else (C.classify_status_text(st_text) or "new")
        filed = C.urls_for_paths(by_path, [path]) if path else []
        urls = filed + C.ref_urls(st_text)
        if label == "known":
            status = C.status_from_urls(urls, default="known") if urls else "known"
        elif label == "fixed":
            status = "fixed"
        elif filed:
            status = C.status_from_urls(filed, default="new")
        else:
            status = "unfiled"
        sev = "minor" if "minor" in st_text.lower() else None
        rec["findings"].append(C.finding(
            f"textformat-{i}", lib, C.strip_md(row["finding"]) + (f" [{C.strip_md(st_text)}]" if label == "known" else ""),
            sev, status, urls, fetch.blob(path) if path else fetch.blob("results/SUMMARY.md"),
            origin="prior" if label == "known" or (label == "fixed" and "NEW" not in st_text) else "ours"))
    return C.finish(rec, fetch)
