"""clinical-calculator-audit: open-source clinical calculators vs two independent reference implementations.

Sources:
  site/summary.json        libs[<runner>].per_calc[<calculator>] = {exact, rounded, minor, major, error} counts
  verify/<case>/FINDING.md independent verifier write-ups; verdict token CONFIRMED-BUG / SPEC-VARIANT ...
  OUTREACH.md              '## Filed' table (Target, Finding, URL), '## Email outreach' log, 'Not reported' table
"""
import json
import re

import common as C

PROJECT = "clinical-calculator-audit"
REPO = "clinical-calculator-audit"
KIND = "conformance"
ECO = {"npm": "JavaScript", "py": "Python", "r": "R", "cran": "R"}
GOOD = ("exact", "rounded")
VERDICT_RE = re.compile(r"\b(CONFIRMED-BUG|SPEC-VARIANT|NOT-A-BUG|REFUTED|FALSE-POSITIVE|UNCONFIRMED)\b")


def collect(fetch):
    rec = C.empty_record(fetch, PROJECT, KIND)
    summ = json.loads(fetch("site/summary.json"))
    for name, lib in sorted(summ["libs"].items()):
        tot = {}
        for calc, c in lib.get("per_calc", {}).items():
            for k, v in c.items():
                tot[k] = tot.get(k, 0) + v
        n = sum(tot.values())
        good = sum(tot.get(k, 0) for k in GOOD)
        worst = ", ".join(sorted(lib.get("worst", {})))
        rec["subjects"].append(C.subject(
            name, ECO.get(name.split("-")[0]), good / n if n else None,
            "share of calculator results matching both references exactly or up to display rounding "
            "(minor = <=0.5% or MELD +-1 point and major/error count against)", n,
            ", ".join(f"{k} {v}" for k, v in sorted(tot.items()) if k not in GOOD)
            + (f"; calculators with deviations: {worst}" if worst else "")
            + (f"; {len(lib.get('stage_changes') or {})} calculators change a KDIGO stage" if lib.get("stage_changes") else "")))
    if summ.get("ref_disagreements"):
        rec["notes"].append(f"{len(summ['ref_disagreements'])} reference A/B disagreements")

    out = fetch.try_fetch("OUTREACH.md") or ""
    filed_rows = []
    t = C.find_table(out, "target", "finding", "url")
    for r in C.table_dicts(t) if t else []:
        filed_rows.append((C.strip_md(r["Target"]), C.strip_md(r["Finding"]), C.issue_urls_in(r["URL"])))
    emailed = []
    for ln in out.splitlines():
        if re.match(r"^\|\s*20\d\d-", ln) and "sent" in ln.lower() and "@" in ln:
            emailed.append(C.split_row(ln))
    dirs = sorted({p.split("/")[1] for p in fetch.tree() if re.fullmatch(r"verify/[^/]+/FINDING\.md", p)})
    k = 0
    for d in dirs:
        path = f"verify/{d}/FINDING.md"
        text = fetch(path)
        v = VERDICT_RE.search(text)
        verdict = v.group(1) if v else None
        title = C.first_heading(text) or d
        if verdict != "CONFIRMED-BUG":
            rec["notes"].append(f"{d}: verdict {verdict or 'none'} (not counted as a finding)")
            continue
        k += 1
        if title.lower().endswith("verification"):
            h = re.search(r"^#+\s*(.*CONFIRMED-BUG.*)$", text, re.M)
            title = C.strip_md(h.group(1)).rstrip(". ") if h else title
        key = re.split(r"[-_]", d)[0]
        keys = {key, C.strip_md(C.first_heading(text) or "").split(":")[0].split()[0].lower()}
        cand = [(C.overlap(title, fin), urls) for tgt, fin, urls in filed_rows
                if any(C.mentions(tgt, kk) or kk in tgt.lower() for kk in keys)]
        urls = max(cand, key=lambda x: x[0])[1] if cand else []
        comments = [u for u in urls if "#issuecomment" in u]
        if urls and not comments:
            status = C.status_from_urls(urls, default="new")
        elif comments:
            status = C.status_from_urls(urls, default="new")  # reported as a new bug in a comment on our own issue
        elif any(kk in " ".join(r).lower() for r in emailed for kk in keys):
            status = "new"  # reported by e-mail to the maintainer (no public tracker)
        else:
            status = "unfiled"
        sev = "documentation" if "documentation" in title.lower() else None
        head = C.strip_md(C.first_heading(text) or d)
        subj = head.split(":")[0] if ":" in head else d
        rec["findings"].append(C.finding(f"clinical-{k}", subj, re.sub(r"\s*\(CONFIRMED-BUG[^)]*\)|\.?\s*CONFIRMED-BUG$", "", title), sev,
                                         status, urls, fetch.blob(path)))
    return C.finish(rec, fetch)
