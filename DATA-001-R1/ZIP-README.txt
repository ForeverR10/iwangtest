DATA-001-R1 review bundle
=========================

Task      : DATA-001-R1 (free data source feasibility, revision 1)
Branch    : task/DATA-001
Head      : f735993   (R1)
First round: bebbb26
Baseline  : 00c95fc   (= accepted-poc-cv-006)
State     : main untouched, not merged, no accepted tag

This archive is the same content as the GitHub mirror FOREVERR10/iwangtest
under DATA-001-R1/, with one packaging difference: the single non-ASCII entry
name was renamed to ASCII (see NAME-MAP.txt). File bytes are identical, so
every sha256 below matches the mirror.

Layout
------
  INDEX.md                     start here: reading order + raw links for every file
  REVIEW-NOTES.md              what changed and why, plus a 5-step review order
  changes.patch                bebbb26 -> f735993 (17 diffs, the delta to read)
  changes-from-baseline.patch  00c95fc -> f735993 (56 diffs, standalone)
  changed-files/               full post-change copies of the 6 touched files
  reports/                     data001-report.json + data001-tests.json
  evidence/                    P0/P1 table, scope controls, anomalies, limits
  samples/                     47 archived API responses + _meta.json (query text)

Verify
------
    sha256sum -c DATA-001-R1/CHECKSUMS.sha256    # run from the directory you
                                                # extracted into, NOT inside
                                                # DATA-001-R1/ (the manifest uses
                                                # the same 'DATA-001-R1/...' prefix
                                                # as the GitHub mirror)
                                                # every line must end in OK
    python -c "import json;print(json.load(open('reports/data001-tests.json'))['summary'])"

Re-run offline (no token, no network):
    cd <repo>/poc/POC-DATA-001
    python tools/data001_report.py
    python tools/test_data001.py

Apply the patch to a clean checkout:
    git checkout 00c95fc
    git apply --whitespace=nowarn changes-from-baseline.patch
    # result must be byte-identical to f735993

Reading order that matters most
-------------------------------
  1. reports/data001-report.json   p0[0..6]: status + scope on every row
  2. evidence/scope-controls.json  the three bracket experiments
  3. evidence/anomalies.json       the residual-week trap and the inert echo
  4. samples/lane_week_explicit.json vs samples/lane_safelane.json
  5. changed-files/test_data001.py the 53 assertions, especially the
                                   no_merged_bracket_cell_is_ever_available guard
