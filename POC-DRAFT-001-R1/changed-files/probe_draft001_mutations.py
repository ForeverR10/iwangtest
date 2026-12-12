"""POC-DRAFT-001 mutation probe: does each rule actually hold the tests up?

A green suite says the model behaves as the tests describe.  It does not say the
tests would notice if a rule were removed.  So each entry below breaks one rule
in `draft_model.py`, reruns the suite, and checks that exactly the case(s) that
claim to defend that rule go red -- no more (an unrelated case going red means
the expectation is wrong) and no fewer (a rule nobody tests is a rule that will
be lost in the port to C#).

The mutation is reverted in a `finally`, and the suite is then run once more on
the restored file so the report on disk belongs to the clean tree.  Mutation
runs write their report to a temporary path for exactly that reason.

Run:  python tools/probe_draft001_mutations.py
"""
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MODEL = os.path.join(ROOT, "tools", "draft_model.py")
SUITE = os.path.join(ROOT, "tools", "test_draft001.py")

# (name, old, new, note, cases expected to go red)
MUTATIONS = (
    ("A_observation_counts_as_confirmed",
     '                    confirmation = "Unknown"',
     '                    confirmation = "Confirmed"',
     "an observed portrait is treated as a locked pick",
     {"an_occupied_slot_is_never_a_confirmed_pick",
      "a_seen_hero_leaves_the_pool_without_joining_the_roster"}),
    ("B_reveal_skips_the_completeness_check",
     "            if done != quota:",
     "            if False:",
     "a round may be revealed while one side is short",
     {"reveal_requires_both_sides_to_finish"}),
    ("C_submit_accepts_a_stale_round",
     '        if round_index is not None and round_index != self.round_number():\n'
     '            raise DraftError("event is for round',
     '        if False:\n            raise DraftError("event is for round',
     "a stale or future event is applied to the open round",
     {"stale_and_future_round_events_are_refused"}),
    ("D_submit_confirms_immediately",
     "        self._submitted[side][slot] = hero_id",
     "        self._submitted[side][slot] = hero_id\n"
     "        self._confirmed[side][slot] = hero_id",
     "a submission publishes itself without a reveal",
     {"a_round_only_publishes_on_reveal",
      "repeat_events_are_refused_and_do_not_change_state",
      "a_submission_is_tentative_until_the_reveal",
      "an_observation_cannot_overwrite_a_decided_slot",
      "the_slot_that_observed_a_hero_may_still_submit_it"}),
    ("E_availability_ignores_sightings",
     "                blocked.add(obs[\"hero_id\"])",
     "                continue",
     "a hero that is on the board still counts as pickable everywhere",
     {"a_seen_hero_leaves_the_pool_without_joining_the_roster",
      "a_hero_observed_on_another_slot_cannot_be_submitted",
      "availability_and_submission_share_one_rule"}),
    ("F_position_duplicate_allowed",
     "        if position in self._positions[side]:",
     "        if False:",
     "two slots on one side may claim the same position",
     {"an_inferred_position_is_always_flagged"}),
    ("G_submit_ignores_sightings_elsewhere",
     "        if hero_id in self._blocked_for(side, slot):",
     "        if hero_id in (set(self.banned) | set(self.unavailable)\n"
     "                       | self._taken()):",
     "submit goes back to checking only picks, while available() still hides "
     "observed heroes",
     {"a_hero_observed_on_another_slot_cannot_be_submitted",
      "availability_and_submission_share_one_rule"}),
    ("H_manual_ignores_the_user_slot",
     '        if source == "manual" and not is_me:',
     "        if False:",
     "any slot may claim the user's manual authority",
     {"manual_is_only_for_the_users_own_slot",
      "without_a_known_user_slot_no_manual_position_is_accepted"}),
    ("I_inference_reaches_the_user_slot",
     '        if source == "inferred" and is_me:',
     "        if False:",
     "the user's own position may be guessed like a team-mate's",
     {"an_inference_may_not_describe_the_users_own_slot",
      "an_inferred_position_is_always_flagged"}),
)


def run_suite(report_path):
    r = subprocess.run([sys.executable, SUITE, "--json", report_path],
                       cwd=ROOT, capture_output=True, text=True)
    red = {line.split("[FAIL]", 1)[1].strip()
           for line in r.stdout.splitlines() if "[FAIL]" in line}
    tail = [line for line in r.stdout.splitlines() if "passed (" in line]
    return r.returncode, red, (tail[-1].strip() if tail else "")


def main():
    original = open(MODEL, encoding="utf-8").read()
    tmpdir = tempfile.mkdtemp(prefix="draft001-mut-")
    problems = []
    rows = []
    try:
        for name, old, new, note, expected in MUTATIONS:
            if original.count(old) != 1:
                problems.append("%s: anchor appears %d times, expected 1"
                                % (name, original.count(old)))
                continue
            open(MODEL, "w", encoding="utf-8", newline="\n").write(
                original.replace(old, new))
            rc, red, tail = run_suite(os.path.join(tmpdir, name + ".json"))
            missing = sorted(expected - red)
            unexpected = sorted(red - expected)
            ok = (rc != 0) and not missing and not unexpected
            rows.append((name, ok, red, missing, unexpected, note))
            if missing:
                problems.append("%s: expected red but stayed green: %s"
                                % (name, ", ".join(missing)))
            if unexpected:
                problems.append("%s: went red without being declared: %s"
                                % (name, ", ".join(unexpected)))
            if rc == 0:
                problems.append("%s: the suite still passed with the rule broken"
                                % name)
    finally:
        open(MODEL, "w", encoding="utf-8", newline="\n").write(original)
        rc, red, tail = run_suite(os.path.join(ROOT, "testdata",
                                               "draft001-report.json"))
        print("restored: rc=%d %s%s" % (rc, tail,
                                        "" if not red else " red=%s" % sorted(red)))
        if rc != 0 or red:
            problems.append("restored tree is not green")

    for name, ok, red, missing, unexpected, note in rows:
        print("%-38s %-4s red=%-2d %s" % (name, "ok" if ok else "BAD", len(red), note))
        for case_name in sorted(red):
            print("      - %s" % case_name)
    print("\n%d/%d mutations caught cleanly" % (sum(1 for r in rows if r[1]), len(rows)))
    if problems:
        print("\nproblems:")
        for p in problems:
            print("  - %s" % p)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
