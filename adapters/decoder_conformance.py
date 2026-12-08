"""decoder-conformance: Rust/Go/JS zstd, LZ4, xz/LZMA, brotli decoders vs the C reference libraries.

Sources:
  results/<impl>.json  list of [input, OK|WRONG|ERROR, detail] on the reference-encoded valid corpus
  findings.json        confirmed findings (id, impl, severity, title, upstream, report, ...)
  OUTREACH.md          table with finding ids in the item cell and the issue/PR URL
"""
import json
import re

import common as C

PROJECT = "decoder-conformance"
REPO = "decoder-conformance"
KIND = "conformance"

ECO = {"andybalholm_brotli": "Go", "klauspost": "Go", "pierrec": "Go", "ulikunitz": "Go",
       "brotli_rs": "Rust", "lz4_flex": "Rust", "lzma_rs": "Rust", "lzma_rust2": "Rust", "ruzstd": "Rust",
       "structured_zstd": "Rust", "brotlijs": "JavaScript", "fzstd": "JavaScript", "lz4js": "JavaScript",
       "lzmajs": "JavaScript"}


def collect(fetch):
    rec = C.empty_record(fetch, PROJECT, KIND)
    paths = sorted(p for p in fetch.tree() if re.fullmatch(r"results/[^/]+\.json", p))
    for p in paths:
        rows = json.loads(fetch(p))
        if not isinstance(rows, list) or not rows:
            continue
        name = p.split("/")[1][:-5]
        n = len(rows)
        cnt = {}
        for r in rows:
            cnt[r[1]] = cnt.get(r[1], 0) + 1
        ok = cnt.get("OK", 0)
        eco = next((v for k, v in ECO.items() if name.startswith(k)), None)
        rec["subjects"].append(C.subject(
            name, eco, ok / n, "share of reference-encoded valid streams decoded byte-exact "
            "(unsupported features such as xz BCJ/delta filters or zstd dictionaries count as failures)", n,
            ", ".join(f"{k} {v}" for k, v in sorted(cnt.items()) if k != "OK")))

    data = json.loads(fetch("findings.json"))
    outreach = fetch.try_fetch("OUTREACH.md") or ""
    # finding id -> URLs from the outreach table (item cell lists ids such as 'Z2+Z3+Z6', 'N1+N2', 'Z1:')
    id_urls, id_comment = {}, {}
    for t in C.md_tables(outreach):
        for r in t["rows"]:
            if len(r) < 4 or not re.match(r"20\d\d-", r[0]):
                continue
            ids = re.findall(r"\b([A-Z]{1,2}\d+)\b", r[2].split(":")[0].split(" ")[0] + " " + r[2])
            for u in C.issue_urls_in(r[3]):
                for i in ids:
                    if "#issuecomment" in u:
                        id_comment.setdefault(i, []).append(u)
                    else:
                        id_urls.setdefault(i, []).append(u)
    for ln in outreach.splitlines():  # rows appended after the table
        if re.match(r"^\|\s*20\d\d-", ln):
            r = C.split_row(ln)
            if len(r) >= 4:
                ids = re.findall(r"\b([A-Z]{1,2}\d+)\b", r[2])
                for u in C.issue_urls_in(r[3]):
                    for i in ids:
                        tgt = id_comment if "#issuecomment" in u else id_urls
                        if u not in tgt.setdefault(i, []):
                            tgt[i].append(u)

    for f in data["findings"]:
        fid = f["id"]
        ids = [fid]
        m = re.fullmatch(r"([A-Z]+)(\d+)-([A-Z]+)?(\d+)", fid)
        if m:
            ids = [f"{m.group(1)}{k}" for k in range(int(m.group(2)), int(m.group(4)) + 1)] + [fid]
        urls = []
        for i in ids:
            urls += id_urls.get(i, [])
        comments = [u for i in ids for u in id_comment.get(i, [])]
        up = (f.get("upstream") or "").lower()
        origin = "ours"
        if urls and "filed" in up:
            status = C.status_from_urls(urls, default="new")
        elif urls or comments or "known" in up or "comment" in up:
            urls = urls + comments
            status = C.status_from_urls(urls, default="known") if urls else "known"
            origin = "prior"
        else:
            status = "unfiled"
        ev = f.get("report") or f.get("patch") or f.get("repro")
        rec["findings"].append(C.finding(
            fid, f["impl"], f["title"], f.get("severity"), status, list(dict.fromkeys(urls)),
            fetch.blob(ev.split("#")[0]) + ("#" + ev.split("#")[1] if "#" in ev else "") if ev else None, origin=origin))
    return C.finish(rec, fetch)
