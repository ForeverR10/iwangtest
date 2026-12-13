# DATA-002-S0-R1 review bundle

**Task**: fix the statistical boundary of S0's position-level sample-size model.
**Verdict**: **PARTIAL GO**.
**Not an acceptance**: product `main` is untouched, no accepted tag exists for DATA-002.

Product repo: `iwang/DotaBpAssistant`, branch `task/DATA-002-S0` = `0cf85f1`
(this round's parent is S0 at `7e36166`, `main` = `c659a9b`).

## What this round changes

S0 asked "how many Immortal matches are there per week" and multiplied that by a
pick probability drawn from a leaderboard-seed sample. R1 splits that into three
questions and answers them separately:

1. **How much of the bracket is the target mode** -- measurable, and measured:
   95,940 matches/week, 97.03% of the bracket.
2. **How much of that is ranked** -- *not* measurable: no field in `HeroStatsQuery`
   takes a lobby argument. It is now a swept parameter, not an assumption of 1.0.
3. **How strong is the pick distribution** -- no longer taken from the sample,
   because the sample fails a representativeness test.

| File | What it settles |
|---|---|
| `evidence/denominator.txt` | the two measurable stages, the missing third, and the lobby mix |
| `evidence/version.txt` | current patch is 192/7.42a; 70 readable sample matches; 0 aggregate rows |
| `evidence/lane-capability.txt` | L1 vs L2 vs L3, and why the statistic is renamed |
| `evidence/representativeness.txt` | TV distance vs a same-size noise band, and effective clusters |
| `evidence/pair-sufficiency.txt` | the sensitivity table and how to read its two halves |
| `evidence/s0-correction.txt` | the hero-universe bug and where the 41.3 weeks came from |
| `evidence/questions.txt` | the five required answers, verbatim |
| `evidence/mutation-probes.txt` | 7 probes showing the assertions bite, and only where intended |
| `evidence/claims-and-limits.txt` | every section's proves / does-not-prove, limitations verbatim |
| `reports/report.json` | machine report, `schema_version=1`, bound to `0cf85f1` |
| `reports/tests.json` | 81 offline assertions, same commit, `worktree_dirty=false` |
| `reports/probe-matrix.json` | the mutation results in machine form |
| `samples/` | 108 raw responses: the 99 S0 ones (unchanged) plus 9 new R1 ones |
| `changes-source.patch` | `7e36166..0cf85f1`: the six files that actually changed |
| `samples-blob-shas.txt` | blob id of every sample, so integrity ties to the commit |
| `build/bundle-builder.py` | the script that produced this bundle, `audit_index()` included |
| `build/audit-selftest.py` | ten corruptions of this INDEX, each of which the audit must catch |

## Pinned paths

- [INDEX.md](https://raw.githubusercontent.com/ForeverR10/iwangtest/data-002-s0-r1-fix-009/DATA-002-S0-R1/INDEX.md)
- [browse the directory](https://github.com/ForeverR10/iwangtest/tree/data-002-s0-r1-fix-009/DATA-002-S0-R1)
- [REVIEW-NOTES.md](https://raw.githubusercontent.com/ForeverR10/iwangtest/data-002-s0-r1-fix-009/DATA-002-S0-R1/REVIEW-NOTES.md)
- [evidence/denominator.txt](https://raw.githubusercontent.com/ForeverR10/iwangtest/data-002-s0-r1-fix-009/DATA-002-S0-R1/evidence/denominator.txt)
- [evidence/version.txt](https://raw.githubusercontent.com/ForeverR10/iwangtest/data-002-s0-r1-fix-009/DATA-002-S0-R1/evidence/version.txt)
- [evidence/lane-capability.txt](https://raw.githubusercontent.com/ForeverR10/iwangtest/data-002-s0-r1-fix-009/DATA-002-S0-R1/evidence/lane-capability.txt)
- [evidence/representativeness.txt](https://raw.githubusercontent.com/ForeverR10/iwangtest/data-002-s0-r1-fix-009/DATA-002-S0-R1/evidence/representativeness.txt)
- [evidence/pair-sufficiency.txt](https://raw.githubusercontent.com/ForeverR10/iwangtest/data-002-s0-r1-fix-009/DATA-002-S0-R1/evidence/pair-sufficiency.txt)
- [evidence/s0-correction.txt](https://raw.githubusercontent.com/ForeverR10/iwangtest/data-002-s0-r1-fix-009/DATA-002-S0-R1/evidence/s0-correction.txt)
- [evidence/questions.txt](https://raw.githubusercontent.com/ForeverR10/iwangtest/data-002-s0-r1-fix-009/DATA-002-S0-R1/evidence/questions.txt)
- [evidence/mutation-probes.txt](https://raw.githubusercontent.com/ForeverR10/iwangtest/data-002-s0-r1-fix-009/DATA-002-S0-R1/evidence/mutation-probes.txt)
- [evidence/claims-and-limits.txt](https://raw.githubusercontent.com/ForeverR10/iwangtest/data-002-s0-r1-fix-009/DATA-002-S0-R1/evidence/claims-and-limits.txt)
- [reports/report.json](https://raw.githubusercontent.com/ForeverR10/iwangtest/data-002-s0-r1-fix-009/DATA-002-S0-R1/reports/report.json)
- [reports/tests.json](https://raw.githubusercontent.com/ForeverR10/iwangtest/data-002-s0-r1-fix-009/DATA-002-S0-R1/reports/tests.json)
- [reports/tests-run.txt](https://raw.githubusercontent.com/ForeverR10/iwangtest/data-002-s0-r1-fix-009/DATA-002-S0-R1/reports/tests-run.txt)
- [reports/probe-matrix.json](https://raw.githubusercontent.com/ForeverR10/iwangtest/data-002-s0-r1-fix-009/DATA-002-S0-R1/reports/probe-matrix.json)
- [changes-source.patch](https://raw.githubusercontent.com/ForeverR10/iwangtest/data-002-s0-r1-fix-009/DATA-002-S0-R1/changes-source.patch)
- [samples-blob-shas.txt](https://raw.githubusercontent.com/ForeverR10/iwangtest/data-002-s0-r1-fix-009/DATA-002-S0-R1/samples-blob-shas.txt)

## Reproduce without a token

Run these inside `poc/POC-DATA-002-S0` of the product repo (the bundle carries copies for reading):

```bash
python tools/r1_report.py             # rebuilds reports/report.json from samples/
python tools/test_r1.py               # 81 assertions, offline
python tools/probe_r1_mutations.py    # 7 mutations against the report, then restores it
python tools/test_s0.py               # S0's 61 must still pass
```

If this bundle is all you have, the same commands work from `DATA-002-S0-R1/` once you have run
`tools/s0_report.py` first -- but read the last section of `README.md` before you do. Two
assertions read git state and cannot pass outside the product repo, and a third inherits S0's
two, so the bundle yields 78/81 and 59/61 rather than 81/81 and 61/61. That is a
path artefact, not a regression, and no assertion was relaxed to make the bundle look green. The
evidence that the authoring checkout was clean is the shipped `reports/report.json`: its `commit`
and `worktree_dirty` fields, protected by `CHECKSUMS.sha256`.

## Numbers a reader should be able to quote back

| Quantity | Value | Where |
|---|---|---|
| Immortal bracket, settled week | 98,878 matches/week | `evidence/denominator.txt` |
| of which gameMode All Pick Ranked | 95,940 matches/week (97.03%) | `evidence/denominator.txt` |
| of which lobbyType RANKED | **not measurable** | `evidence/denominator.txt` |
| sample's ranked share inside All Pick Ranked | 85.0%, biased upward | `evidence/denominator.txt` |
| current patch | 192 = 7.42a | `evidence/version.txt` |
| sample matches on current patch | 70 (1.09 obs per hero-position cell) | `evidence/version.txt` |
| aggregate rows for current patch | 0 | `evidence/version.txt` |
| sample representativeness | TV 0.23-0.31 vs noise 0.13-0.16 | `evidence/representativeness.txt` |
| effective independent clusters | 6.1 behind 303 matches | `evidence/representativeness.txt` |
| facing pairs at n>=30, 12 weeks, s=0.85 | 19.2% of pairs | `evidence/pair-sufficiency.txt` |
| facing observations covered, 12 weeks, s=0.85 | 94.9% | `evidence/pair-sufficiency.txt` |
| weeks to cover 50/80/90/95% of observations | 1/3/6/16 | `evidence/pair-sufficiency.txt` |
| S0's published median / p90 | 41.3 / 543.2 weeks | `evidence/s0-correction.txt` |
| the Laplace prior's own implied figure | 545 weeks | `evidence/s0-correction.txt` |

Every value above equals, byte for byte, a string recomputed from `reports/report.json` at
build time -- not "contains", equals. So does every `Where` pointer, and each one must name a
file the bundle actually ships: a row that points at the wrong evidence file is a number a
reader cannot check, and leaving that column out of the comparison was a gap in the previous
cut. Outside this table every digit is attributed **where it stands**, not merely somewhere:
an inline-code span that is a name by construction -- a declared git object id, a file that
resolves inside this bundle, or a declared string with a pinned count -- a prose line whose
digit slots it fills from the report, or a constant whose occurrence count is pinned. A number
that exists somewhere allowed does not pass, and neither does a span that merely looks like a
name: one earlier cut accepted any run of letters, digits, dots and slashes as a "path", and
the next accepted any run of hex characters as a commit, so in both cases a digit could leave
the ledger inside something that only resembled a name. Every git id printed here is declared
with the object it names and the number of times it appears, and the build resolves each one
through `git rev-parse --verify` before anything is written. Resolving is not identifying: a
commit can exist and still be the wrong one, so the S0 id is pinned in full, checked against
the commit the shipped S0 bundle records for itself -- and that record has to match the digest
in the bundle's own `CHECKSUMS.sha256` -- and required to be an ancestor of the branch head,
which is what makes the patch range the range from S0 to this branch rather than any two
objects that happen to exist. Nor is the check skipped for the
paragraphs under this table: only the table's own lines are exempt, because a figure added to
the prose that follows it is a claim in exactly the way a cell is.
`evidence/index-number-audit.txt` shows each of those decisions with the value it was checked
against, and `build/audit-selftest.py` runs nineteen deliberate corruptions of this file -- a
scaled cell, a swapped `Where` pointer (it names the wrong but existing evidence file), a
`Where` cell with digits appended, an extra row, a duplicated row, a missing row, a changed
label, an altered and a repeated prose value, a number hidden in inline code, three spans that
only look like names (a file-shaped string that does not exist, a bare path-shaped string, an
identifier), a figure added to the paragraphs under this table, a hex string that names no
object, a repeated constant, a repeated declared name, a repeated commit id, an orphaned
rule -- and requires each to be caught by the check meant to catch it. The build stops before
it writes `CHECKSUMS.sha256` if the audit or that self-test fails, so this bundle cannot ship a
number it did not account for. No value in this table is typed by hand, and the script that
does the checking ships as `build/bundle-builder.py`, copied from the running file before the
checksums were computed.

## The three findings that should survive this round

1. `players.lane` is **faction-relative**. A same-label join pairs radiant safe lane with
   dire safe lane -- opposite ends of the map -- and still produces 2v2 per lane, so the
   error is invisible in counts and visible only as wrong heroes.
2. `laneReport` is creep counts and the lane outcomes are faction-level. Real per-player
   laning has **no field**; only same-lane enemy combinations are computable.
3. Even at ~96k ranked All Pick matches a week, position-level hero pairs are sparse at
   the tail. Volume is not the constraint; how often a pair is drafted is. Anything an
   aggregator ships must carry a minimum-sample rule, and the rule decides which pairs
   exist rather than merely filtering them.

## Known gaps, stated rather than buried

- **The ranked share is unmeasured.** No aggregate field accepts a lobby filter, so the
  whole table scales with a number this API does not expose. The sweep is the honest
  answer, and it is why the verdict is PARTIAL GO rather than GO.
- **Independence is still assumed.** Anti-correlated counter pairs are still
  overestimated, so the observation-coverage column is an upper bound.
- **Patch churn.** 90% observation coverage lands around one patch cycle; a new patch
  resets the distribution, so a live aggregator re-learns continuously rather than
  converging.
- **Terms of service still not obtained.** `stratz.com/api` and `/terms` return 403 from
  this network. Caching, redistribution and the non-commercial boundary remain unverified.
- **The current-patch mapping is a calendar argument**, not a version-attributed
  measurement: the aggregates carry no rows for patch 192.

## Name mapping

| Bundle path | Product repo path |
|---|---|
| `docs/DATA-002-S0-R1-boundaries.md` | `poc/POC-DATA-002-S0/docs/DATA-002-S0-R1-统计边界修正.md` |

Byte-identical copies; the patch carries the repo path.
