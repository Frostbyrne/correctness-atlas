#!/usr/bin/env python3
"""Run every adapter against the public repos and print a compact table.

Usage: python3 test_adapters.py [adapter_module ...] [--json out.json]
Set ATLAS_CACHE=<dir> to cache fetched files locally.
"""
import importlib, json, os, sys, time, traceback
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "adapters"))
import common as C

ALL = ["deflate_conformance", "decoder_conformance", "tz_conformance", "float_conformance",
       "textformat_conformance", "regex_conformance", "idna_conformance", "segmentation_conformance",
       "stats_accuracy_atlas", "clinical_calculator_audit", "growth_zscore_audit", "lab_reference_audit",
       "drug_label_dosing_audit", "gho_integrity_audit", "wdi_integrity_audit", "dhs_api_audit",
       "wikidata_audit", "health_facility_audit", "ai_detector_false_positives", "ghg_inventory_audit"]

KEYS = {"project", "title", "kind", "repo", "pages", "doi", "summary_line", "subjects", "findings", "generated_from"}
SKEYS = {"name", "ecosystem", "score", "score_label", "n_cases", "notes"}
FKEYS = {"id", "subject", "title", "severity", "status", "upstream_urls", "evidence_url"}


def validate(rec):
    errs = []
    miss = KEYS - set(rec)
    if miss: errs.append(f"missing keys {sorted(miss)}")
    if rec.get("kind") not in ("conformance", "data-audit"): errs.append("bad kind")
    for s in rec.get("subjects", []):
        if SKEYS - set(s): errs.append(f"subject keys {s}")
        if s["score"] is not None and not (0 <= s["score"] <= 1): errs.append(f"score out of range {s['name']}")
    ids = set()
    for f in rec.get("findings", []):
        if FKEYS - set(f): errs.append(f"finding keys {f}")
        if f["status"] not in C.STATUSES: errs.append(f"bad status {f}")
        if f["id"] in ids: errs.append(f"dup id {f['id']}")
        ids.add(f["id"])
    if not rec.get("summary_line"): errs.append("no summary_line")
    if not rec.get("generated_from"): errs.append("no generated_from")
    return errs


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    out = sys.argv[sys.argv.index("--json") + 1] if "--json" in sys.argv else None
    if out in args: args.remove(out)
    mods = args or ALL
    results, rows = {}, []
    for m in mods:
        t0 = time.time()
        try:
            mod = importlib.import_module(m)
            rec = mod.collect(C.make_fetch(mod.REPO))
            errs = validate(rec)
            results[m] = rec
            sc = C.status_counts(rec)
            scored = sum(1 for s in rec["subjects"] if s["score"] is not None)
            rows.append((m, len(rec["subjects"]), scored, len(rec["findings"]), sc, rec.get("doi") or "-",
                         "OK" if not errs else "; ".join(errs)[:120], time.time() - t0))
        except Exception as e:
            traceback.print_exc()
            rows.append((m, 0, 0, 0, {k: 0 for k in C.STATUSES}, "-", f"FAIL {type(e).__name__}: {e}"[:120], time.time() - t0))
    print(f"{'adapter':28} {'subj':>4} {'scored':>6} {'find':>4} {'new':>4} {'known':>5} {'fixed':>5} {'wontfix':>7} {'unfiled':>7}  check")
    for m, ns, nsc, nf, sc, doi, chk, dt in rows:
        print(f"{m:28} {ns:4d} {nsc:6d} {nf:4d} {sc['new']:4d} {sc['known']:5d} {sc['fixed']:5d} {sc['wontfix']:7d} {sc['unfiled']:7d}  {chk} ({dt:.0f}s)")
    if out:
        json.dump(results, open(out, "w"), indent=1, ensure_ascii=False)


if __name__ == "__main__":
    main()
