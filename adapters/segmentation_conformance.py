"""segmentation-conformance: UAX #29 / UAX #14 segmenters vs the official break tests, version-aware.

Sources:
  results/<impl>.summary.json  runs['<kind>@<version>'] with n / PASS; 'native' = the Unicode version the
                               implementation reports (the conformance verdict uses only native runs)
  findings/CLASSIFICATION.md   '## Every native cell below 100%' table: impl | kind @ native | pass | rules | class | finding
  OUTREACH.md                  '| # | Target | Item | Status |' table + '## Log'
"""
import json
import re

import common as C

PROJECT = "segmentation-conformance"
REPO = "segmentation-conformance"
KIND = "conformance"

ECO = {"bun": "JavaScript", "node": "JavaScript", "formatjs": "JavaScript", "grapheme-splitter": "JavaScript",
       "graphemer": "JavaScript", "linebreak": "JavaScript", "dotnet": ".NET", "go": "Go", "icu4c": "C/C++",
       "icu4j": "Java", "java": "Java", "libgrapheme": "C/C++", "utf8proc": "C/C++", "php": "PHP",
       "py": "Python", "ref": "Python (reference)", "rust": "Rust"}


def eco(name):
    for k in sorted(ECO, key=len, reverse=True):
        if name.startswith(k):
            return ECO[k]
    return None


def collect(fetch):
    rec = C.empty_record(fetch, PROJECT, KIND)
    for p in sorted(p for p in fetch.tree() if re.fullmatch(r"results/[^/]+\.summary\.json", p)):
        d = json.loads(fetch(p))
        name = d.get("name") or p.split("/")[1].split(".summary")[0]
        native = d.get("native")
        runs = d.get("runs") or {}
        nat = {k: v for k, v in runs.items() if native and k.endswith("@" + native)}
        n = sum(v.get("n", 0) for v in nat.values())
        ok = sum(v.get("PASS", 0) for v in nat.values())
        per = ", ".join(f"{v.get('kind')} {v.get('PASS')}/{v.get('n')}" for v in nat.values())
        rec["subjects"].append(C.subject(
            name, eco(name), ok / n if n else None,
            "share of official break-test cases passed at the Unicode version the implementation reports "
            "(all supported kinds: grapheme/word/sentence/line)", n or None,
            f"{d.get('impl', '')}; native {native} ({d.get('version_match')}); {per}"))

    cls = fetch("findings/CLASSIFICATION.md")
    outreach = fetch.try_fetch("OUTREACH.md") or ""
    _, by_num, items = C.filed_by_evidence(outreach)
    tab = C.find_table(cls, "impl", "class", "finding")
    for r in C.table_dicts(tab) if tab else []:  # annotate subjects with the lab's own class (e.g. 'not claimed')
        key = C.strip_md(r["impl"]).split()[0]
        for sub in rec["subjects"]:
            if sub["name"] == key:
                sub["notes"] += f"; classification ({C.strip_md(r.get('kind @ native', ''))}): {C.strip_md(r['class'])}"
    k = 0
    for r in C.table_dicts(tab) if tab else []:
        klass = C.strip_md(r["class"])
        if not re.search(r"NEW|KNOWN", klass):
            continue
        k += 1
        impl = C.strip_md(r["impl"])
        fname = C.strip_md(r["finding"])
        stem = fname[:-3] if fname.endswith(".md") else fname
        refs = C.ref_urls(r["class"])
        filed = [u for n, it in items.items() if by_num.get(n) and stem and stem.lower() in it["text"].lower()
                 for u in by_num[n]]
        if "NEW" in klass.upper():
            status = C.status_from_urls(filed, default="new") if filed else "unfiled"
        elif "design" in klass.lower() and "KNOWN" not in klass:
            status = "wontfix"
        else:
            status = C.status_from_urls(refs, default="known") if refs else "known"
        rec["findings"].append(C.finding(
            f"segmentation-{k}", impl, f"{C.strip_md(r.get('kind @ native', ''))}: {klass} "
            f"(failing rules: {C.strip_md(r.get('failing rules', ''))}; pass {C.strip_md(r.get('pass', ''))})",
            None, status, filed + refs, fetch.blob("findings/" + fname) if fname.endswith(".md") else None,
            origin="ours" if "NEW" in klass.upper() else ("documented" if status == "wontfix" else "prior")))
    return C.finish(rec, fetch)
