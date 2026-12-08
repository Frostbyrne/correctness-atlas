"""wikidata-audit: Wikidata ISO codes vs official registries, and coordinates vs GeoNames.

Sources:
  codes/results.json   wikidata_stats[P] (statements, active_statements), flag_counts[P]['error:*' | 'candidate:*' | 'info:*']
  geo/results.json     meta.stats (evaluated, flagged >20 km), cases[] with cls
  geo/verdicts.json    hand verdicts per QID (wikidata_wrong / geonames_wrong / geonames_link_wrong ...)
  OUTREACH.md          fix batches (QuickStatements) not applied: nothing is filed
"""
import json

import common as C

PROJECT = "wikidata-audit"
REPO = "wikidata-audit"
KIND = "data-audit"
PROPS = {"P297": "ISO 3166-1 alpha-2", "P298": "ISO 3166-1 alpha-3", "P299": "ISO 3166-1 numeric",
         "P300": "ISO 3166-2", "P220": "ISO 639-3", "P498": "ISO 4217"}


def collect(fetch):
    rec = C.empty_record(fetch, PROJECT, KIND)
    codes = json.loads(fetch("codes/results.json"))
    err_by_class = {}
    for p, st in codes["wikidata_stats"].items():
        fc = codes["flag_counts"].get(p, {})
        err = sum(v for k, v in fc.items() if k.startswith("error:"))
        cand = sum(v for k, v in fc.items() if k.startswith("candidate:"))
        for k, v in fc.items():
            if k.startswith("error:"):
                err_by_class.setdefault(k[6:], {})[p] = v
        n = st.get("statements")
        rec["subjects"].append(C.subject(
            f"{p} ({PROPS.get(p, '')})".replace(" ()", ""), "Wikidata", 1 - err / n if n else None,
            "share of statements not flagged as an error against the official registry "
            "(error classes hand-verified at 100%; candidates not counted)", n,
            f"errors {err}; candidates {cand}; items {st.get('items')}"))
    geo = json.loads(fetch("geo/results.json"))
    gs = geo["meta"]["stats"]
    verdicts = json.loads(fetch.try_fetch("geo/verdicts.json") or "{}")
    vcount = {}
    for v in verdicts.values():
        vcount[v.get("verdict")] = vcount.get(v.get("verdict"), 0) + 1
    rec["subjects"].append(C.subject(
        "P625 coordinates (items linked to GeoNames cities500)", "Wikidata",
        1 - gs["flagged"] / gs["evaluated"] if gs.get("evaluated") else None,
        f"share of linked places within {geo['meta'].get('flag_km')} km of GeoNames (agreement, partly circular)",
        gs.get("evaluated"), "hand verdicts on flagged cases: " + ", ".join(f"{k} {v}" for k, v in sorted(vcount.items()))))

    k = 0
    for cls, per in sorted(err_by_class.items(), key=lambda x: -sum(x[1].values())):
        k += 1
        rec["findings"].append(C.finding(
            f"wikidata-{k}", ", ".join(sorted(per)), f"{cls.replace('_', ' ')}: {sum(per.values())} statements",
            None, "unfiled", [], fetch.blob("codes/sample_verification.md")))
    cls_counts = {}
    for c in geo["cases"]:
        if verdicts.get(c["qid"], {}).get("verdict") == "wikidata_wrong":
            cls_counts[c["cls"]] = cls_counts.get(c["cls"], 0) + 1
    for cls, n in sorted(cls_counts.items(), key=lambda x: -x[1]):
        k += 1
        rec["findings"].append(C.finding(
            f"wikidata-{k}", "P625", f"coordinate error class '{cls}': {n} hand-verified Wikidata-wrong items",
            None, "unfiled", [], fetch.blob("geo/sample_verification.md")))
    rec["notes"].append("fix batches (QuickStatements) published for human review; nothing applied to Wikidata")
    return C.finish(rec, fetch)
