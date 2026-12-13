# DATA-003-S0 review bundle

**Task**: decide what the free data can support for position-level Counter / Synergy, and
build the model that proves the boundary instead of asserting it.

**Verdict**: awaiting code review. This is **not an acceptance**: product `main` is
untouched (`c659a9b`), no `accepted` tag exists for DATA-003, and nothing is merged.

Product repo: `iwang/DotaBpAssistant`, branch `task/DATA-003` = `e46dbc6`
(parent `0cf85f1`; `main` = `c659a9b`).

## Bundle revision

rev 2, 2026-12-13. rev 1 (`7aa7028`) shipped a `changes.patch` generated from `b01978d`
while `tools/pairs_model.py` already carried the review-bundle path resolution committed
afterwards, so the patch could not rebuild the file it shipped with. That commit
(`e46dbc6`) is included here and `git apply --reverse --check changes.patch` now
reproduces `HEAD` exactly. No number, test result or conclusion changed.

rev 1 is superseded in place; this bundle has not been accepted, so it is still the same
delivery, corrected.

## What is in here

| Path | What it is |
|---|---|
| `REVIEW-NOTES.md` | the three questions from the review, answered from the code, plus four defects this round found and fixed |
| `POC-README.md` | byte copy of `poc/POC-DATA-003/README.md` -- statistical definitions, projection definitions, limits |
| `tools/pairs_model.py` | observation building, the two pair keys, Beta posteriors, credibility tiers, projection |
| `tools/pairs_cli.py` | CLI and the three output files |
| `tools/test_pairs.py` | 20 cases: statistics, keys, projection, contract |
| `tools/recheck.py` | recomputes all 64 figures `POC-README.md` quotes, and fails if a quoted example row is absent from the data |
| `out/summary.json` | observed and projected kept in separate nodes, each row carrying its `basis` |
| `out/pairs-observed.csv` | 1,125 pairs with n >= 2: raw, prior, shrunk, interval, tier, current-patch posterior |
| `out/coverage.csv` | 2,375 projected rows: 5 shares x 5 horizons x 5 floors x 19 position combinations |
| `changes.patch` | the full diff against `0cf85f1` (8 files, +6,185); reverse-applies cleanly against `HEAD` |
| `cli-output.txt` | what the CLI actually prints |
| `test-output.txt` | `test_pairs.py` 20/20 and `recheck.py` 64/64, as run in this directory |
| `s0/tools`, `s0/samples` | the DATA-002 modules and the 108 sample files this bundle reads, copied so the bundle runs without the private repo |

## How to reproduce

From this directory, no arguments and no network:

```bash
python tools/pairs_cli.py --out out     # 4 lines, then "wrote out, coverage rows 2375, observed pairs written 1125"
python tools/test_pairs.py              # 20/20 passed
python tools/recheck.py                 # 64/64 figures recomputed from the shipped files
```

`out/` is byte-identical to the copy in the product repo (checked before publishing), so
"run it yourself and diff" is a real check, not a courtesy.

## The answer did not change

Counter pairs usable from observations: **0**. Synergy pairs usable from observations:
**0**. Every one of the 7,341 observed pairs is `insufficient`. The current patch (192)
holds 70 of the 303 matches and at most 2 facing / 4 same-team observations per pair.

The projection (s=0.85, 12 weeks, n>=30) says 19.2% of facing pairs and 26.2% of synergy
pairs would reach the floor. That is a plan, not evidence, and it is labelled as such in
the CLI, in `summary.json`, and in every row of `coverage.csv`.

## Limits, unchanged

Team win is the outcome, not a lane result. The 303 matches are a leaderboard-seed draw,
which DATA-002 measured is not representative. The projection assumes independent picks.
`s` is an assumption. The current-patch label is a calendar argument. The 12-week horizon
is longer than a patch cycle. STRATZ's terms were never obtained (403 from this network),
so caching and redistribution remain unverified.
