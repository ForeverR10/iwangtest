DATA-001-R6 review bundle
=========================

Task      : DATA-001-R6 (cross-check covers each claim on its own field)
Branch    : task/DATA-001
Head      : c659a9b
Reviewed  : 6f507fe (R5, accepted; cross-check found under-specified)
Baseline  : 00c95fc (= accepted-poc-cv-006)
State     : main untouched, not merged, no accepted tag

Every entry name is ASCII; nothing needed renaming in this round.

Layout
------
  INDEX.md                      start here: reading order + pinned raw links
  REVIEW-NOTES.md               what R6 changes and why
  changes.patch                 6f507fe -> c659a9b, one file, 30 additions / 9 deletions
  changes-from-baseline.patch   00c95fc -> c659a9b, standalone
  changed-files/                test_data001.py + the generator it must agree with
  reports/                      data001-report.json + data001-tests.json
  evidence/                     probe matrix, claim ladder, side-by-side
                                consistency, P0/P1, controls, regeneration
  samples/                      54 JSON files, unchanged since R2

Verify
------
    sha256sum -c DATA-001-R6/CHECKSUMS.sha256    # from the extraction directory
    python -c "import json;d=json.load(open('reports/data001-tests.json'));print(d['summary'])"

Apply to a clean checkout:
    git checkout 00c95fc
    git apply --whitespace=nowarn changes-from-baseline.patch
    git add -A
    # then: git diff --cached --stat c659a9b  must print nothing (zero file differences)
    # (new files arrive untracked, so git add -A first -- otherwise git diff
    #  reports them as deleted, which is the trap this note exists to prevent)

Read first
----------
  1. evidence/probe-matrix.txt                    four mutations, plus R5-vs-R6 on B
  2. changes.patch                                the whole delta, one file
  3. reports/data001-tests.json                   results.scope, claims + failed
  4. evidence/comparison-method-consistency.txt   report field vs test output
