# DATA-003-S0-R2 review bundle

**Task**: close the four口径 problems the review of DATA-003-S0 found, without redoing the
model, without widening the audit surface, and without moving the answer.

**Verdict**: awaiting review. This is **not** an acceptance. Product `main` is untouched
(`c659a9b`), no `accepted` tag exists for DATA-003, nothing is merged, DATA-002-S0-R1 stays
closed at PARTIAL GO.

Product repo: `iwang/DotaBpAssistant`, branch `task/DATA-003` = `86d4f47`
(parent `e46dbc6`, baseline `0cf85f1`; `main` = `c659a9b`).
This round: one commit, 6 files, +480/−29, confined to `poc/POC-DATA-003/`.

## What changed, in one table

| Review item | What it was | What it is now |
|---|---|---|
| 1. sample game mode | DATA-002's filter is `lobbyType`/`bracket`/`isStats` and never names a mode; all 365 eligible records happened to be `ALL_PICK_RANKED`, so AP purity was luck | `target_mode_only()` applies `gameMode==ALL_PICK_RANKED` explicitly; `sample` records the mix at each stage. `dropped_by_game_mode = 0` here, so no number moved |
| 2. `usable_matches` | `usable_matches: 365` sat next to `matches: 303` and read as if 365 matches entered the counts | `eligible_matches` / `complete_matches_used` / `incomplete_matches`, plus a `sample` node with the funnel |
| 3. `WIN_PRIOR=200` | a chosen strength, presented as if settled | flagged `win_prior_calibrated: false` in `parameters`, in `limits`, and on every row of `win_prior_sensitivity` (50/100/200/400) |
| 4. doc numbers | comment said 236 thin cells while the output says 231; S0's example row read `5000 of 2400` | 231 in both places; `2400 of 5000` (S0 bundle corrected in place, rev 3, documentation only) |

## What did not change

- Counter prior Beta(15,15), synergy logit-additive baseline, `min_n=30`, the two pair keys,
  the observed/projected separation: all untouched.
- 7,341 pairs, 2,727 facing + 6,060 synergy observations, largest n=6, zero usable pairs,
  the 19.2%/94.9% and 26.2%/97.1% projections: all identical to S0.
- No new data source, no purchase, no DOTA2 launch, no DATA-001/DATA-002 file touched.

## What is in here

| Path | What it is |
|---|---|
| `REVIEW-NOTES.md` | the three questions answered from the code, the sensitivity table, and what the mode audit actually found |
| `POC-README.md` | byte copy of `poc/POC-DATA-003/README.md` |
| `tools/pairs_model.py` | observation building, sample funnel, the two keys, Beta posteriors, tiers, sensitivity, projection |
| `tools/pairs_cli.py` | CLI and the three output files |
| `tools/test_pairs.py` | 24 cases: statistics, keys, sample funnel, projection, contract |
| `tools/recheck.py` | recomputes the 88 figures `POC-README.md` quotes; fails if a quoted example row is absent |
| `out/summary.json` | `sample`, `observed`, `marginal_win_rates`, `win_prior_sensitivity`, `projected`, `answers`, `limits` |
| `out/pairs-observed.csv` | 1,125 pairs with n >= 2 |
| `out/coverage.csv` | 2,375 projected rows |
| `changes.patch` | this round only, `e46dbc6..86d4f47` (6 files, +480/−29); reverse-applies cleanly |
| `changes-from-baseline.patch` | the cumulative diff against `0cf85f1` (6,684 lines) |
| `cli-output.txt` | what the CLI actually prints |
| `test-output.txt` | `test_pairs.py` 24/24 and `recheck.py` 88/88, as run in this directory |
| `s0/tools`, `s0/samples` | the DATA-002 modules and the 108 sample files this bundle reads |

## Reproduce

From this directory, no private repo needed:

```
python tools/pairs_cli.py --out out
python tools/test_pairs.py      # 24/24
python tools/recheck.py         # 88/88
```

`out/` is byte-identical to the product repo's `poc/POC-DATA-003/out/`.
`sha256sum -c DATA-003-S0-R2/CHECKSUMS.sha256` runs 125/125 from the repository root.
