"""lab-reference-audit: reference ranges, units and conversion factors in open-source health software.

Sources:
  out/mapping.csv    every extracted definition mapped to a truth analyte (source column)
  out/findings.csv   checker flags with hand-QA classification (CONFIRMED / CONFIRMED-HISTORICAL / CONVENTION ...)
  verified.json      the hand-verified errors (target, sev, what, impact)
  OUTREACH.md        '## Filed' table: Date | Where | Findings | URL
"""
import csv
import io
import json
import re

import common as C

PROJECT = "lab-reference-audit"
REPO = "lab-reference-audit"
KIND = "data-audit"


def collect(fetch):
    rec = C.empty_record(fetch, PROJECT, KIND)
    mapped = {}
    for r in csv.DictReader(io.StringIO(fetch("out/mapping.csv"))):
        mapped[r["source"]] = mapped.get(r["source"], 0) + 1
    conf, hist, conv = {}, {}, {}
    for r in csv.DictReader(io.StringIO(fetch("out/findings.csv"))):
        c = r["classification"]
        tgt = {"CONFIRMED": conf, "CONFIRMED-HISTORICAL": hist, "CONVENTION": conv}.get(c)
        if tgt is not None:
            tgt[r["source"]] = tgt.get(r["source"], 0) + 1
    for src in sorted(set(mapped) | set(conf)):
        n = mapped.get(src)
        bad = conf.get(src, 0)
        rec["subjects"].append(C.subject(
            src, None, 1 - bad / n if n else None,
            "share of extracted definitions mapped to a verified analyte with no hand-CONFIRMED error "
            "(conversion factor, unit/LOINC property, implausible range, sex direction)", n,
            f"confirmed {bad}" + (f"; confirmed in historical release only {hist[src]}" if src in hist else "")
            + (f"; flagged but documented convention {conv[src]}" if src in conv else "")))

    out = fetch.try_fetch("OUTREACH.md") or ""
    rows = []
    t = C.find_table(out, "where", "url")
    for r in C.table_dicts(t) if t else []:
        rows.append((C.strip_md(" ".join(v for k, v in r.items() if k.lower() != "url")), r.get("URL", "")))
    k = 0
    last_target = None
    for v in json.loads(fetch("verified.json")):
        k += 1
        target = v["target"]
        base = re.split(r"[\s(/]", target)[0]
        if base.lower() in ("openmrs",):
            base = "CIEL"
        last_target = base
        urls = []
        for txt, u in rows:
            if (C.mentions(txt, base) or base.lower() in txt.lower()) and not re.search(r"answered|asked about", txt):
                urls += [x for x in C.issue_urls_in(u) if "#issuecomment" not in x]
        impact = v.get("impact", "")
        refs = C.ref_urls(impact)
        if re.search(r"\bFIXED\b", impact):
            status, urls = "fixed", list(dict.fromkeys(urls + refs))
        elif urls:
            status = C.status_from_urls(urls, default="new")
        else:
            status = "unfiled"
        rec["findings"].append(C.finding(f"labref-{k}", target, v["what"], v.get("sev"), status,
                                         list(dict.fromkeys(urls)), fetch.blob("verified.json"),
                                         # 'Fixed on GitHub in 2023 but never released' = upstream fixed it before the audit
                                         origin="prior" if re.search(r"\bfixed on \w+ in \d{4}|already fixed", impact, re.I)
                                         or (status == "fixed" and not urls) else "ours"))
    return C.finish(rec, fetch)
