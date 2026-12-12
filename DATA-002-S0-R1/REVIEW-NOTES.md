# Review notes -- DATA-002-S0-R1

## What the reviewer asked for, and where each item lands

| Requirement | Where it is answered |
|---|---|
| can Immortal + RANKED + All Pick weekly volume be obtained | `evidence/denominator.txt` -- two of three stages yes, the third has no field |
| if not, mark it explicitly unmeasurable | same file, `ranked_weekly_is_measurable: false` in `reports/report.json` |
| do not treat the whole bracket as ranked All Pick | the model's `M` is now `M_alp * s`; S0's `M` is gone |
| do not treat the sample's ranked ratio as the population's | the 85.0% is printed with its bias direction and is only the top of the sweep |
| sensitivity analysis under different shares, labelled as assumption | `evidence/pair-sufficiency.txt`, five values, `s` called unmeasured in the model block |
| check gameVersionId=192 in the 303-match sample | `evidence/version.txt` -- 70 matches, 1.09 obs per cell |
| do not mix versions silently | the version mix is printed per id, and the current patch share is stated |
| if the current patch is too thin, say so | "current_patch_distribution_estimable_from_sample": false |
| name the capability "same physical lane enemy combination" | `evidence/lane-capability.txt`, `renamed_statistic` |
| do not claim real individual laning or its duration | L2 and L3 are `available: false` with a reason each |
| state the statistical unit and its limits | `positions_are_crossed_not_paired`, `unpairable_lane_slots` |
| keep the seed bias, re-examine 303 matches as a population estimator | `evidence/representativeness.txt` -- the sample is rejected, not merely caveated |
| if representativeness cannot be shown, mark it unestimable | done, and the model stops depending on it |

## Two things that were not in the task list but had to be fixed

1. **The hero universe.** S0 iterated `range(1, 128)`. Real ids reach 155 with 28 gaps,
   so that range covered 119 real heroes plus 9 that do not exist, and omitted 9 real
   ones -- all of them recent. Any pair table built on it is wrong at the edges.
   `evidence/s0-correction.txt`.
2. **S0's tail was the Laplace prior.** Its 41.3-week median and 543.2-week p90 came from
   a prior worth 9.55% of each position distribution; the prior's own implied figure is
   544.8 weeks. Two tests rerun S0's statistics function to confirm the quoted values are
   what its code produced, so this is a correction of a real number, not of a typo.

## Where a reviewer should push

- **The `s` sweep is not a measurement.** If you think 0.85 is too high or too low, the
  table moves linearly and so does the verdict. The honest position is that the API does
  not let anyone settle it.
- **"Observations covered" is model-internal.** It is a transform of the same pick
  distribution that produces the counts. I flag it in the report and give the mean
  observations per pair as the anchor that is not circular; a reviewer may still consider
  the weighted column generous.
- **The 12-week horizon is a calendar figure on a frozen distribution.** Patches are
  shorter than that, so "covered in 6 weeks" and "re-learned every 8" coexist.
- **n>=30 is still unexamined as a threshold.** Nothing here says 30 is enough for a
  stable rate; it is the task's stated gate, not a defended one.

## What this round does not do

No aggregator, no database, no long crawl, no paid tier, no change to DATA-001. Nine new
probe calls; every S0 sample is byte-identical.

`reports/tests.json` still carries one authoring path. One test detail quotes the stdout of
the S0 suite, which names the temp file it wrote under the user profile. That file is a
product artifact, byte-identical to what the suite emitted, so it was not rewritten here:
scrubbing it means changing the harness that records it, which is not this task. It is
stated rather than left to be discovered.
