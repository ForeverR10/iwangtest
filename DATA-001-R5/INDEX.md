# DATA-001-R5 - review entry point

All links below are pinned to the tag `data-001-r5`, so neither this index nor the
files it points to can drift when `main` moves.

| field | value |
|---|---|
| task | DATA-001-R5 (test output wording) |
| branch | `task/DATA-001` |
| head | `6f507fe` |
| reviewed base | `64d997a` (R4) |
| accepted baseline | `00c95fc` |
| state | `main` untouched, no accepted tag |

Browsable tree: https://github.com/ForeverR10/iwangtest/tree/data-001-r5/DATA-001-R5

Single download:

    https://github.com/ForeverR10/iwangtest/blob/data-001-r5/DATA-001-R5.zip?raw=true

## What R5 fixes

R4 corrected the report's `comparison_method` but left `t11_scope()` printing
the R3 wording, so the regenerated tests JSON contradicted the report. R5 only
touches the test file:

- comment: says Python object `==`, not `structure + values`
- `method`  -> `Python object equality under == semantics; not strict JSON type
  identity or HTTP byte equality`
- case name -> `the_default_query_returns_equal_python_objects`
- detail key `identical` -> `equal_by_python_eq`
- one new assertion holds the test output and the report to the same wording

One disclosed extra edit sits outside `t11_scope()`: the `identical=same` key in
`t9_report` was renamed too (same over-claim, same file, no logic change). See
REVIEW-NOTES.md section 6 - it is a separate commit (`6f507fe`) and revertible.

Measured probe: reverting `METHOD` to the R3 text makes exactly one case red
(59/60); restoring it returns 60/60.

## Read in this order

1. evidence/comparison-method-consistency.txt - report vs test, side by side.
2. changes.patch - the whole delta; it is one file.
3. reports/data001-tests.json - `results.scope`, the two relevant cases.
4. evidence/claim-scope.txt - R2 -> R5 ladder, guards, known limits.

## Linked files

- [REVIEW-NOTES.md](https://raw.githubusercontent.com/ForeverR10/iwangtest/data-001-r5/DATA-001-R5/REVIEW-NOTES.md) - what R5 changes and why, incl. the disclosed extra edit
- [ZIP-README.txt](https://raw.githubusercontent.com/ForeverR10/iwangtest/data-001-r5/DATA-001-R5/ZIP-README.txt) - bundle layout and verification commands
- [changes.patch](https://raw.githubusercontent.com/ForeverR10/iwangtest/data-001-r5/DATA-001-R5/changes.patch) - 64d997a -> 6f507fe, one file
- [changes-from-baseline.patch](https://raw.githubusercontent.com/ForeverR10/iwangtest/data-001-r5/DATA-001-R5/changes-from-baseline.patch) - 00c95fc -> 6f507fe, standalone
- [MANIFEST.json](https://raw.githubusercontent.com/ForeverR10/iwangtest/data-001-r5/DATA-001-R5/MANIFEST.json) - task / base / head / per-file bytes and hashes
- [CHECKSUMS.sha256](https://raw.githubusercontent.com/ForeverR10/iwangtest/data-001-r5/DATA-001-R5/CHECKSUMS.sha256) - sha256 of every entry
- [evidence/comparison-method-consistency.txt](https://raw.githubusercontent.com/ForeverR10/iwangtest/data-001-r5/DATA-001-R5/evidence/comparison-method-consistency.txt) - report field vs test output, stale-term counts
- [evidence/claim-scope.txt](https://raw.githubusercontent.com/ForeverR10/iwangtest/data-001-r5/DATA-001-R5/evidence/claim-scope.txt) - R2 -> R5 claim ladder, guards and probes
- [evidence/regeneration.txt](https://raw.githubusercontent.com/ForeverR10/iwangtest/data-001-r5/DATA-001-R5/evidence/regeneration.txt) - how the artifacts were re-bound to the fix commit
- [evidence/p0-p1-table.txt](https://raw.githubusercontent.com/ForeverR10/iwangtest/data-001-r5/DATA-001-R5/evidence/p0-p1-table.txt) - availability table, unchanged this round
- [evidence/scope-controls.json](https://raw.githubusercontent.com/ForeverR10/iwangtest/data-001-r5/DATA-001-R5/evidence/scope-controls.json) - bracket controls + same_week_control
- [evidence/anomalies.json](https://raw.githubusercontent.com/ForeverR10/iwangtest/data-001-r5/DATA-001-R5/evidence/anomalies.json) - all recorded traps
- [reports/data001-tests.json](https://raw.githubusercontent.com/ForeverR10/iwangtest/data-001-r5/DATA-001-R5/reports/data001-tests.json) - 60/60, bound to 6f507fe, dirty=False
- [reports/data001-report.json](https://raw.githubusercontent.com/ForeverR10/iwangtest/data-001-r5/DATA-001-R5/reports/data001-report.json) - p0/p1 rows; only commit/generated_at differ from R4
- [changed-files/test_data001.py](https://raw.githubusercontent.com/ForeverR10/iwangtest/data-001-r5/DATA-001-R5/changed-files/test_data001.py) - the file R5 changes
- [changed-files/data001_report.py](https://raw.githubusercontent.com/ForeverR10/iwangtest/data-001-r5/DATA-001-R5/changed-files/data001_report.py) - generator, untouched in R5
- [changed-files/README.md](https://raw.githubusercontent.com/ForeverR10/iwangtest/data-001-r5/DATA-001-R5/changed-files/README.md) - poc readme, untouched in R5

## Samples

54 JSON files under `samples/`, unchanged since R2:

    https://raw.githubusercontent.com/ForeverR10/iwangtest/data-001-r5/DATA-001-R5/samples/<name>.json

## Verify

    sha256sum -c DATA-001-R5/CHECKSUMS.sha256

Applying `changes-from-baseline.patch` to `00c95fc` must reproduce `6f507fe` with zero
file differences. That is what makes the diff trustworthy.
