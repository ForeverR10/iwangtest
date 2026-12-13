# Review notes -- DATA-003-S0

Answers to the three points raised in the review, then the four defects this round
found on its own. Everything below is checkable against `out/` with `tools/recheck.py`,
which recomputes each quoted figure from the shipped files.

## 1. The 52.8%: right number, wrong context

The figure is **not** a Beta(15,15) update, so it cannot be reconciled with 80% or with
57.1%. It is the **synergy** row, whose prior is not 15/15:

| | value |
|---|---|
| row (`out/pairs-observed.csv`) | `synergy, POSITION_2, POSITION_3, 106, 98, n=5, k=5` |
| prior basis | `logit_additive_from_hero_win_rates` |
| prior mean | 0.451 (not 0.5) |
| posterior | `(5 + 30 x 0.451) / (5 + 30)` = **53.0%** (it was 52.8% before the smoothing fix in section 2) |
| interval | 36.6% -- 69.0% |

Under the **counter** prior the same 5-of-5 would be `(5+15)/(5+30)` = **57.1%**
(40.7%--72.8%). Neither is 80%: the prior is worth 30 pseudo-observations, not 5, so
five observations can only move the mean to 20/35. A 20/25 = 80% posterior would require
a prior of 15 wins and 5 losses, which is not what Beta(15,15) means.

**The number was right; the presentation was not.** The worked example sat under the
Counter paragraph with no `kind` column, so a reader is *supposed* to apply Beta(15,15)
and will conclude the code is wrong. `POC-README.md` section 5 now has a `kind` column, a
`prior mean` column, and prints the counter-prior value of the same pair next to it so the
two conventions cannot be confused. `recheck.py` checks all five figures of that row.

## 2. The synergy baseline: three answers are clean, one was not

| Question | Answer |
|---|---|
| same position | Yes. The baseline is looked up per `(position, hero)`; a P2 hero is never compared against a P4 rate. |
| same version / same window | **No, and it is declared.** The baseline is the settled week's population marginals; the observations span six patches (175:79, 178:51, 189:27, 190:57, 191:19, 192:70). Same positions, different window. No free table supplies pair-era marginals, so this is a stated mismatch in `limits`, not a silent one. |
| missing marginal | Returns `None`, falls through to a 0.5 baseline and is labelled `fallback_0.5` in the `prior_basis` column. **Fires 0 times**: the only missing cells are hero 150 at all five positions, and hero 150 does not appear in the sample. `marginal_win_rates.cells_without_games` lists them. |
| smoothing of the marginal | **This was wrong, and is the substantive fix of this round.** See below. |

**The defect: the win rate reused DATA-002's pick-share smoothing.** `ALPHA=0.5` is
calibrated against 958,795 picks -- 0.03% of the mass -- so on a position cell with n=5 it
shrinks by 10% and leaves 0.955 standing:

| cell | raw | under ALPHA=0.5 (old) | under WIN_PRIOR=200 (now) |
|---|---|---|---|
| 5 of 5 | 1.000 | 0.955 | 0.512 |
| 19 of 20 | 0.950 | 0.939 | 0.541 |
| 5000 of 2400 | 0.480 | 0.480 | 0.481 |

231 of the 640 hero-position cells hold fewer than 100 games, and their raw win rates run
from 0.000 to 1.000. Those numbers were entering the synergy baseline as if they were
measured individual strength, which is exactly the "strong hero = synergy" failure the
logit baseline exists to prevent. With `WIN_PRIOR=200` pseudo-observations at 0.5 the
shrunk range over the 640 cells is 0.368--0.568. Three of the 20 tests pin this: the 5-of-5
cell, the real table's ranges, and the fallback label.

A second definition defect was found in the same read: the current-patch tier was graded
against the **all-patch** interval, so a 300-observation interval could certify a
30-observation current-patch count. `k_current_patch` is now counted and the current-patch
level gets its own posterior. One test builds a 380/400 pair that is 20/40 in the current
patch: strong overall, not strong now.

## 3. 303 matches vs the projection: separated in all three outputs

| Output | How the two are kept apart |
|---|---|
| CLI stdout | every line is prefixed `[observed]` or `[projected]`, and the projected block ends with "model estimate of future counts, not a measurement of the sample" |
| `summary.json` | separate `observed`, `projected`, `marginal_win_rates` nodes; each answer carries a `*_basis` field; each projected row has `basis=projected_from_population_marginals` |
| `coverage.csv` | a `basis` column on all 2,375 rows; a test asserts the set is exactly `{projected_from_population_marginals}` |
| `POC-README.md` | section 6 opens with "every number in this section is model output, not observation" |

The projection is also not an input to any observed figure: `observed_rows()` never reads
`Projection`, and the 19.2% / 94.9% / 26.2% / 97.1% figures live only under `projected`.
A recommendation module reading this bundle would have to ignore a `basis` field and a
node name and a line prefix to mistake one for the other.

## 4. Four defects found while answering, all fixed in `b01978d`

1. **Win-rate smoothing on the wrong scale** (section 2). Affected every synergy prior
   mean and every synergy `shrunk` value; did not change any tier, because everything is
   `insufficient` either way.
2. **Current-patch tier borrowed the all-patch interval** (section 2). Silent at the
   default floor of 30; wrong the moment the floor drops to 1.
3. **A worked example that does not exist in the data.** The old `POC-README.md` quoted
   "facing P1/P4, heroes 8+119, n=4, k=4, shrunk 54.6%" -- `pairs-observed.csv` has **zero**
   rows for that pair. It was a plausible-looking illustrative line that was never taken
   from the output. This is the exact failure the review is trying to catch, and it was
   present. It is replaced by a real row (P5/P4, 83+119, n=4, k=0, shrunk 44.1%), and
   `recheck.py` now fails if a quoted example row cannot be found in the CSV.
4. **Wrong patch span.** "Across 191/192" should have been six patches, 175 to 192. The
   correction makes the declared mismatch *larger*, not smaller.

None of the four changes the answer: 0 usable counter pairs, 0 usable synergy pairs, 7,341
of 7,341 pairs `insufficient`.

## 5. What is still not right, and what I did not verify

- **The outcome is the team's win.** No per-lane result exists in the data, and DATA-002
  measured that no field supplies one. "Counter" here means "this physical lane pairing
  co-occurs with a higher team win rate", nothing about the lane itself.
- **The sample is a leaderboard-seed draw**, not a random draw of the population. Its pair
  counts describe 303 matches.
- **Independent picks** is assumed by the projection; real drafts are anti-correlated, so
  the projection overstates anti-synergy pairs.
- **`s` is unmeasured.** Every projected count scales linearly with it; the sweep is in
  `summary.json.projected.s_curve`.
- **The current patch is a calendar argument**, not an aggregate row.
- I did **not** verify STRATZ's terms of service. This network gets 403 from `stratz.com`,
  so caching, redistribution (including a QQ group push), and the non-commercial boundary
  all remain unverified.
- I did **not** re-run the DATA-001 and DATA-002 test suites in this bundle; those ran in
  the product repo with no change to their files, and no file outside `poc/POC-DATA-003/`
  is touched by `changes.patch`.
