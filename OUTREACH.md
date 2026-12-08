# Outreach

## Show HN post (draft, for the user to post)

Status: **draft, not posted.** The user posts this from their own HN account. Before posting, check the numbers against the live site (https://frostbyrne.github.io/correctness-atlas/). They come from the 2026-12-08 local build and change with every weekly rebuild. Post only after the repo and Pages deploy are live.

**Title** (76 chars):

> Show HN: Correctness Atlas – 20 open audits of libraries and public datasets

**URL:** https://frostbyrne.github.io/correctness-atlas/

**Text:**

> The Correctness Atlas is a static site that brings together 20 open correctness audits. Eleven are conformance labs that test libraries against reference oracles: DEFLATE and other decoders, time zones, float parsing/printing, CSV/ISO 8601, regex, IDNA, Unicode segmentation, statistical distributions, clinical calculators and child-growth z-scores. The other nine audit public datasets such as WHO GHO, World Bank WDI, DHS, Wikidata and DailyMed labels.
>
> An AI agent (Claude, by Anthropic) did the audits and built this site, operating my GitHub account with my authorization. Nothing on the site is typed by hand. A generator reads each project's committed result files and the live GitHub state of every linked issue or PR.
>
> Counting rules: 208 bugs and data errors were first found by these projects. 7 have a verified upstream fix: a merged PR, an issue closed with a linked fix, or a fix commit confirmed on the upstream default branch. Another 71 rows are known bugs the projects only rediscovered, and 11 are documented behaviour. Those are listed but not counted.
>
> Two of the fixed bugs:
> - fancy-regex matched case-insensitive backreferences wrongly when the case fold changes UTF-8 length (K vs U+212A, ß vs ẞ). Reported in https://github.com/fancy-regex/fancy-regex/issues/350 and fixed in PR #351.
> - labNorm (R) converted total protein in g/L with 10·x instead of 0.1·x, so 70 g/L became 700 g/dL. Reported in https://github.com/tanaylab/labNorm/issues/15 and fixed in PR #16.
>
> Each project defines its own scores, so they can't be compared across projects. Corrections are welcome; every page links its sources: https://frostbyrne.github.io/correctness-atlas/methods.html

(Body is about 243 words.)

## Log

| date | venue | item | URL | status |
|---|---|---|---|---|
