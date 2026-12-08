"""dhs-api-audit: integrity audit of the DHS Program STATcompiler API.

Sources: docs/root_causes.json, out/flags_summary.csv, out/run_stats.json, OUTREACH.md
(see integrity_common.py for the shared parsing rules).
"""
import json

import common as C
import integrity_common as I

PROJECT = "dhs-api-audit"
REPO = "dhs-api-audit"
KIND = "data-audit"


def collect(fetch):
    rec = C.empty_record(fetch, PROJECT, KIND)
    n = None
    stats = fetch.try_fetch("out/run_stats.json")
    if stats and "rows" != "None":
        n = json.loads(stats).get("rows")
    I.collect_integrity(fetch, rec, "DHS Program STATcompiler API", n, prefix="dhs")
    return C.finish(rec, fetch)
