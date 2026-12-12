DATA-001-R5 review bundle
=========================

Task      : DATA-001-R5 (test output says Python == equality, same as the report)
Branch    : task/DATA-001
Head      : 6f507fe
Reviewed  : 64d997a (R4, core fix accepted; test-side wording still stale)
Baseline  : 00c95fc (= accepted-poc-cv-006)
State     : main untouched, not merged, no accepted tag

Every entry name is ASCII; nothing needed renaming in this round.

Layout
------
  INDEX.md                      start here: reading order + pinned raw links
  REVIEW-NOTES.md               what R5 changes, including one disclosed extra edit
  changes.patch                 64d997a -> 6f507fe, one file
  changes-from-baseline.patch   00c95fc -> 6f507fe, standalone
  changed-files/                test_data001.py + the generator it must agree with
  reports/                      data001-report.json + data001-tests.json
  evidence/                     claim ladder, side-by-side consistency, P0/P1,
                                scope controls, anomalies, regeneration, secret scan
  samples/                      54 JSON files, unchanged since R2

Verify
------
    sha256sum -c DATA-001-R5/CHECKSUMS.sha256    # from the extraction directory
    python -c "import json;print(json.load(open('reports/data001-tests.json'))['summary'])"

Apply to a clean checkout:
    git checkout 00c95fc
    git apply --whitespace=nowarn changes-from-baseline.patch
    # then: git diff --stat 6f507fe  must print nothing (zero file differences)

Read first
----------
  1. evidence/comparison-method-consistency.txt   report field vs test output
  2. changes.patch                                the whole delta, one file
  3. reports/data001-tests.json                   results.scope, two cases
  4. evidence/claim-scope.txt                     R2 -> R5 ladder + probes
