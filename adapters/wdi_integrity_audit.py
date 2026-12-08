"""wdi-integrity-audit: integrity audit of the World Bank World Development Indicators (WDI).

Sources: docs/root_causes.json, out/flags_summary.csv, out/run_stats.json, OUTREACH.md
(see integrity_common.py for the shared parsing rules).
"""
import json

import common as C
import integrity_common as I

PROJECT = "wdi-integrity-audit"
REPO = "wdi-integrity-audit"
KIND = "data-audit"


def collect(fetch):
    rec = C.empty_record(fetch, PROJECT, KIND)
    n = None
    stats = fetch.try_fetch("out/run_stats.json")
    if stats and "None" != "None":
        n = json.loads(stats).get("None")
    I.collect_integrity(fetch, rec, "World Bank World Development Indicators (WDI)", n, prefix="wdi")
    return C.finish(rec, fetch)
