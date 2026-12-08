"""ghg-inventory-audit: national GHG inventories (UNFCCC CRT) vs EDGAR, Climate TRACE and the Global Carbon Budget.

Sources:
  findings.json   verified gap attributions: id, category, confidence, headline, detail
  OUTREACH.md     '## Filed' table (Date | Where | Finding | URL), ready-to-send drafts, 'Not reported (by design)'

The per-party comparison tables behind the results page are not committed as data files, so subjects carry
no score ('not yet machine-readable').  Gap attributions whose category is a methodological / boundary / tier
difference or 'refuted' are not defects and are listed in notes, not findings.
"""
import json
import re

import common as C

PROJECT = "ghg-inventory-audit"
REPO = "ghg-inventory-audit"
KIND = "data-audit"
NOT_DEFECT = re.compile(r"refuted|boundary|tier difference|^country-specific tier|datasets disagree|^emission factor choice", re.I)


def collect(fetch):
    rec = C.empty_record(fetch, PROJECT, KIND)
    fnd = json.loads(fetch("findings.json"))
    out = fetch.try_fetch("OUTREACH.md") or ""
    filed = []
    t = C.find_table(out, "where", "finding", "url")
    for r in C.table_dicts(t) if t else []:
        filed.append((C.strip_md(r["Finding"]), C.issue_urls_in(r["URL"]), "comment" in r["Where"].lower()))
    parties = {}
    k = 0
    for f in fnd:
        party = f["id"].split("-")[0]
        parties.setdefault(party, []).append(f["id"])
        cat = f.get("category", "")
        if NOT_DEFECT.search(cat):
            rec["notes"].append(f"{f['id']}: {cat} (explained gap, not a defect)")
            continue
        k += 1
        urls, is_comment = [], False
        for txt, us, com in filed:
            if C.overlap(txt, f["headline"] + " " + f.get("detail", "")) >= 0.3 and (party[:3].lower() in txt.lower() or
                                                                                    C.overlap(txt, f["headline"]) >= 0.4):
                urls += us
                is_comment |= com
        if urls:
            status = C.status_from_urls(urls, default="known" if is_comment else "new")
        else:
            status = "unfiled"
        subj = "Climate TRACE" if "climate trace" in cat.lower() else party
        rec["findings"].append(C.finding(f"ghg-{f['id']}", subj, f"{f['headline']} [{cat}; confidence {f.get('confidence')}]",
                                         None, status, urls,
                                         fetch.blob(f"verify/{f['id']}/FINDING.md"),
                                         origin="prior" if is_comment else "ours"))
    for party, ids in sorted(parties.items()):
        rec["subjects"].append(C.subject(party, "national inventory (CRT) vs independent datasets", None,
                                         "not yet machine-readable (per-party comparison tables not committed)", None,
                                         "verified gap attributions: " + ", ".join(ids)))
    return C.finish(rec, fetch)
