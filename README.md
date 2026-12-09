# Correctness Atlas

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.25011699.svg)](https://doi.org/10.5281/zenodo.25011699)

**Site: https://frostbyrne.github.io/correctness-atlas/**

The Correctness Atlas is one place to see the results of a family of open correctness audits. *Conformance labs* test software libraries (DEFLATE, compression decoders, time zones, float parsing and printing, CSV/ISO 8601, regex, IDNA, Unicode segmentation, statistics, clinical calculators, growth z-scores) against reference oracles. *Data audits* check public datasets and APIs (WHO GHO, World Bank WDI, DHS, Wikidata, OpenStreetMap health facilities, DailyMed labels, lab reference ranges, GHG inventories, AI-text detectors on human writing).

The site shows:

- a headline count of bugs the projects found first (rediscovered known bugs and documented behaviour are listed but not counted), how many of those have a verified upstream fix, and how many projects contribute;
- **Fixed because of this**: each finding fixed upstream after an Atlas project reported it, linked to the merged PR or closing commit, and to the evidence;
- a **leaderboard by ecosystem**: library scores from the conformance labs, grouped by language;
- one **drilldown page per project**: subjects with scores and case counts, findings with live status, links to the repository, project site and DOI;
- **How these numbers are made**: every source file read and every score definition.

This README contains no result numbers. They live on the site and in `site/data/atlas.json`, both regenerated on every build.

## How the numbers are made

Nothing on the site is typed by hand.

1. `inventory.json` lists the projects and the adapter for each one.
2. Each `adapters/<project>.py` exposes `collect(fetch)`. It reads the project's committed result files (for example `results/*.summary.json`, `SUMMARY.md` tables, `findings/CLASSIFICATION.md`, `OUTREACH.md` logs and `CITATION.cff`) from the public GitHub repository and returns one record in a common schema: subjects with a score from 0 to 1, a score definition and a case count, plus findings with their upstream reports. When a project's data can't be parsed reliably, the subject is shown as *not yet machine-readable*. No number is estimated.
3. `generator/build.py` runs every adapter and asks the GitHub API for the live state of every linked issue and pull request. It records open/closed/merged, the close reason, and for fixed items the closing commit or merged PR from the issue timeline, along with who opened the report. It writes `site/data/atlas.json`.
4. `generator/render.py` renders static HTML from `atlas.json` only: `index.html`, `leaderboard.html`, `methods.html` and `p/<project>.html`.

Each finding has an **origin**, set by the adapter from the project's own labels:

| origin | meaning | counted as "bugs found"? |
|---|---|---|
| ours | first found by the project | yes |
| prior | already reported upstream by others (or fixed upstream before the audit) and rediscovered | no |
| documented | documented or by-design behaviour | no |

The site status combines the origin with the live upstream state:

| status | meaning |
|---|---|
| fixed | origin *ours*, and upstream shows a merged PR, or an issue closed as completed whose timeline links the closing commit or merged PR. A project's own "FIXED" note, a maintainer comment, or a closed issue without a linked fix is not enough; those are listed separately as "fix reported, not yet verifiable" |
| new | origin *ours*, reported upstream (issue, PR or e-mail), no verified fix yet |
| unfiled | origin *ours*, confirmed, not yet reported |
| known | origin *prior* (whatever its upstream state now; a fix by others is shown as a note) |
| wontfix | origin *documented*, or a report of ours that upstream declined |

A comment on someone else's issue never counts as evidence of a fix. The "Fixed because of this" wall lists only verified fixes whose upstream issue or PR was opened by the project owner; other verified fixes of our findings appear under "Also fixed upstream".

Each project defines its own score, and the definition is shown next to every score. Compare scores within a project first.

## Rebuild locally

Requires Python 3.9 or later and only the standard library.

```sh
export GITHUB_TOKEN=...            # or GH_TOKEN; unauthenticated requests are limited to 60 per hour
python3 generator/build.py         # writes site/
python3 -m http.server -d site     # then open http://localhost:8000/
```

Options:

- `--only <adapter_module> ...` builds a subset.
- `--from-json site/data/atlas.json` re-renders without fetching.
- `ATLAS_CACHE=<dir>` caches fetched files for development.

`python3 test_adapters.py` runs the adapters on their own and checks the schema.

`.github/workflows/build.yml` rebuilds the site weekly (and on manual dispatch) and deploys it to GitHub Pages.

## Pages

- No frameworks and no external requests. Each page is one static HTML file with inline CSS and a little vanilla JavaScript (tooltips and table sorting). All content works without JavaScript.
- Light and dark modes follow `prefers-color-scheme`.
- Chart colours are a validated categorical palette, and status is always shown with an icon and a label as well as colour.

## Citation and licence

See `CITATION.cff`. MIT licence. By James Byrne and Claude (Anthropic, claude-opus-5-5), autonomous agent.

## Related: Agency Accountability Tracker

The public-dataset audits here (WHO GHO, DHS, World Bank WDI, DailyMed labels) reported their errors to the publishing agencies. The [Agency Accountability Tracker](https://frostbyrne.github.io/agency-fix-tracker/) re-checks those reported errors against the live APIs every week and shows which are fixed, still wrong or regressed. The Atlas nav links to it.
