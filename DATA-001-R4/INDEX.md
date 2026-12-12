# DATA-001-R4 - review entry point

All links below are pinned to the tag `data-001-r4`, so neither the index nor the
files it points to can drift when `main` moves.

| field | value |
|---|---|
| task | DATA-001-R4 (comparison wording) |
| branch | `task/DATA-001` |
| head | `64d997a` |
| reviewed base | `e35705a` (R3) |
| accepted baseline | `00c95fc` |
| state | `main` untouched, no accepted tag |

Browsable tree: https://github.com/ForeverR10/iwangtest/tree/data-001-r4/DATA-001-R4

Single download:

    https://github.com/ForeverR10/iwangtest/blob/data-001-r4/DATA-001-R4.zip?raw=true

## What R4 fixes

R3 said "JSON content (structure and values) identical". The suite runs
`load(a) == load(b)`, which is Python object equality: `True == 1` and
`1 == 1.0`, so a bool/number or int/float retype would pass. And `what`
named `json.loads` while the code calls `json.load`.

- `what`  -> "Python object equality after json.load() ..."
- `proves` -> "compare equal under Python's == semantics"
- `does_not_prove` -> adds the type-identity limit beside the byte limit
- one new assertion pins those three points so a later edit cannot drop them

Auxiliary evidence (not claimed by the report): the three pairs also compare
equal under a type-strict canonical serialisation, and none of them contains
a bool or float leaf. So this round's conclusion does not depend on the loose
semantics -- see `evidence/claim-scope.txt`.

## Read in this order

1. evidence/claim-scope.txt - the R2 -> R3 -> R4 claim ladder and probes.
2. reports/data001-report.json - `scope_controls.same_week_control`.
3. changed-files/test_data001.py - the two comparison-method guards.
4. changed-files/DATA-001-free-data-source-validation.md - section 3.4.

## Linked files

- [REVIEW-NOTES.md](https://raw.githubusercontent.com/ForeverR10/iwangtest/data-001-r4/DATA-001-R4/REVIEW-NOTES.md) - what R4 changes and why
- [ZIP-README.txt](https://raw.githubusercontent.com/ForeverR10/iwangtest/data-001-r4/DATA-001-R4/ZIP-README.txt) - bundle layout and verification commands
- [NAME-MAP.txt](https://raw.githubusercontent.com/ForeverR10/iwangtest/data-001-r4/DATA-001-R4/NAME-MAP.txt) - the one ASCII rename
- [changes.patch](https://raw.githubusercontent.com/ForeverR10/iwangtest/data-001-r4/DATA-001-R4/changes.patch) - e35705a -> 64d997a, the delta to read
- [changes-from-baseline.patch](https://raw.githubusercontent.com/ForeverR10/iwangtest/data-001-r4/DATA-001-R4/changes-from-baseline.patch) - 00c95fc -> 64d997a, standalone
- [MANIFEST.json](https://raw.githubusercontent.com/ForeverR10/iwangtest/data-001-r4/DATA-001-R4/MANIFEST.json) - task / base / head / per-file bytes and hashes
- [CHECKSUMS.sha256](https://raw.githubusercontent.com/ForeverR10/iwangtest/data-001-r4/DATA-001-R4/CHECKSUMS.sha256) - sha256 of every entry
- [evidence/claim-scope.txt](https://raw.githubusercontent.com/ForeverR10/iwangtest/data-001-r4/DATA-001-R4/evidence/claim-scope.txt) - claim ladder + type-strict auxiliary + probes
- [evidence/scope-controls.json](https://raw.githubusercontent.com/ForeverR10/iwangtest/data-001-r4/DATA-001-R4/evidence/scope-controls.json) - bracket controls + same_week_control
- [evidence/p0-p1-table.txt](https://raw.githubusercontent.com/ForeverR10/iwangtest/data-001-r4/DATA-001-R4/evidence/p0-p1-table.txt) - availability table with status + scope
- [evidence/anomalies.json](https://raw.githubusercontent.com/ForeverR10/iwangtest/data-001-r4/DATA-001-R4/evidence/anomalies.json) - all recorded traps
- [evidence/argument-surface.txt](https://raw.githubusercontent.com/ForeverR10/iwangtest/data-001-r4/DATA-001-R4/evidence/argument-surface.txt) - introspection: which filters each field accepts
- [reports/data001-report.json](https://raw.githubusercontent.com/ForeverR10/iwangtest/data-001-r4/DATA-001-R4/reports/data001-report.json) - p0/p1 rows with status + machine-readable scope
- [reports/data001-tests.json](https://raw.githubusercontent.com/ForeverR10/iwangtest/data-001-r4/DATA-001-R4/reports/data001-tests.json) - 59/59, bound to 64d997a, dirty=False
- [changed-files/test_data001.py](https://raw.githubusercontent.com/ForeverR10/iwangtest/data-001-r4/DATA-001-R4/changed-files/test_data001.py) - the two comparison-method guards
- [changed-files/data001_report.py](https://raw.githubusercontent.com/ForeverR10/iwangtest/data-001-r4/DATA-001-R4/changed-files/data001_report.py) - comparison_method builder
- [changed-files/DATA-001-free-data-source-validation.md](https://raw.githubusercontent.com/ForeverR10/iwangtest/data-001-r4/DATA-001-R4/changed-files/DATA-001-free-data-source-validation.md) - written conclusion, R4 paragraph
- [changed-files/CHANGELOG.md](https://raw.githubusercontent.com/ForeverR10/iwangtest/data-001-r4/DATA-001-R4/changed-files/CHANGELOG.md) - changelog entry for R4
- [changed-files/README.md](https://raw.githubusercontent.com/ForeverR10/iwangtest/data-001-r4/DATA-001-R4/changed-files/README.md) - poc readme (untouched in R4, shown for context)
- [changed-files/stratz_probe.py](https://raw.githubusercontent.com/ForeverR10/iwangtest/data-001-r4/DATA-001-R4/changed-files/stratz_probe.py) - probe writer (untouched in R4)

## Samples

54 JSON files under `samples/`, unchanged since R2:

    https://raw.githubusercontent.com/ForeverR10/iwangtest/data-001-r4/DATA-001-R4/samples/<name>.json

## Verify

    sha256sum -c DATA-001-R4/CHECKSUMS.sha256

Applying `changes-from-baseline.patch` to `00c95fc` must reproduce `64d997a` with zero
file differences. That is what makes the diff trustworthy.
