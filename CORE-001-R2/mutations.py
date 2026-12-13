#!/usr/bin/env python3
"""Put each defect back, and check the tests notice.

A test suite that stays green is not evidence. This script re-introduces each defect on a
clean worktree, runs the suite, restores the file, and reports which tests went red — then
fails if the set does not include the ones that are supposed to catch that defect.

Six mutations: A-C are the R1 defects (kept, so the same run also shows the earlier fixes
still hold), D-F are the R2 ones.

The worktree must be clean: the restore step is `git checkout -- <file>`.
"""
import argparse
import os
import re
import subprocess
import sys

MUTATIONS = [
    {
        "name": "A: the duplicate check stops exempting the target slot",
        "round": "R1",
        "file": "src/DotaBpAssistant.Core/Draft/DraftSession.cs",
        "old": "var check = CheckAvailability(hero, slot);",
        "new": "var check = CheckAvailability(hero);",
        "must_include": [
            "PickRecordTests.A_pick_can_be_registered_after_vision_has_already_seen_it",
        ],
    },
    {
        "name": "B: the 2-2-1 history check is dropped from Restore",
        "round": "R1",
        "file": "src/DotaBpAssistant.Core/Draft/DraftSession.Documents.cs",
        "old": "        ValidateRounds(snapshot.Stage, slots);\n",
        "new": "",
        "must_include": [
            "SnapshotValidationTests.A_snapshot_that_skips_to_the_final_round_is_refused",
            "SnapshotValidationTests.A_snapshot_that_claims_round_two_without_finishing_round_one_is_refused",
        ],
    },
    {
        "name": "C: Reveal confirms the latest reading instead of the pick record",
        "round": "R1",
        "file": "src/DotaBpAssistant.Core/Draft/DraftSession.cs",
        "old": (
            "            if (_pickedHeroes.TryGetValue(slot, out var picked))\n"
            "                _revealedHeroes[slot] = picked;"
        ),
        "new": (
            "            if (_observed.TryGetValue(slot, out var stale) && stale.Hero is not null)\n"
            "                _revealedHeroes[slot] = stale.Hero;"
        ),
        "must_include": [
            "PickRecordTests.Reveal_confirms_the_pick_record_not_the_reading",
        ],
    },
    {
        "name": "D: a reading's Confirmed no longer has to name the effective hero",
        "round": "R2",
        "file": "src/DotaBpAssistant.Core/Draft/DraftSession.cs",
        "old": (
            "        else if (observed is not null && observed.Hero == hero\n"
            "                 && observed.Confirmation == ConfirmationState.Confirmed)"
        ),
        "new": "        else if (observed is { Confirmation: ConfirmationState.Confirmed })",
        "must_include": [
            "ConfirmationBindingTests.A_reading_of_another_hero_does_not_confirm_the_registered_pick",
            "ConfirmationBindingTests.A_reading_of_another_hero_keeps_the_wrong_hero_out_of_the_confirmed_list",
            "ConfirmationBindingTests.A_pick_whose_reading_disagrees_survives_a_snapshot_round_trip",
        ],
    },
    {
        "name": "E: a seat corrected to empty keeps the departed hero's confirmation",
        "round": "R2",
        "file": "src/DotaBpAssistant.Core/Draft/DraftSession.cs",
        "old": (
            "            confirmation = ConfirmationState.Unknown;\n"
            "        }\n"
            "        else if (_revealed.Contains(slot))"
        ),
        "new": (
            "            confirmation = observed?.Confirmation ?? ConfirmationState.Unknown;\n"
            "        }\n"
            "        else if (_revealed.Contains(slot))"
        ),
        "must_include": [
            "ConfirmationBindingTests.A_correction_that_empties_a_seat_leaves_nothing_confirmed",
        ],
    },
    {
        "name": "F: a null entry in the slot list is dereferenced instead of refused",
        "round": "R2",
        "file": "src/DotaBpAssistant.Core/Draft/DraftSession.Documents.cs",
        "old": (
            "            if (slot is null)\n"
            "                throw Invalid(\n"
            '                    "null_slot",\n'
            '                    $"the snapshot\'s slot list has a null entry at position {index}; '
            'every entry must describe a slot");\n'
        ),
        "new": "",
        "must_include": [
            "SnapshotValidationTests.A_null_entry_in_the_slot_list_is_a_document_error_when_built_in_memory",
            "SnapshotValidationTests.A_null_entry_later_in_the_slot_list_names_its_position",
            "SnapshotValidationTests.A_null_entry_that_came_from_json_is_refused_with_the_same_code",
        ],
    },
]


def run(command, cwd):
    return subprocess.run(command, cwd=cwd, capture_output=True, text=True)


def failing_tests(repo, dotnet):
    done = run([dotnet, "test", "DotaBpAssistant.slnx", "--nologo", "-v", "q"], repo)
    names = []
    for line in (done.stdout + done.stderr).splitlines():
        match = re.search(r"\]\s+(\S+)\s+\[FAIL\]", line)
        if match:
            full = match.group(1)
            names.append(full.split("DotaBpAssistant.Core.Tests.", 1)[-1])
    return done.returncode, sorted(set(names))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo", required=True)
    parser.add_argument("--dotnet", required=True, help="path to dotnet(.exe)")
    args = parser.parse_args()

    repo = os.path.abspath(args.repo)
    # Untracked files are ignored on purpose: the restore step only touches tracked paths,
    # and this repository carries a leftover untracked POC directory from an earlier task.
    status = run(["git", "status", "--porcelain", "--untracked-files=no"], repo).stdout.strip()
    if status:
        sys.exit("the worktree has uncommitted tracked changes; refusing to mutate it:\n" + status)

    failures = 0
    for mutation in MUTATIONS:
        path = os.path.join(repo, mutation["file"])
        with open(path, encoding="utf-8", newline="") as handle:
            original = handle.read()

        if original.count(mutation["old"]) != 1:
            sys.exit("{}: expected exactly one occurrence of the mutated snippet".format(mutation["name"]))

        print("=" * 78)
        print("{}  [{}]".format(mutation["name"], mutation["round"]))
        print("  file: {}".format(mutation["file"]))
        try:
            with open(path, "w", encoding="utf-8", newline="") as handle:
                handle.write(original.replace(mutation["old"], mutation["new"]))
            code, caught = failing_tests(repo, args.dotnet)
        finally:
            run(["git", "checkout", "--", mutation["file"]], repo)

        print("  suite exit: {}   red tests: {}".format(code, len(caught)))
        for name in caught:
            print("    - {}".format(name))

        missing = [wanted for wanted in mutation["must_include"] if not any(n.endswith(wanted) for n in caught)]
        if code == 0:
            print("  NOT CAUGHT: the suite still passed")
            failures += 1
        elif missing:
            print("  NOT CAUGHT BY THE INTENDED TEST: {}".format(missing))
            failures += 1
        else:
            print("  caught by the intended test(s)")

    print("=" * 78)
    if failures:
        print("FAILED: {} mutation(s) were not caught as required".format(failures))
        return 1
    print("ALL MUTATIONS CAUGHT")
    return 0


if __name__ == "__main__":
    sys.exit(main())
