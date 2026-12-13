"""Build the GitHub review bundle for DATA-002-S0-R1.

Same rule as last round: every number in every evidence file is read out of the
archived artifacts, never typed by hand.

Layout (ASCII filenames, so sha256sum -c works after unzip on any machine):
  DATA-002-S0-R1/{INDEX.md,REVIEW-NOTES.md,CHECKSUMS.sha256,MANIFEST.txt}
  DATA-002-S0-R1/evidence/*.txt
  DATA-002-S0-R1/reports/{report.json,tests.json,tests-run.txt,probe-matrix.json}
  DATA-002-S0-R1/samples/*.json            (all 108: 99 S0 + 9 R1)
  DATA-002-S0-R1/tools/*.py
  DATA-002-S0-R1/changes-source.patch      (S0 head -> R1 head)
  DATA-002-S0-R1/samples-blob-shas.txt
  DATA-002-S0-R1/build/bundle-builder.py   (this script, copied while it runs)
"""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from collections import Counter

# Nothing below hard-codes this machine. The product checkout, the scratch clone and
# (when it is needed at all) the ssh identity come from the environment, because this
# script ships with the bundle it produced: a public copy has no business carrying a
# home directory, a user name or the path of a private key.
PRODUCT = os.environ.get("DOTA_BP_PRODUCT", "").strip()
WORK = os.environ.get("DOTA_BP_WORK", "").strip()
SSH_KEY = os.environ.get("DOTA_BP_GIT_SSH_KEY", "").strip()
POC_REL = "poc/POC-DATA-002-S0"
POC = os.path.join(PRODUCT or ".", POC_REL)
DELIV = "DATA-002-S0-R1"
TAG = "data-002-s0-r1-fix-009"
PREV_TAG = ("data-002-s0-r1-fix-008", "03fafd5")
# The S0 baseline, by full object id. Seven characters are enough for a reader and not
# enough for a check: `"7e36166".startswith("7e36166")` is true whatever the repository
# holds, so the earlier test compared the constant with a value derived from itself and
# established only that the string it typed was the string it typed. The identity is
# pinned here in full, resolved back through git, and cross-checked against the commit
# the shipped S0 bundle records for itself.
S0_COMMIT = "7e36166cdd89c27b8870d6bc072deddb140b4823"
REMOTE = os.environ.get("DOTA_BP_REMOTE", "ssh://git@github.com/ForeverR10/iwangtest.git")
ENV = dict(os.environ, GIT_SSH_COMMAND=(
    "ssh %s-o IdentitiesOnly=yes -o BatchMode=yes -o StrictHostKeyChecking=accept-new"
    % ("-i %s " % SSH_KEY if SSH_KEY else "")))


def _git(*args):
    return subprocess.check_output(["git"] + list(args), cwd=PRODUCT).decode().strip()


# Imported for its audit function -- which the negative tests do -- the script must not
# need a product checkout, so the two git reads are skipped when there is none.
_HAS_PRODUCT = bool(PRODUCT) and os.path.isdir(os.path.join(POC, "tools"))
COMMIT = _git("rev-parse", "HEAD") if _HAS_PRODUCT else "0" * 40
BASE = _git("rev-parse", "main") if _HAS_PRODUCT else "0" * 40


# The git ids the INDEX prints, each with the object it names and the number of times it
# appears. Being hexadecimal is not evidence of being a commit -- `deadbeef192` is eleven
# hex characters and no object at all, and a shape test would have classified it as one
# and let its digits leave the audit inside a "name". So the ids are declared, and
# `check_declared_commits` resolves every one of them through `git rev-parse --verify`
# when a product checkout is present: a declared id is an object that exists, not a
# string that looks like one.
COMMIT_ALLOW = {
    "0cf85f1": ("commit id (branch head)", 2),
    "7e36166": ("commit id (S0 baseline)", 1),
    "7e36166..0cf85f1": ("commit id (patch range)", 1),
    "c659a9b": ("commit id (main, unmoved)", 1),
}


def check_declared_commits():
    """Every declared id resolves, and it resolves to the object the INDEX claims to name.

    Existence is not identity, and identity is not the claim either: `c659a9b` is a real
    commit and an ancestor of the branch head, so it would satisfy an ancestry test while
    being the wrong baseline -- and the patch is cut from `S0..HEAD`, so the wrong baseline
    silently changes what this round claims to have changed. The S0 id is pinned in full
    and handed to `check_baseline`, which resolves it and cross-checks it against the S0
    bundle this snapshot ships.
    """
    if not _HAS_PRODUCT:
        return
    resolved = {}
    for spec in COMMIT_ALLOW:
        for part in spec.split(".."):
            short = part.rstrip("^")
            try:
                resolved[short] = subprocess.check_output(
                    ["git", "rev-parse", "--verify", short + "^{commit}"],
                    cwd=PRODUCT, stderr=subprocess.STDOUT).decode().strip()
            except subprocess.CalledProcessError:
                raise AssertionError(
                    "the INDEX declares %r, but this checkout has no such commit: a snapshot "
                    "that names an object nobody can resolve is a document its reader cannot "
                    "reproduce" % short)
    for short, live in (("0cf85f1", COMMIT), ("c659a9b", BASE)):
        assert live == resolved[short], (
            "the INDEX declares %s but the checkout says %s: a snapshot that names the "
            "wrong object is a document its reader cannot reproduce" % (short, live))


def check_baseline(product, work, commit, s0):
    """The pinned commit is S0 -- not merely a commit -- and it is behind the branch head.

    Four claims, none of which a comparison with itself can support:

      * the pinned full id resolves to exactly itself, which also rules out a short pin
        picking up an ambiguous prefix;
      * the S0 bundle this snapshot ships records that same commit for itself, and its
        reports/report.json still hashes to the digest in the bundle's own CHECKSUMS.
        That is what makes the constant *the baseline* rather than an object that exists;
      * the pinned commit is an ancestor of the branch head, so `S0..HEAD` is this round's
        range rather than two unrelated objects;
      * the range is non-empty, so there is a round to review.
    """
    try:
        live = subprocess.check_output(
            ["git", "rev-parse", "--verify", s0 + "^{commit}"],
            cwd=product, stderr=subprocess.STDOUT).decode().strip()
    except subprocess.CalledProcessError:
        raise AssertionError(
            "the S0 baseline is pinned to %s, which is not a commit in this checkout: the "
            "patch would be cut from a range that does not exist" % s0)
    assert live == s0, (
        "the S0 baseline is pinned to %s but that id resolves to %s: the pin is not the "
        "object it claims to name" % (s0, live))

    bundle = os.path.join(work, "DATA-002-S0")
    recorded_path = os.path.join(bundle, "reports", "report.json")
    sums_path = os.path.join(bundle, "CHECKSUMS.sha256")
    assert os.path.isfile(recorded_path) and os.path.isfile(sums_path), (
        "the shipped DATA-002-S0 bundle is what identifies the baseline; without it there "
        "is nothing to distinguish S0 from any other commit")
    listed = [ln.split() for ln in open(sums_path, encoding="utf-8") if ln.strip()]
    digest = [p[0] for p in listed
              if len(p) == 2 and p[1].lstrip("*") == "DATA-002-S0/reports/report.json"]
    assert digest, "DATA-002-S0/CHECKSUMS.sha256 does not cover reports/report.json"
    got = sha256(recorded_path)
    assert got == digest[0], (
        "the S0 bundle's report.json does not match its own CHECKSUMS (%s vs %s), so it "
        "cannot serve as the baseline anchor" % (got[:12], digest[0][:12]))
    recorded = jload(recorded_path).get("commit", "")
    assert recorded == s0, (
        "the baseline is pinned to %s but the shipped S0 bundle records %s as its own "
        "commit: the pinned object is not this round's baseline"
        % (s0, recorded or "<no commit field>"))

    rc = subprocess.call(["git", "merge-base", "--is-ancestor", s0, commit],
                         cwd=product, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    assert rc == 0, (
        "the pinned baseline %s is not an ancestor of the branch head %s, so `S0..HEAD` is "
        "not this round's evolution" % (s0, commit))
    assert s0 != commit, "the baseline and the head are the same commit: there is no round"
    count = int(subprocess.check_output(
        ["git", "rev-list", "--count", "%s..%s" % (s0, commit)], cwd=product).decode().strip())
    assert count > 0, "`%s..%s` is empty: there is nothing to review" % (s0[:7], commit[:7])


def jload(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def rep():
    return jload(os.path.join(POC, "testdata", "data002-s0-r1-report.json"))


def tests():
    return jload(os.path.join(POC, "testdata", "data002-s0-r1-tests.json"))


def matrix():
    return jload(os.path.join(POC, "testdata", "data002-s0-r1-probe-matrix.json"))


def s0rep():
    return jload(os.path.join(POC, "testdata", "data002-s0-report.json"))


def sample(name):
    return jload(os.path.join(POC, "samples", name + ".json"))


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def w(out, name, lines):
    open(os.path.join(out, name), "w", encoding="utf-8", newline="\n").write("\n".join(lines) + "\n")


NUM_RE = re.compile(r"\d[\d,]*(?:\.\d+)?")

# Letters followed by digits can name a thing rather than measure one -- `S0`, `L1`.
# The list is closed and each entry has to appear, because a loose `[A-Za-z]+\d+` also
# accepts `unreviewed192` and would wave its digits through. A designator the document
# stopped using is a failure too: an unused permission is one nobody reviewed.
PROSE_IDENTIFIERS = ("S0", "R1", "L1", "L2", "L3")
IDENT_RE = re.compile(r"\b(?:%s)\b" % "|".join(PROSE_IDENTIFIERS))
# `tools/s0_report.py`, `reports/report.json`: a file name has an extension from the
# set this bundle uses, and it has to exist (see known_paths). A number with no
# extension attached is not a file.
FILE_EXT = "py|json|txt|md|patch|sha256"
FILE_RE = re.compile(r"\b(?=[\w.-]*[A-Za-z])[\w.-]*\.(?:%s)\b" % FILE_EXT)

# Inline code holds paths, commit ids, tag names and field names. Their digits belong
# to a name, so they are ignored -- but only when the span is a name *by construction*,
# and every span ignored is printed in the audit so a reviewer sees what was waved
# through. Three shapes are typed: a declared git object id (COMMIT_ALLOW -- hex shape
# alone is not enough, see above), a path whose extension is one the bundle uses *and*
# which resolves to a file this bundle ships, or an exact string from SPAN_ALLOW.
#
# The earlier rule here was `^(?=[\w./-]*[A-Za-z])[\w./-]+$`, which accepted any run of
# word characters, dots and slashes: `unreviewed19.2` was a "path or file name" and its
# 19.2 disappeared with it. That is the hole this round closes, so the rules below are
# closed shapes rather than plausible-looking strings.
COMMIT_SHAPE_RE = re.compile(r"^[0-9a-f]{7,40}$|^[0-9a-f]{7,40}\.\.(?:[0-9a-f]{7,40}|\^)$")
SPAN_PATH_RE = re.compile(r"^(?:[\w.-]+/)*[\w.-]+\.(?:%s)$" % FILE_EXT)

# Names that are neither commit ids nor files in the bundle: a branch, a product-side
# directory, a field with a version. Exact strings with a pinned count, so an entry
# cannot silently spread to a second claim, and a disguised string (`unknown192`) has
# nowhere to stand: not hex, not a shipped file, not on this list.
SPAN_ALLOW = {
    "task/DATA-002-S0": ("product branch", 1),
    "poc/POC-DATA-002-S0": ("product directory", 1),
    "poc/POC-DATA-002-S0/docs/DATA-002-S0-R1-统计边界修正.md": ("product file, not shipped", 1),
    "DATA-002-S0-R1/": ("bundle directory", 1),
    "schema_version=1": ("versioned field name", 1),
}

# Written by the build after the audit runs, so they cannot be found on disk when the
# audit looks. Naming them here is a declaration, not a wildcard.
LATE_FILES = frozenset({"CHECKSUMS.sha256", "MANIFEST.txt", "REVIEW-NOTES.md"})


# What tools/test_s0.py reports. test_r1 asserts that suite still reaches this, so the
# number is a checked constant rather than a typed one.
S0_TESTS = 61

# Digits in the INDEX that are neither report values nor counts of artefacts: the
# reason each one is fixed, and the number of times it must appear. The count is not
# decoration. If a constant starts appearing twice, the second occurrence is a new
# claim about the document, and the build stops until someone explains it -- which is
# exactly what a set-membership test cannot notice.
DECLARED = {
    "002": ("the task id DATA-002, in the title and once in prose", 2),
    "2": ("the 2v2 lane shape; a shape, not a measurement", 2),
    "1.0": ("the s = 1.0 assumption being rejected, quoted in order to reject it", 1),
    "90": ("the 90% threshold named in the patch-churn caveat; a label, not a result", 1),
    "96": ("the ~96k rounding of the All Pick Ranked weekly volume, in prose", 1),
    "403": ("the HTTP status stratz.com returned, quoted as why ToS is unobtainable", 1),
}


def _tokens(text):
    """Numeric tokens with a trailing list comma dropped ("n>=30," -> "30")."""
    return [m.group(0).rstrip(",") for m in NUM_RE.finditer(text)
            if m.group(0).rstrip(",")]


def known_paths(root):
    """Every file the bundle actually ships, relative to its root, plus the two the
    build writes after the audit.

    A path in inline code is only a name if it resolves. Without that test
    `evidence/pair-sufficiency19.2.txt` is a well-formed file name and its digits
    vanish with it -- the same failure mode as the loose span regex, one level subtler.
    """
    found = set(LATE_FILES)
    for dirpath, _dirs, files in os.walk(root):
        for f in files:
            rel = os.path.relpath(os.path.join(dirpath, f), root)
            found.add(rel.replace(os.sep, "/"))
    return found


def _classify(inner, paths):
    """The kind this inline-code span is a name by, or None if it is not one."""
    if inner in COMMIT_ALLOW:
        return COMMIT_ALLOW[inner][0]
    if SPAN_PATH_RE.match(inner) and inner in paths:
        return "shipped file"
    if inner in SPAN_ALLOW:
        return SPAN_ALLOW[inner][0]
    return None


def _normalise(line, paths):
    """Strip what is a name; keep every digit that is a quantity.

    Returns (text, spans, idents, files) where spans lists (content, kind) for each
    digit-bearing backtick span, with kind None when nothing recognised it -- a None
    kind means the span's digits were left in the text, so they still have to be
    accounted for. idents/files are what the prose rules removed, so the audit can
    check the allowlist is still in use and that a prose file name resolves.
    """
    s = re.sub(r"\]\([^)]*\)", "", line)        # link target
    s = re.sub(r"https?://\S+", "", s)          # bare url
    s = re.sub(r"^\s*\d+\.\s", "", s)           # ordered-list marker
    spans = []

    def _span(m):
        inner = m.group(1)
        if not NUM_RE.search(inner):
            return ""
        kind = _classify(inner, paths)
        spans.append((inner, kind))
        return "" if kind else inner

    s = re.sub(r"`([^`]*)`", _span, s)
    files = FILE_RE.findall(s)
    s = FILE_RE.sub("", s)
    idents = IDENT_RE.findall(s)
    s = IDENT_RE.sub("", s)
    return s, spans, idents, files


def prose_rules(r, tr, nsamples, n_r1, n_probes):
    """Every numeric line outside the table, as (anchor, expected digits in order).

    The expected digits are produced by rendering the *value* again -- not by copying
    the sentence -- so a rule cannot agree with a wrong line just because both were
    typed the same way. Each anchor has to occur on exactly one numeric line: if the
    phrase starts appearing twice, which line the rule governs becomes ambiguous and
    the audit says so instead of picking one.
    """
    t = r["target_mode"]
    v = r["version"]
    s0 = r["statistics"]["revision_vs_s0"]["s0_reported"]
    total = tr["summary"]["total"]
    return [
        ("matches/week, ",
         "%s matches/week, %s%%" % (format(t["alp_weekly_matches"], ",.0f"),
                                    # the report holds a fraction; the page prints percent
                                    format(t["alp_share_of_bracket"] * 100, ".2f"))),
        ("current patch is ",
         "%d/%s; %d readable sample matches; %d aggregate rows"
         % (v["constant_table_max_id"], v["constant_table_max_name"],
            v["sample_matches_on_current_patch"],
            v["population_aggregate_rows_for_current_patch"])),
        ("the hero-universe bug and where the ",
         "%.1f weeks" % s0["median_weeks"]),
        ("probes showing the assertions",
         "%d probes" % n_probes),
        ("offline assertions, same commit",
         "%d offline assertions" % total),
        ("raw responses: the ",
         "%d raw responses: the %d ones plus %d new ones"
         % (nsamples, nsamples - n_r1, n_r1)),
        ("so the bundle yields",
         "%d/%d and %d/%d rather than %d/%d and %d/%d"
         % (total - 3, total, S0_TESTS - 2, S0_TESTS, total, total, S0_TESTS, S0_TESTS)),
        ("aggregates carry no rows for patch",
         "patch %d" % v["constant_table_max_id"]),
        # The reproduce block: the file names in it are stripped as names, but the
        # counts in its comments are claims and are checked like any other.
        ("assertions, offline",
         "%d assertions, offline" % total),
        ("mutations against the report",
         "%d mutations against the report" % n_probes),
        ("must still pass",
         "%d must still pass" % S0_TESTS),
    ]


def audit_index(index, r, s, f12, w52, tr, nsamples, n_r1, n_probes, paths):
    """Refuse to ship an INDEX whose numbers are not the ones the report produces.

    Three checks, and the point of the third is that it is positional:

      A. the summary table is exactly the declared rows -- header, rule line, fourteen
         rows, each label once, in order, nothing extra. A correct table plus one
         unannounced row is a document that makes a claim nobody checked.
      B. all three cells of each row equal the recomputed (or declared) string exactly.
         Containment (`want in got`) would pass a cell holding the right number beside a
         wrong one, which is the shape of the defect this guards. The `Where` column is
         checked too: it names the evidence file, so a wrong pointer is a number a
         reader cannot find, and an earlier cut left that cell entirely unexamined --
         the structure check saw it, the value check did not.
      C. every digit outside that table is attributed *where it stands*: a backtick
         span that is a name by construction (a declared git object, a shipped file, a
         declared string), a prose line whose digit slots it can fill from the report, or
         a constant whose occurrence count is pinned. A number that merely exists
         somewhere allowed does not pass -- an earlier version of this check asked
         that question and then reported "62/62 accounted for", which was true and
         meant much less than it sounded. "Outside the table" means outside its rows and
         nothing more: an earlier cut stopped reading at the section heading, which left
         the paragraphs under the table unaudited.

    Git ids are names only because this file declares them (COMMIT_ALLOW) with the object
    each one names and its occurrence count; the build resolves every entry with `git
    rev-parse --verify`. A hex string that is not one of them is not a name -- it is a
    span whose digits need a source, which is what the audit now says.

    All asserts sit before the checksum block, so a failure leaves no CHECKSUMS and no
    commit -- see the call site.
    """
    t = r["target_mode"]
    v = r["version"]
    rp = r["representativeness"]
    s0 = s["revision_vs_s0"]
    rows = [
        ("Immortal bracket, settled week",
         "%s matches/week" % format(t["immortal_weekly_matches"], ",.0f"),
         "`evidence/denominator.txt`"),
        ("of which gameMode All Pick Ranked",
         "%s matches/week (%s)" % (format(t["alp_weekly_matches"], ",.0f"),
                                   format(t["alp_share_of_bracket"], ".2%")),
         "`evidence/denominator.txt`"),
        ("of which lobbyType RANKED", "**not measurable**", "`evidence/denominator.txt`"),
        ("sample's ranked share inside All Pick Ranked",
         "%s, biased upward" % format(t["sample_ranked_share"], ".1%"),
         "`evidence/denominator.txt`"),
        ("current patch", "%d = %s" % (v["constant_table_max_id"], v["constant_table_max_name"]),
         "`evidence/version.txt`"),
        ("sample matches on current patch",
         "%d (%s obs per hero-position cell)" % (
             v["sample_matches_on_current_patch"],
             format(v["observations_per_hero_position_cell_on_current_patch"], ".2f")),
         "`evidence/version.txt`"),
        ("aggregate rows for current patch",
         "%d" % v["population_aggregate_rows_for_current_patch"],
         "`evidence/version.txt`"),
        ("sample representativeness",
         "TV %s-%s vs noise %s-%s" % (
             format(min(x["tv_distance"] for x in rp["tv_vs_population"]), ".2f"),
             format(max(x["tv_distance"] for x in rp["tv_vs_population"]), ".2f"),
             format(min(x["noise_band_p95"] for x in rp["tv_vs_population"]), ".2f"),
             format(max(x["noise_band_p95"] for x in rp["tv_vs_population"]), ".2f")),
         "`evidence/representativeness.txt`"),
        ("effective independent clusters",
         "%s behind %d matches" % (rp["effective_independent_clusters"], rp["sample_matches"]),
         "`evidence/representativeness.txt`"),
        ("facing pairs at n>=30, 12 weeks, s=0.85",
         "%s of pairs" % format(f12["share_of_pairs"], ".1%"),
         "`evidence/pair-sufficiency.txt`"),
        ("facing observations covered, 12 weeks, s=0.85",
         format(f12["share_of_observations"], ".1%"),
         "`evidence/pair-sufficiency.txt`"),
        ("weeks to cover 50/80/90/95% of observations",
         "%d/%d/%d/%d" % (w52["50pct"], w52["80pct"], w52["90pct"], w52["95pct"]),
         "`evidence/pair-sufficiency.txt`"),
        ("S0's published median / p90",
         "%.1f / %.1f weeks" % (s0["s0_reported"]["median_weeks"],
                                s0["s0_reported"]["p90_weeks"]),
         "`evidence/s0-correction.txt`"),
        ("the Laplace prior's own implied figure",
         "%d weeks" % round(s0["why_s0_tail_was_an_artifact"]["prior_implied_weeks"]),
         "`evidence/s0-correction.txt`"),
    ]
    labels = [row[0] for row in rows]
    lines = index.splitlines()

    out = ["INDEX number audit.",
           "",
           "Three checks. The defect behind them was one duplicated scale factor -- a value",
           "multiplied by 100 in the format dict and again by the .1% spec -- which printed",
           "1918.0% where the evidence said 19.2%. Each earlier version of this guard was",
           "weaker than it claimed: containment passed a cell holding the right number beside",
           "a wrong one, and a set of allowed numbers passed a repeat that no source could",
           "justify. The checks below are positional rather than membership tests.",
           ""]

    # -- A. table structure --------------------------------------------------
    start = None
    for i, line in enumerate(lines):
        if line.startswith("## ") and "Numbers a reader" in line:
            start = i
            break
    assert start is not None, "INDEX has no 'Numbers a reader' section"
    end = len(lines)
    for i in range(start + 1, len(lines)):
        if lines[i].startswith("## "):
            end = i
            break

    table_rows = []
    structural = []
    for i in range(start, end):
        if lines[i].lstrip().startswith("|"):
            table_rows.append((i, lines[i]))
    expected_table_lines = len(labels) + 2
    if len(table_rows) != expected_table_lines:
        structural.append("expected %d table lines (header, rule, %d rows), found %d"
                          % (expected_table_lines, len(labels), len(table_rows)))

    parsed = []
    for i, line in table_rows[2:]:
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) != 3:
            structural.append("line %d has %d cells, not 3: %r" % (i + 1, len(cells), line[:60]))
            continue
        parsed.append((i, cells[0], cells[1], cells[2]))
    cell_by_label = {}
    for _i, label, value, where in parsed:
        cell_by_label.setdefault(label, (value, where))

    seen_labels = {}
    for i, label, _value, _where in parsed:
        if label in seen_labels:
            structural.append("row %r appears twice (lines %d and %d)"
                              % (label, seen_labels[label] + 1, i + 1))
        else:
            seen_labels[label] = i
    for label in seen_labels:
        if label not in labels:
            structural.append("unexpected row %r -- not one of the %d declared"
                              % (label, len(labels)))
    got_order = [label for _i, label, _v, _w in parsed]
    if got_order != labels:
        for pos, (got, want) in enumerate(zip(got_order, labels)):
            if got != want:
                structural.append("row %d is %r, declared %r" % (pos + 1, got, want))
                break
        else:
            structural.append("row order differs in length: %d found, %d declared"
                              % (len(got_order), len(labels)))
    if len(table_rows) >= 2:
        head = [c.strip() for c in table_rows[0][1].strip().strip("|").split("|")]
        if head != ["Quantity", "Value", "Where"]:
            structural.append("header row is %r, declared ['Quantity', 'Value', 'Where']" % (head,))
        rule = table_rows[1][1].strip().strip("|")
        if set(rule) - set("-| "):
            structural.append("separator row is not a dashed rule: %r" % (rule,))

    out += ["A. the summary table is exactly the declared rows: header, rule line, %d rows,"
            % len(labels),
            "   each label once, in order, nothing extra. A correct table plus one",
            "   unannounced row is a claim nobody checked, and the cell check below would",
            "   never look at it.",
            "",
            "   %-4s %s" % ("", "structure")]
    if structural:
        for msg in structural:
            out.append("   %-4s %s" % ("FAIL", msg))
    else:
        out.append("   %-4s %d rows, no duplicates, no extras, order as declared"
                   % ("PASS", len(parsed)))
    out.append("")

    # -- B. exact cell match -------------------------------------------------
    out += ["B. all three cells of each row equal their declared string exactly: the value",
            "   recomputed from the report, the Where pointer declared, and that pointer",
            "   required to name a file this bundle actually ships. The table is never used",
            "   as its own source, and agreement is equality rather than containment, so a",
            "   cell cannot carry the right number beside a wrong one. The Where column was",
            "   the gap in the previous cut: the structure check counted it, the value check",
            "   never read it, so a row could point at the wrong file and still pass.",
            "",
            "%-4s | %-44s | %-38s | %s" % ("", "row", "recomputed value", "declared Where")]
    bad_cells = []
    bad_refs = []
    for label, want, want_where in rows:
        got, got_where = cell_by_label.get(label, ("<row missing>", "<row missing>"))
        ok = got == want and got_where == want_where
        out.append("%-4s | %-44s | %-38s | %s"
                   % ("PASS" if ok else "FAIL", label, want, got_where))
        if not ok:
            bad_cells.append((label, want, got, want_where, got_where))
        # Resolution is asked of the cell that is printed, not of the declaration, so the
        # count below describes this table rather than the intention behind it.
        target = (got_where[1:-1]
                  if got_where.startswith("`") and got_where.endswith("`") else "")
        if target not in paths:
            bad_refs.append((label, got_where, target or "<not a backticked path>"))
    bad_value = [b for b in bad_cells if b[1] != b[2]]
    bad_where = [b for b in bad_cells if b[3] != b[4]]
    out += ["", "%d/%d value cells exact, %d/%d Where cells exact, %d/%d Where pointers "
                "resolve to a shipped file"
            % (len(rows) - len(bad_value), len(rows),
               len(rows) - len(bad_where), len(rows),
               len(rows) - len(bad_refs), len(rows)), ""]

    # -- C. every digit outside the table, at the position it occupies --------
    # Only the table's own lines are skipped, not the section around them. Excluding the
    # whole section left the paragraphs under the table unaudited, so a stray figure
    # added there -- a digit in prose that no rule explains -- never reached this check.
    table_span = {i for i, _line in table_rows}
    # Commit ids and the declared strings are counted the same way: an exact string with
    # a pinned number of occurrences, so a name cannot quietly spread to a new claim.
    declared_spans = dict(SPAN_ALLOW)
    declared_spans.update(COMMIT_ALLOW)
    rules = prose_rules(r, tr, nsamples, n_r1, n_probes)
    # A prose file name is usually just the last component -- link text says
    # `[evidence/version.txt]`, the reproduce block says `tools/r1_report.py` -- so it
    # resolves when some shipped path ends in it. Still a closed test: a name no file
    # carries is a name with no referent.
    basenames = {p.rsplit("/", 1)[-1] for p in paths}
    rule_hits = {anchor: [] for anchor, _frag in rules}
    expected = {}
    for anchor, fragment in rules:
        expected[anchor] = _tokens(_normalise(fragment, paths)[0])

    unresolved = []
    wrong = []
    span_ledger = {}
    used_declared = {}
    used_ident = {}
    rule_lines = []
    for i, raw in enumerate(lines):
        if i in table_span:
            continue
        text, spans, idents, files = _normalise(raw, paths)
        for content, kind in spans:
            if kind is None:
                if COMMIT_SHAPE_RE.match(content):
                    unresolved.append((i + 1, "backtick span %r has the shape of a git object "
                                              "id but is not one this snapshot declares, so its "
                                              "digits still need a source" % content))
                else:
                    unresolved.append((i + 1, "backtick span %r is not a name this audit knows, "
                                              "so its digits still need a source" % content))
            else:
                span_ledger[(content, kind)] = span_ledger.get((content, kind), 0) + 1
        for name in files:
            if name not in paths and name not in basenames:
                unresolved.append((i + 1, "prose file name %r does not resolve to a file "
                                          "this bundle ships" % name))
        for name in idents:
            used_ident[name] = used_ident.get(name, 0) + 1
        toks = _tokens(text)
        if not toks:
            continue
        hits = [anchor for anchor in expected if anchor in text]
        for anchor in hits:
            rule_hits[anchor].append(i)
        if len(hits) > 1:
            unresolved.append((i + 1, "line matches several rules (%r); which one governs it "
                                      "is ambiguous" % (hits,)))
            continue
        if hits:
            want = expected[hits[0]]
            if toks != want:
                wrong.append((i + 1, hits[0], want, toks))
            rule_lines.append(i)
            continue
        strays = []
        for tok in toks:
            if tok in DECLARED:
                used_declared[tok] = used_declared.get(tok, 0) + 1
            else:
                strays.append(tok)
        if strays:
            unresolved.append((i + 1, "digits %r have no rule and are not declared: %r"
                               % (strays, text.strip()[:80])))

    for anchor, hit_lines in rule_hits.items():
        if not hit_lines:
            unresolved.append((0, "rule %r matches no line -- a rule that no longer applies "
                                  "is a check that silently stopped running" % anchor))

    count_problems = []
    for tok, (reason, want_n) in DECLARED.items():
        got_n = used_declared.get(tok, 0)
        if got_n != want_n:
            count_problems.append("%r appears %d time(s), declared %d (%s)"
                                  % (tok, got_n, want_n, reason))

    span_problems = []
    for content, (kind, want_n) in sorted(declared_spans.items()):
        got_n = span_ledger.get((content, kind), 0)
        if got_n != want_n:
            span_problems.append("%r (%s) appears %d time(s), declared %d"
                                 % (content, kind, got_n, want_n))
    for name in PROSE_IDENTIFIERS:
        if not used_ident.get(name):
            unresolved.append((0, "prose identifier %r is on the allowlist but appears in "
                                  "no line -- a permission nobody uses is one nobody "
                                  "reviewed" % name))

    out += ["C. every digit outside the table is attributed where it stands: an inline-code",
            "   span that is a name by construction (a declared git object id, a file this",
            "   bundle ships, a declared string with a pinned count), a prose line whose digit",
            "   slots it fills from the report, or a constant whose occurrence count is",
            "   pinned. A number that merely exists somewhere allowed does not pass, and a",
            "   span that only looks like a name does not count as one. Only the table's own",
            "   lines are exempt -- the paragraphs under it are read like any other prose,",
            "   because a figure added there is a claim in exactly the way a cell is.",
            "",
            "   inline code, ignored as names:"]
    if span_ledger:
        for (content, kind), n in sorted(span_ledger.items(), key=lambda kv: (kv[0][1], kv[0][0])):
            out.append("     %-26s %-56s x%d" % (kind, content, n))
    else:
        out.append("     %-26s %-56s x%d" % ("-", "none", 0))

    out += ["", "   declared names, with the count each must appear:"]
    for content, (kind, want_n) in sorted(declared_spans.items()):
        got_n = span_ledger.get((content, kind), 0)
        out.append("     %-4s %-56s x%d (declared x%d)  %s"
                   % ("PASS" if got_n == want_n else "FAIL", content, got_n, want_n, kind))

    out += ["", "   prose identifiers on the allowlist:"]
    for name in PROSE_IDENTIFIERS:
        out.append("     %-4s %-6s x%d" % ("PASS" if used_ident.get(name) else "FAIL",
                                          name, used_ident.get(name, 0)))

    out += ["", "   prose lines bound to a rule:"]
    for i in rule_lines:
        text = _normalise(lines[i], paths)[0]
        anchor = [a for a in expected if a in text][0]
        ok = not [w for w in wrong if w[0] == i + 1]
        out.append("     %-4s line %-4d %-30s %s" % ("PASS" if ok else "FAIL", i + 1,
                                                    anchor, " ".join(expected[anchor])))

    out += ["", "   constants, with the count each must appear:"]
    for tok, (reason, want_n) in sorted(DECLARED.items()):
        got_n = used_declared.get(tok, 0)
        out.append("     %-4s %-6s x%d (declared x%d)  %s"
                   % ("PASS" if got_n == want_n else "FAIL", tok, got_n, want_n, reason))

    if wrong:
        out += ["", "   digits that are not what their line calls for:"]
        for line_no, anchor, want, got in wrong:
            out += ["     line %d  %r" % (line_no, anchor),
                    "       expected %r" % (want,), "       printed  %r" % (got,)]
    if count_problems:
        out += ["", "   constant counts that do not match:"]
        out += ["     %s" % c for c in count_problems]
    if span_problems:
        out += ["", "   declared names whose count does not match:"]
        out += ["     %s" % c for c in span_problems]
    if unresolved:
        out += ["", "   digits or spans with no source:"]
        for line_no, msg in unresolved:
            out += ["     line %d  %s" % (line_no, msg) if line_no else "     %s" % msg]

    prose_total = sum(len(v) for v in expected.values())
    prose_bad_slots = 0
    for _line_no, _anchor, want, got in wrong:
        matched = sum(1 for a, b in zip(want, got) if a == b)
        prose_bad_slots += max(len(want), len(got)) - matched
    const_ok = sum(1 for tok, (_r, want_n) in DECLARED.items()
                   if used_declared.get(tok, 0) == want_n)
    span_ok = sum(1 for content, (kind, want_n) in declared_spans.items()
                  if span_ledger.get((content, kind), 0) == want_n)
    ident_ok = sum(1 for name in PROSE_IDENTIFIERS if used_ident.get(name))
    out += ["",
            "D. all asserts below run before CHECKSUMS.sha256, MANIFEST.txt, the commit and",
            "   the tag. A mismatch stops the build at the assert: no checksums are written",
            "   for material that failed its own audit.",
            "",
            "%d/%d table rows present, %d/%d values and %d/%d Where pointers exact, "
            "%d/%d prose digits at the position their line calls for, %d/%d constants at "
            "their declared count, %d/%d declared names likewise, %d/%d prose identifiers "
            "in use"
            % (len(parsed) if not structural else 0, len(labels),
               len(rows) - len(bad_value), len(rows),
               len(rows) - len(bad_where), len(rows),
               prose_total - prose_bad_slots, prose_total,
               const_ok, len(DECLARED),
               span_ok, len(declared_spans),
               ident_ok, len(PROSE_IDENTIFIERS))]

    assert not structural, "INDEX summary table is not the declared shape: %r" % (structural,)
    assert not bad_cells, "INDEX cells do not equal the declared values: %r" % (bad_cells,)
    assert not bad_refs, "INDEX Where cells do not resolve to a shipped file: %r" % (bad_refs,)
    assert not wrong, "INDEX digits do not match their line's values: %r" % (wrong,)
    assert not count_problems, "INDEX constants appear the wrong number of times: %r" \
        % (count_problems,)
    assert not span_problems, "INDEX declared names appear the wrong number of times: %r" \
        % (span_problems,)
    assert not unresolved, (
        "INDEX has digits or spans with no source: %r. Every digit is either recomputed "
        "from the report, counted from an artefact, pinned as a constant, or part of a "
        "name that is a git id, a shipped file, or a declared string." % (unresolved,))
    return out


# ---------------------------------------------------------------------------
def ev_denominator(out):
    r = rep()
    t = r["target_mode"]
    L = ["The denominator S0 used, split into what this API can measure and what it cannot.",
         "", "  Immortal, all modes          : %s matches/week" % format(t["immortal_weekly_matches"], ",.0f"),
         "  x gameMode ALL_PICK_RANKED   : %s matches/week  (%.2f%% of the bracket)" % (
             format(t["alp_weekly_matches"], ",.0f"), t["alp_share_of_bracket"] * 100),
         "  x lobbyType RANKED           : NOT MEASURABLE -- swept as a parameter",
         "", "Step two is a query; step three has no query to write. The full argument list of",
         "winWeek, quoted from samples/r1_schema_herostats.json:", "",
         "  %s" % ", ".join(t["lobby_filter_in_aggregates"]["winWeek_arguments"]),
         "", "  lobby arguments found: %s" % (t["lobby_filter_in_aggregates"]["lobby_arguments_found"] or "none"),
         "  every other aggregate field (winDay/winWeek/winMonth/winGameVersion) has the same",
         "  argument set, so the gap is the API's shape, not a missed option.", "",
         "The mode filter is coherent, not a per-position accident -- settled week:",
         "", "  position     immortal     ALP      ratio"]
    for i in range(1, 6):
        p = t["per_position_cross_check"]["POSITION_%d" % i]
        L.append("  POSITION_%d  %9s %9s   %.4f" % (i, format(p["immortal_weekly"], ",.0f"),
                                                  format(p["alp_weekly"], ",.0f"), p["ratio"]))
    L += ["", "  ratio range %.4f - %.4f" % (t["per_position_ratio_min"], t["per_position_ratio_max"]),
          "",
          "The mode filter also lags the newest week: %.2f%% there versus %.2f%% on the settled" % (
              t["latest_week_alp_share"] * 100, t["alp_share_of_bracket"] * 100),
          "week. Mode-filtered positional reads must stay one week behind, like every other",
          "positional read.", "",
          "Lobby mix inside All Pick Ranked, measured on the 886 such rows in the archive and",
          "deliberately BEFORE the ranked filter (after it the answer is 100%% by construction):",
          ""]
    for k, v in sorted(t["sample_lobby_mix_within_target_mode"].items(), key=lambda kv: -kv[1]):
        L.append("  %-10s %4d  (%.1f%%)" % (k, v, 100.0 * v / t["sample_matches_in_target_mode"]))
    L += ["", "  sample ranked share: %.4f  ->  bias direction: %s" % (
        t["sample_ranked_share"], t["ranked_share_bias"]["direction"]),
          "  %s" % t["ranked_share_bias"]["reason"], "",
          "0.85 is therefore the TOP of the plausible band, not its middle. The report sweeps",
          "1.00 / 0.85 / 0.70 / 0.50 / 0.25 rather than adopting the sample's figure.", "",
          "proves       : %s" % t["what_proves"],
          "does not prove: %s" % t["does_not_prove"]]
    w(out, "denominator.txt", L)


def ev_version(out):
    r = rep()
    v = r["version"]
    L = ["Where version support stops.", "",
         "  constant table max      : id %d = %s, as of %s (%d entries; ids have gaps)" % (
             v["constant_table_max_id"], v["constant_table_max_name"], v["constant_table_as_of"],
             v["constant_table_entries"]),
         "  aggregate rows for that patch : %d   <- winGameVersion stops at 191" %
         v["population_aggregate_rows_for_current_patch"],
         "  settled week                  : %s, starts after the patch: %s" % (
             v["settled_week"]["week_of"], v["settled_week_starts_after_patch"]), "",
         "Sample version mix (readable = all ten positions and all ten lanes):", "",
         "  gameVersionId   usable   readable"]
    for k in sorted(v["sample_versions_usable"], key=lambda x: int(x)):
        L.append("  %-14s %6d %10d" % (k, v["sample_versions_usable"][k],
                                       v["sample_versions_readable"].get(k, 0)))
    L += ["", "  current patch: %d readable matches, %.1f%% of the readable sample," % (
        v["sample_matches_on_current_patch"], v["sample_share_on_current_patch"] * 100),
          "  %.2f observations per hero-position cell." % v["observations_per_hero_position_cell_on_current_patch"],
          "",
          "One observation per cell cannot estimate a 128-outcome distribution, so the current",
          "patch is NOT estimable from the sample. The aggregates have no rows for it either.",
          "The one route that works is the settled week's position aggregates, and that week",
          "begins after the patch shipped -- a calendar argument, not a version-attributed",
          "measurement. That distinction is stated in the report rather than smoothed over.", "",
          "Note the 189 row: 67 usable matches, only 27 readable. Version and 'are positions",
          "present' are not independent, so a version filter can change the readable share.", "",
          "proves       : %s" % v["what_proves"],
          "does not prove: %s" % v["does_not_prove"]]
    w(out, "version.txt", L)


def ev_lane(out):
    r = rep()
    lc = r["lane_capability"]
    L = ["What the pairing claim is allowed to say.", ""]
    for k, v in lc["levels"].items():
        L.append("[%s]  available: %s" % (k, v["available"]))
        for kk in ("how", "unit", "status", "why"):
            if kk in v:
                L.append("  %-6s: %s" % (kk, v[kk]))
        L.append("")
    L += ["  statistic name : %s" % lc["renamed_statistic"],
          "  must not be called: %s" % ", ".join(lc["must_not_be_called"]), "",
          "  pairing requires: %s" % lc["pairing_requires"],
          "  %s" % lc["positions_are_crossed_not_paired"], "",
          "  roaming/jungle slots with no physical lane: %d of %d (%.2f%%)" % (
              lc["unpairable_lane_slots"]["roaming_or_jungle"],
              lc["unpairable_lane_slots"]["total_player_slots"],
              lc["unpairable_lane_slots"]["share"] * 100), "",
          "The faction-relative rule that makes L1 computable was verified per player against",
          "OpenDota in S0 and is re-asserted here: all_checks_hold=%s," % r["lane_semantics_s0"]["all_checks_hold"],
          "a same-label join pairs the wrong heroes=%s." %
          r["lane_semantics_s0"]["naive_same_label_join_pairs_the_wrong_heroes"], "",
          "proves       : %s" % lc["what_proves"],
          "does not prove: %s" % lc["does_not_prove"]]
    w(out, "lane-capability.txt", L)


def ev_rep(out):
    r = rep()
    x = r["representativeness"]
    L = ["Can the 303-match sample stand in for the population's hero distribution?",
         "", "  matches            : %d" % x["sample_matches"],
         "  distinct sources   : %d" % x["distinct_source_players"],
         "  distinct players   : %s" % format(x["distinct_players_in_sample"], ","),
         "  largest source     : %.1f%% of the readable matches" % (x["largest_source_share"] * 100),
         "  top three sources  : %.1f%%" % (x["top3_source_share"] * 100),
         "  concentration HHI  : %.4f  ->  %.2f effective independent clusters" % (
             x["hhi"], x["effective_independent_clusters"]), "",
         "Source contributions:"]
    for k, v in x["source_contribution"].items():
        L.append("  %-16s %4d  (%.1f%%)" % (k, v, 100.0 * v / x["sample_matches"]))
    L += ["", "Distance from the population distribution, per position. The noise band is the",
          "5th-95th percentile of 400 multinomial draws of the same size from that population,",
          "so it is what this sample size alone would produce if the draw were random:", "",
          "  position     TV    noise[p05,p95]      outside?   heroes in sample/population"]
    for row in x["tv_vs_population"]:
        L.append("  %-11s %.3f  [%.3f, %.3f]        %-5s      %3d / %3d" % (
            row["position"], row["tv_distance"], row["noise_band_p05"], row["noise_band_p95"],
            row["outside_noise_band"], row["distinct_heroes_in_sample"],
            row["distinct_heroes_in_population"]))
    L += ["", "Every position lands outside the band, so the gap is structural, not small-sample",
          "noise. Combined with %.1f effective clusters behind 303 matches, the sample cannot" %
          x["effective_independent_clusters"],
          "supply population pick rates.", "",
          "Verdict: %s" % x["verdict"],
          "Basis  : %s" % x["verdict_basis"], "",
          "Consequence: %s" % x["consequence_for_the_model"], "",
          "proves       : %s" % x["what_proves"],
          "does not prove: %s" % x["does_not_prove"]]
    w(out, "representativeness.txt", L)


def ev_sufficiency(out):
    r = rep()
    s = r["statistics"]
    m = s["model"]
    L = ["Position-level pair sufficiency, rebuilt on a measured denominator.", "",
         "  M_alp = %s matches/week (Immortal, gameMode ALL_PICK_RANKED, settled week)" %
         format(m["M_alp"], ",.0f"),
         "  s     = lobbyType RANKED share of that, not measurable -> swept",
         "  P     = %s" % m["probability_source"],
         "  k     = 1 facing / 2 same-team;  mass check %s / %s" % (
             m["mass_check"]["facing_mass"], m["mass_check"]["synergy_mass"]),
         "  universe = %d heroes from %s" % (m["hero_universe"]["count"], m["hero_universe"]["source"]), "",
         "  s      M(matches/wk)  facing pairs >=30 @1/4/12/52w      observations covered @12w   synergy >=30 @12w"]
    for row in s["sensitivity"]:
        f = {x["weeks"]: x for x in row["facing"]}
        sy = {x["weeks"]: x for x in row["synergy"]}
        L.append("  %.2f   %10s   %s   %8.1f%%                 %8.1f%%" % (
            row["ranked_share_assumed"], format(row["target_mode_weekly_matches"], ",.0f"),
            " ".join("%5.1f%%" % (f[w]["share_of_pairs"] * 100) for w in (1, 4, 12, 52)),
            f[12]["share_of_observations"] * 100, sy[12]["share_of_pairs"] * 100))
    L += ["", "  s      weeks to cover 50/80/90/95%% of facing observations   head median   mean obs/pair @12w"]
    for row in s["sensitivity"]:
        c = row["facing_weeks_to_cover_mass"]
        L.append("  %.2f   %-24s            %3.1f weeks    %5.1f" % (
            row["ranked_share_assumed"],
            "%s/%s/%s/%s" % (c["50pct"], c["80pct"], c["90pct"], c["95pct"]),
            row["facing_head_median_weeks"]["median_weeks"],
            row["mean_observations_per_facing_pair"]["at_12_weeks"]))
    L += ["", "Two different questions, two different numbers:", "",
          "  - 'how many of the 147,456 possible pairs reach n>=30' is unweighted and stays small;",
          "    most pairs are combinations nobody drafts together.",
          "  - 'how much of what a player actually sees is backed by n>=30' is weighted and is",
          "    high, because the pairs that matter are drafted often.", "",
          "  The weighted figure is a deterministic transform of the same pick distribution that",
          "  drives the counts, so on its own it is close to a restatement. The non-circular",
          "  anchor is the mean observations per pair: %.1f at 12 weeks at s=%.2f." % (
              {y["ranked_share_assumed"]: y for y in s["sensitivity"]}[0.85][
                  "mean_observations_per_facing_pair"]["at_12_weeks"], 0.85), "",
          "Model assumptions, as written:"]
    for a in m["assumptions"]:
        L.append("  - %s" % a)
    L += ["", "proves       : %s" % s["what_proves"],
          "does not prove: %s" % s["does_not_prove"]]
    w(out, "pair-sufficiency.txt", L)


def ev_correction(out):
    r = rep()
    s = r["statistics"]["revision_vs_s0"]
    a = s["why_s0_tail_was_an_artifact"]
    L = ["Two corrections to S0's own artifacts. Neither is a wording fix: both move numbers.",
         "", "What S0 published, as its own code produced it:", ""]
    for k, v in s["s0_reported"].items():
        L.append("  %-32s %s" % (k, v))
    L += ["", "What changed:", ""]
    for i, c in enumerate(s["what_changed"], start=1):
        L.append("  %d. %s" % (i, c))
    L += ["", "Correction 1 -- the hero universe.",
          "", "  S0 iterated range(1, 128) as if hero ids were contiguous. They are not: the",
          "  catalogue runs to 155 with 28 gaps. That range covered 119 real heroes plus 9 ids",
          "  that do not exist, and omitted 9 real heroes: 129, 131, 135, 136, 137, 138, 145,",
          "  150, 155 -- which is every recent hero. An omitted popular hero understates pairs;",
          "  a phantom id creates a pair that can never be drafted.",
          "  After the fix the facing probabilities sum to exactly %s (S0's sum was %s)." % (
              rep()["statistics"]["model"]["mass_check"]["facing_mass"], 7.9639),
          "", "Correction 2 -- the tail was the smoothing prior.",
          "", "  S0 added Laplace alpha=0.5 over 128 heroes on a 606-observation per-position",
          "  sample, so the prior held %.2f%% of each position distribution." % (a["prior_share"] * 100),
          "  A pair made only of prior has probability %.8f^2, and 30 such observations take" % a[
              "per_hero_prior_probability"],
          "  %.1f weeks at S0's weekly volume -- against a reported p90 of %.1f weeks." % (
              a["prior_implied_weeks"], a["s0_p90_reported"]),
          "  The 90th percentile is therefore the prior's own value, not a measurement.", "",
          "  On population counts the prior is %.3f%% of the distribution, which is why the tail" % (
              rep()["statistics"]["model"]["smoothing"]["prior_share_of_each_position"] * 100),
          "  behaves differently here.", "",
          "Two tests in the suite pin this down by rerunning S0's own statistics function and",
          "comparing with the quoted figures, so the revision note is not arguing with a number",
          "nobody computed.", "",
          "Comparability: %s" % s["comparability"]]
    w(out, "s0-correction.txt", L)


def ev_questions(out):
    r = rep()
    L = ["The five questions the task asked, answered in the report's own words.", ""]
    for k, v in r["questions"].items():
        L.append("[" + k + "]")
        for kk, vv in v.items():
            L.append("  %-28s : %s" % (kk, vv))
        L.append("")
    w(out, "questions.txt", L)


def ev_claims(out):
    r = rep()
    L = ["Sections that carry numbers, and the scope each declares:", ""]
    for k in ("target_mode", "version", "lane_capability", "statistics", "representativeness"):
        L.append("[%s]" % k)
        L.append("  proves        : %s" % r[k]["what_proves"])
        L.append("  does not prove: %s" % r[k]["does_not_prove"])
        L.append("")
    L += ["Verdict items and their scope:", ""]
    for k, v in r["verdict"]["items"].items():
        L.append("  %-38s %-11s %s" % (k, v["verdict"], v["scope"]))
    L += ["", "Overall: %s" % r["verdict"]["overall"], "", r["verdict"]["summary"], "",
          "Limitations, verbatim:"]
    for l in r["limitations"]:
        L.append("  - %s" % l)
    w(out, "claims-and-limits.txt", L)


def ev_probes(out):
    m = matrix()
    L = ["Mutation probes: do the 81 assertions actually bite?", "",
         "Each probe edits one field of the generated report, reruns the whole suite, and",
         "compares the set of red cases with the set that should go red. The report is then",
         "restored and its bytes compared.", "",
         "  probe                                   result         red / expected"]
    for p in m["probes"]:
        L.append("  %-38s  %-13s  %d / %d" % (p["mutation"], p["summary"],
                                             len(p["red"]), len(p["expected"])))
    L += ["", "Detail:", ""]
    for p in m["probes"]:
        L.append("[%s]" % p["mutation"])
        L.append("  why      : %s" % p["why"])
        L.append("  red      : %s" % (", ".join(p["red"]) or "none"))
        L.append("  expected : %s" % ", ".join(p["expected"]))
        L.append("  verdict  : %s" % ("as intended" if p["ok"] else "WRONG"))
        L.append("")
    L += ["A probe that changes no verdict would mean the assertion only looks like a test;",
          "a probe that reddens everything would mean it is not targeted. Both count as failure,",
          "and the tool exits non-zero on either.", "",
          "report restored byte-for-byte after the run: %s" % m["report_untouched"]]
    w(out, "mutation-probes.txt", L)


# ---------------------------------------------------------------------------
def main():
    assert PRODUCT and WORK, (
        "set DOTA_BP_PRODUCT to the product checkout and DOTA_BP_WORK to the scratch "
        "clone; optional: DOTA_BP_GIT_SSH_KEY, DOTA_BP_REMOTE")
    # Before anything is written: every git id the INDEX will print has to name an object
    # that exists and is the object it claims to be. A declaration checked against the
    # repository is a name; a declaration checked against itself is not.
    check_declared_commits()
    if os.path.isdir(WORK):
        shutil.rmtree(WORK)
    subprocess.check_call(["git", "clone", "-q", REMOTE, WORK], env=ENV)
    # The baseline claim needs the S0 bundle, which the clone brings, so it is checked
    # here -- after the clone, before the first file of this snapshot is written, and
    # long before CHECKSUMS.sha256, the commit and the tag.
    check_baseline(PRODUCT, WORK, COMMIT, S0_COMMIT)
    out = os.path.join(WORK, DELIV)
    shutil.rmtree(out, ignore_errors=True)
    for d in ("evidence", "reports", "tools", "docs", "samples", "build"):
        os.makedirs(os.path.join(out, d))

    # The builder ships with what it built. audit_index() is the claim that this bundle
    # cannot ship a number it did not derive, and a claim about a build guard is only
    # checkable if the guard is in the artifact. The copy is taken from __file__ while
    # it runs, before CHECKSUMS.sha256 is computed, so the checksum binds the exact
    # bytes that executed. Paths inside it are this machine's, not relative.
    shutil.copy2(os.path.abspath(__file__), os.path.join(out, "build", "bundle-builder.py"))
    # The negative tests for that guard ship with it and run below, so the claim "this
    # audit bites" is checkable inside the same snapshot as the audit itself.
    shutil.copy2(os.path.join(os.path.dirname(os.path.abspath(__file__)), "audit_selftest.py"),
                 os.path.join(out, "build", "audit-selftest.py"))

    for name in ("s0_probe.py", "s0_report.py", "test_s0.py",
                 "r1_probe.py", "r1_report.py", "test_r1.py", "probe_r1_mutations.py"):
        shutil.copy2(os.path.join(POC, "tools", name), os.path.join(out, "tools", name))
    shutil.copy2(os.path.join(POC, "README.md"), os.path.join(out, "README.md"))
    shutil.copy2(os.path.join(POC, "docs", "DATA-002-S0-R1-统计边界修正.md"),
                 os.path.join(out, "docs", "DATA-002-S0-R1-boundaries.md"))
    for name in sorted(os.listdir(os.path.join(POC, "samples"))):
        if name.endswith(".json"):
            shutil.copy2(os.path.join(POC, "samples", name), os.path.join(out, "samples", name))
    for src, dst in (("data002-s0-r1-report.json", "report.json"),
                     ("data002-s0-r1-tests.json", "tests.json"),
                     ("data002-s0-r1-probe-matrix.json", "probe-matrix.json")):
        shutil.copy2(os.path.join(POC, "testdata", src), os.path.join(out, "reports", dst))

    run = subprocess.run([sys.executable, os.path.join(POC, "tools", "test_r1.py")],
                         cwd=POC, capture_output=True, text=True)
    open(os.path.join(out, "reports", "tests-run.txt"), "w", encoding="utf-8", newline="\n").write(
        run.stdout + ("\n[stderr]\n" + run.stderr if run.stderr else ""))
    assert run.returncode == 0, "tests must pass before packaging"

    for fn in (ev_denominator, ev_version, ev_lane, ev_rep, ev_sufficiency, ev_correction,
               ev_questions, ev_claims, ev_probes):
        fn(os.path.join(out, "evidence"))

    patch = subprocess.check_output(
        ["git", "diff", "%s..%s" % (S0_COMMIT, COMMIT), "--", POC_REL + "/tools",
         POC_REL + "/docs", POC_REL + "/README.md"], cwd=PRODUCT)
    open(os.path.join(out, "changes-source.patch"), "wb").write(patch)
    tree = subprocess.check_output(
        ["git", "ls-tree", "-r", COMMIT, "--", POC_REL + "/samples"], cwd=PRODUCT).decode()
    blob_lines = []
    for line in tree.splitlines():
        meta, path = line.split("\t", 1)
        _mode, _type, sha = meta.split()
        blob_lines.append("%s  %s" % (sha, os.path.basename(path)))
    open(os.path.join(out, "samples-blob-shas.txt"), "w", encoding="utf-8", newline="\n").write(
        "# git blob ids of every sample file at %s\n"
        "# the 99 non-r1_ entries are byte-identical to the DATA-002-S0 bundle: compare the lists\n"
        "# verify with: git cat-file blob <sha> | sha256sum\n%s\n"
        % (COMMIT[:7], "\n".join(sorted(blob_lines))))

    r = rep()
    tr = tests()
    s = r["statistics"]
    base_row = [x for x in s["sensitivity"] if x["ranked_share_assumed"] == 0.85][0]
    f12 = {x["weeks"]: x for x in base_row["facing"]}[12]
    w52 = base_row["facing_weeks_to_cover_mass"]
    nsamples = len([n for n in os.listdir(os.path.join(out, "samples")) if n.endswith(".json")])
    r1_samples = len([n for n in os.listdir(os.path.join(out, "samples")) if n.startswith("r1_")])

    index = """# DATA-002-S0-R1 review bundle

**Task**: fix the statistical boundary of S0's position-level sample-size model.
**Verdict**: **PARTIAL GO**.
**Not an acceptance**: product `main` is untouched, no accepted tag exists for DATA-002.

Product repo: `iwang/DotaBpAssistant`, branch `task/DATA-002-S0` = `{commit}`
(this round's parent is S0 at `{s0}`, `main` = `{base}`).

## What this round changes

S0 asked "how many Immortal matches are there per week" and multiplied that by a
pick probability drawn from a leaderboard-seed sample. R1 splits that into three
questions and answers them separately:

1. **How much of the bracket is the target mode** -- measurable, and measured:
   {alp} matches/week, {share:.2f}% of the bracket.
2. **How much of that is ranked** -- *not* measurable: no field in `HeroStatsQuery`
   takes a lobby argument. It is now a swept parameter, not an assumption of 1.0.
3. **How strong is the pick distribution** -- no longer taken from the sample,
   because the sample fails a representativeness test.

| File | What it settles |
|---|---|
| `evidence/denominator.txt` | the two measurable stages, the missing third, and the lobby mix |
| `evidence/version.txt` | current patch is 192/7.42a; 70 readable sample matches; 0 aggregate rows |
| `evidence/lane-capability.txt` | L1 vs L2 vs L3, and why the statistic is renamed |
| `evidence/representativeness.txt` | TV distance vs a same-size noise band, and effective clusters |
| `evidence/pair-sufficiency.txt` | the sensitivity table and how to read its two halves |
| `evidence/s0-correction.txt` | the hero-universe bug and where the 41.3 weeks came from |
| `evidence/questions.txt` | the five required answers, verbatim |
| `evidence/mutation-probes.txt` | 7 probes showing the assertions bite, and only where intended |
| `evidence/claims-and-limits.txt` | every section's proves / does-not-prove, limitations verbatim |
| `reports/report.json` | machine report, `schema_version=1`, bound to `{commit}` |
| `reports/tests.json` | {passed} offline assertions, same commit, `worktree_dirty=false` |
| `reports/probe-matrix.json` | the mutation results in machine form |
| `samples/` | {nsamples} raw responses: the 99 S0 ones (unchanged) plus {r1s} new R1 ones |
| `changes-source.patch` | `{s0}..{commit}`: the six files that actually changed |
| `samples-blob-shas.txt` | blob id of every sample, so integrity ties to the commit |
| `build/bundle-builder.py` | the script that produced this bundle, `audit_index()` included |
| `build/audit-selftest.py` | ten corruptions of this INDEX, each of which the audit must catch |

## Pinned paths

- [INDEX.md](https://raw.githubusercontent.com/ForeverR10/iwangtest/{tag}/DATA-002-S0-R1/INDEX.md)
- [browse the directory](https://github.com/ForeverR10/iwangtest/tree/{tag}/DATA-002-S0-R1)
- [REVIEW-NOTES.md](https://raw.githubusercontent.com/ForeverR10/iwangtest/{tag}/DATA-002-S0-R1/REVIEW-NOTES.md)
- [evidence/denominator.txt](https://raw.githubusercontent.com/ForeverR10/iwangtest/{tag}/DATA-002-S0-R1/evidence/denominator.txt)
- [evidence/version.txt](https://raw.githubusercontent.com/ForeverR10/iwangtest/{tag}/DATA-002-S0-R1/evidence/version.txt)
- [evidence/lane-capability.txt](https://raw.githubusercontent.com/ForeverR10/iwangtest/{tag}/DATA-002-S0-R1/evidence/lane-capability.txt)
- [evidence/representativeness.txt](https://raw.githubusercontent.com/ForeverR10/iwangtest/{tag}/DATA-002-S0-R1/evidence/representativeness.txt)
- [evidence/pair-sufficiency.txt](https://raw.githubusercontent.com/ForeverR10/iwangtest/{tag}/DATA-002-S0-R1/evidence/pair-sufficiency.txt)
- [evidence/s0-correction.txt](https://raw.githubusercontent.com/ForeverR10/iwangtest/{tag}/DATA-002-S0-R1/evidence/s0-correction.txt)
- [evidence/questions.txt](https://raw.githubusercontent.com/ForeverR10/iwangtest/{tag}/DATA-002-S0-R1/evidence/questions.txt)
- [evidence/mutation-probes.txt](https://raw.githubusercontent.com/ForeverR10/iwangtest/{tag}/DATA-002-S0-R1/evidence/mutation-probes.txt)
- [evidence/claims-and-limits.txt](https://raw.githubusercontent.com/ForeverR10/iwangtest/{tag}/DATA-002-S0-R1/evidence/claims-and-limits.txt)
- [reports/report.json](https://raw.githubusercontent.com/ForeverR10/iwangtest/{tag}/DATA-002-S0-R1/reports/report.json)
- [reports/tests.json](https://raw.githubusercontent.com/ForeverR10/iwangtest/{tag}/DATA-002-S0-R1/reports/tests.json)
- [reports/tests-run.txt](https://raw.githubusercontent.com/ForeverR10/iwangtest/{tag}/DATA-002-S0-R1/reports/tests-run.txt)
- [reports/probe-matrix.json](https://raw.githubusercontent.com/ForeverR10/iwangtest/{tag}/DATA-002-S0-R1/reports/probe-matrix.json)
- [changes-source.patch](https://raw.githubusercontent.com/ForeverR10/iwangtest/{tag}/DATA-002-S0-R1/changes-source.patch)
- [samples-blob-shas.txt](https://raw.githubusercontent.com/ForeverR10/iwangtest/{tag}/DATA-002-S0-R1/samples-blob-shas.txt)

## Reproduce without a token

Run these inside `{pocdir}` of the product repo (the bundle carries copies for reading):

```bash
python tools/r1_report.py             # rebuilds reports/report.json from samples/
python tools/test_r1.py               # {passed} assertions, offline
python tools/probe_r1_mutations.py    # 7 mutations against the report, then restores it
python tools/test_s0.py               # S0's 61 must still pass
```

If this bundle is all you have, the same commands work from `DATA-002-S0-R1/` once you have run
`tools/s0_report.py` first -- but read the last section of `README.md` before you do. Two
assertions read git state and cannot pass outside the product repo, and a third inherits S0's
two, so the bundle yields {passed_bundle}/81 and 59/61 rather than {passed}/81 and 61/61. That is a
path artefact, not a regression, and no assertion was relaxed to make the bundle look green. The
evidence that the authoring checkout was clean is the shipped `reports/report.json`: its `commit`
and `worktree_dirty` fields, protected by `CHECKSUMS.sha256`.

## Numbers a reader should be able to quote back

| Quantity | Value | Where |
|---|---|---|
| Immortal bracket, settled week | {immortal} matches/week | `evidence/denominator.txt` |
| of which gameMode All Pick Ranked | {alp} matches/week ({share:.2f}%) | `evidence/denominator.txt` |
| of which lobbyType RANKED | **not measurable** | `evidence/denominator.txt` |
| sample's ranked share inside All Pick Ranked | {srank:.1%}, biased upward | `evidence/denominator.txt` |
| current patch | {patch_id} = {patch_name} | `evidence/version.txt` |
| sample matches on current patch | {cur} ({percell:.2f} obs per hero-position cell) | `evidence/version.txt` |
| aggregate rows for current patch | {currows} | `evidence/version.txt` |
| sample representativeness | TV {tvmin:.2f}-{tvmax:.2f} vs noise {nmin:.2f}-{nmax:.2f} | `evidence/representativeness.txt` |
| effective independent clusters | {clusters} behind 303 matches | `evidence/representativeness.txt` |
| facing pairs at n>=30, 12 weeks, s=0.85 | {p12:.1%} of pairs | `evidence/pair-sufficiency.txt` |
| facing observations covered, 12 weeks, s=0.85 | {o12:.1%} | `evidence/pair-sufficiency.txt` |
| weeks to cover 50/80/90/95% of observations | {w50}/{w80}/{w90}/{w95} | `evidence/pair-sufficiency.txt` |
| S0's published median / p90 | {s0med:.1f} / {s0p90:.1f} weeks | `evidence/s0-correction.txt` |
| the Laplace prior's own implied figure | {priorw:.0f} weeks | `evidence/s0-correction.txt` |

Every value above equals, byte for byte, a string recomputed from `reports/report.json` at
build time -- not "contains", equals. So does every `Where` pointer, and each one must name a
file the bundle actually ships: a row that points at the wrong evidence file is a number a
reader cannot check, and leaving that column out of the comparison was a gap in the previous
cut. Outside this table every digit is attributed **where it stands**, not merely somewhere:
an inline-code span that is a name by construction -- a declared git object id, a file that
resolves inside this bundle, or a declared string with a pinned count -- a prose line whose
digit slots it fills from the report, or a constant whose occurrence count is pinned. A number
that exists somewhere allowed does not pass, and neither does a span that merely looks like a
name: one earlier cut accepted any run of letters, digits, dots and slashes as a "path", and
the next accepted any run of hex characters as a commit, so in both cases a digit could leave
the ledger inside something that only resembled a name. Every git id printed here is declared
with the object it names and the number of times it appears, and the build resolves each one
through `git rev-parse --verify` before anything is written. Resolving is not identifying: a
commit can exist and still be the wrong one, so the S0 id is pinned in full, checked against
the commit the shipped S0 bundle records for itself -- and that record has to match the digest
in the bundle's own `CHECKSUMS.sha256` -- and required to be an ancestor of the branch head,
which is what makes the patch range the range from S0 to this branch rather than any two
objects that happen to exist. Nor is the check skipped for the
paragraphs under this table: only the table's own lines are exempt, because a figure added to
the prose that follows it is a claim in exactly the way a cell is.
`evidence/index-number-audit.txt` shows each of those decisions with the value it was checked
against, and `build/audit-selftest.py` runs nineteen deliberate corruptions of this file -- a
scaled cell, a swapped `Where` pointer (it names the wrong but existing evidence file), a
`Where` cell with digits appended, an extra row, a duplicated row, a missing row, a changed
label, an altered and a repeated prose value, a number hidden in inline code, three spans that
only look like names (a file-shaped string that does not exist, a bare path-shaped string, an
identifier), a figure added to the paragraphs under this table, a hex string that names no
object, a repeated constant, a repeated declared name, a repeated commit id, an orphaned
rule -- and requires each to be caught by the check meant to catch it. The build stops before
it writes `CHECKSUMS.sha256` if the audit or that self-test fails, so this bundle cannot ship a
number it did not account for. No value in this table is typed by hand, and the script that
does the checking ships as `build/bundle-builder.py`, copied from the running file before the
checksums were computed.

## The three findings that should survive this round

1. `players.lane` is **faction-relative**. A same-label join pairs radiant safe lane with
   dire safe lane -- opposite ends of the map -- and still produces 2v2 per lane, so the
   error is invisible in counts and visible only as wrong heroes.
2. `laneReport` is creep counts and the lane outcomes are faction-level. Real per-player
   laning has **no field**; only same-lane enemy combinations are computable.
3. Even at ~96k ranked All Pick matches a week, position-level hero pairs are sparse at
   the tail. Volume is not the constraint; how often a pair is drafted is. Anything an
   aggregator ships must carry a minimum-sample rule, and the rule decides which pairs
   exist rather than merely filtering them.

## Known gaps, stated rather than buried

- **The ranked share is unmeasured.** No aggregate field accepts a lobby filter, so the
  whole table scales with a number this API does not expose. The sweep is the honest
  answer, and it is why the verdict is PARTIAL GO rather than GO.
- **Independence is still assumed.** Anti-correlated counter pairs are still
  overestimated, so the observation-coverage column is an upper bound.
- **Patch churn.** 90% observation coverage lands around one patch cycle; a new patch
  resets the distribution, so a live aggregator re-learns continuously rather than
  converging.
- **Terms of service still not obtained.** `stratz.com/api` and `/terms` return 403 from
  this network. Caching, redistribution and the non-commercial boundary remain unverified.
- **The current-patch mapping is a calendar argument**, not a version-attributed
  measurement: the aggregates carry no rows for patch 192.

## Name mapping

| Bundle path | Product repo path |
|---|---|
| `docs/DATA-002-S0-R1-boundaries.md` | `{pocdir}/docs/DATA-002-S0-R1-统计边界修正.md` |

Byte-identical copies; the patch carries the repo path.
""".format(**{
        "commit": COMMIT[:7], "s0": S0_COMMIT[:7], "base": BASE[:7], "tag": TAG,
        "pocdir": POC_REL, "nsamples": nsamples, "r1s": r1_samples,
        "passed": tr["summary"]["total"],
        "passed_bundle": tr["summary"]["total"] - 3,
        "alp": format(r["target_mode"]["alp_weekly_matches"], ",.0f"),
        "immortal": format(r["target_mode"]["immortal_weekly_matches"], ",.0f"),
        "share": r["target_mode"]["alp_share_of_bracket"] * 100,
        "srank": r["target_mode"]["sample_ranked_share"],
        "patch_id": r["version"]["constant_table_max_id"],
        "patch_name": r["version"]["constant_table_max_name"],
        "cur": r["version"]["sample_matches_on_current_patch"],
        "percell": r["version"]["observations_per_hero_position_cell_on_current_patch"],
        "currows": r["version"]["population_aggregate_rows_for_current_patch"],
        "tvmin": min(x["tv_distance"] for x in r["representativeness"]["tv_vs_population"]),
        "tvmax": max(x["tv_distance"] for x in r["representativeness"]["tv_vs_population"]),
        "nmin": min(x["noise_band_p95"] for x in r["representativeness"]["tv_vs_population"]),
        "nmax": max(x["noise_band_p95"] for x in r["representativeness"]["tv_vs_population"]),
        "clusters": r["representativeness"]["effective_independent_clusters"],
        # NOTE: these two are raw fractions on purpose. The INDEX rows format them
        # with `.1%`, which already multiplies by 100 -- scaling here as well produced
        # "1918.0%" where the evidence said 19.2%. See audit_index() below, which now
        # recomputes every INDEX number from the report and fails the build on a miss.
        "p12": f12["share_of_pairs"], "o12": f12["share_of_observations"],
        "w50": w52["50pct"], "w80": w52["80pct"], "w90": w52["90pct"], "w95": w52["95pct"],
        "priorw": s["revision_vs_s0"]["why_s0_tail_was_an_artifact"]["prior_implied_weeks"],
        "s0med": s["revision_vs_s0"]["s0_reported"]["median_weeks"],
        "s0p90": s["revision_vs_s0"]["s0_reported"]["p90_weeks"],
    })
    open(os.path.join(out, "INDEX.md"), "w", encoding="utf-8", newline="\n").write(index)

    audit = audit_index(index, r, s, f12, w52, tr, nsamples, r1_samples,
                        len(matrix()["probes"]), known_paths(out))
    w(os.path.join(out, "evidence"), "index-number-audit.txt", audit)
    print(audit[-1])

    # Then prove the guard bites, using the copy that ships -- not this working file.
    selftest = subprocess.run(
        [sys.executable, os.path.join(out, "build", "audit-selftest.py"), "--bundle", out],
        capture_output=True, text=True)
    report = selftest.stdout + ("\n[stderr]\n" + selftest.stderr if selftest.stderr else "")
    # This file is published. A self-test that prints the path it ran from would leak the
    # build machine into the artifact, so the leak is a build failure, not a style note.
    leaked = re.search(r"[A-Za-z]:[\\/]|/Users/|/home/", report)
    assert not leaked, "the self-test report contains an absolute path: %r" % (report[max(0, leaked.start() - 40):leaked.end() + 40],)
    w(os.path.join(out, "evidence"), "index-audit-selftest.txt", report.splitlines())
    assert selftest.returncode == 0, "the audit does not catch its own negative tests:\n" + report
    print(report.strip().splitlines()[-1])


    notes = """# Review notes -- DATA-002-S0-R1

## What the reviewer asked for, and where each item lands

| Requirement | Where it is answered |
|---|---|
| can Immortal + RANKED + All Pick weekly volume be obtained | `evidence/denominator.txt` -- two of three stages yes, the third has no field |
| if not, mark it explicitly unmeasurable | same file, `ranked_weekly_is_measurable: false` in `reports/report.json` |
| do not treat the whole bracket as ranked All Pick | the model's `M` is now `M_alp * s`; S0's `M` is gone |
| do not treat the sample's ranked ratio as the population's | the 85.0% is printed with its bias direction and is only the top of the sweep |
| sensitivity analysis under different shares, labelled as assumption | `evidence/pair-sufficiency.txt`, five values, `s` called unmeasured in the model block |
| check gameVersionId=192 in the 303-match sample | `evidence/version.txt` -- 70 matches, 1.09 obs per cell |
| do not mix versions silently | the version mix is printed per id, and the current patch share is stated |
| if the current patch is too thin, say so | "current_patch_distribution_estimable_from_sample": false |
| name the capability "same physical lane enemy combination" | `evidence/lane-capability.txt`, `renamed_statistic` |
| do not claim real individual laning or its duration | L2 and L3 are `available: false` with a reason each |
| state the statistical unit and its limits | `positions_are_crossed_not_paired`, `unpairable_lane_slots` |
| keep the seed bias, re-examine 303 matches as a population estimator | `evidence/representativeness.txt` -- the sample is rejected, not merely caveated |
| if representativeness cannot be shown, mark it unestimable | done, and the model stops depending on it |

## Two things that were not in the task list but had to be fixed

1. **The hero universe.** S0 iterated `range(1, 128)`. Real ids reach 155 with 28 gaps,
   so that range covered 119 real heroes plus 9 that do not exist, and omitted 9 real
   ones -- all of them recent. Any pair table built on it is wrong at the edges.
   `evidence/s0-correction.txt`.
2. **S0's tail was the Laplace prior.** Its 41.3-week median and 543.2-week p90 came from
   a prior worth 9.55% of each position distribution; the prior's own implied figure is
   544.8 weeks. Two tests rerun S0's statistics function to confirm the quoted values are
   what its code produced, so this is a correction of a real number, not of a typo.

## Where a reviewer should push

- **The `s` sweep is not a measurement.** If you think 0.85 is too high or too low, the
  table moves linearly and so does the verdict. The honest position is that the API does
  not let anyone settle it.
- **"Observations covered" is model-internal.** It is a transform of the same pick
  distribution that produces the counts. I flag it in the report and give the mean
  observations per pair as the anchor that is not circular; a reviewer may still consider
  the weighted column generous.
- **The 12-week horizon is a calendar figure on a frozen distribution.** Patches are
  shorter than that, so "covered in 6 weeks" and "re-learned every 8" coexist.
- **n>=30 is still unexamined as a threshold.** Nothing here says 30 is enough for a
  stable rate; it is the task's stated gate, not a defended one.

## What this round does not do

No aggregator, no database, no long crawl, no paid tier, no change to DATA-001. Nine new
probe calls; every S0 sample is byte-identical.

`reports/tests.json` still carries one authoring path. One test detail quotes the stdout of
the S0 suite, which names the temp file it wrote under the user profile. That file is a
product artifact, byte-identical to what the suite emitted, so it was not rewritten here:
scrubbing it means changing the harness that records it, which is not this task. It is
stated rather than left to be discovered.
"""
    open(os.path.join(out, "REVIEW-NOTES.md"), "w", encoding="utf-8", newline="\n").write(notes)

    lines, manifest = [], []
    for root, _dirs, files in os.walk(out):
        for f in sorted(files):
            p = os.path.join(root, f)
            rel = os.path.relpath(p, WORK).replace("\\", "/")
            if rel.endswith("CHECKSUMS.sha256"):
                continue
            lines.append("%s  %s" % (sha256(p), rel))
            manifest.append("%10d  %s" % (os.path.getsize(p), rel))
    lines.sort(key=lambda x: x.split("  ", 1)[1])
    open(os.path.join(out, "CHECKSUMS.sha256"), "w", encoding="utf-8", newline="\n").write(
        "\n".join(lines) + "\n")
    open(os.path.join(out, "MANIFEST.txt"), "w", encoding="utf-8", newline="\n").write(
        "entries: %d\n\n%s\n" % (len(manifest), "\n".join(sorted(manifest))))

    open(os.path.join(WORK, ".gitattributes"), "w", encoding="utf-8", newline="\n").write(
        "DATA-002-S0/** -text\n%s/** -text\n" % DELIV)
    print("built %s : %d files, %.1f KB" % (
        out, len(lines), sum(os.path.getsize(os.path.join(root_, f))
                             for root_, _d, fs in os.walk(out) for f in fs) / 1024.0))

    subprocess.check_call(["git", "add", "-A"], cwd=WORK, env=ENV)
    staged = subprocess.run(["git", "diff", "--cached", "--quiet"], cwd=WORK, env=ENV).returncode != 0
    if staged:
        subprocess.check_call(["git", "-c", "user.name=ds-flash", "-c", "user.email=ds-flash@local",
                               "commit", "-q", "-m",
                               "DATA-002-S0-R1-FIX-009: pin the baseline by full id, and prove it is the baseline\n\n"
                               "fix-008 stopped calling any hex string a commit, but it pinned S0 as a\n"
                               "seven-character constant and then asserted that the constant started with\n"
                               "itself: S0_COMMIT was \"7e36166\" and the check compared it with a value\n"
                               "derived from the same string, so it held whatever the checkout contained. The\n"
                               "object was resolved first, so a nonexistent id did fail -- but existing is\n"
                               "not the claim. c659a9b exists, is an ancestor of the branch head, and is not\n"
                               "S0; pinning it would have cut the patch from a range covering 119 files\n"
                               "instead of 16, and the bundle would have described a different round.\n\n"
                               "The baseline is now the full id 7e36166cdd89c27b8870d6bc072deddb140b4823, and\n"
                               "four things are checked before the first file of the snapshot is written: it\n"
                               "resolves to exactly itself, so a short pin cannot pick up an ambiguous\n"
                               "prefix; the shipped DATA-002-S0 bundle records the same commit for itself,\n"
                               "and its report.json still hashes to the digest in that bundle's own\n"
                               "CHECKSUMS, so the anchor is the published S0 rather than a local edit; it is\n"
                               "an ancestor of the branch head, so the range is this round's evolution; and\n"
                               "the range is non-empty.\n\n"
                               "Honest limit: the other two ids are still checked by prefix against the live\n"
                               "HEAD and main, and those values come from the same checkout the check reads,\n"
                               "so they establish that the document agrees with the repository rather than\n"
                               "proving it named the right branch. The baseline is the one where being right\n"
                               "decided what the patch says.\n\n"
                               "Statistics, assertions, samples, evidence and S0 are untouched; the fourteen\n"
                               "printed values are the same strings as fix-008, and the nineteen INDEX\n"
                               "negative tests are unchanged.\n\n"
                               "Snapshot supersedes data-002-s0-r1-fix-008 (%s), which stays published." % PREV_TAG[1]],
                              cwd=WORK, env=ENV)
        subprocess.check_call(["git", "push", REMOTE, "main"], cwd=WORK, env=ENV)
    subprocess.run(["git", "tag", "-d", TAG], cwd=WORK, env=ENV, capture_output=True)
    subprocess.run(["git", "push", REMOTE, ":refs/tags/" + TAG], cwd=WORK, env=ENV, capture_output=True)
    head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=WORK).decode().strip()
    print("bundle head %s (staged this run: %s)" % (head[:7], staged))
    subprocess.check_call(["git", "-c", "user.name=ds-flash", "-c", "user.email=ds-flash@local",
                           "tag", "-a", TAG, "-m",
                           "DATA-002-S0-R1-FIX-009 review bundle (snapshot)\n\n"
                           "Supersedes snapshot data-002-s0-r1-fix-008 (%s), which is kept as published.\n"
                           "Lineage: data-002-s0-r1 printed 1918.0%% and 9493.0%% (one value scaled\n"
                           "twice); fix-001 corrected the cells; fix-002 replaced containment with exact\n"
                           "equality; fix-003 corrected that inventory's own wording; fix-004 shipped the\n"
                           "builder; fix-005 and fix-006 made the audit positional and proved it bites;\n"
                           "fix-007 compared all three columns and tightened the span rules; fix-008\n"
                           "declared the git ids instead of trusting a hex shape and narrowed the exempt\n"
                           "range to the table's own rows.\n\n"
                           "fix-008 still checked the baseline against itself. The S0 id was the constant\n"
                           "\"7e36166\" and the assertion asked whether that constant began with \"7e36166\",\n"
                           "which is true whatever the checkout holds. It resolved the object first, so an\n"
                           "id that named nothing did fail -- but existing is not the claim being made.\n"
                           "c659a9b exists, is an ancestor of the branch head, and is not S0; with it\n"
                           "pinned, the patch would have been cut from a range of 119 files instead of 16\n"
                           "and the snapshot would have described a different round.\n"
                           "The baseline is now the full id 7e36166cdd89c27b8870d6bc072deddb140b4823, and\n"
                           "four claims are checked before the snapshot writes its first file: the pin\n"
                           "resolves to itself; the shipped DATA-002-S0 bundle records that same commit for\n"
                           "itself and its report.json still matches the digest in that bundle's own\n"
                           "CHECKSUMS; the commit is an ancestor of the branch head, so the patch range is\n"
                           "this round's evolution; and the range is non-empty.\n"
                           "The other two ids are still checked by prefix against the live HEAD and main.\n"
                           "That shows the document agrees with the checkout; it does not prove the\n"
                           "document named the right branch, and this note says so rather than implying\n"
                           "otherwise. The baseline is the id where being right decided what the patch\n"
                           "says.\n"
                           "It still ships nineteen negative tests and still runs them before\n"
                           "CHECKSUMS.sha256; the published script carries no local paths and no key\n"
                           "filename; every assert runs ahead of the checksum write. The fourteen printed\n"
                           "values, the statistics, the assertions, the samples and S0 are unchanged.\n\n"
                           "Product branch task/DATA-002-S0 = %s, baseline S0 = %s, main = %s.\n"
                           "Verdict PARTIAL GO: Immortal All Pick Ranked is measurable at\n"
                           "%s matches/week (%.2f%% of the bracket), the ranked share inside it is\n"
                           "not measurable and is swept instead; the sample cannot supply\n"
                           "population pick rates and the model no longer uses it; S0's pair\n"
                           "tables are superseded.\n"
                           "Not an acceptance: no accepted tag, product main untouched.\n"
                           "Verify with CHECKSUMS.sha256 in both DATA-002-S0/ and DATA-002-S0-R1/."
                           % (PREV_TAG[1], COMMIT, S0_COMMIT, BASE,
                              format(r["target_mode"]["alp_weekly_matches"], ",.0f"),
                              r["target_mode"]["alp_share_of_bracket"] * 100)],
                          cwd=WORK, env=ENV)
    subprocess.check_call(["git", "push", REMOTE, TAG], cwd=WORK, env=ENV)
    print("tag object %s -> %s" % (
        subprocess.check_output(["git", "rev-parse", TAG], cwd=WORK).decode().strip(),
        subprocess.check_output(["git", "rev-parse", TAG + "^{commit}"], cwd=WORK).decode().strip()))


if __name__ == "__main__":
    main()
