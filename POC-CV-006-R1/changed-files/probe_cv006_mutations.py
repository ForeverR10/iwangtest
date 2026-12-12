"""Prove that test_cv006.py fails when the guards it freezes are removed.

A green suite is a description until something shows it can go red.  For each
guard added or relied on in this task, this probe edits the *source* so that one
rule stops working, re-runs the suite in a separate process, and checks that a
**named** set of cases failed -- and that the set is exactly that, not a
superset.  A mutation that reddens more than declared means the expectation was
wrong; one that reddens less means nothing guards that rule.

Mutations are applied to a scratch copy of `tools/`, never to the repository,
and each replacement must match exactly once ("the patch must bite").  The suite
is run as a subprocess so module state cannot leak between mutations.

Mutations (each names the case(s) it must redden):

    A  grid_integrity: duplicate-hero detection removed
    B  grid_integrity: lattice bounds check removed
    C  grid_integrity: roster membership removed
    D  grid_integrity: attribute-agreement removed
    E  grid_integrity: shift-signature threshold neutralised
    F  grid_integrity: consensus check removed
    G  asset_check:    build-version equality removed
    H  asset_index:    build-version equality removed
    I  grid_table:     integrity verdict ignored by the accessor
    J  grid_integrity: an unvoted table entry is skipped again instead of refused

Run from poc/POC-CV-001:  python tools/probe_cv006_mutations.py
Exit status: 0 = every mutation caught exactly as declared; 1 = see the report.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

TOOLS = os.path.dirname(os.path.abspath(__file__))
POC = os.environ.get("POC_CV001_DIR") or os.path.dirname(TOOLS)
PY = sys.executable

# (label, file, exact text to replace, replacement, cases that MUST go red)
MUTATIONS = [
    ("A duplicate-hero check removed",
     "grid_integrity.py",
     "    dups = {h: v for h, v in per_hero.items() if len(v) > 1}",
     "    dups = {}",
     {"duplicate_hero_is_refused",
      "an_incoherent_table_is_refused_at_the_accessor",
      "an_incoherent_table_is_not_used_by_recognition"}),

    ("B lattice bounds check removed",
     "grid_integrity.py",
     "        if row >= rows or col >= cols:",
     "        if False:",
     {"a_cell_the_lattice_does_not_draw_is_refused"}),

    ("C roster membership removed",
     "grid_integrity.py",
     "    unknown = [f\"{sid}:{e.get('hero_id')}\" for sid, e in slots.items()\n"
     "               if e.get(\"hero_id\") not in roster]",
     "    unknown = []",
     {"hero_outside_the_roster_is_refused"}),

    ("D attribute-agreement removed",
     "grid_integrity.py",
     "        if rostered is not None and not (attr == declared == rostered):\n"
     "            attr_bad.append(f\"{sid}: slot={attr} entry={declared} roster={rostered}\")\n"
     "        elif declared is not None and attr != declared:\n"
     "            attr_bad.append(f\"{sid}: slot={attr} entry={declared}\")",
     "        pass",
     {"hero_in_the_wrong_attribute_group_is_refused"}),

    ("E shift-signature threshold neutralised",
     "grid_integrity.py",
     "MAX_SHIFT_MATCH = 0.10",
     "MAX_SHIFT_MATCH = 1.01",
     # `no_scene_is_shifted...` asserts a *measurement* about the real data (0
     # matches), so moving a threshold cannot redden it -- it is evidence, not a
     # guard.  Only the refusal case belongs to this mutation.
     {"a_grid_shifted_by_one_cell_is_caught"}),

    ("F consensus check removed",
     "grid_integrity.py",
     "        if hero not in winners:",
     "        if False:",
     {"an_entry_that_no_scene_votes_for_is_caught"}),

    ("G build-version equality removed (grid guard)",
     "asset_check.py",
     "        ok = want.get(key) == inf.get(key)",
     "        ok = True",
     {"the_7026_stamped_table_is_refused_on_the_7029_client",
      "the_7026_table_cannot_be_rescued_by_policy",
      "a_stale_table_never_reaches_the_accessor"}),

    ("H build-version equality removed (index gate)",
     "asset_index.py",
     "            ok = want.get(key) == inf.get(key)",
     "            ok = True",
     {"the_7026_index_is_refused_and_recognition_uses_the_local_tables"}),

    ("I accessor ignores the integrity verdict",
     "grid_table.py",
     "            if not self.integrity[\"ok\"]:",
     "            if False:",
     {"an_incoherent_table_is_refused_at_the_accessor",
      "an_incoherent_table_is_not_used_by_recognition"}),

    ("J unvoted-entry rule reverted to a silent skip",
     "grid_integrity.py",
     "            unvoted.append(f\"{sid}: table={short(hero)} observed by 0 scene(s)\")\n"
     "            continue",
     "            continue",
     {"a_slot_no_scene_observed_is_refused"}),
]


def run_suite(tools_dir, report_path):
    env = dict(os.environ)
    env.pop("PYTHONPATH", None)
    env.pop("POC_CV001_DIR", None)          # the mirror *is* the POC
    proc = subprocess.run(
        [PY, os.path.join(tools_dir, "test_cv006.py"), "--json", report_path],
        cwd=os.path.dirname(tools_dir), env=env, capture_output=True, text=True,
        encoding="utf-8", errors="replace")
    try:
        with open(report_path, encoding="utf-8") as f:
            report = json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return None, proc
    failed = {c["name"] for group in report["results"].values()
              for c in group if not c["ok"]}
    return failed, proc


def build_mirror(scratch):
    """A self-contained copy of the POC the suite can run against.

    The recogniser resolves its data by module location, so a bare copy of
    `tools/` cannot work.  Mirror the inputs instead -- `data/` plus the frames
    the suite reads -- and take only the JSON of `diag-out`, which is 45 MB of
    annotated PNGs that no test opens.
    """
    tools = os.path.join(scratch, "tools")
    shutil.copytree(TOOLS, tools,
                    ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    shutil.copytree(os.path.join(POC, "data"), os.path.join(scratch, "data"))
    for sub in ("raw", "raw-hires"):
        shutil.copytree(os.path.join(POC, "testdata", sub),
                        os.path.join(scratch, "testdata", sub))
    diag = os.path.join(scratch, "testdata", "diag-out")
    os.makedirs(diag, exist_ok=True)
    src_diag = os.path.join(POC, "testdata", "diag-out")
    for name in os.listdir(src_diag):
        if name.endswith(".json"):
            shutil.copy(os.path.join(src_diag, name), os.path.join(diag, name))
    return tools


def main():
    problems = []
    scratch = tempfile.mkdtemp(prefix="probe-cv006-")
    tools = build_mirror(scratch)
    report = os.path.join(scratch, "report.json")

    def restore():
        shutil.rmtree(tools, ignore_errors=True)
        shutil.copytree(TOOLS, tools,
                        ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))

    try:
        failed, proc = run_suite(tools, report)
        if failed is None:
            print("baseline did not produce a report:\n" + proc.stdout[-2000:]
                  + proc.stderr[-2000:])
            return 1
        print(f"baseline: {len(failed)} failure(s)"
              + ("" if not failed else f" -- {sorted(failed)}"))
        if failed:
            problems.append("baseline is not green")

        for label, filename, old, new, must_catch in MUTATIONS:
            path = os.path.join(tools, filename)
            with open(path, encoding="utf-8") as f:
                src = f.read()
            hits = src.count(old)
            print(f"\n[{label}]")
            if hits != 1:
                print(f"  NOT APPLIED: pattern matched {hits} time(s) in {filename}")
                problems.append(f"{label}: patch did not bite ({hits} matches)")
                continue
            with open(path, "w", encoding="utf-8", newline="\n") as f:
                f.write(src.replace(old, new))
            failed, proc = run_suite(tools, report)
            restore()
            if failed is None:
                print("  suite produced no report; treating as not caught")
                problems.append(f"{label}: suite crashed")
                continue
            missing = sorted(must_catch - failed)
            extra = sorted(failed - must_catch)
            print("  expected red: " + ", ".join(sorted(must_catch)))
            print("  actually red: " + (", ".join(sorted(failed)) or "none"))
            if missing:
                print("  NOT CAUGHT: " + ", ".join(missing))
                problems.append(f"{label}: {', '.join(missing)} stayed green")
            if extra:
                print("  UNEXPECTED RED: " + ", ".join(extra))
                problems.append(f"{label}: reddened more than declared: "
                                + ", ".join(extra))

        failed, _ = run_suite(tools, report)
        print(f"\nafter restore: {len(failed or [])} failure(s)")
        if failed:
            problems.append(f"clean tree is not green: {sorted(failed)}")
    finally:
        shutil.rmtree(scratch, ignore_errors=True)

    print("\nverdict: " + ("every mutation was caught exactly as declared"
                           if not problems else f"{len(problems)} problem(s)"))
    for p in problems:
        print("  - " + p)
    return 0 if not problems else 1


if __name__ == "__main__":
    sys.exit(main())
