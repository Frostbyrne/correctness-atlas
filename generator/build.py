#!/usr/bin/env python3
"""Correctness Atlas generator.

Runs every adapter listed in inventory.json against the public project repos,
looks up the live GitHub state of every upstream issue/PR URL, and writes

  site/data/atlas.json        everything the pages show (the only data source for HTML)
  site/index.html             headline, findings-by-status chart, ecosystem leaderboard, fixed wall
  site/p/<project>.html       one drilldown page per project
  site/methods.html           how the numbers are made + every source file read

No number in the HTML is typed by hand: each is computed from atlas.json, which
in turn is built only from fetched source files and the live GitHub API.

Usage:  python3 generator/build.py [--out site] [--only adapter_module ...]
Env:    GITHUB_TOKEN / GH_TOKEN (strongly recommended; 60 req/h without),
        ATLAS_CACHE=<dir> (optional local cache of fetched files, for development)
"""
from __future__ import annotations

import datetime as _dt
import importlib
import json
import os
import re
import sys
import traceback

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "adapters"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as C  # noqa: E402
import render  # noqa: E402

STATUS_ORDER = ("fixed", "new", "known", "wontfix", "unfiled")

# Display-only normalisation of ecosystem labels written differently by different projects.
ECO_ALIAS = {"C#": ".NET", "JS": "JavaScript", "TS/JS": "JavaScript", "C": "C/C++", "C++": "C/C++",
             "Kotlin/JS": "Kotlin"}


def norm_eco(e):
    if not e:
        return None
    return ECO_ALIAS.get(e, e)


# --------------------------------------------------------------------------
# Live GitHub lookups

def _api(path):
    return json.loads(C._http("https://api.github.com" + path))


_timeline_cache = {}


def linked_fix(url):
    """For a closed issue, find a closing commit or a merged cross-referenced PR in its timeline."""
    m = C.ISSUE_RE.match(url or "")
    if not m:
        return None
    owner, repo, _kind, num = m.groups()
    key = f"{owner}/{repo}#{num}"
    if key in _timeline_cache:
        return _timeline_cache[key]
    p = C._cache_path("_timeline", key.replace("/", "__") + ".json")
    if p and os.path.exists(p):
        res = json.load(open(p))
        _timeline_cache[key] = res
        return res
    res = None
    try:
        events = _api(f"/repos/{owner}/{repo}/issues/{num}/timeline?per_page=100")
    except Exception:
        events = []
    for ev in events:
        if ev.get("event") == "closed" and ev.get("commit_id"):
            res = {"kind": "closing commit", "url": f"https://github.com/{owner}/{repo}/commit/{ev['commit_id']}"}
            break
    if not res:
        for ev in events:
            if ev.get("event") == "cross-referenced":
                iss = (ev.get("source") or {}).get("issue") or {}
                pr = iss.get("pull_request") or {}
                if pr.get("merged_at"):
                    res = {"kind": "merged PR", "url": iss.get("html_url")}
                    break
    _timeline_cache[key] = res
    if p:
        os.makedirs(os.path.dirname(p), exist_ok=True)
        json.dump(res, open(p, "w"))
    return res


_author_cache = {}


def issue_author(url):
    """Login of the account that opened a GitHub issue/PR (None if unavailable)."""
    m = C.ISSUE_RE.match(url or "")
    if not m:
        return None
    owner, repo, _kind, num = m.groups()
    key = f"{owner}/{repo}#{num}"
    if key not in _author_cache:
        p = C._cache_path("_author", key.replace("/", "__") + ".json")
        if p and os.path.exists(p):
            _author_cache[key] = json.load(open(p))
        else:
            try:
                _author_cache[key] = (_api(f"/repos/{owner}/{repo}/issues/{num}").get("user") or {}).get("login")
            except Exception:
                _author_cache[key] = None
            if p:
                os.makedirs(os.path.dirname(p), exist_ok=True)
                json.dump(_author_cache[key], open(p, "w"))
    return _author_cache[key]


def upstream_entry(url):
    st = C.github_state(url)
    e = {"url": url, "github": bool(C.ISSUE_RE.match(url or "")), "comment": "#issuecomment" in (url or "")}
    if st:
        e.update({"kind": st.get("kind"), "state": st.get("state"), "reason": st.get("reason"),
                  "title": st.get("title"), "updated_at": st.get("updated_at")})
    else:
        e.update({"kind": None, "state": None, "reason": None})
    return e


_commit_cache = {}


def default_branch_commit_fix(f):
    """A fix commit linked from the finding's own evidence file that is contained in the upstream
    repository's default branch (checked with the compare API). Used when a maintainer committed the
    fix without closing the issue. Returns evidence dict or None."""
    ev_url = f.get("evidence_url") or ""
    ups = [u["url"] for u in f["upstream"] if u["github"] and not u["comment"]]
    repos = set()
    for u in ups:
        m = re.match(r"https://github.com/([^/]+/[^/]+)/(?:issues|pull)/\d+", u)
        if m:
            repos.add(m.group(1).lower())
    if not ev_url or not repos:
        return None
    raw = ev_url
    m = re.match(r"https://github.com/([^/]+/[^/]+)/blob/([^/]+)/(.+)", ev_url)
    if m:
        raw = f"https://raw.githubusercontent.com/{m.group(1)}/{m.group(2)}/{m.group(3)}"
    try:
        text = C._http(raw)
        if isinstance(text, bytes):
            text = text.decode("utf-8", "replace")
    except Exception:
        return None
    for cm in re.finditer(r"https://github.com/([^/]+/[^/]+)/commit/([0-9a-f]{7,40})", text):
        repo, sha = cm.group(1), cm.group(2)
        if repo.lower() not in repos:
            continue
        key = (repo.lower(), sha)
        if key not in _commit_cache:
            try:
                info = _api(f"/repos/{repo}")
                cmp = _api(f"/repos/{repo}/compare/{sha}...{info['default_branch']}")
                _commit_cache[key] = cmp.get("status") in ("ahead", "identical")
            except Exception:
                _commit_cache[key] = False
        if _commit_cache[key]:
            return {"kind": "fix commit on the upstream default branch", "url": f"https://github.com/{repo}/commit/{sha}",
                    "via": ups[0]}
    return None


def verified_fix(f):
    """Upstream evidence of a fix: a merged PR, or an issue closed as completed whose timeline links a
    closing commit or a merged PR. Comments on someone else's issue never count. None if neither."""
    ups = [u for u in f["upstream"] if u["github"] and not u["comment"]]
    for u in ups:
        if u["state"] == "merged":
            return {"kind": "merged PR", "url": u["url"], "via": u["url"]}
    for u in ups:
        if u["state"] == "closed" and u["reason"] == "completed":
            lf = linked_fix(u["url"])
            if lf:
                return {"kind": "issue closed as completed, " + lf["kind"] + " linked", "url": lf["url"],
                        "via": u["url"]}
    if f.get("status") == "fixed":
        return default_branch_commit_fix(f)
    return None


def finalize_status(f):
    """Site status from the finding's origin and the live upstream state.

    The adapter's status (the project's own record) is kept as project_status.
      origin prior      -> known    (rediscovered; never counted as found or fixed by us)
      origin documented -> wontfix  (documented / by-design behaviour; not a bug)
      origin ours       -> fixed only with verified upstream evidence (verified_fix); otherwise
                           wontfix if upstream declined, new if reported, unfiled if not reported.
    """
    f["project_status"] = ps = f["status"]
    ev = None if f.get("partial_fix") else verified_fix(f)
    f["fix_evidence"] = None
    f["fix_note"] = None
    if f["origin"] == "documented":
        f["status"] = "wontfix"
    elif f["origin"] == "prior":
        f["status"] = "known"
        if ev:
            f["fix_note"] = "since fixed upstream (" + ev["kind"] + "), independently of this project"
        elif ps == "fixed":
            f["fix_note"] = "the project records it as fixed upstream, independently of this project"
    else:
        if ev:
            f["status"], f["fix_evidence"] = "fixed", ev
        elif ps == "wontfix":
            f["status"] = "wontfix"
        elif f["upstream_urls"] or ps in ("new", "fixed"):
            f["status"] = "new"
        else:
            f["status"] = "unfiled"
        if f.get("partial_fix"):
            f["fix_note"] = "partly fixed upstream; part of the finding still reproduces on the fixed release"
        elif not ev:
            closed = [u for u in f["upstream"] if u["github"] and not u["comment"]
                      and u["state"] == "closed" and u["reason"] == "completed"]
            if closed:
                f["fix_note"] = "upstream issue closed as completed, but no closing commit or merged PR is linked"
            elif ps == "fixed":
                open_ = [u for u in f["upstream"] if u["github"] and u["state"] == "open"]
                f["fix_note"] = ("the project records a fix, but the upstream issue is still open" if open_ else
                                 "the project records a fix that has no upstream issue/PR state to verify")


# --------------------------------------------------------------------------

def stub_record(proj, err):
    return {"project": proj["project"], "title": proj["project"], "kind": proj["kind"],
            "repo": proj.get("repo"), "pages": proj.get("pages"), "doi": proj.get("doi"), "version": None,
            "summary_line": "", "subjects": [], "findings": [], "generated_from": [], "notes": [],
            "machine_readable": False, "error": err}


def subject_mr(s):
    lab = (s.get("score_label") or "").lower()
    return not (s["score"] is None and lab.startswith("not yet machine-readable"))


EXTRA_COMMUNITY_REPOS = ["Frostbyrne/search-parity"]  # related public repos outside the 20 projects


def community_contributions(repos, owner="Frostbyrne"):
    """Merged pull requests by outside contributors in the Atlas projects' public repositories
    (plus EXTRA_COMMUNITY_REPOS), via one GitHub search query restricted with repo: qualifiers."""
    import urllib.parse
    repos = sorted({r for r in list(repos) + EXTRA_COMMUNITY_REPOS if r})
    q = "is:pr is:merged " + " ".join("repo:" + r for r in repos) + f" -author:{owner}"
    try:
        res = _api("/search/issues?per_page=100&q=" + urllib.parse.quote(q))
    except Exception as ex:
        return {"items": [], "error": str(ex)}
    items = []
    for it in res.get("items", []):
        if (it.get("user") or {}).get("type") == "Bot":
            continue
        repo = it["repository_url"].split("/repos/", 1)[1]
        items.append({"repo": repo, "number": it["number"], "title": it["title"], "url": it["html_url"],
                      "author": it["user"]["login"], "merged": (it.get("pull_request") or {}).get("merged_at") or it.get("closed_at")})
    items.sort(key=lambda x: x["merged"] or "", reverse=True)
    return {"items": items, "query": q}


def build(only=None):
    inv = json.load(open(os.path.join(ROOT, "inventory.json")))
    projects = []
    for proj in inv["projects"]:
        modname = os.path.splitext(os.path.basename(proj["adapter"]))[0]
        if only and modname not in only:
            continue
        print(f"[atlas] {proj['project']} ...", file=sys.stderr, flush=True)
        try:
            mod = importlib.import_module(modname)
            rec = mod.collect(C.make_fetch(mod.REPO))
            rec.setdefault("machine_readable", True)
            rec["error"] = None
        except Exception as e:  # shown on the site as "not yet machine-readable"
            traceback.print_exc()
            rec = stub_record(proj, f"{type(e).__name__}: {e}")
        rec["adapter"] = proj["adapter"]
        for s in rec["subjects"]:
            s["ecosystem_display"] = norm_eco(s.get("ecosystem"))
            s["machine_readable"] = subject_mr(s)
        for f in rec["findings"]:
            f["upstream"] = [upstream_entry(u) for u in f["upstream_urls"]]
            finalize_status(f)
            if f["status"] == "fixed" or f["fix_note"]:
                gh = [u for u in f["upstream"] if u["github"] and not u["comment"]]
                for u in gh:
                    u["author"] = issue_author(u["url"])
                own = (inv.get("owner") or "").lower()
                # True: an upstream issue/PR was opened by the project owner; None: no GitHub report to check
                f["reported_by_project"] = (any((u.get("author") or "").lower() == own for u in gh) if gh else None)
        sc = {k: 0 for k in STATUS_ORDER}
        for f in rec["findings"]:
            sc[f["status"]] += 1
        rec["status_counts"] = sc
        rec["n_found"] = sum(1 for f in rec["findings"] if f["origin"] == "ours")
        rec["found_counts"] = {k: sum(1 for f in rec["findings"] if f["origin"] == "ours" and f["status"] == k)
                               for k in STATUS_ORDER}
        rec["n_subjects"] = len(rec["subjects"])
        rec["n_scored"] = sum(1 for s in rec["subjects"] if s["score"] is not None)
        rec["n_not_machine_readable"] = sum(1 for s in rec["subjects"] if not s["machine_readable"])
        projects.append(rec)

    tot = {k: sum(p["status_counts"][k] for p in projects) for k in STATUS_ORDER}
    found = {k: sum(p["found_counts"][k] for p in projects) for k in STATUS_ORDER}
    n_find = sum(p["n_found"] for p in projects)
    n_rows = sum(tot.values())
    by_kind = {}
    for p in projects:
        by_kind.setdefault(p["kind"], {"projects": 0, "findings": 0, "fixed": 0})
        by_kind[p["kind"]]["projects"] += 1
        by_kind[p["kind"]]["findings"] += p["n_found"]
        by_kind[p["kind"]]["fixed"] += p["status_counts"]["fixed"]
    gh_urls = {u["url"] for p in projects for f in p["findings"] for u in f["upstream"] if u["github"]}
    looked = {u["url"] for p in projects for f in p["findings"] for u in f["upstream"]
              if u["github"] and u["state"]}
    fe_kinds = {}
    for p in projects:
        for f in p["findings"]:
            if f["fix_evidence"]:
                k = f["fix_evidence"]["kind"]
                fe_kinds[k] = fe_kinds.get(k, 0) + 1

    org = lambda o: sum(1 for p in projects for f in p["findings"] if f["origin"] == o)
    headline = {
        # 'findings' = bugs/errors first found by the projects (origin ours); rediscovered known bugs and
        # documented/by-design behaviour are listed but not counted
        "findings": n_find, "fixed": tot["fixed"], "projects": len(projects),
        "rows": n_rows, "status": tot, "found_status": found, "by_kind": by_kind,
        "prior_known": org("prior"), "documented": org("documented"),
        "declined": found["wontfix"],
        "prior_since_fixed": sum(1 for p in projects for f in p["findings"] if f["origin"] == "prior" and f["fix_note"]),
        "fix_unverified": sum(1 for p in projects for f in p["findings"]
                              if f["origin"] == "ours" and f["status"] != "fixed" and f["fix_note"]),
        "subjects": sum(p["n_subjects"] for p in projects),
        "subjects_scored": sum(p["n_scored"] for p in projects),
        "github_urls": len(gh_urls), "github_urls_resolved": len(looked),
        "fix_evidence_kinds": fe_kinds,
        "fixed_after_our_report": sum(1 for p in projects for f in p["findings"]
                                      if f["status"] == "fixed" and f.get("reported_by_project")),
        "projects_with_doi": sum(1 for p in projects if p.get("doi")),
        "not_machine_readable_projects": [p["project"] for p in projects if not p["machine_readable"]],
        "not_machine_readable_subjects": sum(p["n_not_machine_readable"] for p in projects),
    }

    # leaderboard: conformance-lab subjects with a score, grouped by (normalised) ecosystem
    eco = {}
    for p in projects:
        if p["kind"] != "conformance":
            continue
        for s in p["subjects"]:
            e = s["ecosystem_display"]
            if s["score"] is None or not e or "reference" in e.lower():
                continue
            eco.setdefault(e, []).append({"name": s["name"], "project": p["project"], "score": s["score"],
                                          "n_cases": s["n_cases"], "score_label": s["score_label"]})
    leaderboard = []
    for e, rows in eco.items():
        rows.sort(key=lambda r: (-r["score"], -(r["n_cases"] or 0), r["name"].lower()))
        sc = sorted(r["score"] for r in rows)
        n = len(sc)
        med = sc[n // 2] if n % 2 else (sc[n // 2 - 1] + sc[n // 2]) / 2
        leaderboard.append({"ecosystem": e, "n": n, "projects": sorted({r["project"] for r in rows}),
                            "median": med, "perfect": sum(1 for x in sc if x >= 1.0),
                            "n_cases": sum(r["n_cases"] or 0 for r in rows), "rows": rows})
    leaderboard.sort(key=lambda g: (-g["n"], g["ecosystem"]))

    atlas = {
        "generated_at": _dt.datetime.now(_dt.timezone.utc).replace(microsecond=0).isoformat(),
        "owner": inv.get("owner"),
        "site_url": os.environ.get("ATLAS_SITE_URL") or _site_url(),
        "headline": headline, "leaderboard": leaderboard, "projects": projects,
        "not_adapted": inv.get("not_adapted", []),
        "status_rules": {
            "fixed": "first found by an Atlas project, and upstream shows a merged pull request, or an issue closed as completed whose timeline links the closing commit or merged pull request. A project's own 'FIXED' note, or a closed issue with no linked fix, is not enough",
            "new": "first found by an Atlas project and reported upstream (issue, PR or e-mail); no verified fix yet",
            "known": "already reported upstream by others before the project rediscovered it (including ones since fixed), or we only commented on an existing report. Not counted as found or fixed",
            "wontfix": "documented or by-design behaviour (not counted as a bug), or a report of ours that upstream declined",
            "unfiled": "first found by an Atlas project, confirmed, not (yet) reported upstream",
        },
    }
    atlas["community"] = community_contributions(
        [re.sub(r"^https://github.com/", "", (p.get("repo") or "")).strip("/") for p in atlas["projects"]])
    atlas["headline"]["community_prs"] = len(atlas["community"]["items"])
    return atlas


def _site_url():
    repo = os.environ.get("GITHUB_REPOSITORY", "Frostbyrne/correctness-atlas")
    owner, name = repo.split("/", 1)
    return f"https://{owner.lower()}.github.io/{name}/"


def main():
    args = sys.argv[1:]
    out = os.path.join(ROOT, "site")
    if "--out" in args:
        i = args.index("--out")
        out = os.path.abspath(args[i + 1])
        del args[i:i + 2]
    only = None
    if "--only" in args:
        only = args[args.index("--only") + 1:]
    if "--from-json" in args:  # re-render only (development)
        atlas = json.load(open(args[args.index("--from-json") + 1]))
    else:
        atlas = build(only)
    os.makedirs(os.path.join(out, "data"), exist_ok=True)
    with open(os.path.join(out, "data", "atlas.json"), "w") as fh:
        json.dump(atlas, fh, ensure_ascii=False, indent=1)
    render.write_site(atlas, out)
    h = atlas["headline"]
    print(f"[atlas] {h['findings']} findings · {h['fixed']} fixed upstream · {h['projects']} projects -> {out}",
          file=sys.stderr)


if __name__ == "__main__":
    main()
