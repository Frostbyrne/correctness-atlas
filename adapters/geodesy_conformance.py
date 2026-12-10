"""geodesy-conformance: coordinate transformation libraries vs IOGP Guidance Note 7-2, PROJ gie, GeographicLib.

Sources:
  results/<impl>.summary.json  status counts (PASS, OUT_OF_TOLERANCE, REJECT, ERROR, WRONG_AXIS,
                               NOT_APPLICABLE, EXTENDED_RANGE_INFO, CRASH, TIMEOUT) and lineage
  findings/CLASSIFICATION.md   '(b) Candidate bugs' table (B1..Bn) and the shared proj4-port table
  OUTREACH.md                  '## Log' rows '| date | Bk Library | filed <url> |'
"""
import json
import re

import common as C

PROJECT = "geodesy-conformance"
REPO = "geodesy-conformance"
KIND = "conformance"

ECO = {"boost": "C/C++", "gdal": "C/C++", "proj": "C/C++", "georust": "Rust", "proj4rs": "Rust",
       "go": "Go", "proj4js": "JavaScript", "proj4j": "Java", "geotools": "Java", "projnet": ".NET",
       "pyproj": "Python", "pygeodesy": "Python"}
NOT_JUDGED = ("NOT_APPLICABLE", "EXTENDED_RANGE_INFO")


def _eco(name):
    for k, v in ECO.items():
        if name.lower().startswith(k):
            return v
    return None


def collect(fetch):
    rec = C.empty_record(fetch, PROJECT, KIND)
    for p in sorted(p for p in fetch.tree() if re.fullmatch(r"results/[^/]+\.summary\.json", p)):
        d = json.loads(fetch(p))
        name = d.get("impl") or p.split("/")[1].split(".summary")[0]
        st = d.get("status") or {}
        judged = sum(v for k, v in st.items() if k not in NOT_JUDGED)
        bad = {k: v for k, v in st.items() if k not in NOT_JUDGED + ("PASS",) and v}
        rec["subjects"].append(C.subject(
            name, _eco(name), st.get("PASS", 0) / judged if judged else None,
            "PASS / judged cases (G7-2 worked examples, PROJ gie, GeographicLib); NOT_APPLICABLE and "
            "extended-range (informational) cases excluded; REJECT counts as a failure", judged,
            f"lineage {d.get('lineage')}; " + ", ".join(f"{k} {v}" for k, v in bad.items())))

    cls = fetch("findings/CLASSIFICATION.md")
    outreach = fetch.try_fetch("OUTREACH.md") or ""
    filed = {}
    for m in re.finditer(r"^\|[^|]*\|\s*(B\d+)\b[^|]*\|([^|]*)\|", outreach, re.M):
        urls = C.urls_in(m.group(2)) if "filed" in m.group(2).lower() else []
        filed.setdefault(m.group(1), []).extend(urls)
    t = C.find_table(cls, "library (lineage)", "finding", "status")
    for r in C.table_dicts(t) if t else []:
        bid = C.strip_md(r["#"]).strip()
        lib = C.strip_md(r["library (lineage)"])
        status_txt = C.strip_md(r["status"]).upper()
        if not status_txt.startswith("CONFIRMED"):
            continue  # PLAUSIBLE / not confirmed rows are not counted
        urls = filed.get(bid, [])
        status = C.status_from_urls(urls, default="new") if urls else "unfiled"
        rec["findings"].append(C.finding(f"geodesy-{bid}", lib, C.strip_md(r["finding"])[:300], None, status, urls,
                                         fetch.blob("findings/CLASSIFICATION.md")))
    shared = C.find_table(cls, "pattern", "affected here", "common origin")
    k = 0
    for r in C.table_dicts(shared) if shared else []:
        k += 1
        origin = C.strip_md(r["common origin"])
        rec["findings"].append(C.finding(f"geodesy-shared-{k}", C.strip_md(r["affected here"])[:120],
                                         C.strip_md(r["pattern"])[:300], None, "known", C.urls_in(r["common origin"]),
                                         fetch.blob("findings/CLASSIFICATION.md"), origin="prior"))
    return C.finish(rec, fetch)
