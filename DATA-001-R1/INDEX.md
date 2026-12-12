# DATA-001-R1 — review entry point

Everything below is reachable without authentication. If you only open one
file, open `REVIEW-NOTES.md`; the table here is the map.

| field | value |
|---|---|
| task | DATA-001-R1 (free data source feasibility, revision 1) |
| branch | `task/DATA-001` |
| head | `f735993` |
| first round | `bebbb26` |
| baseline | `00c95fc` (= `accepted-poc-cv-006`) |
| verdict sought | PARTIAL GO (owner's preliminary call) |
| repository state | `main` untouched, not merged, no accepted tag |
| verdict | p0[0] stays `partial` per owner decision |

Browsable tree: https://github.com/ForeverR10/iwangtest/tree/main/DATA-001-R1

Single download (same bytes as this directory, ASCII entry names):

    https://github.com/ForeverR10/iwangtest/blob/main/DATA-001-R1.zip?raw=true

## Read in this order

1. `reports/data001-report.json` — walk `p0[0..6]`; every row carries
   `status` plus `scope{brackets,position_specific,window}`. The four
   cells that moved to `partial` are Counter, Synergy, lane, current-version.
2. `changed-files/test_data001.py` — find `no_merged_bracket_cell_is_ever_available`.
   That assertion is what stops a future reader from trusting a merged-bracket
   row; it fails the build rather than relying on prose.
3. `evidence/scope-controls.json` — the three bracket experiments that prove
   filtering really works (lane 8,681 / 4,563 / 65,987 across three brackets).
4. `evidence/anomalies.json` — three traps: omitting `week` silently returns a
   partial week (~1/5 of the sample), the echoed `bracketBasicIds` is inert,
   and the no-position aggregate double-counts for some heroes.
5. `samples/lane_week_explicit.json` vs `samples/lane_safelane.json` — same
   query shape, one with an explicit week; compare `matchCount` totals.

## Linked files (raw)

- [REVIEW-NOTES.md](https://raw.githubusercontent.com/ForeverR10/iwangtest/main/DATA-001-R1/REVIEW-NOTES.md) — what changed, why, and the 5-step review order
- [ZIP-README.txt](https://raw.githubusercontent.com/ForeverR10/iwangtest/main/DATA-001-R1/ZIP-README.txt) — bundle layout and verification commands
- [NAME-MAP.txt](https://raw.githubusercontent.com/ForeverR10/iwangtest/main/DATA-001-R1/NAME-MAP.txt) — the one ASCII rename, with both hashes
- [changes.patch](https://raw.githubusercontent.com/ForeverR10/iwangtest/main/DATA-001-R1/changes.patch) — bebbb26 -> f735993, 17 diffs (the delta to read)
- [changes-from-baseline.patch](https://raw.githubusercontent.com/ForeverR10/iwangtest/main/DATA-001-R1/changes-from-baseline.patch) — 00c95fc -> f735993, 56 diffs (standalone)
- [MANIFEST.json](https://raw.githubusercontent.com/ForeverR10/iwangtest/main/DATA-001-R1/MANIFEST.json) — task / base / head / per-file bytes and hashes
- [CHECKSUMS.sha256](https://raw.githubusercontent.com/ForeverR10/iwangtest/main/DATA-001-R1/CHECKSUMS.sha256) — sha256 of every entry, ZIP-internal paths
- [changed-files/data001_report.py](https://raw.githubusercontent.com/ForeverR10/iwangtest/main/DATA-001-R1/changed-files/data001_report.py) — availability table builder (v2 schema)
- [changed-files/stratz_probe.py](https://raw.githubusercontent.com/ForeverR10/iwangtest/main/DATA-001-R1/changed-files/stratz_probe.py) — probe harness; token never printed
- [changed-files/test_data001.py](https://raw.githubusercontent.com/ForeverR10/iwangtest/main/DATA-001-R1/changed-files/test_data001.py) — 53 assertions incl. the merged-bracket guard
- [changed-files/README.md](https://raw.githubusercontent.com/ForeverR10/iwangtest/main/DATA-001-R1/changed-files/README.md) — poc readme, boundaries restated
- [changed-files/CHANGELOG.md](https://raw.githubusercontent.com/ForeverR10/iwangtest/main/DATA-001-R1/changed-files/CHANGELOG.md) — changelog entry for DATA-001
- [changed-files/DATA-001-free-data-source-validation.md](https://raw.githubusercontent.com/ForeverR10/iwangtest/main/DATA-001-R1/changed-files/DATA-001-free-data-source-validation.md) — full written conclusion (renamed from the Chinese filename)
- [reports/data001-report.json](https://raw.githubusercontent.com/ForeverR10/iwangtest/main/DATA-001-R1/reports/data001-report.json) — p0/p1 rows with status + machine-readable scope
- [reports/data001-tests.json](https://raw.githubusercontent.com/ForeverR10/iwangtest/main/DATA-001-R1/reports/data001-tests.json) — 53/53, bound to f735993, dirty=false
- [evidence/p0-p1-table.txt](https://raw.githubusercontent.com/ForeverR10/iwangtest/main/DATA-001-R1/evidence/p0-p1-table.txt) — the same table, plain text
- [evidence/scope-controls.json](https://raw.githubusercontent.com/ForeverR10/iwangtest/main/DATA-001-R1/evidence/scope-controls.json) — three bracket-level control experiments
- [evidence/anomalies.json](https://raw.githubusercontent.com/ForeverR10/iwangtest/main/DATA-001-R1/evidence/anomalies.json) — residual-week trap, inert bracket echo, aggregate bug
- [evidence/argument-surface.txt](https://raw.githubusercontent.com/ForeverR10/iwangtest/main/DATA-001-R1/evidence/argument-surface.txt) — introspection: which filters each field accepts
- [evidence/cross-check.json](https://raw.githubusercontent.com/ForeverR10/iwangtest/main/DATA-001-R1/evidence/cross-check.json) — STRATZ vs OpenDota per-hero Divine comparison
- [evidence/limits-and-auth.txt](https://raw.githubusercontent.com/ForeverR10/iwangtest/main/DATA-001-R1/evidence/limits-and-auth.txt) — quota, auth, and the Cloudflare/proxy note
- [evidence/secret-scan.txt](https://raw.githubusercontent.com/ForeverR10/iwangtest/main/DATA-001-R1/evidence/secret-scan.txt) — proof no bearer token leaked into samples

## Raw samples

48 JSON files under `samples/`, all sharing this prefix:

    https://raw.githubusercontent.com/ForeverR10/iwangtest/main/DATA-001-R1/samples/<name>.json

`_meta.json` records, for every probe, the full query text, HTTP status and
byte count, so each number can be re-derived without a token. Names worth
starting with: `weekly_immortal_position_1..5`, `counter_week_explicit`,
`synergy_week_explicit`, `lane_week_explicit`, `type_herostatsquery`.

## Verifying this bundle

`CHECKSUMS.sha256` uses `DATA-001-R1/...` paths, matching the raw URLs above.
Run it from the directory you extracted into:

    sha256sum -c DATA-001-R1/CHECKSUMS.sha256

Applying `changes-from-baseline.patch` to `00c95fc` must reproduce `f735993`
byte for byte; that is the check that makes the diff trustworthy.
