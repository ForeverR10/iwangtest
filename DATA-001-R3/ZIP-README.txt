DATA-001-R3 review bundle
=========================

Task      : DATA-001-R3 (claim scope: JSON content, not HTTP bytes)
Branch    : task/DATA-001
Head      : e35705a
Reviewed  : dcc1bcb (R2, core logic accepted; wording and scan width fixed here)
Baseline  : 00c95fc (= accepted-poc-cv-006)
State     : main untouched, not merged, no accepted tag

Every entry name is ASCII. One file was renamed from its Chinese name; see
NAME-MAP.txt. Bytes are unchanged.

Layout
------
  INDEX.md                     start here: reading order + pinned raw links
  REVIEW-NOTES.md              what R3 changes and why
  changes.patch                dcc1bcb -> e35705a, the delta to read
  changes-from-baseline.patch  00c95fc -> e35705a, standalone
  changed-files/               5 touched files + stratz_probe.py for context
  reports/                     data001-report.json + data001-tests.json
  evidence/                    claim scope, P0/P1 table, scope controls,
                               anomalies, argument surface, limits, secret scan
  samples/                     54 JSON files; _meta.json carries query text

Verify
------
    sha256sum -c DATA-001-R3/CHECKSUMS.sha256   # from the directory you extracted
                                                # into; every line must say OK
    python -c "import json;print(json.load(open('reports/data001-tests.json'))['summary'])"

Re-run offline (no token, no network):
    cd <repo>/poc/POC-DATA-001
    python tools/data001_report.py
    python tools/test_data001.py

Apply to a clean checkout:
    git checkout 00c95fc
    git apply --whitespace=nowarn changes-from-baseline.patch
    # then: git diff --stat e35705a  must print nothing (zero file differences)

Read first
----------
  1. evidence/claim-scope.txt         what the comparison proves, and the probes
  2. changed-files/test_data001.py    walk_strings() + the two guards
  3. reports/data001-report.json      scope_controls.same_week_control
  4. changed-files/DATA-001-free-data-source-validation.md   section 3.4 prose
