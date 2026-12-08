"""Shared logic for the three statistical-database integrity audits (GHO, WDI, DHS).

Each repo has:
  docs/root_causes.json   list (or {'root_causes': [...]}) of confirmed root causes: sev, title, what/extent, url/api
  out/flags_summary.csv   automated check flags by check and class (ERROR / LIKELY ERROR / ANOMALY)
  verify/precision.csv    hand-verified precision per check/class
  OUTREACH.md             notices to the data publisher (no public trackers); WDI lists which root causes were sent
"""
import csv
import io
import json
import re

import common as C


def rc_ids(text):
    """'RC1–RC6, RC8' -> {'RC1',...,'RC6','RC8'}"""
    out = set()
    for a, b in re.findall(r"RC(\d+)(?:\s*[–-]\s*RC(\d+))?", text or ""):
        lo = int(a)
        hi = int(b) if b else lo
        out |= {f"RC{i}" for i in range(lo, hi + 1)}
    return out


def flag_notes(fetch):
    txt = fetch.try_fetch("out/flags_summary.csv")
    if not txt:
        return ""
    rows = list(csv.DictReader(io.StringIO(txt)))
    if not rows:
        return ""
    cls_col = next((c for c in ("class_final", "cls", "class") if c in rows[0]), None)
    n_col = next((c for c in ("n_flags", "flags") if c in rows[0]), None)
    if not cls_col or not n_col:
        return ""
    tot = {}
    for r in rows:
        c = (r.get(cls_col) or "").strip()
        if not c:
            continue
        tot[c] = tot.get(c, 0) + (C.to_int(r[n_col]) or 0)
    return "automated flags: " + ", ".join(f"{k} {v}" for k, v in sorted(tot.items()))


def collect_integrity(fetch, rec, subject_name, n_records=None, prefix="rc"):
    rec["subjects"].append(C.subject(
        subject_name, "statistical database API", None,
        "not scored: integrity audit of one database (see root-cause findings)", n_records, flag_notes(fetch)))
    data = json.loads(fetch("docs/root_causes.json"))
    rcs = data["root_causes"] if isinstance(data, dict) else data
    out = fetch.try_fetch("OUTREACH.md") or ""
    sent_ids = set()
    any_sent = False
    for t in C.md_tables(out):
        hl = [h.lower() for h in t["header"]]
        if "status" in hl and "covers" in hl:
            for r in C.table_dicts(t):
                st = r.get("Status", "") or r.get("status", "")
                if re.match(r"\W*sent\b", st.strip(), re.I):
                    sent_ids |= rc_ids(r.get("Covers", ""))
                    any_sent = True
    for i, rc in enumerate(rcs, 1):
        rid = rc.get("id") or f"RC{i}"
        if rid in sent_ids:
            status = "new"  # reported to the publisher by e-mail (no public tracker)
        else:
            status = "unfiled"
        ev = rc.get("api") or rc.get("url") or rc.get("web")
        title = C.strip_md(re.sub(r"<[^>]+>", "", rc["title"]))
        ext = C.strip_md(re.sub(r"<[^>]+>", "", rc.get("extent", "")))
        rec["findings"].append(C.finding(
            f"{prefix}-{rid}", rc.get("attr") or subject_name, title + (f" [{ext}]" if ext else ""),
            (rc.get("sev") or "").lower() or None, status, [], ev))
    if any_sent:
        rec["notes"].append("status 'new' = reported to the publisher by e-mail (no public issue tracker)")
    elif not re.search(r"^\|\s*20\d\d-[^\n]*\bsent\b", out, re.M | re.I):
        rec["notes"].append("publisher notice drafted, not sent (OUTREACH.md); all root causes 'unfiled'")
    return rec
