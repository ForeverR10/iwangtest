DATA-001-R4 review bundle
=========================

Task      : DATA-001-R4 (comparison wording == Python equality)
Branch    : task/DATA-001
Head      : 64d997a
Reviewed  : e35705a (R3, two core fixes accepted)
Baseline  : 00c95fc (= accepted-poc-cv-006)
State     : main untouched, not merged, no accepted tag

Every entry name is ASCII. One file was renamed from its Chinese name; see
NAME-MAP.txt. Bytes are unchanged.

Layout
------
  INDEX.md                     start here: reading order + pinned raw links
  REVIEW-NOTES.md              what R4 changes and why
  changes.patch                e35705a -> 64d997a, the delta to read
  changes-from-baseline.patch  00c95fc -> 64d997a, standalone
  changed-files/               4 touched files + 2 untouched, for context
  reports/                     data001-report.json + data001-tests.json
  evidence/                    claim scope, P0/P1 table, scope controls,
                               anomalies, argument surface, limits, secret scan
  samples/                     54 JSON files; _meta.json carries query text

Verify
------
    sha256sum -c DATA-001-R4/CHECKSUMS.sha256   # from the directory you extracted
                                                # into; every line must say OK
    python -c "import json;print(json.load(open('reports/data001-tests.json'))['summary'])"

Re-run offline (no token, no network):
    cd <repo>/poc/POC-DATA-001
    python tools/data001_report.py
    python tools/test_data001.py

Apply to a clean checkout:
    git checkout 00c95fc
    git apply --whitespace=nowarn changes-from-baseline.patch
    # then: git diff --stat 64d997a  must print nothing (zero file differences)

Read first
----------
  1. evidence/claim-scope.txt       the claim ladder R2 -> R3 -> R4, plus probes
  2. reports/data001-report.json    scope_controls.same_week_control
  3. changed-files/test_data001.py  the two comparison-method guards
  4. changed-files/DATA-001-free-data-source-validation.md   section 3.4
