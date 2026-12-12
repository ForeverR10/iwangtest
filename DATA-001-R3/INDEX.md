# DATA-001-R3 - review entry point

All links below are pinned to the tag `data-001-r3`, so neither the index nor the
files it points to can drift when `main` moves.

| field | value |
|---|---|
| task | DATA-001-R3 (claim scope, regression scan width) |
| branch | `task/DATA-001` |
| head | `e35705a` |
| reviewed base | `dcc1bcb` (R2) |
| accepted baseline | `00c95fc` |
| state | `main` untouched, no accepted tag |

Browsable tree: https://github.com/ForeverR10/iwangtest/tree/data-001-r3/DATA-001-R3

Single download:

    https://github.com/ForeverR10/iwangtest/blob/data-001-r3/DATA-001-R3.zip?raw=true

## What R3 fixes

Two imprecisions in R2, neither touching the experiment:

1. The paired responses were described as identical "byte for byte". The
   check is parsed-JSON equality (structure + values), and the archived
   samples are `json.dumps(body, indent=1)` re-serialisations, not wire
   bytes. Wording is now "response JSON content (structure and values)",
   and the report carries `same_week_control.comparison_method` stating
   what is proved and what is not.
2. `no_completion_ratio_is_published` scanned `reading`, one anomaly and
   `p0` -- narrower than its comment claimed. It now walks the entire
   report object and reports the offending json-path.

## Read in this order

1. evidence/claim-scope.txt - the scope table plus the mutation probes.
2. changed-files/test_data001.py - `walk_strings` and the two guards.
3. reports/data001-report.json - `scope_controls.same_week_control`.
4. The prose: docs section 3.4, README boundary 4, CHANGELOG.

## Linked files

- [REVIEW-NOTES.md](https://raw.githubusercontent.com/ForeverR10/iwangtest/data-001-r3/DATA-001-R3/REVIEW-NOTES.md) - what R3 changes and why
- [ZIP-README.txt](https://raw.githubusercontent.com/ForeverR10/iwangtest/data-001-r3/DATA-001-R3/ZIP-README.txt) - bundle layout and verification commands
- [NAME-MAP.txt](https://raw.githubusercontent.com/ForeverR10/iwangtest/data-001-r3/DATA-001-R3/NAME-MAP.txt) - the one ASCII rename
- [changes.patch](https://raw.githubusercontent.com/ForeverR10/iwangtest/data-001-r3/DATA-001-R3/changes.patch) - dcc1bcb -> e35705a, the delta to read
- [changes-from-baseline.patch](https://raw.githubusercontent.com/ForeverR10/iwangtest/data-001-r3/DATA-001-R3/changes-from-baseline.patch) - 00c95fc -> e35705a, standalone
- [MANIFEST.json](https://raw.githubusercontent.com/ForeverR10/iwangtest/data-001-r3/DATA-001-R3/MANIFEST.json) - task / base / head / per-file bytes and hashes
- [CHECKSUMS.sha256](https://raw.githubusercontent.com/ForeverR10/iwangtest/data-001-r3/DATA-001-R3/CHECKSUMS.sha256) - sha256 of every entry
- [evidence/claim-scope.txt](https://raw.githubusercontent.com/ForeverR10/iwangtest/data-001-r3/DATA-001-R3/evidence/claim-scope.txt) - comparison_method + mutation probes
- [evidence/scope-controls.json](https://raw.githubusercontent.com/ForeverR10/iwangtest/data-001-r3/DATA-001-R3/evidence/scope-controls.json) - bracket controls + same_week_control
- [evidence/p0-p1-table.txt](https://raw.githubusercontent.com/ForeverR10/iwangtest/data-001-r3/DATA-001-R3/evidence/p0-p1-table.txt) - availability table with status + scope
- [evidence/anomalies.json](https://raw.githubusercontent.com/ForeverR10/iwangtest/data-001-r3/DATA-001-R3/evidence/anomalies.json) - all recorded traps
- [evidence/argument-surface.txt](https://raw.githubusercontent.com/ForeverR10/iwangtest/data-001-r3/DATA-001-R3/evidence/argument-surface.txt) - introspection: which filters each field accepts
- [reports/data001-report.json](https://raw.githubusercontent.com/ForeverR10/iwangtest/data-001-r3/DATA-001-R3/reports/data001-report.json) - p0/p1 rows with status + machine-readable scope
- [reports/data001-tests.json](https://raw.githubusercontent.com/ForeverR10/iwangtest/data-001-r3/DATA-001-R3/reports/data001-tests.json) - 58/58, bound to e35705a, dirty=False
- [changed-files/test_data001.py](https://raw.githubusercontent.com/ForeverR10/iwangtest/data-001-r3/DATA-001-R3/changed-files/test_data001.py) - walk_strings() + the two R3 guards
- [changed-files/data001_report.py](https://raw.githubusercontent.com/ForeverR10/iwangtest/data-001-r3/DATA-001-R3/changed-files/data001_report.py) - comparison_method builder
- [changed-files/stratz_probe.py](https://raw.githubusercontent.com/ForeverR10/iwangtest/data-001-r3/DATA-001-R3/changed-files/stratz_probe.py) - six paired r2 probes (unchanged in R3)
- [changed-files/DATA-001-free-data-source-validation.md](https://raw.githubusercontent.com/ForeverR10/iwangtest/data-001-r3/DATA-001-R3/changed-files/DATA-001-free-data-source-validation.md) - written conclusion, reworded
- [changed-files/README.md](https://raw.githubusercontent.com/ForeverR10/iwangtest/data-001-r3/DATA-001-R3/changed-files/README.md) - poc readme, boundary 4 reworded
- [changed-files/CHANGELOG.md](https://raw.githubusercontent.com/ForeverR10/iwangtest/data-001-r3/DATA-001-R3/changed-files/CHANGELOG.md) - changelog entry for R3

## Samples

54 JSON files under `samples/`, prefix:

    https://raw.githubusercontent.com/ForeverR10/iwangtest/data-001-r3/DATA-001-R3/samples/<name>.json

Start with `r2_*_default.json`, `r2_*_week_current.json`, `_meta.json`,
`type_herostatsquery.json`.

## Verify

    sha256sum -c DATA-001-R3/CHECKSUMS.sha256

Applying `changes-from-baseline.patch` to `00c95fc` must reproduce `e35705a` with zero
file differences. That is what makes the diff trustworthy.
