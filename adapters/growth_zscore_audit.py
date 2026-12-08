"""growth-zscore-audit: 30 WHO child-growth z-score implementations vs an independent 50-digit reference.

Sources:
  docs/data.json         rows[]: id, name, lang, findings[{severity,title,status}], agreement{supported, flips,
                         max_abs, survey_diff, class}, survey{...}; n_cases, n_survey (built by site/build.py)
  outreach/filed.json    one consolidated upstream issue per implementation (impl, url)
"""
import json
import re

import common as C

PROJECT = "growth-zscore-audit"
REPO = "growth-zscore-audit"
KIND = "conformance"


def map_status(label, filed):
    """-> (status, urls, origin) from the project's own status label."""
    s = (label or "").strip()
    low = s.lower()
    if low.startswith("new → fixed") or low.startswith("new -> fixed"):
        return "fixed", filed, "ours"
    if "fixed in" in low and "not in this" in low:  # fixed elsewhere, still present in this implementation
        return "known", [], "prior"
    if low.startswith("fixed"):  # fixed upstream independently of this project
        return "fixed", [], "prior"
    if low.startswith("known"):
        return "known", [], "prior"
    if low.startswith("documented") or low.startswith("design") or "documented design" in low:
        return "wontfix", [], "documented"
    if low.startswith("new"):
        if filed:
            return C.status_from_urls(filed, default="new"), filed, "ours"
        return "unfiled", [], "ours"
    if "fixed in" in low:
        return "fixed", [], "prior"
    return "unfiled", [], "ours"


def collect(fetch):
    rec = C.empty_record(fetch, PROJECT, KIND)
    data = json.loads(fetch("docs/data.json"))
    n_cases = data.get("n_cases")
    n_survey = data.get("n_survey")
    filed = {}
    try:
        for f in json.loads(fetch("outreach/filed.json")):
            if f.get("url"):
                filed.setdefault(f["impl"], []).append(f["url"])
    except C.FetchError:
        pass
    k = 0
    for row in data["rows"]:
        ag = row.get("agreement") or {}
        sup = ag.get("supported") or []
        denom = (n_cases or 0) * len(sup)
        score = 1 - (ag.get("flips") or 0) / denom if denom else None
        sv = row.get("survey") or {}
        surv = ", ".join(f"{k2} {v['diff']}" for k2, v in sv.items() if v and v.get("diff"))
        rec["subjects"].append(C.subject(
            row["name"], row.get("lang"), score,
            "share of synthetic case x indicator z-scores (WAZ/HAZ/WHZ/BAZ) whose WHO category matches at least "
            "one defensible WHO reading", denom or None,
            f"class {ag.get('class')}; max |dz| {ag.get('max_abs'):.3g}; survey children (n={n_survey}) "
            f"misclassified: {ag.get('survey_diff')}" + (f" ({surv})" if surv else "")
            if ag else "not compared on synthetic cases (survey run only)"))
        for f in row.get("findings", []):
            if "not separately verified" in (f.get("status") or "").lower():
                rec["notes"].append(f"{row['name']}: '{f['title']}' is adapter-observed only (not counted)")
                continue
            k += 1
            status, urls, origin = map_status(f.get("status"), filed.get(row["id"], []))
            urls = urls + C.ref_urls(f.get("status", ""))
            rec["findings"].append(C.finding(
                f"growth-{k}", row["name"], C.strip_md(f["title"]) + (f" [{f['status']}]" if f.get("status") else ""),
                (f.get("severity") or "").lower() or None, status, urls,
                fetch.blob(f"verification/{row['id']}/FINDINGS.md"), origin=origin))
    rec["notes"].append("one consolidated upstream issue per repository (OUTREACH.md); NEW findings of an "
                        "implementation share that issue URL")
    return C.finish(rec, fetch)
