DATA-001-R2 review bundle
=========================

Task      : DATA-001-R2 (residual-week evidence, revision 2)
Branch    : task/DATA-001
Head      : dcc1bcb
Reviewed  : f735993 (R1, already reviewed and not reopened)
Baseline  : 00c95fc (= accepted-poc-cv-006)
State     : main untouched, not merged, no accepted tag

Every entry name is ASCII. One file was renamed from its Chinese name; see
NAME-MAP.txt. Bytes are unchanged.

Layout
------
  INDEX.md                     start here: reading order + pinned raw links
  REVIEW-NOTES.md              what R2 changes and why
  changes.patch                f735993 -> dcc1bcb, the delta to read
  changes-from-baseline.patch  00c95fc -> dcc1bcb, standalone
  changed-files/               full copies of the 6 touched files
  reports/                     data001-report.json + data001-tests.json
  evidence/                    P0/P1 table, scope controls, same-week control,
                               anomalies, argument surface, limits, secret scan
  samples/                     54 JSON files; _meta.json carries query text

Verify
------
    sha256sum -c DATA-001-R2/CHECKSUMS.sha256   # from the directory you extracted
                                                # into; every line must say OK
    python -c "import json;print(json.load(open('reports/data001-tests.json'))['summary'])"

Re-run offline (no token, no network):
    cd <repo>/poc/POC-DATA-001
    python tools/data001_report.py
    python tools/test_data001.py

Apply to a clean checkout:
    git checkout 00c95fc
    git apply --whitespace=nowarn changes-from-baseline.patch
    # result must be byte-identical to dcc1bcb

Read first
----------
  1. evidence/same-week-control.txt   the whole R2 argument in one page
  2. reports/data001-report.json      scope_controls.same_week_control
  3. changed-files/test_data001.py    the three replacement assertions
  4. samples/r2_*_default.json vs samples/r2_*_week_current.json   byte-identical
