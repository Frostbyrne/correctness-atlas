"""Shared helpers for Correctness Atlas adapters.

COMMON SCHEMA returned by every adapters/<project>.py  collect(fetch) -> dict:
  project        repo name (stable id)
  title          CITATION.cff title (fallback: README H1)
  kind           'conformance' | 'data-audit'
  repo, pages    GitHub URL; GitHub Pages URL (Pages API, else README/CITATION url) or None
  doi            https://doi.org/... from CITATION.cff, or None
  version        CITATION.cff version (extra)
  summary_line   README first prose paragraph, verbatim (markdown kept)
  subjects[]     {name, ecosystem, score (0..1 or None), score_label (what the score means), n_cases, notes}
  findings[]     {id, subject, title, severity, status, upstream_urls[], evidence_url}
                 status: new     = found by the project and reported upstream (issue/PR/e-mail), still open
                         known   = already reported upstream by others (or we commented on an existing report)
                 origin: ours / prior / documented (see finding()); build.py derives the site status from it
                         fixed   = fixed upstream (merged PR, issue closed as completed, or the project says FIXED)
                         wontfix = upstream declined / documented or by-design behaviour
                         unfiled = confirmed but not (yet) reported
  generated_from[]  raw.githubusercontent.com URLs of every file read
  notes[]        (extra) things deliberately not counted, reporting channels without URLs


Every adapter exposes ``collect(fetch) -> dict`` in the common schema (see
``empty_record``).  ``fetch(path)`` returns the text of ``path`` inside the
project's public GitHub repo (raw.githubusercontent.com), or raises
``FetchError``.  Nothing here may hand-type a number: every value comes from a
fetched file or from the live GitHub API.
"""
from __future__ import annotations

import json
import os
import re
import time
import urllib.error
import urllib.request

OWNER = "Frostbyrne"
RAW = "https://raw.githubusercontent.com/{owner}/{repo}/{ref}/{path}"
UA = "correctness-atlas-generator"
CACHE_DIR = os.environ.get("ATLAS_CACHE")  # optional on-disk cache (local testing)


class FetchError(Exception):
    pass


# --------------------------------------------------------------------------
# HTTP

def _http(url, accept=None, token=True):
    headers = {"User-Agent": UA}
    if accept:
        headers["Accept"] = accept
    tok = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if token and tok and "api.github.com" in url:
        headers["Authorization"] = "Bearer " + tok
    last = None
    for attempt in range(3):
        try:
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=60) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code in (404, 410, 451):
                raise FetchError(f"{e.code} {url}") from e
            last = e
        except Exception as e:  # network hiccup
            last = e
        time.sleep(1.5 * (attempt + 1))
    raise FetchError(f"{url}: {last}")


def _cache_path(*parts):
    if not CACHE_DIR:
        return None
    safe = [re.sub(r"[^A-Za-z0-9._-]", "_", p) for p in parts]
    return os.path.join(CACHE_DIR, *safe)


def default_branch(repo):
    p = _cache_path("_meta", repo + ".json")
    if p and os.path.exists(p):
        return json.load(open(p))["default_branch"]
    meta = json.loads(_http(f"https://api.github.com/repos/{OWNER}/{repo}"))
    if p:
        os.makedirs(os.path.dirname(p), exist_ok=True)
        json.dump({"default_branch": meta["default_branch"]}, open(p, "w"))
    return meta["default_branch"]


def make_fetch(repo, ref=None):
    """Return fetch(path)->str for the public repo; fetch.url(path) gives the source URL."""
    ref = ref or default_branch(repo)
    seen = []

    def fetch(path):
        url = RAW.format(owner=OWNER, repo=repo, ref=ref, path=path)
        p = _cache_path(repo, ref, path.replace("/", "__"))
        if p and os.path.exists(p):
            data = open(p, "rb").read()
        else:
            data = _http(url)
            if p:
                os.makedirs(os.path.dirname(p), exist_ok=True)
                open(p, "wb").write(data)
        if url not in seen:
            seen.append(url)
        return data.decode("utf-8", errors="replace")

    def try_fetch(path):
        try:
            return fetch(path)
        except FetchError:
            return None

    fetch.url = lambda path: RAW.format(owner=OWNER, repo=repo, ref=ref, path=path)
    fetch.blob = lambda path: f"https://github.com/{OWNER}/{repo}/blob/{ref}/{path}"
    fetch.tree = lambda: list_tree(repo, ref)
    fetch.try_fetch = try_fetch
    fetch.repo = repo
    fetch.ref = ref
    fetch.seen = seen
    return fetch


def list_tree(repo, ref):
    """All blob paths in the repo (GitHub git-trees API)."""
    p = _cache_path("_meta", f"{repo}.{ref}.tree.json")
    if p and os.path.exists(p):
        return json.load(open(p))
    data = json.loads(_http(f"https://api.github.com/repos/{OWNER}/{repo}/git/trees/{ref}?recursive=1"))
    paths = [t["path"] for t in data.get("tree", []) if t.get("type") == "blob"]
    if p:
        os.makedirs(os.path.dirname(p), exist_ok=True)
        json.dump(paths, open(p, "w"))
    return paths


# --------------------------------------------------------------------------
# Live upstream state

ISSUE_RE = re.compile(r"https://github\.com/([\w.-]+)/([\w.-]+)/(issues|pull)/(\d+)(?:#issuecomment-\d+)?")
_state_cache = {}


def github_state(url):
    """Live state of a GitHub issue/PR URL.

    Returns dict {state: open|closed|merged, reason, kind} or None if the URL
    is not a GitHub issue/PR or the API is unavailable.
    """
    m = ISSUE_RE.match(url or "")
    if not m:
        return None
    owner, repo, kind, num = m.groups()
    key = f"{owner}/{repo}#{num}"
    if key in _state_cache:
        return _state_cache[key]
    p = _cache_path("_state", key.replace("/", "__") + ".json")
    if p and os.path.exists(p) and time.time() - os.path.getmtime(p) < 6 * 3600:
        res = json.load(open(p))
        _state_cache[key] = res
        return res
    try:
        d = json.loads(_http(f"https://api.github.com/repos/{owner}/{repo}/issues/{num}"))
    except FetchError:
        _state_cache[key] = None
        return None
    res = {"kind": "pull" if "pull_request" in d else "issue", "state": d.get("state"),
           "reason": d.get("state_reason"), "title": d.get("title"),
           "comments": d.get("comments"), "updated_at": d.get("updated_at")}
    if res["kind"] == "pull" and res["state"] == "closed":
        merged = (d.get("pull_request") or {}).get("merged_at")
        if merged:
            res["state"] = "merged"
    _state_cache[key] = res
    if p:
        os.makedirs(os.path.dirname(p), exist_ok=True)
        json.dump(res, open(p, "w"))
    return res


def status_from_urls(urls, default="new"):
    """Derive a finding status from the live state of the issues/PRs we filed.

    merged PR or issue closed as completed -> fixed; closed not_planned -> wontfix;
    otherwise (open / unknown) -> default.
    """
    # comments on someone else's issue say nothing about whether *our* finding was fixed
    states = [s for s in (github_state(u) for u in urls if "#issuecomment" not in u) if s]
    if any(s["state"] == "merged" or (s["state"] == "closed" and s["reason"] == "completed") for s in states):
        return "fixed"
    if states and all(s["state"] == "closed" and s["reason"] in ("not_planned", None) for s in states):
        return "wontfix"
    return default


# --------------------------------------------------------------------------
# Markdown parsing

URL_RE = re.compile(r"https?://[^\s)\]>|`\"']+")
MDLINK_RE = re.compile(r"\[([^\]]*)\]\(([^)\s]+)\)")


def strip_md(s):
    s = MDLINK_RE.sub(r"\1", s)
    s = re.sub(r"\*\*|__|[*`]", "", s)
    s = re.sub(r"(?<![\w])_([^_]+)_(?![\w])", r"\1", s)
    return s.strip()


def split_row(line):
    line = line.strip()
    if line.startswith("|"):
        line = line[1:]
    if line.endswith("|"):
        line = line[:-1]
    # split on unescaped pipes not inside backticks
    cells, cur, tick = [], [], False
    i = 0
    while i < len(line):
        c = line[i]
        if c == "`":
            tick = not tick
        if c == "\\" and i + 1 < len(line) and line[i + 1] == "|":
            cur.append("|"); i += 2; continue
        if c == "|" and not tick:
            cells.append("".join(cur).strip()); cur = []
        else:
            cur.append(c)
        i += 1
    cells.append("".join(cur).strip())
    return cells


def md_tables(text):
    """Return list of tables: {'heading': last heading, 'header': [...], 'rows': [[...]], 'line': n}."""
    lines = text.splitlines()
    out, heading, i = [], "", 0
    while i < len(lines):
        ln = lines[i]
        if ln.startswith("#"):
            heading = ln.lstrip("#").strip()
        if ln.strip().startswith("|") and i + 1 < len(lines) and re.match(r"^\s*\|?\s*:?-{2,}", lines[i + 1]):
            header = split_row(ln)
            rows, j = [], i + 2
            while j < len(lines) and lines[j].strip().startswith("|"):
                rows.append(split_row(lines[j]))
                j += 1
            out.append({"heading": heading, "header": header, "rows": rows, "line": i + 1})
            i = j
            continue
        i += 1
    return out


def table_dicts(table):
    h = table["header"]
    return [dict(zip(h, r + [""] * (len(h) - len(r)))) for r in table["rows"]]


def find_table(text, *must_have, heading=None):
    """First table whose header contains all of must_have (case-insensitive substrings)."""
    for t in md_tables(text):
        hl = [c.lower() for c in t["header"]]
        if all(any(m.lower() in c for c in hl) for m in must_have):
            if heading is None or heading.lower() in t["heading"].lower():
                return t
    return None


def sections(text, level=2):
    """Split markdown into [(heading, body)] at the given heading level."""
    pat = re.compile(r"^(#{%d})\s+(.*)$" % level, re.M)
    ms = list(pat.finditer(text))
    out = []
    for k, m in enumerate(ms):
        end = ms[k + 1].start() if k + 1 < len(ms) else len(text)
        out.append((m.group(2).strip(), text[m.end():end]))
    return out


def first_heading(text):
    for ln in text.splitlines():
        if ln.startswith("#"):
            return strip_md(ln.lstrip("#").strip())
    return None


def readme_first_paragraph(text):
    """First prose paragraph of a README, verbatim (skips title, badges, blank lines, HTML)."""
    paras, cur = [], []
    for ln in text.splitlines():
        if ln.strip() == "":
            if cur:
                paras.append("\n".join(cur)); cur = []
            continue
        cur.append(ln)
    if cur:
        paras.append("\n".join(cur))
    for p in paras:
        s = p.strip()
        if s.startswith("#") or s.startswith("<") or s.startswith("|") or s.startswith("```"):
            continue
        if re.fullmatch(r"(\[!\[[^\n]*\]\([^)]*\)\]\([^)]*\)\s*)+", s) or s.startswith("[!["):
            continue
        if s.startswith(">"):
            continue
        return s
    return None


def urls_in(text):
    return [u.rstrip(".,;:") for u in URL_RE.findall(text or "")]


def issue_urls_in(text):
    return [m.group(0) for m in ISSUE_RE.finditer(text or "")]


def outreach_log(text):
    """Rows of the OUTREACH '## Log' table (and any other date-first table).

    Returns list of {date, item, status, urls} where urls are GitHub issue/PR URLs
    in the status/item cells that the row describes as filed/commented/opened.
    """
    out = []
    for t in md_tables(text):
        h = [c.lower() for c in t["header"]]
        if not h or "date" not in h[0]:
            continue
        for r in t["rows"]:
            if len(r) < 2:
                continue
            item = r[1] if len(r) > 1 else ""
            status = " | ".join(r[2:]) if len(r) > 2 else ""
            out.append({"date": r[0], "item": item, "status": status,
                        "urls": issue_urls_in(item + " " + status)})
    # stray log rows appended after a table break ("| 2026-.. | .. | .. |" lines)
    seen = {(o["date"], o["item"], o["status"]) for o in out}
    for ln in text.splitlines():
        if re.match(r"^\|\s*20\d\d-\d\d-\d\d\s*\|", ln):
            r = split_row(ln)
            key = (r[0], r[1] if len(r) > 1 else "", " | ".join(r[2:]))
            if key not in seen:
                seen.add(key)
                out.append({"date": key[0], "item": key[1], "status": key[2],
                            "urls": issue_urls_in(key[1] + " " + key[2])})
    return out


def filed_urls(text):
    """All GitHub issue/PR URLs that OUTREACH.md records as filed/opened by us.

    Heuristic on the cell text: a URL counts when the row/line says filed, opened,
    PR, submitted or commented (comment URLs are kept separately).
    """
    filed = []
    for ln in text.splitlines():
        low = ln.lower()
        if re.search(r"\b(filed|opened|submitted|posted|re-?filed)\b", low):
            for u in issue_urls_in(ln):
                if "#issuecomment" in u:
                    continue
                if u not in filed:
                    filed.append(u)
    return filed


# --------------------------------------------------------------------------
# CITATION.cff (tiny YAML subset)

def parse_cff(text):
    out = {}
    if not text:
        return out
    for key in ("title", "doi", "version", "date-released", "repository-code", "url", "license"):
        m = re.search(r"^%s:\s*(.+?)\s*$" % re.escape(key), text, re.M)
        if m:
            out[key] = m.group(1).strip().strip('"').strip("'")
    # identifiers: - type: doi / value: ...
    if "doi" not in out:
        m = re.search(r"type:\s*doi\s*\n\s*value:\s*\"?([^\s\"]+)", text)
        if m:
            out["doi"] = m.group(1)
    return out


# --------------------------------------------------------------------------
# Record scaffolding

STATUSES = ("new", "known", "fixed", "wontfix", "unfiled")


def empty_record(fetch, project, kind, title=None):
    readme = fetch.try_fetch("README.md") or ""
    cff = parse_cff(fetch.try_fetch("CITATION.cff"))
    pages = pages_url(fetch.repo)
    if not pages:  # fall back to a Pages link written in the README
        m = re.search(r"https://%s\.github\.io/%s/?" % (OWNER.lower(), re.escape(fetch.repo)), readme, re.I)
        pages = m.group(0) if m else None
    if not pages and "github.io" in (cff.get("url") or ""):
        pages = cff["url"]
    doi = cff.get("doi")
    rec = {
        "project": project,
        "title": cff.get("title") or first_heading(readme) or project,
        "kind": kind,
        "repo": f"https://github.com/{OWNER}/{fetch.repo}",
        "pages": pages,
        "doi": ("https://doi.org/" + doi) if doi and not doi.startswith("http") else doi,
        "version": cff.get("version"),
        "summary_line": readme_first_paragraph(readme),
        "subjects": [],
        "findings": [],
        "generated_from": [],
        "machine_readable": True,
        "notes": [],
    }
    return rec


def pages_url(repo):
    p = _cache_path("_meta", repo + ".pages.json")
    if p and os.path.exists(p):
        return json.load(open(p)).get("url")
    try:
        d = json.loads(_http(f"https://api.github.com/repos/{OWNER}/{repo}/pages"))
        url = d.get("html_url")
    except FetchError:
        url = None
    except Exception:
        return None
    if p:
        os.makedirs(os.path.dirname(p), exist_ok=True)
        json.dump({"url": url}, open(p, "w"))
    return url


def _sanitize(t):
    """Drop local absolute paths that some result files embed (e.g. harness build dirs)."""
    return re.sub(r"(?:/home|/Users)/[^/\s]+/[^\s;,)]*", "<local path>", t or "")


def subject(name, ecosystem=None, score=None, score_label="", n_cases=None, notes=""):
    notes = _sanitize(notes)
    if score is not None:
        score = max(0.0, min(1.0, float(score)))
    return {"name": name, "ecosystem": ecosystem, "score": score, "score_label": score_label,
            "n_cases": n_cases, "notes": notes}


def dedupe_urls(urls):
    """Drop duplicates, treating github .../issues/N and .../pull/N as the same item (keep the first)."""
    out, seen = [], set()
    for u in urls:
        if not u:
            continue
        key = re.sub(r"/(issues|pull)/(\d+)$", r"/#\2", u)
        if key in seen:
            continue
        seen.add(key)
        out.append(u)
    return out


ORIGINS = ("ours", "prior", "documented")


def finding(id, subject, title, severity=None, status="unfiled", upstream_urls=(), evidence_url=None, origin=None):
    """origin: 'ours'       = first found by the project (counts as a bug found)
               'prior'      = already reported/known upstream before the project (rediscovered; not counted)
               'documented' = documented or by-design behaviour (not counted as a bug)
    If not given: known -> prior, wontfix -> documented, everything else -> ours."""
    assert status in STATUSES, status
    if origin is None:
        origin = {"known": "prior", "wontfix": "documented"}.get(status, "ours")
    assert origin in ORIGINS, origin
    return {"id": id, "subject": subject, "title": title, "severity": severity, "status": status,
            "origin": origin, "upstream_urls": dedupe_urls(upstream_urls), "evidence_url": evidence_url}


def finish(rec, fetch):
    rec["generated_from"] = list(fetch.seen)
    return rec


def to_int(s):
    if s is None:
        return None
    s = str(s).strip().replace(",", "").replace("\u202f", "").replace(" ", "")
    s = strip_md(s)
    if s in ("", ".", "-", "–", "—", "n/a"):
        return 0 if s in (".", "-", "–", "—") else None
    m = re.match(r"^-?\d+", s)
    return int(m.group(0)) if m else None


def status_counts(rec):
    c = {k: 0 for k in STATUSES}
    for f in rec["findings"]:
        c[f["status"]] += 1
    return c


# --------------------------------------------------------------------------
# Ecosystem guess from an implementation name (only a label; never a number)

ECO_PREFIX = [
    ("py", "Python"), ("python", "Python"), ("cpython", "Python"), ("js", "JavaScript"), ("node", "JavaScript"),
    ("bun", "JavaScript"), ("go", "Go"), ("rust", "Rust"), ("rs", "Rust"), ("java", "Java"), ("jvm", "Java"),
    ("dotnet", ".NET"), ("nodatime", ".NET"), ("cpp", "C/C++"), ("c", "C/C++"), ("ruby", "Ruby"), ("php", "PHP"),
    ("perl", "Perl"), ("lua", "Lua"), ("r", "R"), ("swift", "Swift"), ("zig", "Zig"), ("icu4j", "Java"),
    ("icu4c", "C/C++"), ("icu", "C/C++"), ("kotlin", "Kotlin"), ("julia", "Julia"), ("haskell", "Haskell"),
]


def guess_ecosystem(name, table=None):
    n = name.lower()
    if table:
        for k, v in table.items():
            if n == k.lower() or n.startswith(k.lower()):
                return v
    head = re.split(r"[-_. ]", n)[0]
    for k, v in ECO_PREFIX:
        if head == k:
            return v
    return None


# --------------------------------------------------------------------------
# Cross-referencing helpers

REF_RE = re.compile(r"(?<![\w/.-])([A-Za-z0-9][\w.-]*)/([\w.-]+)#(\d+)\b")


JIRA = {"JDK": "https://bugs.openjdk.org/browse/", "ICU": "https://unicode-org.atlassian.net/browse/",
        "DHIS2": "https://dhis2.atlassian.net/browse/", "ANDROAPP": "https://dhis2.atlassian.net/browse/",
        "O3": "https://openmrs.atlassian.net/browse/", "MATH": "https://issues.apache.org/jira/browse/"}
JIRA_RE = re.compile(r"\b(%s)-(\d{3,})\b" % "|".join(JIRA))


def ref_urls(text):
    """Issue URLs from full GitHub URLs, 'owner/repo#123' shorthand (a following bare '#456'
    inherits the same owner/repo) and known Jira keys (JDK-, ICU-, DHIS2-, O3- ...)."""
    text = text or ""
    out = issue_urls_in(text)
    last = None
    for m in re.finditer(r"(?<![\w/.-])(?:([A-Za-z0-9][\w.-]*)/([\w.-]+))?#(\d+)\b", text):
        if m.group(1):
            last = (m.group(1), m.group(2))
        elif last is None or text[max(0, m.start() - 40):m.start()].count(")") > 0:
            continue
        if last is None:
            continue
        u = f"https://github.com/{last[0]}/{last[1]}/issues/{m.group(3)}"
        base = f"https://github.com/{last[0]}/{last[1]}/"
        if not any(x.startswith(base) and re.search(r"/(issues|pull)/%s\b" % m.group(3), x) for x in out):
            out.append(u)
    for m in JIRA_RE.finditer(text):
        out.append(JIRA[m.group(1)] + m.group(0))
    return list(dict.fromkeys(out))


def mentions(text, key):
    """Word-ish match of key in text (hyphens/underscores count as part of a word)."""
    if not key:
        return False
    return re.search(r"(?<![\w-])%s(?![\w-])" % re.escape(key.lower()), (text or "").lower()) is not None


WORD_RE = re.compile(r"[a-z0-9][a-z0-9_.+-]{2,}")
STOP = set("the and for with from that this are was not but its into when than then also only all any one two "
           "has have had does did use uses used per via who what which their there these those been being "
           "issue issues filed open comment posted status new pr fix".split())


def tokens(s):
    return {w.strip(".-_") for w in WORD_RE.findall(strip_md(s or "").lower())} - STOP


def overlap(a, b):
    ta, tb = tokens(a), tokens(b)
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / min(len(ta), len(tb))


def classify_status_text(s):
    """Map a free-text status/label cell to a schema status (or None if no signal)."""
    t = (s or "").lower()
    if re.search(r"\bfixed\b|\bresolved\b|\bmerged\b", t) and not re.search(r"not (yet )?fixed|unfixed", t):
        return "fixed"
    if re.search(r"won'?t ?fix|by design|\bdesign\b|documented|not planned|wontfix", t):
        return "wontfix"
    if re.search(r"\bknown\b|already reported|duplicate", t):
        return "known"
    if re.search(r"\bnew\b", t):
        return "new"
    return None


def outreach_sections(text):
    """Numbered OUTREACH sections '## N. title' -> {N: {'title','body','links'}}.

    'links' are repo-relative markdown link targets in the body; 'same evidence as #M'
    inherits section M's links.
    """
    out = {}
    for head, body in sections(text, 2):
        m = re.match(r"(\d+)\.\s*(.*)", head)
        if not m:
            continue
        links = {t for _, t in MDLINK_RE.findall(body) if not t.startswith("http")}
        out[int(m.group(1))] = {"title": m.group(2), "body": body, "links": links,
                                "same": [int(x) for x in re.findall(r"same (?:evidence|content) as #(\d+)", body)]}
    for n, sec in out.items():
        for k in sec["same"]:
            if k in out:
                sec["links"] |= out[k]["links"]
    return out


def log_section_numbers(item):
    """Section numbers referenced by a log row item: '(#3)', '#3', or a leading '3 '."""
    nums = [int(x) for x in re.findall(r"\(#(\d+)\)", item)]
    if not nums:
        m = re.match(r"\s*(\d+)\b(?![-./])", item)
        if m:
            nums = [int(m.group(1))]
    return nums


EVID_RE = re.compile(r"(?:findings|verify|verification|triage|patches|outreach)/[\w./-]+")


def filed_by_evidence(text):
    """Map evidence paths (findings/x.md ...) to filed upstream URLs recorded in OUTREACH.md.

    Combines: numbered '## N.' sections (their repo-relative links) with log rows that cite
    '(#N)' or start with 'N'; and '| # | ... |' tables whose rows carry evidence paths and either
    a filed issue URL in the row or log rows citing their number.  Returns (by_path, by_number,
    numbered_items) where numbered_items[N] = {'text': row/section text, 'paths': set()}.
    """
    items = {}
    for n, sec in outreach_sections(text).items():
        items[n] = {"text": sec["title"] + " " + sec["body"], "paths": set(sec["links"]) | set(EVID_RE.findall(sec["body"])),
                    "urls": []}
    for t in md_tables(text):
        if not t["header"] or t["header"][0].strip() not in ("#", "No.", "n"):
            continue
        for r in t["rows"]:
            m = re.match(r"\s*(\d+)", r[0])
            if not m:
                continue
            n = int(m.group(1))
            row = " | ".join(r)
            it = items.setdefault(n, {"text": "", "paths": set(), "urls": []})
            it["text"] += " " + row
            it["paths"] |= set(EVID_RE.findall(row))
            if re.search(r"\bfiled\b|\bopened\b|\bposted\b", row.lower()):
                it["urls"] += [u for u in issue_urls_in(row) if "/Frostbyrne/" not in u]
    for lg in outreach_log(text):
        nums = log_section_numbers(lg["item"])
        st = lg["status"].lower() + " " + lg["item"].lower()
        if not re.search(r"\bfiled\b|\bopened\b|\bposted\b|\bcommented\b|\bpr\b", st):
            continue
        for n in nums:
            if n in items:
                items[n]["urls"] += [u for u in lg["urls"] if "/Frostbyrne/" not in u]
    by_path, by_num = {}, {}
    for n, it in items.items():
        it["urls"] = list(dict.fromkeys(it["urls"]))
        by_num[n] = it["urls"]
        for pth in it["paths"]:
            pth = pth.rstrip(".,;:)")
            if it["urls"]:
                by_path.setdefault(pth, [])
                by_path[pth] += [u for u in it["urls"] if u not in by_path[pth]]
    return by_path, by_num, items


def urls_for_paths(by_path, paths):
    out = []
    for p in paths:
        for k, us in by_path.items():
            if k == p or k.startswith(p.rstrip("/") + "/") or p.startswith(k.rstrip("/") + "/"):
                out += us
    return list(dict.fromkeys(out))
