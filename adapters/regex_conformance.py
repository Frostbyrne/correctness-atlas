"""regex-conformance: regex engines' Unicode behaviour judged against each engine's own documented claims.

Sources:
  results/<impl>.summary.json  'ran' and 'totals' per verdict (CLAIM_VIOLATION = contradicts own docs)
  findings/CLASSIFICATION.md   '## Remaining CLAIM_VIOLATIONs' table: engine | n | root cause | label | reference
  OUTREACH.md                  '| # | Target | Item | Status |' table (+ '## Log')
"""
import json
import re

import common as C

PROJECT = "regex-conformance"
REPO = "regex-conformance"
KIND = "conformance"

ECO = {"python_re": "Python", "python_regex": "Python", "dotnet": ".NET", "fancy_regex": "Rust", "rust": "Rust",
       "go": "Go", "icu": "C/C++", "java": "Java", "js_v8": "JavaScript", "oniguruma": "C/C++", "pcre2": "C/C++",
       "re2": "C/C++"}
BAD = ("CLAIM_VIOLATION", "COMPILE_REJECT", "CRASH", "TIMEOUT", "ERROR")


def collect(fetch):
    rec = C.empty_record(fetch, PROJECT, KIND)
    for p in sorted(p for p in fetch.tree() if re.fullmatch(r"results/[^/]+\.summary\.json", p)):
        d = json.loads(fetch(p))
        if "totals" not in d:
            continue
        name = d.get("impl") or p.split("/")[1].split(".summary")[0]
        ran = d.get("ran") or 0
        tot = d["totals"]
        bad = sum(tot.get(k, 0) for k in BAD)
        rec["subjects"].append(C.subject(
            name, ECO.get(d.get("engine")), 1 - bad / ran if ran else None,
            "share of run cases that do not contradict the engine's own documentation (CLAIM_VIOLATION, "
            "COMPILE_REJECT, crash, timeout, error count against; DIALECT_DIFF is informational)", ran,
            f"engine {d.get('engine')}; Unicode {d.get('unicode_version')}; "
            + ", ".join(f"{k} {tot[k]}" for k in BAD + ("DIALECT_DIFF",) if tot.get(k))))

    cls = fetch("findings/CLASSIFICATION.md")
    outreach = fetch.try_fetch("OUTREACH.md") or ""
    _, by_num, items = C.filed_by_evidence(outreach)
    tab = C.find_table(cls, "engine", "label", "reference")
    k = 0
    for row in C.table_dicts(tab):
        label = C.strip_md(row["label"])
        if not re.search(r"NEW|KNOWN|DESIGN", label):
            continue
        k += 1
        eng = C.strip_md(row["engine / impl"] if "engine / impl" in row else list(row.values())[0])
        key = re.split(r"[\s(]", eng)[0].lower()
        refs = C.ref_urls(row["reference"])
        filed = []
        if label.startswith("NEW"):
            for n, it in items.items():
                if by_num.get(n) and C.mentions(it["text"], key):
                    filed += by_num[n]
        urls = filed + refs
        L = label.upper()
        origin = "ours" if (filed or L.startswith("NEW")) else ("documented" if "DESIGN" in L else "prior")
        if filed:
            status = C.status_from_urls(filed, default="new")
        elif L.startswith("NEW"):
            status = "unfiled"
        elif "FIXED" in L:
            status = "fixed"
        elif "DESIGN" in L and "KNOWN" not in L:
            status = "wontfix"
        elif "DESIGN" in L or "deliberate" in row["reference"].lower():
            status = "wontfix"
        else:
            status = C.status_from_urls(refs, default="known") if refs else "known"
        cause_col = [c for c in row if "cause" in c.lower()]
        title = C.strip_md(row[cause_col[0]]) if cause_col else ""
        rec["findings"].append(C.finding(
            f"regex-{k}", eng, title[:300], None, status, urls, fetch.blob("findings/CLASSIFICATION.md"),
            origin=origin))
    return C.finish(rec, fetch)
