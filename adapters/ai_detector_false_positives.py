"""ai-detector-false-positives: open AI-text detectors' false-positive rates on pre-ChatGPT human writing.

Sources:
  results/summary.json  n_docs per group; detectors[d].strata[group][threshold] = {fpr, lo, hi, n}; auroc_raid
                        thresholds: T_fpr1 (1% FPR on RAID human calibration text), T_tpr90, T_0.5 (model default)
  README.md             '## Headline results' table (# | Finding | Evidence)
  OUTREACH.md           log table: date | venue 'owner/repo#N' | what | status
"""
import json
import re

import common as C

PROJECT = "ai-detector-false-positives"
REPO = "ai-detector-false-positives"
KIND = "data-audit"
CALIB = "raid_human"
NULL_RESULT = re.compile(r"not flagged more|no clear excess", re.I)


def pooled(strata, thr):
    flagged = n = 0
    for g, s in strata.items():
        if g == CALIB or thr not in s:
            continue
        flagged += s[thr]["fpr"] * s[thr]["n"]
        n += s[thr]["n"]
    return (flagged / n if n else None), n


def collect(fetch):
    rec = C.empty_record(fetch, PROJECT, KIND)
    summ = json.loads(fetch("results/summary.json"))
    for name, d in summ["detectors"].items():
        fpr, n = pooled(d["strata"], "T_fpr1")
        dfl, _ = pooled(d["strata"], "T_0.5")
        notes = f"AUROC on RAID {d.get('auroc_raid'):.3f}"
        if dfl is not None:
            notes += f"; pooled false-positive rate at the model's default 0.5 cut-off {dfl:.3f}"
        worst = max(((g, s["T_fpr1"]["fpr"]) for g, s in d["strata"].items() if g != CALIB and "T_fpr1" in s),
                    key=lambda x: x[1], default=None)
        if worst:
            notes += f"; highest group FPR at calibrated threshold: {worst[0]} {worst[1]:.3f}"
        rec["subjects"].append(C.subject(
            name, "AI-text detector", 1 - fpr if fpr is not None else None,
            "share of genuine pre-2022 human documents (all audited groups pooled) NOT flagged as AI at the "
            "threshold frozen for 1% false positives on RAID human calibration text", n, notes))

    readme = fetch("README.md")
    out = fetch.try_fetch("OUTREACH.md") or ""
    filed = []
    for t in C.md_tables(out):
        for r in C.table_dicts(t):
            venue = r.get("venue", "")
            m = re.match(r"\s*([\w.-]+/[\w.-]+)#(\d+)", venue)
            if m and "filed" in r.get("status", "").lower():
                filed.append((r.get("what", ""), f"https://github.com/{m.group(1)}/issues/{m.group(2)}"))
    tab = C.find_table(readme, "#", "finding", "evidence")
    rows = C.table_dicts(tab) if tab else []
    assign = {}
    for what, url in filed:  # each filed issue goes to the headline row it overlaps most
        best = max(rows, key=lambda r: C.overlap(what, r["Finding"] + " " + r["Evidence"]), default=None)
        if best is not None:
            assign.setdefault(best["#"], []).append(url)
    k = 0
    for r in rows:
        fin = C.strip_md(r["Finding"])
        if NULL_RESULT.search(fin):
            rec["notes"].append(f"headline {r['#']} is a null result (not a finding): {fin}")
            continue
        k += 1
        urls = assign.get(r["#"], [])
        status = C.status_from_urls(urls, default="new") if urls else "unfiled"
        rec["findings"].append(C.finding(f"aidetect-{k}", "open AI-text detectors", fin, None, status, urls,
                                         fetch.blob("results/RESULTS.md")))
    return C.finish(rec, fetch)
