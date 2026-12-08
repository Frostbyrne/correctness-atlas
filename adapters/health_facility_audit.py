"""health-facility-audit: OpenStreetMap health facilities vs the WHO/KEMRI list for sub-Saharan Africa.

Sources:
  results/per_country.csv   per country: WHO, WHO_located, OSM, strong, weak, missing, misplaced, osm_dup_groups, who_anomalies
  results/who_anomalies.csv errors in the WHO list (anomaly type per facility)
  OUTREACH.md               suggestions only; nothing filed or edited in OSM
"""
import csv
import io

import common as C

PROJECT = "health-facility-audit"
REPO = "health-facility-audit"
KIND = "data-audit"


def collect(fetch):
    rec = C.empty_record(fetch, PROJECT, KIND)
    rows = list(csv.DictReader(io.StringIO(fetch("results/per_country.csv"))))
    tot = {}
    for r in rows:
        n = C.to_int(r["WHO_located"]) or 0
        strong = C.to_int(r["strong"]) or 0
        for k in ("WHO", "WHO_located", "OSM", "strong", "weak", "missing", "misplaced", "osm_dup_groups", "who_anomalies"):
            tot[k] = tot.get(k, 0) + (C.to_int(r.get(k)) or 0)
        rec["subjects"].append(C.subject(
            f"OSM {r['Country']} ({r['ISO3']})", "OpenStreetMap", strong / n if n else None,
            "share of located WHO-listed public facilities with a strong OSM match (<=2 km, same distinctive name)", n,
            f"missing {r['missing']}, weak {r['weak']}, misplaced 2-50 km {r['misplaced']}, OSM duplicate groups "
            f"{r['osm_dup_groups']}, WHO-list anomalies {r['who_anomalies']}"))
    anomalies = {}
    for r in csv.DictReader(io.StringIO(fetch("results/who_anomalies.csv"))):
        anomalies[r["anomaly"]] = anomalies.get(r["anomaly"], 0) + 1
    k = 0
    for name, n in sorted(anomalies.items(), key=lambda x: -x[1]):
        if "doubt" in name or "inconsistent" in name:  # screening flags, not asserted errors
            rec["notes"].append(f"WHO-list screening flag '{name}': {n} (not counted as a finding)")
            continue
        k += 1
        rec["findings"].append(C.finding(f"hfa-{k}", "WHO/KEMRI public health facility list",
                                         f"WHO list: {name.replace('_', ' ')} ({n} facilities)", None, "unfiled", [],
                                         fetch.blob("results/who_anomalies.csv")))
    # coverage gap, not an error in either dataset: shown as a note, not counted as a finding
    rec["notes"].append(f"WHO-listed facilities with no OSM match: {tot.get('missing')} (coverage gap, not counted as a finding)")
    for key, label, path in (("misplaced", "same facility placed 2-50 km apart in OSM vs WHO", "results/misplaced.geojson"),
                             ("osm_dup_groups", "OSM duplicate facility groups", "results/osm_duplicates.geojson")):
        k += 1
        rec["findings"].append(C.finding(f"hfa-{k}", "OpenStreetMap", f"{label}: {tot.get(key)}", None, "unfiled", [],
                                         fetch.blob(path)))
    rec["notes"].append("no OSM edits or MapRoulette challenges filed (imports need community discussion first)")
    return C.finish(rec, fetch)
