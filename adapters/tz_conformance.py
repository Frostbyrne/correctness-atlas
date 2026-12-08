"""tz-conformance: time-zone libraries vs tzcode built from the same tzdata release.

Sources:
  results/<impl>.summary.json   checked counts (u2l, l2u) and per-category difference counts
  findings/CLASSIFICATION.md    table 'impl | (a) data | (b) semantic | (c) bugs'; (c) items labelled NEW/KNOWN/FIXED
  OUTREACH.md                   numbered sections linking findings/<lib>.md; '## Log' rows '(#N)' with filed URLs
"""
import json
import re

import common as C

PROJECT = "tz-conformance"
REPO = "tz-conformance"
KIND = "conformance"

HARD = ("OFFSET", "ABBR", "DST_FLAG", "CRASH", "TIMEOUT", "PROTOCOL")
ECO = {"cpp": "C/C++", "dotnet": ".NET", "nodatime": ".NET", "go": "Go", "java": "Java", "js": "JavaScript",
       "py": "Python", "python": "Python", "rust": "Rust", "tzcode": "C (reference)"}


def eco(name):
    return ECO.get(name.split("-")[0])


def split_items(cell):
    """Split a (c) bugs cell into labelled items: [(label, text)]."""
    out = []
    for part in re.split(r";\s*(?=(?:\*\*)?(?:NEW|KNOWN|FIXED))", cell):
        part = part.strip()
        m = re.match(r"(?:\*\*)?(NEW candidate|NEW|KNOWN[^:]*|FIXED)(?:\*\*)?\s*(\([^)]*\))?\s*(?:→\s*\**FIXED\**)?[^:]*:?\s*(.*)", part, re.S)
        if not m:
            continue
        label = m.group(1)
        if "FIXED" in part.split(":")[0]:
            label = label + " FIXED"
        out.append((label, m.group(2), part))
    return out


def collect(fetch):
    rec = C.empty_record(fetch, PROJECT, KIND)
    for p in sorted(p for p in fetch.tree() if re.fullmatch(r"results/[^/]+\.summary\.json", p)):
        d = json.loads(fetch(p))
        name = d.get("impl") or p.split("/")[1].split(".summary")[0]
        chk = d.get("checked", {})
        n = (chk.get("u2l") or 0) + (chk.get("l2u") or 0)
        cnt = d.get("counts", {})
        hard = sum(cnt.get(k, 0) or 0 for k in HARD)
        soft = {k: v for k, v in cnt.items() if k not in HARD and v}
        rep = d.get("reported", {})
        rec["subjects"].append(C.subject(
            name, eco(name), (n - hard) / n if n else None,
            "share of instant→local and local→instant checks with no OFFSET/ABBR/DST_FLAG/CRASH/TIMEOUT/PROTOCOL "
            "difference vs tzcode (gap/overlap policy, refusals and missing zones excluded)", n,
            f"{rep.get('impl', '')}; tzdata {rep.get('tzdata', '?')}; oracle {d.get('oracle', '?')}; "
            + ", ".join(f"{k} {v}" for k, v in soft.items())))

    cls = fetch("findings/CLASSIFICATION.md")
    outreach = fetch.try_fetch("OUTREACH.md") or ""
    secs = C.outreach_sections(outreach)
    log = C.outreach_log(outreach)
    # findings file stem -> filed URLs (via numbered sections)
    stem_urls = {}
    for lg in log:
        for n in C.log_section_numbers(lg["item"]):
            for link in secs.get(n, {}).get("links", ()):
                if link.startswith("findings/") and link.endswith(".md") and lg["urls"]:
                    stem_urls.setdefault(link[9:-3], []).extend(lg["urls"])
    tab = C.find_table(cls, "impl", "bugs")
    bug_col = [h for h in tab["header"] if "bug" in h.lower()][0]
    k = 0
    for row in C.table_dicts(tab):
        impls = [x.strip() for x in C.strip_md(row["impl"]).split("(")[0].split(",")]
        for label, qual, text in split_items(row[bug_col]):
            if qual and qual.strip("()").upper() in ("ICU",):  # same root cause as another library's row
                continue
            k += 1
            plain = C.strip_md(text)
            urls = C.ref_urls(text)
            filed = []
            for stem, us in stem_urls.items():
                if any(stem.lower() in i.lower() for i in impls):
                    filed += us
            origin = "ours"
            if "FIXED" in label:
                status = "fixed"
                origin = "prior" if label.lstrip().upper().startswith("KNOWN") else "ours"
                urls = filed + urls
            elif label.startswith("KNOWN"):
                origin = "prior"
                status = C.status_from_urls(urls, default="known") if urls else "known"
                if "won't fix" in label.lower() or "wont fix" in label.lower():
                    status = "wontfix"
            elif filed:
                urls = filed + urls
                status = C.status_from_urls(filed, default="new")
            else:
                status = "unfiled"
            fm = re.search(r"findings/[\w.-]+\.md", text)
            rec["findings"].append(C.finding(
                f"tz-{k}", ", ".join(impls), re.sub(r"^[^:]*:\s*", "", plain, count=1) if ":" in plain[:40] else plain,
                None, status, urls, fetch.blob(fm.group(0)) if fm else fetch.blob("findings/CLASSIFICATION.md"),
                origin=origin))
    return C.finish(rec, fetch)
