# DATA-002-S0 review bundle

**Task**: free per-match data feasibility, the follow-up to DATA-001's PARTIAL GO.
**Verdict**: **PARTIAL GO** -- the data chain works end to end, but position-specific
pair counts are sparse (median facing pair needs 41 weeks to reach n=30).
**Not an acceptance**: the product repo `main` is untouched; no accepted tag exists for this task.

Product repo: `iwang/DotaBpAssistant`, branch `task/DATA-002-S0` = `7e36166` (baseline `main` = `c659a9b`).

## Start here

| File | What it settles |
|---|---|
| `REVIEW-NOTES.md` | what to check, in what order, and what this round does *not* answer |
| `evidence/quota.txt` | free-tier ceilings, and the measured absence of 429 |
| `evidence/volume.txt` | weekly Immortal volume, the falling trend, the one-week parse lag |
| `evidence/harvest-yield.txt` | rows per request, dedupe, usable share, field presence |
| `evidence/lane-semantics.txt` | **the decisive one**: lane is faction-relative, verified per player |
| `evidence/pair-sparsity.txt` | how long n>=30 takes, and the model's stated assumptions |
| `evidence/capacity.txt` | is the quota enough, and what actually binds |
| `evidence/denied.txt` | batch-by-id is denied on the free token |
| `evidence/claims-and-limits.txt` | every section's proves / does-not-prove, and the limitations verbatim |
| `reports/report.json` | machine report, `schema_version=1`, bound to `7e36166` |
| `reports/tests.json` | 61 offline assertions, same commit, `worktree_dirty=false` |
| `reports/tests-run.txt` | the run itself, captured |
| `samples/` | 99 raw responses, one per probe |
| `changes-source.patch` | `c659a9b..7e36166`: tools, docs, README, gitignore (the part that needs reading) |
| `samples-blob-shas.txt` | git blob id of each sample, so sample integrity ties to the commit without a 4.9 MB patch |

All paths below are absolute and pinned to the tag `data-002-s0`; nothing points at `main`.

## Pinned paths

- [INDEX.md](https://raw.githubusercontent.com/ForeverR10/iwangtest/data-002-s0/DATA-002-S0/INDEX.md)
- [browse the directory](https://github.com/ForeverR10/iwangtest/tree/data-002-s0/DATA-002-S0)
- [REVIEW-NOTES.md](https://raw.githubusercontent.com/ForeverR10/iwangtest/data-002-s0/DATA-002-S0/REVIEW-NOTES.md)
- [evidence/quota.txt](https://raw.githubusercontent.com/ForeverR10/iwangtest/data-002-s0/DATA-002-S0/evidence/quota.txt)
- [evidence/volume.txt](https://raw.githubusercontent.com/ForeverR10/iwangtest/data-002-s0/DATA-002-S0/evidence/volume.txt)
- [evidence/harvest-yield.txt](https://raw.githubusercontent.com/ForeverR10/iwangtest/data-002-s0/DATA-002-S0/evidence/harvest-yield.txt)
- [evidence/lane-semantics.txt](https://raw.githubusercontent.com/ForeverR10/iwangtest/data-002-s0/DATA-002-S0/evidence/lane-semantics.txt)
- [evidence/pair-sparsity.txt](https://raw.githubusercontent.com/ForeverR10/iwangtest/data-002-s0/DATA-002-S0/evidence/pair-sparsity.txt)
- [evidence/capacity.txt](https://raw.githubusercontent.com/ForeverR10/iwangtest/data-002-s0/DATA-002-S0/evidence/capacity.txt)
- [evidence/denied.txt](https://raw.githubusercontent.com/ForeverR10/iwangtest/data-002-s0/DATA-002-S0/evidence/denied.txt)
- [evidence/claims-and-limits.txt](https://raw.githubusercontent.com/ForeverR10/iwangtest/data-002-s0/DATA-002-S0/evidence/claims-and-limits.txt)
- [reports/report.json](https://raw.githubusercontent.com/ForeverR10/iwangtest/data-002-s0/DATA-002-S0/reports/report.json)
- [reports/tests.json](https://raw.githubusercontent.com/ForeverR10/iwangtest/data-002-s0/DATA-002-S0/reports/tests.json)
- [reports/tests-run.txt](https://raw.githubusercontent.com/ForeverR10/iwangtest/data-002-s0/DATA-002-S0/reports/tests-run.txt)
- [changes-source.patch](https://raw.githubusercontent.com/ForeverR10/iwangtest/data-002-s0/DATA-002-S0/changes-source.patch)
- [samples-blob-shas.txt](https://raw.githubusercontent.com/ForeverR10/iwangtest/data-002-s0/DATA-002-S0/samples-blob-shas.txt)

## Reproduce without a token

```bash
python tools/s0_report.py        # rebuilds reports/report.json from samples/
python tools/test_s0.py          # 61 assertions, offline
```

`s0_report.py` reads only `samples/`, so the same samples must regenerate the same
document apart from `commit` and `generated_at`. Several cases in `test_s0.py`
recompute a number from samples and then compare it with the report, rather than
trusting the report's own figure.

## Numbers a reader should be able to quote back

| Quantity | Value | Where |
|---|---|---|
| free tier | 8/s, 150/min, 1500/h, 15000/day | `evidence/quota.txt` |
| 429 observed | none, sequential or concurrent | `evidence/quota.txt` |
| Immortal matches, settled week | 98,878 | `evidence/volume.txt` |
| positional aggregate coverage, newest week | 67.3% vs 99.8% settled | `evidence/volume.txt` |
| leaderboard seeds readable | 27/40 | `evidence/harvest-yield.txt` |
| rows per request (cap) | 100 | `evidence/harvest-yield.txt` |
| unique matches from 18 requests | 1,442 | `evidence/harvest-yield.txt` |
| usable (ranked + Immortal + parsed) | 365 (25.3%) | `evidence/harvest-yield.txt` |
| all ten positions / all ten lanes | 83.8% / 89.9% | `evidence/harvest-yield.txt` |
| facing pairs at n>=30 in 12 weeks | 26.1% | `evidence/pair-sparsity.txt` |
| median weeks for one facing pair to reach 30 | 41.3 | `evidence/pair-sparsity.txt` |

## Three traps this bundle documents

1. `lane` is faction-relative. Same-label pairing matches radiant safe lane against
   dire safe lane -- opposite ends of the map -- and still yields 2v2, so the error
   is invisible in counts and visible only as wrong heroes.
2. `lobbyType`, not `gameMode`, separates ranked from practice: 451 practice rows
   also carry `gameMode=ALL_PICK_RANKED`.
3. Positional aggregates lag one week behind the total (67.3% vs 99.8%),
   so positional statistics read from the newest week lose about a third of the volume.

## Name mapping

The repo keeps the analysis document under its Chinese filename; the bundle uses an
ASCII path so `unzip` and `sha256sum -c` behave the same on every machine:

| Bundle path | Product repo path |
|---|---|
| `docs/DATA-002-S0-feasibility.md` | `poc/POC-DATA-002-S0/docs/DATA-002-S0-逐场数据可行性.md` |

Both are byte-identical copies; the patch carries the repo path.

## Known gaps, stated rather than buried

- **Terms of service were not obtained.** `stratz.com/api` and `/terms` both return
  403 from this network (Cloudflare). Caching duration, redistribution (including
  pushing aggregates into a QQ group), and the boundary of personal non-commercial
  use remain unverified. This is the one thing the task asked for that this round
  could not deliver.
- The lane rule rests on 3 matches x 10 players. It is consistent and cross-sourced,
  but it is a seed for a regression set, not a regression set.
- Seeds are the top 10 of each division, so the readable share and the pick
  distribution are biased toward the top of the ladder.
- Pair counts come from a model whose hero-pick independence assumption overestimates
  anti-correlated counters. The published numbers are optimistic.
- No long crawl was run; the coverage figures are a model over measured inputs.
