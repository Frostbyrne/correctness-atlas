"""deflate-conformance: DEFLATE/zlib/gzip implementations vs madler/zlib.

Sources:
  results/MATRIX.md   probe table (bold cell = violates the expectation), fuzz + round-trip tables
  README.md           'Confirmed findings' table and the 'Already reported upstream' sentence
  OUTREACH.md         '## Log' table with filed issue/PR URLs
"""
import re

import common as C

PROJECT = "deflate-conformance"
REPO = "deflate-conformance"
KIND = "conformance"

ECO = {"zlib": "C/C++", "zlib-ng": "C/C++", "libdeflate": "C/C++", "miniz": "C/C++", "puff": "C/C++",
       "lodepng": "C/C++", "tinf": "C/C++", "uzlib": "C/C++", "stb-image": "C/C++", "stb-image-write": "C/C++",
       "sinfl": "C/C++", "sdefl": "C/C++", "wuffs": "C/C++", "isal": "C/C++", "zopfli": "C/C++", "yazi": "C/C++",
       "miniz_oxide": "Rust", "zlib-rs": "Rust", "zune-inflate": "Rust", "libflate": "Rust", "fdeflate": "Rust",
       "rs-inflate": "Rust", "rs-deflate": "Rust", "flate2": "Rust", "async-compression": "Rust",
       "go-stdlib": "Go", "klauspost": "Go", "pgzip": "Go", "node-zlib": "JavaScript", "pako": "JavaScript",
       "fflate": "JavaScript", "tiny-inflate": "JavaScript", "tiny-inflate-fixed": "JavaScript",
       "zlibjs": "JavaScript", "uzip": "JavaScript", "dotnet": ".NET", "zig-std": "Zig"}


def _subjects(matrix):
    probe = C.find_table(matrix, "probe", "expect")
    fuzz = C.find_table(matrix, "library", "ACCEPT", "REJECT")
    rt = C.find_table(matrix, "role", "library", "failures")
    fuzz_tot = {}
    if fuzz:
        for row in C.table_dicts(fuzz):
            fuzz_tot[row["library"]] = sum(C.to_int(v) or 0 for k, v in row.items() if k != "library")
    rt_tot = {}
    if rt:
        for row in C.table_dicts(rt):
            rt_tot[row["library"]] = rt_tot.get(row["library"], 0) + (C.to_int(row["failures"]) or 0)
    subs = []
    impls = probe["header"][2:]
    for j, name in enumerate(impls):
        n = bad = 0
        for r in probe["rows"]:
            expect = C.strip_md(r[1])
            cell = r[2 + j] if 2 + j < len(r) else ""
            if expect not in ("ok", "error") or C.strip_md(cell) in ("·", ""):
                continue
            n += 1
            if "**" in cell:
                bad += 1
        notes = []
        if name in fuzz_tot:
            notes.append(f"{fuzz_tot[name]} disagreements with zlib in structural fuzzing")
        if name in rt_tot:
            notes.append(f"{rt_tot[name]} round-trip failures")
        subs.append(C.subject(name, ECO.get(name), (n - bad) / n if n else None,
                              "share of applicable hand-written probes (expect ok/error) meeting the RFC expectation",
                              n, "; ".join(notes) or ("no applicable decoder probes (compress-only or unsupported formats)" if not n else "")))
    return subs


def collect(fetch):
    rec = C.empty_record(fetch, PROJECT, KIND)
    readme = fetch("README.md")
    matrix = fetch("results/MATRIX.md")
    outreach = fetch.try_fetch("OUTREACH.md") or ""
    rec["subjects"] = _subjects(matrix)

    log = C.outreach_log(outreach)
    secs = C.outreach_sections(outreach)
    tab = C.find_table(readme, "library", "bug", "severity")
    for i, row in enumerate(C.table_dicts(tab), 1):
        lib_cell = C.strip_md(row["Library"])
        key = re.split(r"[\s,]", lib_cell)[0]
        name = lib_cell.split("(")[0].strip()
        sev_cell = row.get("Severity", "")
        arts = {t for _, t in C.MDLINK_RE.findall(row.get("Artifacts", "")) if not t.startswith("http")}
        keys = [k.split()[0] for k in name.split(",") if k.strip()]
        urls = []
        for lg in log:
            nums = C.log_section_numbers(lg["item"])
            if nums:
                hit = False
                for n in nums:
                    sec = secs.get(n, {})
                    if sec.get("links"):
                        hit |= bool(arts & sec["links"])
                    elif sec:
                        hit |= any(C.mentions(sec["title"] + " " + sec["body"], k) for k in keys)
            else:
                hit = C.mentions(lg["item"], key)
            if hit and lg["urls"]:
                urls += [u for u in lg["urls"] if "/Frostbyrne/" not in u]
        urls += [u for u in C.issue_urls_in(sev_cell) if "/Frostbyrne/" not in u]
        if C.classify_status_text(C.strip_md(sev_cell)) == "fixed":
            status = "fixed"
        elif urls:
            status = C.status_from_urls(urls, default="new")
        else:
            status = "unfiled"
        sev = re.match(r"\s*([a-z]+)", C.strip_md(sev_cell))
        ev = sorted(a for a in arts if a.startswith("findings/"))
        rec["findings"].append(C.finding(
            f"deflate-{i}", name, C.strip_md(row["Bug"]), sev.group(1) if sev else None, status, urls,
            fetch.blob(ev[0]) if ev else None))

    # 'Already reported upstream and rediscovered independently' sentence
    m = re.search(r"Already reported upstream and rediscovered independently[^:]*:(.*?)(?:\n\n|$)", readme, re.S)
    if m:
        sent = C.MDLINK_RE.sub(lambda x: x.group(2) if x.group(2).startswith("http") else x.group(1), m.group(1))
        for j, (title, refs) in enumerate(re.findall(r"\s*([^,()]+?)\s*\(([^()]*)\)", sent), 1):
            urls = C.ref_urls(refs)
            title = title.strip().rstrip(".")
            status = C.status_from_urls(urls, default="known") if urls else "known"
            rec["findings"].append(C.finding(f"deflate-known-{j}", title.split()[0].rstrip("'s"), title + f" ({refs})",
                                             None, status, urls, None, origin="prior"))
    return C.finish(rec, fetch)
