# DATA-001-R6 - review entry point

All links below are pinned to the tag `data-001-r6`, so neither this index nor the
files it points to can drift when `main` moves.

| field | value |
|---|---|
| task | DATA-001-R6 (cross-check completeness) |
| branch | `task/DATA-001` |
| head | `c659a9b` |
| reviewed base | `6f507fe` (R5) |
| accepted baseline | `00c95fc` |
| state | `main` untouched, no accepted tag |

Browsable tree: https://github.com/ForeverR10/iwangtest/tree/data-001-r6/DATA-001-R6

Single download:

    https://github.com/ForeverR10/iwangtest/blob/data-001-r6/DATA-001-R6.zip?raw=true

## What R6 fixes

R5 checked the three claims against the concatenation of `what`, `proves` and
`does_not_prove`, and asked `does_not_prove` only for the substring `byte`.
So deleting `raw HTTP bytes are not compared` -- or moving a claim into another
field -- still passed. R6 asserts nine named claims, each on the field that has
to carry it, and publishes them in the test output.

`does_not_prove` now has to contain both `strict JSON type identity` and
`HTTP bytes` + `not compared`; `proves` has to name `Python`, `==` and
`semantics`; `what` has to name `Python object equality` and `json.load` while
rejecting `json.loads`; the test `METHOD` has to exclude both limits; and the
retired R3 wording stays banned on both sides.

Decisive probe (measured): mutate `does_not_prove` to drop the HTTP-bytes
clause but keep the word `byte` -- R5's assertion gives 60/60 (misses it),
R6's gives 59/60 with exactly that case red. See `evidence/probe-matrix.txt`.

## Read in this order

1. evidence/probe-matrix.txt - four mutations, and R5 vs R6 on the decisive one.
2. changes.patch - the whole delta; one file.
3. reports/data001-tests.json - `results.scope`, the `claims` block.
4. evidence/comparison-method-consistency.txt - report field vs test output.

## Linked files

- [REVIEW-NOTES.md](https://raw.githubusercontent.com/ForeverR10/iwangtest/data-001-r6/DATA-001-R6/REVIEW-NOTES.md) - what R6 changes and why
- [ZIP-README.txt](https://raw.githubusercontent.com/ForeverR10/iwangtest/data-001-r6/DATA-001-R6/ZIP-README.txt) - bundle layout and verification commands
- [changes.patch](https://raw.githubusercontent.com/ForeverR10/iwangtest/data-001-r6/DATA-001-R6/changes.patch) - 6f507fe -> c659a9b, one file
- [changes-from-baseline.patch](https://raw.githubusercontent.com/ForeverR10/iwangtest/data-001-r6/DATA-001-R6/changes-from-baseline.patch) - 00c95fc -> c659a9b, standalone
- [MANIFEST.json](https://raw.githubusercontent.com/ForeverR10/iwangtest/data-001-r6/DATA-001-R6/MANIFEST.json) - task / base / head / per-file bytes and hashes
- [CHECKSUMS.sha256](https://raw.githubusercontent.com/ForeverR10/iwangtest/data-001-r6/DATA-001-R6/CHECKSUMS.sha256) - sha256 of every entry
- [evidence/probe-matrix.txt](https://raw.githubusercontent.com/ForeverR10/iwangtest/data-001-r6/DATA-001-R6/evidence/probe-matrix.txt) - four negative mutations + R5-vs-R6 on the decisive one
- [evidence/comparison-method-consistency.txt](https://raw.githubusercontent.com/ForeverR10/iwangtest/data-001-r6/DATA-001-R6/evidence/comparison-method-consistency.txt) - report field vs test output, claims, counts
- [evidence/claim-scope.txt](https://raw.githubusercontent.com/ForeverR10/iwangtest/data-001-r6/DATA-001-R6/evidence/claim-scope.txt) - R2 -> R6 ladder, nine claims, known limits
- [evidence/regeneration.txt](https://raw.githubusercontent.com/ForeverR10/iwangtest/data-001-r6/DATA-001-R6/evidence/regeneration.txt) - how the artifacts were re-bound to the fix commit
- [evidence/p0-p1-table.txt](https://raw.githubusercontent.com/ForeverR10/iwangtest/data-001-r6/DATA-001-R6/evidence/p0-p1-table.txt) - availability table, unchanged this round
- [evidence/scope-controls.json](https://raw.githubusercontent.com/ForeverR10/iwangtest/data-001-r6/DATA-001-R6/evidence/scope-controls.json) - bracket controls + same_week_control
- [evidence/anomalies.json](https://raw.githubusercontent.com/ForeverR10/iwangtest/data-001-r6/DATA-001-R6/evidence/anomalies.json) - all recorded traps
- [reports/data001-tests.json](https://raw.githubusercontent.com/ForeverR10/iwangtest/data-001-r6/DATA-001-R6/reports/data001-tests.json) - 60/60, bound to c659a9b, dirty=False
- [reports/data001-report.json](https://raw.githubusercontent.com/ForeverR10/iwangtest/data-001-r6/DATA-001-R6/reports/data001-report.json) - p0/p1 rows; only commit/generated_at differ from R5
- [changed-files/test_data001.py](https://raw.githubusercontent.com/ForeverR10/iwangtest/data-001-r6/DATA-001-R6/changed-files/test_data001.py) - the file R6 changes
- [changed-files/data001_report.py](https://raw.githubusercontent.com/ForeverR10/iwangtest/data-001-r6/DATA-001-R6/changed-files/data001_report.py) - generator, untouched in R6
- [changed-files/README.md](https://raw.githubusercontent.com/ForeverR10/iwangtest/data-001-r6/DATA-001-R6/changed-files/README.md) - poc readme, untouched in R6

## Samples

54 JSON files under `samples/`, unchanged since R2:

    https://raw.githubusercontent.com/ForeverR10/iwangtest/data-001-r6/DATA-001-R6/samples/<name>.json

## Verify

    sha256sum -c DATA-001-R6/CHECKSUMS.sha256

Applying `changes-from-baseline.patch` to `00c95fc` must reproduce `c659a9b` with zero
file differences after `git add -A`. That is what makes the diff trustworthy.
