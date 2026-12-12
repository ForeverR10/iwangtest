# DATA-001-R2 - review entry point

All links below are pinned to the tag `data-001-r2`, so neither the index nor the
files it points to can drift when `main` moves.

| field | value |
|---|---|
| task | DATA-001-R2 (residual-week evidence) |
| branch | `task/DATA-001` |
| head | `dcc1bcb` |
| reviewed base | `f735993` (R1) |
| accepted baseline | `00c95fc` |
| state | `main` untouched, no accepted tag |

Browsable tree: https://github.com/ForeverR10/iwangtest/tree/data-001-r2/DATA-001-R2

Single download:

    https://github.com/ForeverR10/iwangtest/blob/data-001-r2/DATA-001-R2.zip?raw=true

## What R2 fixes

R1 claimed omitting `week` yields ~1/5 of a week, from a ratio between week
2971 (default) and week 2970 (explicit). Those are different windows, so the
ratio cannot measure one week's completeness. R2 retires it and proves the
real claim directly: default == explicit current week, byte for byte.

## Read in this order

1. evidence/same-week-control.txt - the entire argument on one page.
2. reports/data001-report.json - scope_controls.same_week_control.
3. changed-files/test_data001.py - the three replacement assertions plus
   no_completion_ratio_is_published, which fails the build if the ratio
   comes back as a completion figure.
4. samples/r2_lane_default.json vs samples/r2_lane_week_current.json -
   identical bodies; repeat for counter and synergy.

## Linked files

- [REVIEW-NOTES.md](https://raw.githubusercontent.com/ForeverR10/iwangtest/data-001-r2/DATA-001-R2/REVIEW-NOTES.md) - what R2 changes and why
- [ZIP-README.txt](https://raw.githubusercontent.com/ForeverR10/iwangtest/data-001-r2/DATA-001-R2/ZIP-README.txt) - bundle layout and verification commands
- [NAME-MAP.txt](https://raw.githubusercontent.com/ForeverR10/iwangtest/data-001-r2/DATA-001-R2/NAME-MAP.txt) - the one ASCII rename
- [changes.patch](https://raw.githubusercontent.com/ForeverR10/iwangtest/data-001-r2/DATA-001-R2/changes.patch) - f735993 -> dcc1bcb, 9 diffs (the delta to read)
- [changes-from-baseline.patch](https://raw.githubusercontent.com/ForeverR10/iwangtest/data-001-r2/DATA-001-R2/changes-from-baseline.patch) - 00c95fc -> dcc1bcb, standalone
- [MANIFEST.json](https://raw.githubusercontent.com/ForeverR10/iwangtest/data-001-r2/DATA-001-R2/MANIFEST.json) - task / base / head / per-file bytes and hashes
- [CHECKSUMS.sha256](https://raw.githubusercontent.com/ForeverR10/iwangtest/data-001-r2/DATA-001-R2/CHECKSUMS.sha256) - sha256 of every entry
- [evidence/same-week-control.txt](https://raw.githubusercontent.com/ForeverR10/iwangtest/data-001-r2/DATA-001-R2/evidence/same-week-control.txt) - R2's argument on one page
- [evidence/scope-controls.json](https://raw.githubusercontent.com/ForeverR10/iwangtest/data-001-r2/DATA-001-R2/evidence/scope-controls.json) - bracket controls + same_week_control
- [evidence/p0-p1-table.txt](https://raw.githubusercontent.com/ForeverR10/iwangtest/data-001-r2/DATA-001-R2/evidence/p0-p1-table.txt) - availability table with status + scope
- [evidence/anomalies.json](https://raw.githubusercontent.com/ForeverR10/iwangtest/data-001-r2/DATA-001-R2/evidence/anomalies.json) - all recorded traps, rewritten residual-week entry
- [evidence/argument-surface.txt](https://raw.githubusercontent.com/ForeverR10/iwangtest/data-001-r2/DATA-001-R2/evidence/argument-surface.txt) - introspection: which filters each field accepts
- [reports/data001-report.json](https://raw.githubusercontent.com/ForeverR10/iwangtest/data-001-r2/DATA-001-R2/reports/data001-report.json) - p0/p1 rows with status + machine-readable scope
- [reports/data001-tests.json](https://raw.githubusercontent.com/ForeverR10/iwangtest/data-001-r2/DATA-001-R2/reports/data001-tests.json) - 57/57, bound to dcc1bcb, dirty=false
- [changed-files/test_data001.py](https://raw.githubusercontent.com/ForeverR10/iwangtest/data-001-r2/DATA-001-R2/changed-files/test_data001.py) - the three replacement assertions
- [changed-files/data001_report.py](https://raw.githubusercontent.com/ForeverR10/iwangtest/data-001-r2/DATA-001-R2/changed-files/data001_report.py) - same_week_control builder
- [changed-files/stratz_probe.py](https://raw.githubusercontent.com/ForeverR10/iwangtest/data-001-r2/DATA-001-R2/changed-files/stratz_probe.py) - six paired r2 probes
- [changed-files/DATA-001-free-data-source-validation.md](https://raw.githubusercontent.com/ForeverR10/iwangtest/data-001-r2/DATA-001-R2/changed-files/DATA-001-free-data-source-validation.md) - written conclusion, corrected
- [changed-files/README.md](https://raw.githubusercontent.com/ForeverR10/iwangtest/data-001-r2/DATA-001-R2/changed-files/README.md) - poc readme, boundary 4 rewritten
- [changed-files/CHANGELOG.md](https://raw.githubusercontent.com/ForeverR10/iwangtest/data-001-r2/DATA-001-R2/changed-files/CHANGELOG.md) - changelog entry for R2

## Samples

54 JSON files under `samples/`, prefix:

    https://raw.githubusercontent.com/ForeverR10/iwangtest/data-001-r2/DATA-001-R2/samples/<name>.json

Start with `r2_*_default.json`, `r2_*_week_current.json`,
`_meta.json`, `type_herostatsquery.json`.

## Verify

    sha256sum -c DATA-001-R2/CHECKSUMS.sha256

Applying `changes-from-baseline.patch` to `00c95fc` must reproduce `dcc1bcb` byte
for byte. That is what makes the diff trustworthy.
