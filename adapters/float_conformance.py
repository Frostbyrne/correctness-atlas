"""float-conformance: float parsing/printing in runtimes and JSON libraries vs an exact rational oracle.

Sources:
  findings/CLASSIFICATION.md  generated per-(impl, op) count table (misround column carries '(-0: n)')
                              and the '## Verdict per implementation' bullet list (BUG-NEW / BUG-KNOWN / DOC / INFO / OK)
  OUTREACH.md                 '## Log' table (filed URLs, if any)
"""
import re

import common as C

PROJECT = "float-conformance"
REPO = "float-conformance"
KIND = "conformance"

ECO = {"cjson": "C/C++", "double-conversion": "C/C++", "dragonbox": "C/C++", "fast_float": "C/C++", "fmt": "C/C++",
       "gawk": "C/C++", "glibc": "C/C++", "jansson": "C/C++", "json-c": "C/C++", "libstdcxx": "C/C++",
       "nlohmann": "C/C++", "rapidjson": "C/C++", "ryu": "C/C++", "sajson": "C/C++", "simdjson": "C/C++",
       "sqlite": "C/C++", "yyjson": "C/C++", "dotnet": ".NET", "go": "Go", "java": "Java", "lua": "Lua",
       "luajit": "Lua", "node": "JavaScript", "numpy": "Python", "orjson": "Python", "py": "Python",
       "python": "Python", "simplejson": "Python", "ujson": "Python", "perl": "Perl", "php": "PHP", "ruby": "Ruby",
       "rust": "Rust", "zig": "Zig"}


def eco(name):
    for k in sorted(ECO, key=len, reverse=True):
        if name == k or name.startswith(k + "-") or name.startswith(k + "_") or name == k:
            return ECO[k]
    return C.guess_ecosystem(name)


def parse_verdicts(text, labels=("BUG-NEW", "BUG-KNOWN")):
    out = []
    for m in re.finditer(r"^- \*\*([A-Z-]+)\*\* `([^`]+)`:\s*(.*)$", text, re.M):
        if m.group(1) in labels:
            out.append((m.group(1), m.group(2), m.group(3).strip()))
    return out


def collect(fetch):
    rec = C.empty_record(fetch, PROJECT, KIND)
    cls = fetch("findings/CLASSIFICATION.md")
    tab = C.find_table(cls, "impl", "op", "tested", "misround")
    agg = {}
    for r in C.table_dicts(tab):
        a = agg.setdefault(r["impl"], {"tested": 0, "bad": 0, "ops": []})
        tested = C.to_int(r["tested"]) or 0
        mis = C.to_int(r["misround"]) or 0
        negz = re.search(r"\(-0:\s*(\d+)\)", r["misround"])
        mis -= int(negz.group(1)) if negz else 0
        bad = mis + sum(C.to_int(r[k]) or 0 for k in ("reject", "NOT_RT", "error", "crash", "timeout"))
        a["tested"] += tested
        a["bad"] += bad
        a["ops"].append(f"{r['op']}: {bad}")
    for name, a in agg.items():
        rec["subjects"].append(C.subject(
            name, eco(name), 1 - a["bad"] / a["tested"] if a["tested"] else None,
            "share of parse/print cases that are correctly rounded and round-trip (misround excluding -0, "
            "reject-valid, not-round-trip, error, crash, timeout); not-shortest/not-closest and lenient grammar excluded",
            a["tested"], "failures by op: " + ", ".join(a["ops"])))

    outreach = fetch.try_fetch("OUTREACH.md") or ""
    by_path, _, _ = C.filed_by_evidence(outreach)
    seen_files, seen_urls, k = {}, set(), 0
    for label, impl, text in parse_verdicts(cls):
        fm = re.search(r"findings/[\w.-]+\.md", text)
        urls = [u for u in C.ref_urls(text)]
        # bare '#2433' / 'PR #138242' after a known repo are already resolved by ref_urls
        if fm and fm.group(0) in seen_files:  # same root cause as an earlier entry (e.g. php-float/php-json)
            f = seen_files[fm.group(0)]
            f["subject"] += ", " + impl
            continue
        if label == "BUG-KNOWN" and urls and set(urls) <= seen_urls:  # 'inherits' / 'via strconv' duplicates
            f = next(x for x in rec["findings"] if set(urls) & set(x["upstream_urls"]))
            f["subject"] += ", " + impl
            if re.match(r"^[\w./-]+#\d+", f["title"]):  # title was only a reference; take the fuller one
                f["title"] = C.strip_md(re.sub(r"\s+-\s+[\w./-]*#\d+.*$", "", text))
            continue
        if label == "BUG-KNOWN" and not urls and re.search(r"inherits|via |\(#\d+\)", text):
            continue
        k += 1
        if label == "BUG-KNOWN":
            if re.search(r"\bfixed\b", text, re.I):
                status = "fixed"
            else:
                status = C.status_from_urls(urls, default="known") if urls else "known"
        else:
            mine = C.urls_for_paths(by_path, [fm.group(0)]) if fm else []
            urls = mine + urls
            status = C.status_from_urls(mine, default="new") if mine else "unfiled"
        seen_urls |= set(urls)
        title = re.sub(r"\s*\(findings/[^)]*\)", "", text)
        title = re.sub(r"\s+-\s+[\w./-]*#\d+.*$", "", title)
        f = C.finding(f"float-{k}", impl, C.strip_md(title), None, status, urls,
                      fetch.blob(fm.group(0)) if fm else fetch.blob("findings/CLASSIFICATION.md"),
                      origin="prior" if label == "BUG-KNOWN" else "ours")
        rec["findings"].append(f)
        if fm:
            seen_files[fm.group(0)] = f
    return C.finish(rec, fetch)
