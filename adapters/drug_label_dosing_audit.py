"""drug-label-dosing-audit: current DailyMed labels that still carry superseded renal-dosing guidance.

Sources:
  tracker/status.csv   weekly recheck of every flagged label (drug, role, status STILL_STALE / UPDATED / ...)
  README.md            headline table: Drug | Reference change | Original labels stale 'x / N' |
                       Repackager labels stale 'x / N' | Superseded guidance  (denominators N)
  OUTREACH.md          '## Log' rows (FDA notice sent / labeler notices)
"""
import csv
import io
import re

import common as C

PROJECT = "drug-label-dosing-audit"
REPO = "drug-label-dosing-audit"
KIND = "data-audit"


def frac(cell):
    m = re.search(r"(\d[\d,]*)\s*/\s*(\d[\d,]*)", C.strip_md(cell or ""))
    return (C.to_int(m.group(1)), C.to_int(m.group(2))) if m else (None, None)


def collect(fetch):
    rec = C.empty_record(fetch, PROJECT, KIND)
    readme = fetch("README.md")
    status = list(csv.DictReader(io.StringIO(fetch("tracker/status.csv"))))
    now = {}
    for r in status:
        d = now.setdefault(r["drug"], {"stale": 0, "tracked": 0, "other": {}})
        d["tracked"] += 1
        if r["status"] == "STILL_STALE":
            d["stale"] += 1
        else:
            d["other"][r["status"]] = d["other"].get(r["status"], 0) + 1
    tab = C.find_table(readme, "drug", "superseded")
    out = fetch.try_fetch("OUTREACH.md") or ""
    fda_sent = any("fda" in (lg["item"] + lg["status"]).lower() and re.search(r"\bsent\b", lg["status"].lower())
                   and "not sent" not in lg["status"].lower() for lg in C.outreach_log(out))
    if not fda_sent:  # log rows written without a header row
        fda_sent = bool(re.search(r"^\|[^\n]*FDA[^\n]*\|\s*sent\b", out, re.M | re.I))
    k = 0
    for row in C.table_dicts(tab) if tab else []:
        drug_cell = C.strip_md(row["Drug"])
        drug = drug_cell.split()[0].lower()
        ocol = next(c for c in row if c.lower().startswith("original"))
        rcol = next(c for c in row if c.lower().startswith("repackager"))
        o_st, o_n = frac(row[ocol])
        r_st, r_n = frac(row[rcol])
        total = (o_n or 0) + (r_n or 0)
        cur = now.get(drug, {"stale": None, "tracked": 0, "other": {}})
        stale = cur["stale"] if cur["tracked"] else (o_st or 0) + (r_st or 0)
        rec["subjects"].append(C.subject(
            drug_cell, "US DailyMed SPL", 1 - stale / total if total else None,
            "share of current DailyMed labels (originals + repackagers) whose renal-dosing text matches the current "
            "reference labeling; stale count from the latest weekly recheck", total or None,
            f"at finding: originals {o_st}/{o_n}, repackagers {r_st}/{r_n}; tracked {cur['tracked']}, still stale "
            f"{cur['stale']}" + (f", {cur['other']}" if cur["other"] else "")))
        k += 1
        st = "fixed" if cur["tracked"] and cur["stale"] == 0 else ("new" if fda_sent else "unfiled")
        rec["findings"].append(C.finding(
            f"druglabel-{k}", drug_cell,
            f"{stale} current labels still show superseded renal-dosing guidance: {C.strip_md(row.get('Superseded guidance', ''))}"
            f" (reference change: {C.strip_md(row.get('Reference change', ''))})",
            None, st, [], fetch.blob(f"verify/{drug}/FINDING.md")))
    if fda_sent:
        rec["notes"].append("reported by e-mail to FDA CDER Division of Drug Information (no public tracker); "
                            "status 'new' = reported, still stale at the latest recheck")
    return C.finish(rec, fetch)
