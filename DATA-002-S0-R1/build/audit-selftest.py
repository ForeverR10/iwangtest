"""Negative tests for the INDEX audit in bundle-builder.py.

The audit makes a claim about the document: every digit is either recomputed from the
report, counted from an artefact, pinned as a constant with an occurrence count, or part
of a name it can classify by construction. A guard is only worth what it catches, so this
runs the audit against deliberately broken copies of the shipped INDEX and requires each
one to fail -- and to fail for the reason it was built to fail for, not merely to fail.

Two of the corruptions exist because an earlier cut of the audit did not read what it
counted: a Where cell that names the wrong evidence file (the column was parsed and then
dropped), and a span that only looks like a name (the path rule accepted any run of word
characters, dots and slashes, so a digit could ride inside one). Three more exist because
the cut after that still trusted two things it should not have: a hex string was taken for
a git object without checking that any such object exists, and the check for stray digits
skipped the whole "Numbers a reader" section instead of only its table, so a figure added
to the paragraphs underneath it was never read.

Run from the bundle root, or from build/:

    python build/audit-selftest.py            # or: python audit-selftest.py

Exit code 0 means every mutation was caught by the intended check and the untouched
document still passes. Nothing here writes to the bundle.
"""
import importlib.util
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))

CATEGORY = {
    "INDEX summary table is not the declared shape": "A structure",
    "INDEX cells do not equal the declared values": "B cells",
    "INDEX Where cells do not resolve to a shipped file": "B where",
    "INDEX digits do not match their line's values": "C position",
    "INDEX constants appear the wrong number of times": "C constant count",
    "INDEX declared names appear the wrong number of times": "C name count",
    "INDEX has digits or spans with no source": "C no source",
}


def _builder_path():
    for name in ("bundle-builder.py", "build_gh_data002s0r1.py"):
        p = os.path.join(HERE, name)
        if os.path.isfile(p):
            return p
    raise SystemExit("audit-selftest: no builder next to this script")


def _bundle_path():
    for cand in (os.path.dirname(HERE), HERE):
        if os.path.isfile(os.path.join(cand, "reports", "report.json")):
            return cand
    raise SystemExit("audit-selftest: run this from the bundle, or pass --bundle")


def _load_builder(path):
    spec = importlib.util.spec_from_file_location("bundle_builder", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def context(bundle, jload, known_paths):
    r = jload(os.path.join(bundle, "reports", "report.json"))
    tr = jload(os.path.join(bundle, "reports", "tests.json"))
    probes = len(jload(os.path.join(bundle, "reports", "probe-matrix.json"))["probes"])
    s = r["statistics"]
    base = [x for x in s["sensitivity"] if x["ranked_share_assumed"] == 0.85][0]
    f12 = {x["weeks"]: x for x in base["facing"]}[12]
    w52 = base["facing_weeks_to_cover_mass"]
    samples = [n for n in os.listdir(os.path.join(bundle, "samples")) if n.endswith(".json")]
    return {
        "r": r, "s": s, "tr": tr, "f12": f12, "w52": w52,
        "nsamples": len(samples),
        "n_r1": len([n for n in samples if n.startswith("r1_")]),
        "n_probes": probes,
        "paths": known_paths(bundle),
    }


def run(mod, index, ctx):
    """Return (category, message) for the assertion this index trips, or None."""
    try:
        mod.audit_index(index, ctx["r"], ctx["s"], ctx["f12"], ctx["w52"], ctx["tr"],
                        ctx["nsamples"], ctx["n_r1"], ctx["n_probes"], ctx["paths"])
    except AssertionError as e:
        msg = str(e)
        for prefix, category in CATEGORY.items():
            if msg.startswith(prefix):
                return category, msg
        return "unrecognised", msg
    return None


def _replace_once(text, old, new):
    assert text.count(old) == 1, "fixture drifted: %r appears %d times" % (old, text.count(old))
    return text.replace(old, new)


# Each mutation is (name, function, intended category, string that must appear in the
# failure message). Naming the intended check is not decoration: an index that fails for
# the wrong reason is an index whose real defect went unnoticed.
def mutations(index):
    facing_row = ("| facing pairs at n>=30, 12 weeks, s=0.85 | 19.2% of pairs | "
                  "`evidence/pair-sufficiency.txt` |")

    def cell_scaled(t):
        # The original defect, reproduced: the share scaled by 100 twice.
        return _replace_once(t, "| 19.2% of pairs |", "| 1918.0% of pairs |")

    def where_swapped(t):
        # Right row, wrong evidence file -- and the file it now names does exist, so only
        # an exact comparison of the third cell catches this. The previous cut split the
        # row into three cells, counted them, and then compared two.
        return _replace_once(t, facing_row,
                             "| facing pairs at n>=30, 12 weeks, s=0.85 | 19.2% of pairs | "
                             "`evidence/version.txt` |")

    def where_digits(t):
        # A number appended to the Where cell. The value column is untouched, so this is
        # the claim that a digit can ride along in the column nobody compared.
        return _replace_once(t, "| 1/3/6/16 | `evidence/pair-sufficiency.txt` |",
                             "| 1/3/6/16 | `evidence/pair-sufficiency.txt` 19.2 |")

    def extra_row(t):
        # A fifteenth row that makes a claim nobody checks. The cell check would never
        # look at it; only the structure check can see it.
        return _replace_once(t, facing_row,
                             facing_row + "\n| an unannounced quantity | 42 | `nowhere` |")

    def duplicate_row(t):
        return _replace_once(t, facing_row, facing_row + "\n" + facing_row)

    def missing_row(t):
        return _replace_once(t, "| the Laplace prior's own implied figure | 545 weeks | "
                                "`evidence/s0-correction.txt` |\n", "")

    def relabelled_row(t):
        # Same count of rows, same cell text, different digit in the label: the label is
        # A's join key, so the row must stop being found.
        return _replace_once(t, "| facing observations covered, 12 weeks, s=0.85 |",
                             "| facing observations covered, 13 weeks, s=0.85 |")

    def prose_value(t):
        return _replace_once(t, "95,940 matches/week, 97.03% of the bracket",
                             "95,941 matches/week, 97.03% of the bracket")

    def prose_repeat(t):
        # A number that exists and is correct, printed once more where nothing explains
        # it. Membership would pass this; position does not.
        return t.rstrip("\n") + "\n\nAlso 19.2% of pairs.\n"

    def number_in_backticks(t):
        # Inline code is where a number could hide: the span is no longer a name, so its
        # digits have to be attributed and there is nothing to attribute them to.
        return t.rstrip("\n") + "\n\nA number in inline code: `19.2`.\n"

    def disguised_file(t):
        # File-shaped: real directory, allowed extension, plausible stem -- and no such
        # file. Accepting this is how a digit gets out of the ledger.
        return t.rstrip("\n") + ("\n\nA file-shaped span: "
                                 "`evidence/pair-sufficiency19.2.txt`.\n")

    def disguised_path(t):
        # The exact shape the old rule accepted: letters, digits, a dot, no extension.
        return t.rstrip("\n") + "\n\nThe old span rule took this for a path: `unreviewed19.2`.\n"

    def disguised_identifier(t):
        return t.rstrip("\n") + "\n\nSo would this pass as a designator: `unknown192`.\n"

    def constant_repeated(t):
        return t.rstrip("\n") + "\n\nA third look at the 2v2 shape.\n"

    def declared_repeated(t):
        # A declared name printed twice: the second occurrence is a new claim about the
        # document, and the pinned count is what notices.
        return _replace_once(t, "`schema_version=1`",
                             "`schema_version=1` and again `schema_version=1`")

    def rule_orphaned(t):
        # The phrase a rule keys on is reworded, so the rule governs nothing. A rule that
        # silently stops running is worse than no rule.
        return _replace_once(t, "aggregates carry no rows for patch 192",
                             "aggregates have no rows for patch 192")

    last_row = ("| the Laplace prior's own implied figure | 545 weeks | "
                "`evidence/s0-correction.txt` |")

    def prose_after_table(t):
        # Inside the section, below the table. The previous cut excluded every line from
        # the heading to the next heading, so this paragraph was audited by nothing --
        # a figure could sit here permanently and the check that exists for stray digits
        # would never look at it.
        return _replace_once(t, last_row + "\n",
                             last_row + "\n\nAn unannounced figure under the table: 19.2.\n")

    def fake_commit(t):
        # Eleven hex characters and no object. The rule this replaces accepted any hex
        # run as a commit id, so the digits left the ledger inside a "name".
        return t.rstrip("\n") + "\n\nA commit-shaped span: `deadbeef192`.\n"

    def commit_repeated(t):
        # A declared id printed a second time. Existence is not the only thing an id
        # needs: like every other name here it has a pinned count, so a new claim about
        # where the branch is gets noticed.
        return t.rstrip("\n") + "\n\nAgain `c659a9b`.\n"

    return [
        ("cell value scaled twice", cell_scaled, "B cells", "1918.0% of pairs"),
        ("Where pointer swapped", where_swapped, "B cells", "evidence/version.txt"),
        ("Where cell given a digit", where_digits, "B cells", "19.2"),
        ("extra table row", extra_row, "A structure", "not one of the 14 declared"),
        ("duplicated table row", duplicate_row, "A structure", "appears twice"),
        ("missing table row", missing_row, "A structure", "expected 16 table lines"),
        ("row label digit changed", relabelled_row, "A structure", "unexpected row"),
        ("prose value changed", prose_value, "C position", "95,941"),
        ("prose value repeated", prose_repeat, "C no source", "have no rule"),
        ("number inside backticks", number_in_backticks, "C no source",
         "not a name this audit knows"),
        ("number disguised as file", disguised_file, "C no source",
         "not a name this audit knows"),
        ("number disguised as path", disguised_path, "C no source",
         "not a name this audit knows"),
        ("number disguised as identifier", disguised_identifier, "C no source",
         "not a name this audit knows"),
        ("digit under the table", prose_after_table, "C no source", "have no rule"),
        ("hex string that is not a commit", fake_commit, "C no source",
         "shape of a git object id"),
        ("constant repeated", constant_repeated, "C constant count", "'2' appears 4"),
        ("declared name repeated", declared_repeated, "C name count", "appears 2 time(s)"),
        ("commit id repeated", commit_repeated, "C name count", "declared 1"),
        ("rule orphaned", rule_orphaned, "C no source", "matches no line"),
    ]


def main(argv):
    bundle = argv[2] if len(argv) > 2 and argv[1] == "--bundle" else _bundle_path()
    mod = _load_builder(_builder_path())
    ctx = context(bundle, mod.jload, mod.known_paths)
    index = open(os.path.join(bundle, "INDEX.md"), encoding="utf-8").read()

    print("INDEX audit negative tests")
    print("  builder: %s" % os.path.basename(_builder_path()))
    # The output is shipped as evidence, so it names the bundle rather than the machine
    # it was built on: no drive letter, no home directory.
    print("  bundle : %s" % os.path.basename(bundle))
    print("")

    control = run(mod, index, ctx)
    if control is not None:
        print("CONTROL FAILED: the shipped INDEX does not pass its own audit (%s)"
              % control[0])
        print(control[1][:400])
        return 1
    print("  %-4s %-30s the untouched document" % ("PASS", "control"))

    failures = 0
    total = mutations(index)
    print("")
    print("  %-4s %-31s %-20s %s" % ("", "mutation", "intended check", "result"))
    for name, fn, want, why in total:
        mutated = fn(index)
        assert mutated != index, "%s did not change the document" % name
        got = run(mod, mutated, ctx)
        if got is None:
            print("  %-4s %-31s %-20s survived -- the audit did not notice"
                  % ("FAIL", name, want))
            failures += 1
            continue
        category, msg = got
        ok = category == want and why in msg
        print("  %-4s %-31s %-20s %s" % ("PASS" if ok else "FAIL", name, want, category))
        if not ok:
            print("       expected category %r with %r in the message" % (want, why))
            print("       got %r" % (msg[:200],))
            failures += 1

    print("")
    print("%d/%d mutations caught by the intended check" % (len(total) - failures, len(total)))
    return 0 if failures == 0 else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
