"""formula-conformance: spreadsheet formula engines vs OpenFormula / exact (mpmath) / Microsoft-documented references.

Sources:
  results/<engine>.summary.json  counts (PASS, WRONG_VALUE, WRONG_ERROR, ERROR, UNSUPPORTED, DIALECT_DIFF, CONTESTED)
  findings/CLASSIFICATION.md     '(c) Verified candidate bugs' table (id, engine, status, severity, summary)
  OUTREACH.md                    '## Log' rows '| date | owner/repo | filed <url> |' (one consolidated issue per engine)
"""
import json
import re

import common as C

PROJECT = "formula-conformance"
REPO = "formula-conformance"
KIND = "conformance"

ECO = {"hyperformula": "JavaScript", "formulajs": "JavaScript", "fast-formula-parser": "JavaScript",
       "socialcalc": "JavaScript", "ironcalc": "Rust", "formulas": "Python", "pycel": "Python",
       "xlcalculator": "Python"}
# engine id used in CLASSIFICATION.md -> repo name in OUTREACH log
VENUE = {"ironcalc": "IronCalc", "formulajs": "formulajs", "ffp": "fast-formula-parser", "formulas": "formulas",
         "pycel": "pycel", "xlcalculator": "xlcalculator", "socialcalc": "socialcalc", "hyperformula": "hyperformula"}
NOT_JUDGED = ("UNSUPPORTED", "DIALECT_DIFF", "CONTESTED")


def _eco(name):
    for k, v in ECO.items():
        if name.lower().startswith(k):
            return v
    return None


def collect(fetch):
    rec = C.empty_record(fetch, PROJECT, KIND)
    for p in sorted(p for p in fetch.tree() if re.fullmatch(r"results/[^/]+\.summary\.json", p)):
        d = json.loads(fetch(p))
        name = d.get("name") or p.split("/")[1].split(".summary")[0]
        st = d.get("counts") or {}
        judged = sum(v for k, v in st.items() if k not in NOT_JUDGED)
        bad = {k: v for k, v in st.items() if k not in ("PASS",) and v}
        rec["subjects"].append(C.subject(
            name, _eco(name), st.get("PASS", 0) / judged if judged else None,
            "PASS / judged cases (OpenFormula, exact mpmath and Microsoft-documented references); "
            "unsupported functions, dialect differences and contested spec points excluded", judged,
            f"dialect {d.get('dialect')}; " + ", ".join(f"{k} {v}" for k, v in bad.items())))

    cls = fetch("findings/CLASSIFICATION.md")
    outreach = fetch.try_fetch("OUTREACH.md") or ""
    filed = {}
    for m in re.finditer(r"^\|[^|]*\|\s*[\w.-]+/([\w.-]+)\s*\|([^|]*)\|", outreach, re.M):
        if "filed" in m.group(2).lower() and "not filed" not in m.group(2).lower():
            # only the filed issue itself (first link); later links in the row are follow-ups such as a fix PR
            # that covers just some of the findings, which are linked per row in CLASSIFICATION.md instead
            filed.setdefault(m.group(1).lower(), []).extend(C.urls_in(m.group(2))[:1])
    t = C.find_table(cls, "id", "engine", "status", "summary")
    for r in C.table_dicts(t) if t else []:
        fid = C.strip_md(r["id"]).strip()
        eng = C.strip_md(r["engine"]).strip()
        st_raw = r["status"]
        st = C.strip_md(st_raw).upper()
        if st.startswith("UNCONFIRMED"):
            continue
        sev = C.strip_md(r.get("severity", "")).strip() or None
        title = C.strip_md(r["summary"])[:300]
        ev = fetch.blob("findings/CLASSIFICATION.md")
        if st.startswith("NEW"):
            # a fix PR/issue linked on the row itself (e.g. "NEW, FIXED upstream [199](...)") takes precedence
            urls = C.urls_in(st_raw) or filed.get(VENUE.get(eng, eng).lower(), [])
            status = C.status_from_urls(urls, default="new") if urls else "unfiled"
            rec["findings"].append(C.finding(f"formula-{fid}", eng, title, sev, status, urls, ev))
            if "PARTLY FIXED" in st:
                rec["findings"][-1]["partial_fix"] = True  # the upstream release fixed only part of it
        else:  # KNOWN / PARTLY KNOWN: independently rediscovered prior reports
            urls = C.urls_in(st_raw)
            rec["findings"].append(C.finding(f"formula-{fid}", eng, title, sev,
                                             C.status_from_urls(urls, default="known") if urls else "known",
                                             urls, ev, origin="prior"))
    return C.finish(rec, fetch)
