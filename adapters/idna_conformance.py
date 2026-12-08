"""idna-conformance: IDNA / UTS #46 library configurations vs Unicode's IdnaTestV2 (profile-aware).

Sources:
  results/<impl>.summary.json  per-op verdict counts (PASS, WRONG_OUTPUT, ACCEPT_INVALID, REJECT_VALID,
                               PROFILE_UNJUDGED, ERROR, CRASH, TIMEOUT)
  findings/CLASSIFICATION.md   '## NEW candidate bugs' and '## KNOWN' tables; matrix 'verdict' column
  OUTREACH.md                  '| # | Target | Item | Status |' table + '## Log'
"""
import json
import re

import common as C

PROJECT = "idna-conformance"
REPO = "idna-conformance"
KIND = "conformance"

ECO = {"dotnet": ".NET", "go": "Go", "go127": "Go", "icu": "C/C++", "icu4j": "Java", "java": "Java",
       "libidn2": "C/C++", "node": "JavaScript", "tr46": "JavaScript", "whatwg": "JavaScript", "ada": "C/C++",
       "php": "PHP", "py": "Python", "python": "Python", "rust": "Rust", "uts46": "Python (reference)",
       "ruby": "Ruby", "perl": "Perl", "curl": "C/C++"}


def collect(fetch):
    rec = C.empty_record(fetch, PROJECT, KIND)
    cls = fetch("findings/CLASSIFICATION.md")
    verdict = {}
    mt = C.find_table(cls, "impl", "verdict")
    if mt:
        for r in C.table_dicts(mt):
            verdict.setdefault(r["impl"], C.strip_md(r["verdict"]))
    for p in sorted(p for p in fetch.tree() if re.fullmatch(r"results/[^/]+\.summary\.json", p)):
        d = json.loads(fetch(p))
        name = d.get("impl_name") or p.split("/")[1].split(".summary")[0]
        counts = d.get("counts") or {}
        if d.get("status") != "ok" or not counts:
            rec["subjects"].append(C.subject(name, ECO.get(re.split(r"[-_]", name)[0]), None,
                                             "not scored", None, f"status {d.get('status')}"))
            continue
        judged = passed = 0
        bad = {}
        for op, c in counts.items():
            judged += sum(v for k, v in c.items() if k != "PROFILE_UNJUDGED" and not re.search(r"_(minor|serious)$", k))
            passed += c.get("PASS", 0)
            for k, v in c.items():
                if k not in ("PASS", "PROFILE_UNJUDGED") and v and not k.endswith("_serious"):
                    bad[k] = bad.get(k, 0) + v
        rec["subjects"].append(C.subject(
            name, ECO.get(re.split(r"[-_]", name)[0]), passed / judged if judged else None,
            "PASS / judged IdnaTestV2 rows (to_ascii + to_unicode) under the library's own documented profile and "
            "Unicode version; PROFILE_UNJUDGED excluded", judged,
            (f"verdict: {verdict[name]}; " if name in verdict else "") + ", ".join(f"{k} {v}" for k, v in bad.items())))

    outreach = fetch.try_fetch("OUTREACH.md") or ""
    _, by_num, items = C.filed_by_evidence(outreach)
    k = 0
    new = C.find_table(cls, "library", "finding", "repro")
    for r in C.table_dicts(new) if new else []:
        k += 1
        lib = C.strip_md(r["library"])
        key = re.sub(r"[`]", "", lib).split()[0].lower()
        if key == "rust":
            key = "rust-url"
        filed = [u for n, it in items.items() if by_num.get(n) and (C.mentions(it["text"], key) or key in it["text"].lower())
                 for u in by_num[n]]
        status = C.status_from_urls(filed, default="new") if filed else "unfiled"
        m = re.search(r"findings/[\w.-]+\.md", " ".join(r.values()))
        rec["findings"].append(C.finding(f"idna-{k}", lib, C.strip_md(r["finding"])[:300], None, status, filed,
                                         fetch.blob(m.group(0)) if m else fetch.blob("findings/CLASSIFICATION.md")))
    known = C.find_table(cls, "library", "finding", "tracker")
    for r in C.table_dicts(known) if known else []:
        k += 1
        tr = r["tracker"]
        low = C.strip_md(tr).lower()
        urls = C.ref_urls(tr) + [u for u in C.urls_in(tr) if "github.com" not in u]
        if "fixed" in low:
            status = "fixed"
        elif "documented" in low or ("by design" in low and "open" not in low):
            status = "wontfix"
        else:
            status = C.status_from_urls(urls, default="known") if urls else "known"
        rec["findings"].append(C.finding(f"idna-{k}", C.strip_md(r["library"]), C.strip_md(r["finding"]), None,
                                         status, urls, fetch.blob("findings/CLASSIFICATION.md"),
                                         origin="documented" if status == "wontfix" else "prior"))
    return C.finish(rec, fetch)
