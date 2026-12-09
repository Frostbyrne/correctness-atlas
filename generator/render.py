"""Static HTML renderer for the Correctness Atlas.

Every number written into a page is read from the atlas dict (site/data/atlas.json).
"""
from __future__ import annotations

import html
import os
import re

STATUS_ORDER = ("fixed", "new", "known", "wontfix", "unfiled")
STATUS_LABEL = {"fixed": "fixed upstream (verified)", "new": "reported, no verified fix", "known": "known before (not counted)",
                "wontfix": "by design / declined", "unfiled": "not yet filed"}
STATUS_ICON = {"fixed": "✓", "new": "●", "known": "◆", "wontfix": "✕", "unfiled": "○"}

# Categorical slots from the dataviz reference palette, ordered so adjacent stack
# segments pass the validator in both modes (aqua, blue, orange, violet, yellow).
CSS = r"""
:root{color-scheme:light;--page:#f9f9f7;--surface:#fcfcfb;--ink:#0b0b0b;--ink2:#52514e;--muted:#6f6d68;
--grid:#e1e0d9;--axis:#c3c2b7;--ring:rgba(11,11,11,.10);--accent:#2a78d6;--link:#1c5cab;
--s-fixed:#1baf7a;--s-new:#2a78d6;--s-known:#eb6834;--s-wontfix:#6250d6;--s-unfiled:#eda100;--dot:#2a78d6;
--chip-ink:#0b0b0b;--fixed-text:#0f7a55}
@media (prefers-color-scheme:dark){:root{color-scheme:dark;--page:#0d0d0d;--surface:#1a1a19;--ink:#f0efec;
--ink2:#c3c2b7;--muted:#a3a19a;--grid:#2c2c2a;--axis:#383835;--ring:rgba(255,255,255,.10);--accent:#3987e5;
--link:#86b6ef;--s-fixed:#199e70;--s-new:#3987e5;--s-known:#d95926;--s-wontfix:#9085e9;--s-unfiled:#c98500;
--dot:#3987e5;--fixed-text:#3fc792}}
*{box-sizing:border-box}
html{-webkit-text-size-adjust:100%}
body{margin:0;background:var(--page);color:var(--ink);font:16px/1.5 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}
a{color:var(--link);text-underline-offset:2px}
a:hover{text-decoration-thickness:2px}
.wrap{max-width:1080px;margin:0 auto;padding:0 20px}
header.top{border-bottom:1px solid var(--grid);background:var(--surface)}
header.top .wrap{display:flex;gap:16px;align-items:center;justify-content:space-between;flex-wrap:wrap;padding-top:12px;padding-bottom:12px}
.brand{font-weight:700;letter-spacing:-.01em;color:var(--ink);text-decoration:none;font-size:18px}
.brand span{color:var(--muted);font-weight:500}
nav a{margin-left:16px;color:var(--ink2);text-decoration:none;font-size:15px}
nav a:hover{color:var(--ink);text-decoration:underline}
nav a:first-child{margin-left:0}
h1{font-size:clamp(28px,5vw,44px);line-height:1.1;letter-spacing:-.02em;margin:40px 0 12px}
h2{font-size:24px;letter-spacing:-.01em;margin:56px 0 8px}
h3{font-size:18px;margin:0 0 4px}
p.lede{font-size:18px;color:var(--ink2);max-width:760px;margin:0 0 8px}
.sub{color:var(--ink2);max-width:760px;margin:0 0 20px}
.muted{color:var(--muted)}
.small{font-size:14px}
.hero{font-size:clamp(28px,5.4vw,52px);line-height:1.1;font-weight:700;letter-spacing:-.025em;margin:44px 0 10px}
.hero .sep{color:var(--axis);font-weight:400;padding:0 .18em}
.hero .fx{color:var(--fixed-text)}
a:focus-visible,svg [tabindex]:focus-visible{outline:2px solid var(--ink);outline-offset:2px}
.card{background:var(--surface);border:1px solid var(--ring);border-radius:12px;padding:18px 20px}
.tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:12px;margin:24px 0}
.tile .v{font-size:30px;font-weight:700;letter-spacing:-.02em;line-height:1.15}
.tile .l{font-size:14px;color:var(--ink2)}
.legend{display:flex;flex-wrap:wrap;gap:6px 18px;font-size:14px;color:var(--ink2);margin:8px 0 12px;padding:0;list-style:none}
.legend li{display:flex;align-items:center;gap:6px}
.sw{display:inline-block;width:12px;height:12px;border-radius:3px;flex:none}
.sw.fixed,.b-fixed{background:var(--s-fixed);fill:var(--s-fixed)}.sw.new,.b-new{background:var(--s-new);fill:var(--s-new)}
.sw.known,.b-known{background:var(--s-known);fill:var(--s-known)}.sw.wontfix,.b-wontfix{background:var(--s-wontfix);fill:var(--s-wontfix)}
.sw.unfiled,.b-unfiled{background:var(--s-unfiled);fill:var(--s-unfiled)}
.chip{display:inline-flex;align-items:center;gap:5px;white-space:nowrap;font-size:13px;line-height:1;padding:4px 8px 4px 6px;border-radius:999px;border:1px solid var(--ring);background:var(--page);color:var(--ink)}
.chip i{font-style:normal;display:inline-grid;place-items:center;width:16px;height:16px;border-radius:50%;color:#fff;font-size:10px}
.chip.fixed i{background:var(--s-fixed)}.chip.new i{background:var(--s-new)}.chip.known i{background:var(--s-known)}
.chip.wontfix i{background:var(--s-wontfix)}.chip.unfiled i{background:var(--s-unfiled);color:#0b0b0b}
svg{display:block;max-width:100%;height:auto;overflow:visible}
svg text{fill:var(--ink2);font:12px system-ui,-apple-system,"Segoe UI",sans-serif}
svg .lab{fill:var(--ink);font-size:13px}
svg .gl{stroke:var(--grid);stroke-width:1}
svg .ax{stroke:var(--axis);stroke-width:1}
svg .gap{stroke:var(--surface);stroke-width:2}
svg .dot{fill:var(--dot);stroke:var(--surface);stroke-width:2}
svg .hit{fill:transparent}
svg a .lab{fill:var(--link)}
svg [data-tip]:hover{opacity:.85}
.chartwrap{overflow-x:auto}
table{border-collapse:collapse;width:100%;font-size:14px}
th,td{text-align:left;padding:7px 10px;border-bottom:1px solid var(--grid);vertical-align:top}
th{font-weight:600;color:var(--ink2);white-space:nowrap;position:sticky;top:0;background:var(--surface)}
th button{all:unset;cursor:pointer}
th button:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
th[aria-sort] button::after{content:" \2195";color:var(--muted)}
th[aria-sort=ascending] button::after{content:" \2191"}th[aria-sort=descending] button::after{content:" \2193"}
td.n,th.n{text-align:right;font-variant-numeric:tabular-nums}
.tbl{overflow-x:auto;max-height:none}
.bar{display:inline-block;vertical-align:middle;height:8px;border-radius:0 4px 4px 0;background:var(--dot);margin-left:8px}
.bartrack{display:inline-block;width:90px;height:8px;background:var(--grid);border-radius:0 4px 4px 0;vertical-align:middle;margin-left:8px;position:relative}
.bartrack>span{position:absolute;left:0;top:0;bottom:0;background:var(--dot);border-radius:0 4px 4px 0}
details{margin:8px 0}
summary{cursor:pointer;color:var(--ink2);font-size:14px}
summary:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
.grid2{display:grid;grid-template-columns:repeat(auto-fill,minmax(300px,1fr));gap:12px}
.wall .card{display:flex;flex-direction:column;gap:6px}
.wall .card .t{font-weight:600;overflow-wrap:anywhere}
td{overflow-wrap:anywhere}
.wall .meta{font-size:13px;color:var(--ink2)}
.links{display:flex;flex-wrap:wrap;gap:4px 14px;font-size:14px}
.eco{margin:14px 0}
.eco header{display:flex;justify-content:space-between;align-items:baseline;flex-wrap:wrap;gap:4px 16px}
.kv{display:flex;flex-wrap:wrap;gap:4px 18px;font-size:14px;color:var(--ink2)}
.kv b{color:var(--ink);font-weight:600}
.pill{font-size:12px;border:1px solid var(--ring);border-radius:999px;padding:2px 8px;color:var(--ink2);white-space:nowrap}
.nmr{color:var(--muted);font-style:italic}
ul.plain{padding-left:18px}
ul.src{font-size:13px;word-break:break-all;padding-left:18px}
code{font:13px ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;background:var(--grid);padding:1px 4px;border-radius:4px}
footer{margin:72px 0 0;padding:24px 0 40px;border-top:1px solid var(--grid);color:var(--muted);font-size:14px}
#tip{position:fixed;pointer-events:none;z-index:10;background:var(--surface);color:var(--ink);border:1px solid var(--ring);border-radius:8px;padding:6px 9px;font-size:13px;box-shadow:0 4px 16px rgba(0,0,0,.12);max-width:320px;display:none;white-space:pre-line}
.skip{position:absolute;left:-9999px}.skip:focus{left:12px;top:12px;background:var(--surface);padding:6px;z-index:20}
@media (max-width:640px){body{font-size:15px}.wrap{padding:0 14px}nav a{margin-left:12px}th,td{padding:6px 6px}
.hide-sm{display:none}}
@media (forced-colors:active){.sw,.chip i,.bartrack>span{forced-color-adjust:none}}
"""

JS = r"""
(function(){
var tip=document.createElement('div');tip.id='tip';tip.setAttribute('role','tooltip');document.body.appendChild(tip);
document.querySelectorAll('svg title').forEach(function(t){
 var el=t.parentNode;if(el.tagName.toLowerCase()==='svg')return;
 el.setAttribute('data-tip',t.textContent);t.remove();
 el.setAttribute('tabindex','0');el.setAttribute('role','img');el.setAttribute('aria-label',t.textContent);
 function show(e){tip.textContent=el.getAttribute('data-tip');tip.style.display='block';
  var r=el.getBoundingClientRect(),x=(e&&e.clientX)||r.left+r.width/2,y=(e&&e.clientY)||r.top;
  var w=tip.offsetWidth,h=tip.offsetHeight;var L=Math.min(window.innerWidth-w-8,Math.max(8,x+12));var T=y-h-12;if(T<8)T=y+16;
  tip.style.left=L+'px';tip.style.top=T+'px';}
 el.addEventListener('mousemove',show);el.addEventListener('focus',function(){show(null)});
 el.addEventListener('mouseleave',function(){tip.style.display='none'});el.addEventListener('blur',function(){tip.style.display='none'});
});
document.querySelectorAll('table.sortable').forEach(function(tb){
 var ths=tb.tHead.rows[0].cells;
 Array.prototype.forEach.call(ths,function(th,i){
  var b=document.createElement('button');b.innerHTML=th.innerHTML;th.innerHTML='';th.appendChild(b);th.setAttribute('aria-sort','none');
  b.addEventListener('click',function(){
   var dir=th.getAttribute('aria-sort')==='descending'?'ascending':'descending';
   Array.prototype.forEach.call(ths,function(o){o.setAttribute('aria-sort','none')});th.setAttribute('aria-sort',dir);
   var rows=Array.prototype.slice.call(tb.tBodies[0].rows);
   rows.sort(function(a,c){var x=a.cells[i].getAttribute('data-v'),y=c.cells[i].getAttribute('data-v');
    if(x===null)x=a.cells[i].textContent;if(y===null)y=c.cells[i].textContent;
    var nx=parseFloat(x),ny=parseFloat(y),r;
    if(!isNaN(nx)&&!isNaN(ny))r=nx-ny;else if(isNaN(nx)&&!isNaN(ny))r=-1;else if(!isNaN(nx)&&isNaN(ny))r=1;else r=x.localeCompare(y);
    return dir==='ascending'?r:-r;});
   rows.forEach(function(r){tb.tBodies[0].appendChild(r)});});
 });
});
})();
"""


def e(s):
    return html.escape("" if s is None else str(s), quote=True)


def md(s):
    """Tiny inline-markdown renderer: escape first, then **bold**, *em*, `code`, [text](url)."""
    t = e(s)
    t = re.sub(r"`([^`]+)`", r"<code>\1</code>", t)
    t = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", t)
    t = re.sub(r"(?<![\w*])\*([^*\s][^*]*)\*(?![\w*])", r"<em>\1</em>", t)
    t = re.sub(r"\[([^\]]+)\]\((https?://[^)\s]+|[\w./#-]+)\)",
               lambda m: f'<a href="{m.group(2)}">{m.group(1)}</a>' if m.group(2).startswith("http") else m.group(1), t)
    return t


def nint(n):
    return "–" if n is None else f"{n:,}"


def pct(x):
    if x is None:
        return "–"
    if x >= 1:
        return "100%"
    if x <= 0:
        return "0%"
    for d in (1, 2, 3):
        v = round(x * 100, d)
        if v < 100 and (d > 1 or x < 0.995):
            return f"{v:.{d}f}%"
    return ">99.99%"


def chip(status):
    return (f'<span class="chip {status}"><i aria-hidden="true">{STATUS_ICON[status]}</i>'
            f'{e(STATUS_LABEL[status])}</span>')


def ext(url, text=None):
    return f'<a href="{e(url)}" rel="noopener">{e(text or url)}</a>'


def short_url(u):
    m = re.match(r"https://github\.com/([\w.-]+)/([\w.-]+)/(issues|pull)/(\d+)", u or "")
    if m:
        return f"{m.group(1)}/{m.group(2)}#{m.group(4)}"
    m = re.match(r"https://github\.com/([\w.-]+)/([\w.-]+)/commit/([0-9a-f]{7})", u or "")
    if m:
        return f"{m.group(1)}/{m.group(2)}@{m.group(3)}"
    return re.sub(r"^https?://(www\.)?", "", u or "")[:60]


def up_state(u):
    if not u["github"]:
        return "external"
    if u["comment"]:
        return "comment"
    if not u["state"]:
        return "state unavailable"
    k = "PR" if u.get("kind") == "pull" else "issue"
    if u["state"] == "closed" and u.get("reason"):
        return f"{k} · closed ({u['reason'].replace('_', ' ')})"
    return f"{k} · {u['state']}"


def page(title, desc, body, atlas, path, depth=0):
    root = "../" * depth
    url = atlas["site_url"] + path
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{e(title)}</title>
<meta name="description" content="{e(desc)}">
<meta name="color-scheme" content="light dark">
<meta property="og:type" content="website"><meta property="og:site_name" content="Correctness Atlas">
<meta property="og:title" content="{e(title)}"><meta property="og:description" content="{e(desc)}">
<meta property="og:url" content="{e(url)}"><meta name="twitter:card" content="summary">
<link rel="canonical" href="{e(url)}">
<link rel="icon" href="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 16 16'%3E%3Ccircle cx='8' cy='8' r='7' fill='%232a78d6'/%3E%3Cpath d='M4.5 8.2l2.2 2.2 4.8-4.8' stroke='white' stroke-width='2' fill='none'/%3E%3C/svg%3E">
<style>{CSS}</style></head>
<body><a class="skip" href="#main">Skip to content</a>
<header class="top"><div class="wrap"><a class="brand" href="{root}index.html">Correctness Atlas</a>
<nav aria-label="Site"><a href="{root}index.html#fixed">Fixed</a><a href="{root}leaderboard.html">Leaderboard</a><a href="{root}index.html#projects">Projects</a><a href="{root}methods.html">Methods</a><a href="{root}data/atlas.json">Data</a><a href="https://frostbyrne.github.io/agency-fix-tracker/">Agency fix tracker</a></nav></div></header>
<main id="main" class="wrap">
{body}
</main>
<footer><div class="wrap">Generated {e(atlas['generated_at'])} from the projects' public source files and live GitHub issue and pull-request state.
Every number on this page is computed from <a href="{root}data/atlas.json">atlas.json</a>; see <a href="{root}methods.html">how these numbers are made</a>.
Code and data: MIT. By James Byrne and Claude (Anthropic, claude-opus-5-5), autonomous agent.</div></footer>
<script>{JS}</script>
</body></html>
"""


# --------------------------------------------------------------------------
# charts

def _rbar(x, y, w, h, r=4):
    """Rect with rounded right (data) end, square at the baseline."""
    r = min(r, w, h / 2)
    if w <= 0:
        return ""
    return (f"M{x:.1f},{y:.1f}h{w - r:.1f}a{r},{r} 0 0 1 {r},{r}v{h - 2 * r:.1f}"
            f"a{r},{r} 0 0 1 -{r},{r}h-{w - r:.1f}z")


def status_stack_chart(rows, depth):
    """rows: [(label, href, counts dict)] -> horizontal stacked bars of finding status."""
    mx = max([sum(c.values()) for _, _, c in rows] + [1])
    lw, W, rh, bh = 210, 760, 26, 14
    pw = W - lw - 44
    H = rh * len(rows) + 28
    out = [f'<svg viewBox="0 0 {W} {H}" width="{W}" role="img" aria-label="Findings per project by status">']
    # gridlines
    step = _nice_step(mx)
    t = 0
    while t <= mx:
        x = lw + pw * t / mx
        out.append(f'<line class="gl" x1="{x:.1f}" x2="{x:.1f}" y1="0" y2="{H - 22}"/>'
                   f'<text x="{x:.1f}" y="{H - 6}" text-anchor="middle">{t}</text>')
        t += step
    for i, (label, href, c) in enumerate(rows):
        y = i * rh + 6
        lab = f'<text class="lab" x="{lw - 10}" y="{y + bh - 2}" text-anchor="end">{e(label)}</text>'
        out.append(f'<a href="{e(href)}">{lab}</a>' if href else lab)
        x = lw
        tot = sum(c.values())
        segs = [(s, c[s]) for s in STATUS_ORDER if c.get(s)]
        for j, (s, n) in enumerate(segs):
            w = pw * n / mx
            last = j == len(segs) - 1
            tip = f"{label}\n{STATUS_LABEL[s]}: {n} of {tot}"
            d = _rbar(x, y, w, bh) if last else f"M{x:.1f},{y}h{w:.1f}v{bh}h-{w:.1f}z"
            out.append(f'<path class="b-{s}" d="{d}"><title>{e(tip)}</title></path>')
            if not last:
                out.append(f'<line class="gap" x1="{x + w:.1f}" x2="{x + w:.1f}" y1="{y}" y2="{y + bh}"/>')
            x += w
        out.append(f'<text x="{x + 6:.1f}" y="{y + bh - 2}">{tot}</text>')
    out.append(f'<line class="ax" x1="{lw}" x2="{lw}" y1="0" y2="{H - 22}"/>')
    out.append("</svg>")
    return "".join(out)


def _nice_step(mx):
    for s in (1, 2, 5, 10, 20, 25, 50, 100, 200, 500):
        if mx / s <= 6:
            return s
    return 1000


def legend():
    return '<ul class="legend" aria-label="Status legend">' + "".join(
        f'<li><span class="sw {s}" aria-hidden="true"></span>{STATUS_ICON[s]} {e(STATUS_LABEL[s])}</li>'
        for s in STATUS_ORDER) + "</ul>"


def status_bar(counts, label):
    """One 100% bar of status shares + legend with the counts."""
    tot = sum(counts.values()) or 1
    W, h = 760, 16
    out = [f'<svg viewBox="0 0 {W} {h}" width="{W}" role="img" aria-label="{e(label)}">']
    x = 0
    segs = [(s, counts[s]) for s in STATUS_ORDER if counts.get(s)]
    for j, (s, n) in enumerate(segs):
        w = W * n / tot
        tip = f"{STATUS_LABEL[s]}: {n} of {tot}"
        out.append(f'<rect class="b-{s}" x="{x:.1f}" y="0" width="{w:.1f}" height="{h}" rx="{4 if j in (0, len(segs) - 1) else 0}"><title>{e(tip)}</title></rect>')
        if j:
            out.append(f'<line class="gap" x1="{x:.1f}" x2="{x:.1f}" y1="0" y2="{h}"/>')
        x += w
    out.append("</svg>")
    leg = '<ul class="legend">' + "".join(
        f'<li><span class="sw {s}" aria-hidden="true"></span>{STATUS_ICON[s]} {e(STATUS_LABEL[s])} <b>{counts.get(s, 0)}</b></li>'
        for s in STATUS_ORDER) + "</ul>"
    return leg + "".join(out)


def dot_strip(group):
    W, H, l, r = 760, 46, 12, 70
    pw = W - l - r
    out = [f'<svg viewBox="0 0 {W} {H}" width="{W}" role="img" aria-label="{e(group["ecosystem"])}: score of each library">']
    for t in (0, .25, .5, .75, 1):
        x = l + pw * t
        out.append(f'<line class="gl" x1="{x:.1f}" x2="{x:.1f}" y1="4" y2="28"/>'
                   f'<text x="{x:.1f}" y="44" text-anchor="middle">{int(t * 100)}%</text>')
    out.append(f'<line class="ax" x1="{l}" x2="{l + pw}" y1="28" y2="28"/>')
    for row in sorted(group["rows"], key=lambda r: r["score"]):
        x = l + pw * row["score"]
        tip = f"{row['name']} ({row['project']})\nscore {pct(row['score'])} over {nint(row['n_cases'])} cases"
        out.append(f'<g><title>{e(tip)}</title><circle class="hit" cx="{x:.1f}" cy="16" r="9"/>'
                   f'<circle class="dot" cx="{x:.1f}" cy="16" r="5"/></g>')
    out.append(f'<text x="{l + pw + 10}" y="20">{group["perfect"]} at 100%</text>')
    out.append("</svg>")
    return "".join(out)


# --------------------------------------------------------------------------
# pages

def fixed_items(atlas):
    items = []
    for p in atlas["projects"]:
        for f in p["findings"]:
            if f["status"] == "fixed":
                items.append((p, f))
    return items


def wall_card(p, f):
    fe = f["fix_evidence"] or {}
    k = fe.get("kind", "")
    links = []
    if fe.get("url"):
        if k.startswith("project"):
            lab = "project record"
        elif "no linked fix" in k:
            lab = "closed issue: " + short_url(fe["url"])
        else:
            lab = "fix: " + short_url(fe["url"])
        links.append(ext(fe["url"], lab))
    if fe.get("via") and fe.get("via") != fe.get("url"):
        u = next((x for x in f["upstream"] if x["url"] == fe["via"]), None)
        st = f' <span class="muted">({e(up_state(u))})</span>' if u and u["github"] else ""
        links.append(ext(fe["via"], "report: " + short_url(fe["via"])) + st)
    if f.get("evidence_url") and f["evidence_url"] != fe.get("url"):
        links.append(ext(f["evidence_url"], "evidence"))
    return (f'<div class="card"><div class="meta"><a href="p/{e(p["project"])}.html">{e(p["project"])}</a> \u00b7 {e(f["subject"])}</div>'
            f'<div class="t">{md(f["title"])}</div><div>{chip("fixed")} <span class="small muted">{e(k)}</span></div>'
            f'<div class="links">{" ".join(links)}</div></div>')


def index_page(atlas):
    h = atlas["headline"]
    bk = h["by_kind"]
    conf = bk.get("conformance", {"findings": 0, "projects": 0})
    da = bk.get("data-audit", {"findings": 0, "projects": 0})
    desc = (f"{h['findings']} new bugs and data errors found · {h['fixed']} fixed upstream · {h['projects']} projects. "
            "Open correctness audits of software libraries and public datasets, with live upstream status.")
    b = []
    b.append(f'<p class="hero">{h["findings"]} new bugs &amp; data errors found<span class="sep">·</span>'
             f'<span class="fx">{h["fixed"]} fixed upstream</span><span class="sep">·</span>{h["projects"]} projects</p>')
    b.append(f'<p class="lede">The Correctness Atlas collects the results of {h["projects"]} open audits: '
             f'{conf["projects"]} conformance labs that test software libraries against reference oracles, and '
             f'{da["projects"]} data audits that check public datasets. '
             f'{conf["findings"]} of the findings are software bugs; {da["findings"]} are data errors.</p>')
    b.append(f'<p class="sub small">Built {e(atlas["generated_at"][:10])}. Upstream status comes from the live state of '
             f'{h["github_urls_resolved"]} of {h["github_urls"]} linked GitHub issues and pull requests.</p>')
    tiles = [(nint(h["subjects"]), "libraries, datasets and sources tested"),
             (nint(h["found_status"]["new"]), "reported by us, no verified fix yet"),
             (nint(h["found_status"]["unfiled"]), "confirmed, not yet filed"),
             (nint(h["prior_known"]), "already-known bugs reproduced (not counted)"),
             (nint(h["documented"]), "documented / by-design differences (not counted)"),
             (nint(h["projects_with_doi"]), "projects with a Zenodo DOI")]
    b.append('<div class="tiles">' + "".join(
        f'<div class="card tile"><div class="v">{v}</div><div class="l">{e(l)}</div></div>' for v, l in tiles) + "</div>")
    b.append(f'<p class="sub small">“Found” counts only findings an Atlas project found first: {h["findings"]} of the '
             f'{h["rows"]} listed rows. The other {h["prior_known"] + h["documented"]} rows are bugs that were already reported '
             f'upstream before the project rediscovered them ({h["prior_known"]}) and documented or by-design behaviour ({h["documented"]}). '
             f'“Fixed upstream” needs a merged pull request, or an issue closed as completed with a linked closing commit or merged pull request.</p>')
    b.append('<div class="card">' + status_bar(h["status"], f"All {h['rows']} listed rows by status") + "</div>")

    # fixed wall
    items = fixed_items(atlas)
    ours = [(p, f) for p, f in items if f.get("reported_by_project")]
    other = [(p, f) for p, f in items if not f.get("reported_by_project")]
    b.append(f'<h2 id="fixed">Fixed because of this</h2><p class="sub">{len(ours)} findings were fixed upstream after an '
             f'Atlas project opened the issue or pull request. Each card links the fix (merged pull request or closing commit), '
             f'the report, and the evidence behind the finding.</p>')
    b.append('<div class="grid2 wall">' + "".join(wall_card(p, f) for p, f in ours) + "</div>")
    if other:
        b.append(f'<h3 style="margin:28px 0 6px">Also fixed upstream <span class="muted">({len(other)})</span></h3>'
                 '<p class="sub small">Found by an Atlas project and fixed upstream with a verified fix, but the GitHub issue or pull '
                 'request was not opened by the Atlas account (for example a report by e-mail that a maintainer turned into a PR).</p>')
        b.append('<div class="grid2 wall">' + "".join(wall_card(p, f) for p, f in other) + "</div>")
    pend = [(p, f) for p in atlas["projects"] for f in p["findings"] if f["origin"] == "ours" and f["status"] != "fixed" and f.get("fix_note")]
    if pend:
        b.append(f'<h3 style="margin:28px 0 6px">Fix reported, not yet verifiable <span class="muted">({len(pend)})</span></h3>'
                 '<p class="sub small">The project records these as fixed (for example a maintainer comment), but upstream has no merged '
                 'pull request or completed-with-fix closure yet, so they are not counted as fixed.</p><ul class="plain small">' + "".join(
                     f'<li><a href="p/{e(p["project"])}.html">{e(p["project"])}</a> · {e(f["subject"])}: {e(f["fix_note"])} ' +
                     " ".join(ext(u["url"], short_url(u["url"])) + f' <span class="muted">({e(up_state(u))})</span>' for u in f["upstream"]) +
                     "</li>" for p, f in pend) + "</ul>")

    comm = (atlas.get("community") or {}).get("items") or []
    if comm:
        b.append(f'<h3 style="margin:28px 0 6px">Community contributions <span class="muted">({len(comm)})</span></h3>'
                 '<p class="sub small">Pull requests by outside contributors merged into these projects\' repositories '
                 '(found with a GitHub search, not entered by hand).</p><ul class="plain small">' + "".join(
                     f'<li>{ext(c["url"], c["repo"] + " #" + str(c["number"]))}: {e(c["title"])} '
                     f'<span class="muted">by @{e(c["author"])}, merged {e((c["merged"] or "")[:10])}</span></li>' for c in comm) + "</ul>")

    # findings per project chart
    projs = sorted(atlas["projects"], key=lambda p: (-len(p["findings"]), p["project"]))
    b.append('<h2 id="findings">Findings by project</h2><p class="sub">Every confirmed finding, coloured by where it stands upstream. '
             'Hover a segment for its count; the table below has the same numbers.</p>')
    b.append('<div class="card">' + legend() + '<div class="chartwrap">' +
             status_stack_chart([(p["project"], f'p/{p["project"]}.html', p["status_counts"]) for p in projs], 0) +
             "</div>")
    b.append('<details><summary>Table view</summary><div class="tbl"><table class="sortable"><thead><tr><th>project</th><th>kind</th>' +
             "".join(f'<th class="n">{e(STATUS_LABEL[s])}</th>' for s in STATUS_ORDER) + '<th class="n">total</th></tr></thead><tbody>')
    for p in projs:
        c = p["status_counts"]
        b.append(f'<tr><td><a href="p/{e(p["project"])}.html">{e(p["project"])}</a></td><td>{e(p["kind"])}</td>' +
                 "".join(f'<td class="n">{c[s]}</td>' for s in STATUS_ORDER) + f'<td class="n">{len(p["findings"])}</td></tr>')
    b.append("</tbody></table></div></details></div>")

    # leaderboard
    lb = atlas["leaderboard"]
    nlib = sum(g["n"] for g in lb)
    b.append(f'<h2 id="leaderboard">Leaderboard by ecosystem</h2><p class="sub">{nlib} scored library configurations from the '
             'conformance labs, grouped by language. A score is the share of a project’s test cases the library gets right; '
             'each project defines its own cases, so compare libraries <em>within</em> a project first (the project is named on every row). '
             'Each dot is one library; hover for details.</p>')
    for g in lb:
        top = g["rows"][:3]
        bot = [r for r in g["rows"][-3:] if r not in top]
        b.append(f'<section class="card eco" aria-labelledby="eco-{_slug(g["ecosystem"])}"><header><h3 id="eco-{_slug(g["ecosystem"])}">{e(g["ecosystem"])}</h3>'
                 f'<div class="kv"><span><b>{g["n"]}</b> libraries</span><span><b>{len(g["projects"])}</b> projects</span>'
                 f'<span>median <b>{pct(g["median"])}</b></span><span><b>{nint(g["n_cases"])}</b> cases</span></div></header>')
        b.append('<div class="chartwrap">' + dot_strip(g) + "</div>")
        b.append('<div class="small">Top: ' + ", ".join(
            f'{e(r["name"])} <span class="muted">({e(r["project"])}, {pct(r["score"])})</span>' for r in top) + "</div>")
        if bot:
            b.append('<div class="small">Lowest: ' + ", ".join(
                f'{e(r["name"])} <span class="muted">({e(r["project"])}, {pct(r["score"])})</span>' for r in reversed(bot)) + "</div>")
        b.append(f'<div class="small"><a href="leaderboard.html#eco-{_slug(g["ecosystem"])}">All {g["n"]} {e(g["ecosystem"])} libraries, ranked</a></div>')
        b.append("</section>")

    # projects
    b.append('<h2 id="projects">Projects</h2>')
    for kind, label in (("conformance", "Conformance labs"), ("data-audit", "Data audits")):
        ps = [p for p in atlas["projects"] if p["kind"] == kind]
        b.append(f'<h3 style="margin:20px 0 10px">{label} <span class="muted">({len(ps)})</span></h3><div class="grid2">')
        for p in ps:
            c = p["status_counts"]
            mr = "" if p["machine_readable"] and not p["n_not_machine_readable"] else \
                f'<div class="small nmr">{"not yet machine-readable" if not p["machine_readable"] else str(p["n_not_machine_readable"]) + " subjects not yet machine-readable"}</div>'
            b.append(f'<div class="card"><h3><a href="p/{e(p["project"])}.html">{e(p["project"])}</a></h3>'
                     f'<div class="kv"><span><b>{p["n_subjects"]}</b> subjects</span><span><b>{p["n_found"]}</b> found</span>'
                     f'<span><b>{c["fixed"]}</b> fixed</span></div>{mr}</div>')
        b.append("</div>")
    if atlas.get("not_adapted"):
        b.append('<details><summary>Related repositories not included</summary><ul class="plain small">' + "".join(
            f'<li>{e(x["repo"])}: {e(x["reason"])}</li>' for x in atlas["not_adapted"]) + "</ul></details>")
    return page(f"Correctness Atlas: {h['findings']} new bugs and data errors found, {h['fixed']} fixed upstream", desc, "\n".join(b), atlas,
                "index.html", 0)


def leaderboard_page(atlas):
    lb = atlas["leaderboard"]
    b = ['<h1>Leaderboard by ecosystem</h1>',
         f'<p class="lede">{sum(g["n"] for g in lb)} scored library configurations from the conformance labs, ranked within each language '
         'by score, then by number of cases. Scores are project-specific: hover a score for its definition, and compare rows from the same project first.</p>']
    b.append('<p class="small">' + " \u00b7 ".join(f'<a href="#eco-{_slug(g["ecosystem"])}">{e(g["ecosystem"])}</a> ({g["n"]})' for g in lb) + "</p>")
    for g in lb:
        b.append(f'<h2 id="eco-{_slug(g["ecosystem"])}">{e(g["ecosystem"])}</h2><div class="kv"><span><b>{g["n"]}</b> libraries</span>'
                 f'<span>median <b>{pct(g["median"])}</b></span><span><b>{g["perfect"]}</b> at 100%</span><span><b>{nint(g["n_cases"])}</b> cases</span></div>')
        b.append('<div class="card tbl" style="margin-top:10px"><table class="sortable"><thead><tr>'
                 '<th class="n">#</th><th>library</th><th>project</th><th class="n">score</th><th class="n">cases</th></tr></thead><tbody>')
        for i, r in enumerate(g["rows"], 1):
            b.append(f'<tr><td class="n">{i}</td><td>{e(r["name"])}</td><td><a href="p/{e(r["project"])}.html">{e(r["project"])}</a></td>'
                     f'<td class="n" data-v="{r["score"]}" title="{e(r["score_label"])}">{pct(r["score"])}</td>'
                     f'<td class="n" data-v="{r["n_cases"] or 0}">{nint(r["n_cases"])}</td></tr>')
        b.append("</tbody></table></div>")
    return page("Leaderboard by ecosystem \u00b7 Correctness Atlas",
                "Library correctness scores from the Correctness Atlas conformance labs, by language.", "\n".join(b), atlas,
                "leaderboard.html", 0)


def _slug(s):
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


def project_page(p, atlas):
    c = p["status_counts"]
    desc = f"{p['title']}: {p['n_subjects']} subjects, {p['n_found']} findings found by the project, {c['fixed']} fixed upstream."
    b = [f'<p class="small" style="margin-top:28px"><a href="../index.html#projects">All projects</a> · {e(p["kind"])}</p>',
         f'<h1>{md(p["title"])}</h1>']
    if p.get("summary_line"):
        b.append(f'<p class="lede">{md(p["summary_line"])}</p>')
    links = [ext(p["repo"], "Repository")] if p.get("repo") else []
    if p.get("pages"):
        links.append(ext(p["pages"], "Project site"))
    if p.get("doi"):
        links.append(ext(p["doi"], "DOI " + p["doi"].replace("https://doi.org/", "")))
    if p.get("version"):
        links.append(f'<span class="pill">v{e(p["version"])}</span>')
    b.append(f'<div class="links">{" ".join(links)}</div>')
    if not p["machine_readable"]:
        b.append(f'<div class="card" style="margin-top:20px"><p class="nmr">Not yet machine-readable: the adapter could not '
                 f'parse this project’s source files on this build ({e(p.get("error"))}).</p></div>')
    tiles = [(nint(p["n_subjects"]), "subjects"), (nint(p["n_scored"]), "with a score"),
             (nint(p["n_found"]), "found by this project"), (nint(c["fixed"]), "fixed upstream (verified)")]
    b.append('<div class="tiles">' + "".join(
        f'<div class="card tile"><div class="v">{v}</div><div class="l">{e(l)}</div></div>' for v, l in tiles) + "</div>")
    if p["findings"]:
        b.append('<div class="card">' + status_bar(c, f"{p['project']} findings by status") + "</div>")

    # subjects
    labels = sorted({s["score_label"] for s in p["subjects"] if s["score"] is not None and s["score_label"]})
    b.append(f'<h2 id="subjects">Subjects</h2>')
    if len(labels) == 1:
        b.append(f'<p class="sub small"><b>Score</b> = {e(labels[0])}.</p>')
    elif labels:
        b.append('<p class="sub small"><b>Scores</b> (hover a score for its definition): ' +
                 "; ".join(e(l) for l in labels) + ".</p>")
    if p["subjects"]:
        b.append('<div class="card tbl"><table class="sortable"><thead><tr><th>name</th><th class="hide-sm">ecosystem</th>'
                 '<th class="n">score</th><th class="n">cases</th><th class="hide-sm">notes</th></tr></thead><tbody>')
        for s in sorted(p["subjects"], key=lambda s: (s["score"] is None, -(s["score"] or 0), s["name"].lower())):
            if s["score"] is None:
                sc = f'<td class="n nmr" data-v="-1">{e("not yet machine-readable" if not s["machine_readable"] else "not scored")}</td>'
            else:
                sc = (f'<td class="n" data-v="{s["score"]}" title="{e(s["score_label"])}">{pct(s["score"])}'
                      f'<span class="bartrack" aria-hidden="true"><span style="width:{s["score"] * 100:.1f}%"></span></span></td>')
            b.append(f'<tr><td>{e(s["name"])}</td><td class="hide-sm">{e(s.get("ecosystem_display") or "")}</td>{sc}'
                     f'<td class="n" data-v="{s["n_cases"] if s["n_cases"] is not None else -1}">{nint(s["n_cases"])}</td>'
                     f'<td class="hide-sm small">{md(s.get("notes"))}</td></tr>')
        b.append("</tbody></table></div>")

    # findings
    b.append(f'<h2 id="findings">Findings</h2>')
    if p["findings"]:
        b.append('<div class="card tbl"><table class="sortable"><thead><tr><th>id</th><th>subject</th><th>finding</th>'
                 '<th class="hide-sm">severity</th><th>status</th><th>upstream</th></tr></thead><tbody>')
        for f in p["findings"]:
            ups = []
            for u in f["upstream"]:
                ups.append(f'{ext(u["url"], short_url(u["url"]))} <span class="muted small">{e(up_state(u))}</span>')
            if f.get("fix_evidence") and f["fix_evidence"].get("url") and f["fix_evidence"]["url"] not in f["upstream_urls"]:
                ups.append(ext(f["fix_evidence"]["url"], "fix: " + short_url(f["fix_evidence"]["url"])))
            ev = f' · {ext(f["evidence_url"], "evidence")}' if f.get("evidence_url") else ""
            b.append(f'<tr><td class="small">{e(f["id"])}</td><td>{e(f["subject"])}</td><td>{md(f["title"])}{ev}</td>'
                     f'<td class="hide-sm">{e(f.get("severity") or "")}</td>'
                     f'<td data-v="{STATUS_ORDER.index(f["status"])}">{chip(f["status"])}'
                     + (f'<div class="small muted">{e(f["fix_note"])}</div>' if f.get("fix_note") else "") + '</td>'
                     f'<td class="small">{"<br>".join(ups) or "<span class=muted>–</span>"}</td></tr>')
        b.append("</tbody></table></div>")
    else:
        b.append('<p class="muted">No findings recorded.</p>')
    if p.get("notes"):
        b.append('<h2 id="notes">Not counted</h2><p class="sub small">Items the project deliberately does not count as findings, '
                 'and reporting channels without a public URL.</p><ul class="plain small">' +
                 "".join(f"<li>{md(n)}</li>" for n in p["notes"]) + "</ul>")
    b.append('<h2 id="sources">Source files</h2><ul class="src">' + "".join(
        f'<li>{ext(u)}</li>' for u in p["generated_from"]) + "</ul>")
    return page(f"{p['project']} · Correctness Atlas", desc, "\n".join(b), atlas, f"p/{p['project']}.html", 1)


def methods_page(atlas):
    h = atlas["headline"]
    b = ['<h1>How these numbers are made</h1>',
         '<p class="lede">Nothing on this site is typed by hand. A generator runs one adapter per project; each adapter reads '
         'the project’s committed result files from its public GitHub repository and returns subjects (libraries, datasets, '
         'sources) with scores, and findings with their upstream reports. The generator then asks the GitHub API for the live '
         'state of every linked issue and pull request, and writes <a href="data/atlas.json">atlas.json</a>. Every page is rendered from that file.</p>',
         '<h2>Status of a finding</h2><ul class="plain">']
    for s in STATUS_ORDER:
        b.append(f'<li>{chip(s)} {e(atlas["status_rules"][s])}.</li>')
    b.append(f'</ul><p class="small">Every finding also has an origin from the project’s own labels: <b>ours</b> (first found by the project; '
             f'{h["findings"]} findings, the “found” count), <b>prior</b> (already reported upstream before the project rediscovered it, '
             f'or fixed upstream before the audit; {h["prior_known"]}, of which {h["prior_since_fixed"]} have since been fixed by others) and '
             f'<b>documented</b> (documented or by-design behaviour; {h["documented"]}). Only <b>ours</b> counts as found or fixed. '
             f'{h["fix_unverified"]} of our findings have a fix recorded by the project that upstream state does not yet confirm; they stay “reported”.</p>')
    b.append('<p class="small">A comment on someone else’s issue never counts as evidence of a fix. '
             f'On this build {h["github_urls_resolved"]} of {h["github_urls"]} linked GitHub issue and PR URLs returned a live state.</p>')
    b.append('<h3 style="margin-top:20px">Evidence behind the fixed count</h3><table><thead><tr><th>evidence</th><th class="n">findings</th></tr></thead><tbody>' +
             "".join(f'<tr><td>{e(k)}</td><td class="n">{v}</td></tr>' for k, v in sorted(h["fix_evidence_kinds"].items(), key=lambda kv: -kv[1])) +
             "</tbody></table>")
    b.append('<h2>Scores</h2><p class="sub">A score is always between 0 and 1 and means exactly what its definition says. '
             'Definitions differ between projects, so a score is comparable only within one project. The leaderboard groups '
             'conformance-lab libraries by language and excludes reference implementations and unscored subjects.</p>')
    if h["not_machine_readable_projects"] or h["not_machine_readable_subjects"]:
        b.append(f'<p class="small">Not yet machine-readable on this build: {len(h["not_machine_readable_projects"])} projects'
                 f' and {h["not_machine_readable_subjects"]} subjects. These are listed without a score rather than with an estimated one.</p>')
    b.append('<h2>Every source file used</h2>')
    for p in atlas["projects"]:
        labels = sorted({s["score_label"] for s in p["subjects"] if s["score_label"]})
        b.append(f'<section class="card" style="margin:12px 0"><h3><a href="p/{e(p["project"])}.html">{e(p["project"])}</a> '
                 f'<span class="muted small">adapter <code>{e(p.get("adapter"))}</code></span></h3>')
        if labels:
            b.append('<p class="small"><b>Score:</b> ' + "; ".join(e(l) for l in labels) + "</p>")
        b.append(f'<details><summary>{len(p["generated_from"])} files read</summary><ul class="src">' +
                 "".join(f"<li>{ext(u)}</li>" for u in p["generated_from"]) + "</ul></details></section>")
    b.append('<h2>Rebuild it yourself</h2><p>Clone the repository and run <code>GITHUB_TOKEN=… python3 generator/build.py</code>. '
             'The output lands in <code>site/</code>. A weekly GitHub Actions job does the same and publishes the result.</p>')
    return page("How these numbers are made · Correctness Atlas",
                "Methods and every source file behind the Correctness Atlas.", "\n".join(b), atlas, "methods.html", 0)


def write_site(atlas, out):
    os.makedirs(os.path.join(out, "p"), exist_ok=True)
    with open(os.path.join(out, "index.html"), "w") as fh:
        fh.write(index_page(atlas))
    with open(os.path.join(out, "leaderboard.html"), "w") as fh:
        fh.write(leaderboard_page(atlas))
    with open(os.path.join(out, "methods.html"), "w") as fh:
        fh.write(methods_page(atlas))
    keep = set()
    for p in atlas["projects"]:
        fn = f"{p['project']}.html"
        keep.add(fn)
        with open(os.path.join(out, "p", fn), "w") as fh:
            fh.write(project_page(p, atlas))
    for fn in os.listdir(os.path.join(out, "p")):
        if fn not in keep:
            os.remove(os.path.join(out, "p", fn))
    with open(os.path.join(out, ".nojekyll"), "w") as fh:
        fh.write("")
