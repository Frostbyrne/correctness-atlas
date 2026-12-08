"""stats-accuracy-atlas: statistical distribution functions in 16 libraries vs 50-digit mpmath references.

Sources:
  site/data.json  libs[]: key, name, lang, version, n_core, core_good, core_bad, n_extreme, ext_good, median_digits
                  (regenerated weekly by the repo's Action)
  OUTREACH.md     '## Filed / posted' table (Date | Target | Kind | Finding | URL | Status) and
                  '## Not filed (with reason)' table (Finding | Reason)
"""
import json
import re

import common as C

PROJECT = "stats-accuracy-atlas"
REPO = "stats-accuracy-atlas"
KIND = "conformance"


def collect(fetch):
    rec = C.empty_record(fetch, PROJECT, KIND)
    data = json.loads(fetch("site/data.json"))
    thr = data.get("thresholds", {})
    for lib in data["libs"]:
        n = lib.get("n_core") or 0
        rec["subjects"].append(C.subject(
            f"{lib['name']} {lib.get('version', '')}".strip(), lib.get("lang"),
            lib["core_good"] / n if n else None,
            f"share of core-tier cases with relative error <= {thr.get('good')} vs mpmath (50 digits)", n,
            f"core cases worse than {thr.get('warn')} or non-finite/wrong: {lib.get('core_bad')}; "
            f"extreme tier {lib.get('ext_good')}/{lib.get('n_extreme')} good; median correct digits "
            f"{round(lib['median_digits'], 2) if lib.get('median_digits') is not None else 'n/a'}"))

    out = fetch("OUTREACH.md")
    filed = C.find_table(out, "target", "kind", "url")
    issues = []  # findings created from 'new issue' rows
    k = 0
    for r in C.table_dicts(filed) if filed else []:
        kind = C.strip_md(r["Kind"]).lower()
        url = (C.issue_urls_in(r["URL"]) or [None])[0]
        target = C.strip_md(r["Target"])
        if kind.startswith("new issue"):
            k += 1
            f = C.finding(f"stats-{k}", target, C.strip_md(r["Finding"]), None,
                          C.status_from_urls([url], default="new") if url else "unfiled", [url] if url else [],
                          fetch.blob("OUTREACH.md"))
            issues.append(f)
            rec["findings"].append(f)
        elif "fix pr" in kind:
            m = re.search(r"#(\d+)", kind)
            parent = next((f for f in issues if m and f["subject"] == target and
                           any(u.endswith("/" + m.group(1)) for u in f["upstream_urls"])), None)
            if parent and url:
                parent["upstream_urls"].append(url)
                parent["status"] = C.status_from_urls(parent["upstream_urls"], default="new")
        elif "comment" in kind:
            k += 1
            rec["findings"].append(C.finding(
                f"stats-{k}", target, C.strip_md(r["Finding"]), None,
                C.status_from_urls([url], default="known") if url else "known", [url] if url else [],
                fetch.blob("OUTREACH.md"), origin="prior"))

    nf = C.find_table(out, "finding", "reason")
    for r in C.table_dicts(nf) if nf else []:
        k += 1
        reason = r["Reason"]
        low = C.strip_md(reason).lower()
        urls = C.ref_urls(reason)
        if re.match(r"\W*(already )?fixed\b", low):
            status = "fixed"
        elif "already reported" in low or "known to" in low:
            status = C.status_from_urls(urls, default="known") if urls else "known"
        else:
            status, urls = "unfiled", []
        fin = C.strip_md(r["Finding"])
        subj = re.split(r"[:`(]", fin)[0].strip()
        rec["findings"].append(C.finding(f"stats-{k}", subj, fin, None, status, urls, fetch.blob("OUTREACH.md"),
                                         origin="ours" if status == "unfiled" else "prior"))
    return C.finish(rec, fetch)
