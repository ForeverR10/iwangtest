"""DATA-002-S0-R1: mutation probes -- do the R1 assertions actually bite?

Each probe edits one field of the machine report, reruns the full R1 suite, and
compares the set of red cases with the set that *should* go red. A mutation that
changes no verdict is a test that only looks like a test, and a mutation that
turns everything red is a test that is not targeted.

The report file is restored byte-for-byte after every probe, and the tool exits
non-zero if any probe produced the wrong red set.

Usage:
  python tools/probe_r1_mutations.py
  python tools/probe_r1_mutations.py --list
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
REPORT = os.path.join(ROOT, "testdata", "data002-s0-r1-report.json")


def edit(doc, path, value):
    cur = doc
    for key in path[:-1]:
        cur = cur[key]
    cur[path[-1]] = value


MUTATIONS = [
    {
        "name": "denominator_back_to_the_whole_bracket",
        "why": "the exact mistake S0 made: put the bracket total back in place of the target-mode slice",
        "edits": [(("target_mode", "alp_weekly_matches"), 98878.0),
                  (("target_mode", "alp_share_of_bracket"), 1.0)],
        "expect_red": ["the_reported_alp_volume_recomputes_from_the_sample"],
    },
    {
        "name": "s0_smoothing_mass_restored",
        "why": "the S0-era probability mass (7.96 instead of 9.0), which the range(1,128) universe produced",
        "edits": [(("statistics", "model", "mass_check", "facing_mass"), 7.9639)],
        "expect_red": ["the_facing_probabilities_sum_to_nine"],
    },
    {
        "name": "lane_claim_upgraded_to_a_counter",
        "why": "renaming the statistic to what the fields cannot support",
        "edits": [(("lane_capability", "renamed_statistic"), "counter matchup")],
        "expect_red": ["the_statistic_is_renamed_to_what_the_fields_support"],
    },
    {
        "name": "sample_declared_representative",
        "why": "hiding the bias instead of reporting it",
        "edits": [(("representativeness", "verdict"), "representative"),
                  (("representativeness", "all_positions_outside_noise_band"), False)],
        "expect_red": ["the_verdict_is_not_representative",
                       "every_position_is_outside_the_sampling_noise_band"],
    },
    {
        "name": "current_patch_sample_inflated",
        "why": "claiming the current patch is estimable when it holds 70 readable matches",
        "edits": [(("version", "sample_matches_on_current_patch"), 300),
                  (("version", "sample_share_on_current_patch"), 0.990),
                  (("version", "observations_per_hero_position_cell_on_current_patch"), 4.69),
                  (("version", "current_patch_distribution_estimable_from_sample"), True)],
        "expect_red": ["the_current_patch_has_too_few_readable_matches_to_estimate_a_distribution",
                       "the_current_patch_share_of_the_sample_recomputes",
                       "the_sample_is_not_silently_mixed_across_versions"],
    },
    {
        "name": "ranked_share_declared_measured",
        "why": "the reviewer's original complaint: pretending the lobby share is known",
        "edits": [(("target_mode", "ranked_weekly_is_measurable"), True)],
        "expect_red": ["the_report_does_not_claim_the_ranked_volume_is_measured"],
    },
    {
        "name": "limitations_emptied",
        "why": "the cheapest way to make a report look clean",
        "edits": [(("limitations",), [])],
        "expect_red": ["the_ranked_share_gap_is_disclosed",
                       "the_independence_assumption_is_disclosed",
                       "the_patch_churn_is_disclosed",
                       "the_s0_supersede_is_disclosed",
                       "the_limitations_list_is_not_short"],
    },
]


def run_suite():
    proc = subprocess.run([sys.executable, os.path.join(HERE, "test_r1.py")],
                          capture_output=True, text=True, cwd=HERE)
    red = re.findall(r"^FAIL\s+(\S+)\s+(\S+)$", proc.stdout, re.M)
    total = re.search(r"^(\d+)/(\d+) passed$", proc.stdout, re.M)
    return [name for _grp, name in red], (total.group(0) if total else "no summary")


def main():
    ap = argparse.ArgumentParser(description="R1 mutation probes")
    ap.add_argument("--list", action="store_true")
    a = ap.parse_args()
    if a.list:
        for m in MUTATIONS:
            print("%-42s %s" % (m["name"], m["why"]))
        return 0
    if not os.path.isfile(REPORT):
        print("missing %s -- run tools/r1_report.py first" % REPORT)
        return 2

    original = open(REPORT, "rb").read()
    base = json.loads(original.decode("utf-8"))
    results, bad = [], []
    try:
        for m in MUTATIONS:
            doc = json.loads(original.decode("utf-8"))
            for path, value in m["edits"]:
                edit(doc, path, value)
            with open(REPORT, "w", encoding="utf-8") as f:
                f.write(json.dumps(doc, ensure_ascii=False, indent=1) + "\n")
            red, summary = run_suite()
            missing = [c for c in m["expect_red"] if c not in red]
            extra = [c for c in red if c not in m["expect_red"]]
            ok = not missing and not extra
            results.append({"mutation": m["name"], "why": m["why"], "red": red,
                            "expected": m["expect_red"], "missing": missing, "extra": extra,
                            "summary": summary, "ok": ok})
            if not ok:
                bad.append(m["name"])
            print("%-4s %-42s %s" % ("ok" if ok else "FAIL", m["name"], summary))
            if missing:
                print("        expected but green: %s" % missing)
            if extra:
                print("        red but not expected: %s" % extra)
    finally:
        with open(REPORT, "wb") as f:
            f.write(original)

    after = open(REPORT, "rb").read()
    print("\nreport restored byte-for-byte: %s" % (after == original))
    print("%d/%d probes behaved as intended" % (len(results) - len(bad), len(results)))

    out = os.path.join(ROOT, "testdata", "data002-s0-r1-probe-matrix.json")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w", encoding="utf-8") as f:
        json.dump({"task": "DATA-002-S0-R1", "report_untouched": after == original,
                   "probes": results}, f, ensure_ascii=False, indent=1)
    print("wrote %s" % out)
    return 1 if bad or after != original else 0


if __name__ == "__main__":
    sys.exit(main())
