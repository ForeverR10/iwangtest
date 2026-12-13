# Review notes -- DATA-003-S0-R2

Scope: the four items in the R2 task. No model change, no new data source, no new auditor,
`min_n=30` and the two priors untouched.

---

## 1. The pair sample and the game mode

### The gap

`R1.sample_matches()` keeps a match on `lobbyType == "RANKED"`, `bracket == 8`,
`isStats`. It never looks at `gameMode`. The marginals and the projection in this task are
All Pick Ranked throughout, so the pair counts were AP **by accident** if they were AP at
all.

### What the sample actually contains

| Stage | Records | Game modes |
|---|---|---|
| union (every record any seed returned) | 1,442 | AP Ranked 886, Captains Mode 379, Event 93, Random Draft 52, Turbo 21, Single Draft 9, All Pick 1, All Random 1 |
| eligible (`RANKED` + `bracket 8` + `isStats`) | **365** | **ALL_PICK_RANKED 365 -- nothing else** |
| target mode (`gameMode == ALL_PICK_RANKED`) | **365** | ALL_PICK_RANKED 365 |
| complete (positions and lanes readable) | **303** | ALL_PICK_RANKED 303 |
| incomplete (dropped from the pair counts) | **62** | -- |

So: **all 303 counted matches are Ranked All Pick, and `dropped_by_game_mode = 0`.** The
pair statistics were not a mode mix. The published 2,429 / 4,912 / 7,341 counts are Ranked
AP counts.

### Why the code changed anyway

"All 365 happen to be AP" is a property of this harvest, not of the filter. The union holds
379 Captains Mode records and 52 Random Draft records: ranked lobbies of other modes are
demonstrably present in the data this task reads. A future harvest where one CM record
carries bracket 8 and `isStats` would have entered the pair counts silently, and the
report would have gone on calling itself All Pick Ranked.

`target_mode_only()` now applies the mode explicitly, and `sample_funnel()` records the
drop count. Two tests pin it:

- `the sample funnel names each stage and what was counted is AP` -- asserts 1,442 / 365 /
  303 / 62, that `complete_game_modes == {ALL_PICK_RANKED: 303}`, and that the union
  really is mixed (`len(union_game_modes) > 1`), so the filter is not a no-op by nature.
- `the mode filter drops a ranked match of another mode` -- feeds a synthetic Captains
  Mode record and a record with no mode at all; both must be dropped, and the funnel must
  report `dropped_by_game_mode = 2`.

If the reviewer would rather keep the mixed-mode sample as a contrast, that is a defensible
choice, but it would have to stop calling itself AP: every marginal, every projection and
`M_alp = 95,940` are AP quantities.

---

## 2. `usable_matches` was the wrong noun

`summary.json` used to carry:

```
"matches": 303,
"usable_matches": 365,
```

365 is what the eligibility filter admitted; 303 is what the pair statistics consumed. Both
are true, and side by side they read as if 365 matches entered the counts. Replaced by:

| field | value | meaning |
|---|---|---|
| `eligible_matches` | 365 | passed RANKED + bracket 8 + isStats |
| `complete_matches_used` | 303 | entered the pair counts |
| `incomplete_matches` | 62 | eligible, but a player had no position or an `UNKNOWN` lane |

plus a top-level `sample` node carrying the mode mix at each stage and the full filter
description. The CLI prints the funnel before any other line:

```
[sample]    union 1442 -> eligible 365 -> target mode 365 -> complete 303 (incomplete 62, dropped by mode 0)
[sample]    counted modes: {'ALL_PICK_RANKED': 303}; union modes: 8
```

The 62 were already excluded before this round -- completeness has always been required --
so the denominator did not move, it only got a name.

---

## 3. `WIN_PRIOR` is an assumption, and the table says so

200 pseudo-observations at 0.5 is a chosen strength. No free table says how far a 5-game
hero-position cell should be pulled toward 0.5, so it cannot be "calibrated" from this data
and is not presented as if it were:

- `parameters.win_prior_calibrated: false`
- a `limits` line: *"win_prior=200 is a declared strength, not a calibrated one"*
- every row of `win_prior_sensitivity` carries `calibrated: false`

### The four strengths, recomputed from the same data

| WIN_PRIOR | marginal shrunk range | 5-of-5 cell | synergy prior mean range | usable pairs (facing / synergy) |
|---|---|---|---|---|
| 50 | 0.355–0.589 | 54.5% | 27.8%–61.1% | 0 / 0 |
| 100 | 0.359–0.578 | 52.4% | 30.3%–60.7% | 0 / 0 |
| **200 (default)** | **0.368–0.568** | **51.2%** | **31.2%–60.0%** | **0 / 0** |
| 400 | 0.382–0.558 | 50.6% | 33.0%–59.0% | 0 / 0 |

The last column is the reason a provisional 200 is acceptable **here**: no strength produces
a usable pair, because `tier()` returns `insufficient` on `n < min_n` before it consults the
interval, and the largest n is 6. The strength moves the baseline (54.5% → 50.6% on a 5-0
cell) and moves no verdict.

Two consequences worth stating:

- The table only grades above-floor cells, so it costs 0.06 s instead of 16 s. That shortcut
  would be a correctness risk if it diverged from `observed_rows()`, so a test builds a
  400-observation pair and asserts the two agree at two different strengths.
- When a future sample does put pairs above the floor, this table stops being decorative.
  At that point 200 must be calibrated or replaced, and the column that changes first will
  be the last one.

---

## 4. The document numbers

- **236 vs 231.** `pairs_model.py`'s comment on `WIN_PRIOR` said 236 thin cells;
  `summary.json` said 231. 231 is right (cells with `n < 100` out of 640, settled week);
  the comment now says 231 and `recheck.py` asserts `thin_cells_below_100_games == 231`.
- **`5000 of 2400`.** The S0 bundle's worked-example row meant 2,400 wins in 5,000 games.
  Corrected to `2400 of 5000` (0.480 raw, 0.480 under the old smoothing, 0.481 under
  WIN_PRIOR=200 -- the three values were always right, only the label was transposed). The
  S0 bundle is marked rev 3 with "documentation only" in its `MANIFEST.json`; no source,
  output or test result in it changed.
- **The rest.** `recheck.py` now recomputes 88 figures instead of 64, including the whole
  `sample` node, the four sensitivity rows and the three union mode counts. It fails, not
  warns, when a quoted number or a quoted example row cannot be found in `out/`.

---

## What this round does not settle

- Whether continuous pair collection is worth doing. The 12-week projection
  (19.2% of facing pairs, 94.9% of facing observations) is a model estimate under an
  unmeasured `s`, not a measurement, and it is labelled that way in
  `projected_from_population_marginals`.
- Whether 200 is the right strength. The table brackets it; nothing fits it.
- Whether team win is a usable proxy for pair quality. It is the only outcome the records
  carry, and DATA-002 already measured that no field supplies a per-lane result.

The product conclusion of S0 stands unchanged: **0 usable Counter pairs, 0 usable Synergy
pairs, 100% of 7,341 observed pairs `insufficient`.** What changed is the standing of the
numbers around it -- they now name their mode, their denominator, and the assumption behind
their baseline.
