"""POC-DRAFT-001: the draft state machine and the roster context it produces.

What this suite is for.  The model has to answer "what does each side have, what
is merely visible, what is still pickable, and which round may accept a pick"
without a screenshot, a client file or a running game.  So every case here is a
scenario built from plain values, and every rule in `draft_model` is either
exercised or refused on purpose.

Evidence labels, same convention as the CV suites:

    structural    shape, vocabulary, serialisation, refusal rules
    scenario      a draft played through the real event path
    synthetic     one hand-built input that isolates a single rule

What a pass means: the model refuses illegal transitions instead of quietly
producing a roster, keeps an observation from ever becoming a confirmation, and
replays identically from the same event log.

What a pass does *not* mean: it says nothing about recognising a real BP screen
(that is POC-CV-00x), nothing about which hero is a good pick (no recommendation
here), and nothing about real Random Draft turn order -- the task fixes RD to the
shared 2-2-1 machine, and the model documents that limit instead of pretending
otherwise.

Run:  python tools/test_draft001.py [--json PATH]
"""
import argparse
import ast
import datetime
import json
import os
import subprocess
import sys

import draft_model as dm

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPO = os.path.dirname(os.path.dirname(ROOT))
OUT = os.path.join(ROOT, "testdata", "draft001-report.json")
CV005_TOOLS = os.path.join(REPO, "poc", "POC-CV-001", "tools")

ROSTER = dm.load_roster()
HEROES = sorted(ROSTER)


def case(name, ok, evidence, **detail):
    return {"name": name, "ok": bool(ok), "evidence": evidence, **detail}


def _git(*args):
    try:
        return subprocess.run(["git"] + list(args), cwd=REPO, capture_output=True,
                              text=True, timeout=20).stdout.strip()
    except Exception:
        return ""


def _raises(fn, *args, **kwargs):
    """Return (raised, message) so a case can assert *which* rule fired."""
    try:
        fn(*args, **kwargs)
        return False, ""
    except dm.DraftError as exc:
        return True, str(exc)


def pool(*indexes):
    return [HEROES[i] for i in indexes]


def _play_plan(model, plan):
    """plan: per round, per side, the (slot, hero) entries to submit, then reveal."""
    for entries in plan:
        for side in dm.SIDES:
            for slot, hero in entries[side]:
                model.submit(side, slot, hero)
        model.reveal()
    return model


ROUND_ONE = {"radiant": [(0, HEROES[0]), (1, HEROES[1])],
             "dire": [(0, HEROES[2]), (1, HEROES[3])]}
FULL_PLAN = [ROUND_ONE,
             {"radiant": [(2, HEROES[4]), (3, HEROES[5])],
              "dire": [(2, HEROES[6]), (3, HEROES[7])]},
             {"radiant": [(4, HEROES[8])], "dire": [(4, HEROES[9])]}]


def _vocabularies_match():
    if not os.path.isdir(CV005_TOOLS):
        return False, {"error": "POC-CV-001 tools not found at %s" % CV005_TOOLS}
    sys.path.insert(0, CV005_TOOLS)
    try:
        import player_contract as pc
    finally:
        sys.path.remove(CV005_TOOLS)
    ok = (tuple(dm.PRESENCE_STATES) == tuple(pc.PRESENCE_STATES)
          and tuple(dm.CONFIRMATION_STATES) == tuple(pc.CONFIRMATION_STATES))
    return ok, {"player_bar_presence": list(pc.PRESENCE_STATES),
                "player_bar_confirmation": list(pc.CONFIRMATION_STATES),
                "draft_presence": list(dm.PRESENCE_STATES),
                "draft_confirmation": list(dm.CONFIRMATION_STATES),
                "note": "one vocabulary, asserted equal instead of copied by comment"}


def _slot_fields_match_cv005():
    model = dm.DraftModel("ranked_ap", pool=pool(*range(20)))
    model.observe("radiant", 0, HEROES[0], "Occupied")
    model.submit("dire", 0, HEROES[1])
    slots = [s for side in dm.SIDES for s in model.context()["sides"][side]["slots"]]
    bad = []
    for slot in slots:
        if slot["presence_state"] not in dm.PRESENCE_STATES:
            bad.append((slot["slot_id"], "presence", slot["presence_state"]))
        if slot["selection_confirmation"] not in dm.CONFIRMATION_STATES:
            bad.append((slot["slot_id"], "confirmation",
                        slot["selection_confirmation"]))
        side, index = slot["slot_id"].split(":")
        if side not in dm.SIDES or int(index) != slot["index"]:
            bad.append((slot["slot_id"], "id", slot["index"]))
    return not bad, {"slots": len(slots), "bad": bad,
                     "fields": sorted(slots[0]),
                     "note": "same three field names and the same closed enums as "
                             "the player-bar contract, plus draft-only position "
                             "fields that the contract does not have"}


def _no_image_stack():
    source = open(os.path.abspath(dm.__file__), encoding="utf-8").read()
    tree = ast.parse(source)
    imported = {node.names[0].name.split(".")[0]
                for node in ast.walk(tree) if isinstance(node, ast.Import)}
    imported |= {node.module.split(".")[0]
                 for node in ast.walk(tree)
                 if isinstance(node, ast.ImportFrom) and node.module}
    offenders = sorted(m for m in imported if m in ("cv2", "numpy", "PIL"))
    return not offenders, {"imports": sorted(imported), "image_modules": offenders,
                           "note": "the model takes values, not pixels; running it "
                                   "needs no OpenCV"}


def build_suites():
    groups = {}

    # ---- T1: declared shape, input validation, shared vocabulary --------
    t1 = []
    vocab_ok, vocab_detail = _vocabularies_match()
    t1.append(case("vocabularies_match_the_cv005_contract", vocab_ok,
                   "structural", **vocab_detail))

    t1.append(case(
        "round_shape_is_two_two_one_per_side",
        dm.ROUND_SHAPE == ((2, 2), (2, 2), (1, 1)) and dm.PICKS_PER_SIDE == 5
        and [q[0] for q in dm.ROUND_SHAPE] == [2, 2, 1],
        "structural",
        round_shape=[list(q) for q in dm.ROUND_SHAPE],
        picks_per_side=dm.PICKS_PER_SIDE,
        note="both sides move simultaneously, so each round carries one quota per "
             "side, not an alternating order"))

    short_pool = pool(0, 1, 2)
    ap_short = dm.DraftModel("ranked_ap", pool=short_pool)
    rd_short = dm.DraftModel("normal_rd", pool=short_pool)
    immortal = dm.DraftModel("immortal_draft", pool=short_pool)
    t1.append(case(
        "mode_is_an_input_and_is_never_inferred_from_the_pool",
        (ap_short.family, rd_short.family, immortal.family) == ("ap", "rd", "ap")
        and ap_short.context()["available"] == rd_short.context()["available"],
        "structural",
        families={"ranked_ap": ap_short.family, "normal_rd": rd_short.family,
                  "immortal_draft": immortal.family},
        pool_size=len(short_pool),
        note="an identical short pool yields identical availability under AP and "
             "RD: only the declared mode decides the family; immortal_draft is the "
             "AP flow without position markers"))

    empty_raised, empty_msg = _raises(dm.DraftModel, "ranked_ap", [])
    unknown_raised, unknown_msg = _raises(dm.DraftModel, "ranked_ap",
                                          [HEROES[0], "npc_dota_hero_not_a_hero"])
    dup_raised, dup_msg = _raises(dm.DraftModel, "ranked_ap", [HEROES[0], HEROES[0]])
    t1.append(case(
        "pool_is_an_input_and_is_validated",
        empty_raised and unknown_raised and dup_raised
        and "empty" in empty_msg and "not a hero this client knows" in unknown_msg
        and "twice" in dup_msg,
        "structural",
        empty_pool=empty_msg, unknown_hero=unknown_msg, duplicate=dup_msg,
        note="the pool is never derived from the mode or from a hero count"))

    bad_mode_raised, bad_mode_msg = _raises(dm.DraftModel, "captains_mode",
                                            [HEROES[0]])
    bad_ban_raised, bad_ban_msg = _raises(dm.DraftModel, "ranked_ap", [HEROES[0]],
                                          banned=["npc_dota_hero_nope"])
    t1.append(case(
        "unknown_mode_and_unknown_banned_hero_are_refused",
        bad_mode_raised and bad_ban_raised and "unknown mode" in bad_mode_msg
        and "banned/unavailable" in bad_ban_msg,
        "structural",
        mode=bad_mode_msg, ban=bad_ban_msg))
    bad_me_side, bad_me_side_msg = _raises(dm.DraftModel, "ranked_ap",
                                           pool=short_pool, me=("mid", 0))
    bad_me_slot, bad_me_slot_msg = _raises(dm.DraftModel, "ranked_ap",
                                           pool=short_pool, me=("radiant", 9))
    bad_me_type, bad_me_type_msg = _raises(dm.DraftModel, "ranked_ap",
                                           pool=short_pool, me="radiant:0")
    bad_me_keys, bad_me_keys_msg = _raises(dm.DraftModel, "ranked_ap", pool=short_pool,
                                           me={"side": "radiant", "slot": 0, "x": 1})
    good_me, good_me_msg = _raises(dm.DraftModel, "ranked_ap", pool=short_pool,
                                   me={"side": "radiant", "slot": 0})
    t1.append(case(
        "an_invalid_user_slot_is_refused",
        bad_me_side and bad_me_slot and bad_me_type and bad_me_keys
        and "unknown side" in bad_me_side_msg and "0..4" in bad_me_slot_msg
        and "(side, slot) pair" in bad_me_type_msg
        and "keys side and slot" in bad_me_keys_msg and not good_me,
        "structural",
        bad_side=bad_me_side_msg, bad_slot=bad_me_slot_msg,
        string_form=bad_me_type_msg, extra_keys=bad_me_keys_msg,
        dict_form="accepted" if not good_me else good_me_msg,
        note="`me` is normalised at construction, so a typo cannot quietly become "
             "a slot that later claims manual authority"))
    groups["T1_model"] = t1

    # ---- T2: the 2-2-1 machine -----------------------------------------
    t2 = []
    mid = dm.DraftModel("ranked_ap", pool=pool(*range(20)))
    mid.submit("radiant", 0, HEROES[0])
    mid.submit("dire", 0, HEROES[1])
    mid_ctx = mid.context()
    still_open = (mid_ctx["phase"] == "pick" and mid_ctx["round"] == 1
                  and mid_ctx["sides"]["radiant"]["confirmed"] == []
                  and mid_ctx["sides"]["radiant"]["slots"][0]["selection_confirmation"]
                  == "Tentative")
    mid.submit("radiant", 1, HEROES[2])
    mid.submit("dire", 1, HEROES[3])
    mid.reveal()
    after = mid.context()
    t2.append(case(
        "a_round_only_publishes_on_reveal",
        still_open and after["round"] == 2
        and len(after["sides"]["radiant"]["confirmed"]) == 2
        and len(after["sides"]["dire"]["confirmed"]) == 2,
        "scenario",
        before_reveal={"phase": mid_ctx["phase"], "round": mid_ctx["round"],
                       "radiant_confirmed": mid_ctx["sides"]["radiant"]["confirmed"],
                       "slot0": mid_ctx["sides"]["radiant"]["slots"][0][
                           "selection_confirmation"]},
        after_reveal={"round": after["round"],
                      "radiant_confirmed": after["sides"]["radiant"]["confirmed"]},
        note="simultaneous picks stay tentative for the whole round"))

    incomplete = dm.DraftModel("ranked_ap", pool=pool(*range(20)))
    incomplete.submit("radiant", 0, HEROES[0])
    incomplete.submit("radiant", 1, HEROES[1])
    incomplete.submit("dire", 0, HEROES[2])
    digest_before = dm.digest(incomplete.context())
    refused, refused_msg = _raises(incomplete.reveal)
    t2.append(case(
        "reveal_requires_both_sides_to_finish",
        refused and "submitted 1 of 2" in refused_msg
        and dm.digest(incomplete.context()) == digest_before,
        "scenario",
        message=refused_msg,
        state_unchanged=dm.digest(incomplete.context()) == digest_before))

    quota = dm.DraftModel("ranked_ap", pool=pool(*range(20)))
    quota.submit("radiant", 0, HEROES[0])
    quota.submit("radiant", 1, HEROES[1])
    over_raised, over_msg = _raises(quota.submit, "radiant", 2, HEROES[2])
    t2.append(case(
        "round_quota_is_enforced",
        over_raised and "quota is 2" in over_msg,
        "scenario",
        message=over_msg,
        note="a third pick in round 1 is refused instead of being queued"))

    done = _play_plan(dm.DraftModel("ranked_ap", pool=pool(*range(20))), FULL_PLAN)
    final = done.context()
    closed_raised, closed_msg = _raises(done.submit, "radiant", 0, HEROES[10])
    reveal_raised, reveal_msg = _raises(done.reveal)
    t2.append(case(
        "five_picks_apiece_completes_the_draft",
        final["complete"] and final["phase"] == "complete" and final["round"] == 3
        and len(final["sides"]["radiant"]["confirmed"]) == 5
        and len(final["sides"]["dire"]["confirmed"]) == 5
        and closed_raised and reveal_raised and "phase 'complete'" in closed_msg,
        "scenario",
        round=final["round"], complete=final["complete"],
        radiant=[c["hero_id"] for c in final["sides"]["radiant"]["confirmed"]],
        after_complete=closed_msg))

    stale = dm.DraftModel("ranked_ap", pool=pool(*range(20)))
    stale_raised, stale_msg = _raises(stale.submit, "radiant", 0, HEROES[0],
                                      round_index=2)
    future_raised, future_msg = _raises(stale.reveal, round_index=3)
    t2.append(case(
        "stale_and_future_round_events_are_refused",
        stale_raised and future_raised and "round 1 is open" in stale_msg
        and "round 1 is open" in future_msg,
        "synthetic",
        submit=stale_msg, reveal=future_msg,
        note="an event tagged with another round would rewind or skip the machine"))

    repeat = dm.DraftModel("ranked_ap", pool=pool(*range(20)))
    repeat.submit("radiant", 0, HEROES[0])
    digest_once = dm.digest(repeat.context())
    same_raised, same_msg = _raises(repeat.submit, "radiant", 0, HEROES[0])
    slot_raised, slot_msg = _raises(repeat.submit, "radiant", 0, HEROES[1])
    taken_raised, taken_msg = _raises(repeat.submit, "radiant", 1, HEROES[0])
    t2.append(case(
        "repeat_events_are_refused_and_do_not_change_state",
        same_raised and slot_raised and taken_raised
        and "already picked" in same_msg and "already has a submission" in slot_msg
        and "already picked" in taken_msg
        and dm.digest(repeat.context()) == digest_once,
        "synthetic",
        repeated_event=same_msg, slot_reuse=slot_msg, duplicate_hero=taken_msg,
        note="a replayed event cannot double-count a pick or reopen a slot"))

    rd = dm.DraftModel("normal_rd", pool=pool(*range(20)), banned=[HEROES[19]])
    ap = dm.DraftModel("ranked_ap", pool=pool(*range(20)), banned=[HEROES[19]])
    for model in (rd, ap):
        model.submit("radiant", 0, HEROES[0])
        model.submit("dire", 0, HEROES[1])
    keys = ("slot_id", "presence_state", "hero_id", "selection_confirmation")
    rd_slots = [{k: s[k] for k in keys} for s in rd.context()["sides"]["radiant"]["slots"]]
    ap_slots = [{k: s[k] for k in keys} for s in ap.context()["sides"]["radiant"]["slots"]]
    outside_raised, outside_msg = _raises(rd.submit, "radiant", 1, HEROES[25])
    t2.append(case(
        "rd_shares_the_ap_machine_and_only_restricts_the_pool",
        rd_slots == ap_slots and rd.context()["mode_family"] == "rd"
        and ap.context()["mode_family"] == "ap"
        and outside_raised and "not in the candidate pool" in outside_msg,
        "scenario",
        families={"normal_rd": rd.context()["mode_family"],
                  "ranked_ap": ap.context()["mode_family"]},
        outside_pick=outside_msg,
        note="the two modes differ in pool and label only; the machine is shared"))
    groups["T2_rounds"] = t2

    # ---- T3: roster semantics ------------------------------------------
    t3 = []
    seen = dm.DraftModel("ranked_ap", pool=pool(*range(20)))
    seen.observe("radiant", 0, HEROES[0], "Occupied")
    seen_ctx = seen.context()
    slot0 = seen_ctx["sides"]["radiant"]["slots"][0]
    t3.append(case(
        "an_occupied_slot_is_never_a_confirmed_pick",
        slot0["presence_state"] == "Occupied" and slot0["hero_id"] == HEROES[0]
        and slot0["selection_confirmation"] == "Unknown"
        and seen_ctx["sides"]["radiant"]["confirmed"] == []
        and dm.confirmed_heroes(seen_ctx) == []
        and len(seen_ctx["sides"]["radiant"]["observed"]) == 1,
        "scenario",
        slot=slot0, confirmed=seen_ctx["sides"]["radiant"]["confirmed"],
        note="the portrait is evidence of an avatar, not of a locked pick -- the "
             "POC-CV-005 rule, enforced by the model instead of by convention"))

    tent = dm.DraftModel("ranked_ap", pool=pool(*range(20)))
    tent.submit("radiant", 0, HEROES[0])
    tent.submit("dire", 0, HEROES[1])
    before = tent.context()
    t3.append(case(
        "a_submission_is_tentative_until_the_reveal",
        before["sides"]["radiant"]["slots"][0]["selection_confirmation"] == "Tentative"
        and dm.confirmed_heroes(before) == [],
        "scenario",
        before_reveal=before["sides"]["radiant"]["slots"][0]["selection_confirmation"],
        roster=dm.confirmed_heroes(before),
        note="in a simultaneous round nothing is published, so nothing is confirmed"))

    tent.submit("radiant", 1, HEROES[2])
    tent.submit("dire", 1, HEROES[3])
    tent.reveal()
    after = tent.context()
    t3.append(case(
        "only_the_reveal_turns_a_submission_into_a_confirmed_pick",
        after["sides"]["radiant"]["slots"][0]["selection_confirmation"] == "Confirmed"
        and sorted(dm.confirmed_heroes(after))
        == sorted([HEROES[0], HEROES[2], HEROES[1], HEROES[3]]),
        "scenario",
        after_reveal=after["sides"]["radiant"]["slots"][0]["selection_confirmation"],
        roster=dm.confirmed_heroes(after)))

    avail = dm.DraftModel("ranked_ap", pool=pool(*range(20)))
    avail.observe("dire", 3, HEROES[5], "Occupied")
    avail_ctx = avail.context()
    t3.append(case(
        "a_seen_hero_leaves_the_pool_without_joining_the_roster",
        HEROES[5] not in avail_ctx["available"]
        and avail_ctx["sides"]["dire"]["confirmed"] == []
        and dm.confirmed_heroes(avail_ctx) == [],
        "scenario",
        excluded_hero=HEROES[5], still_available=HEROES[5] in avail_ctx["available"],
        confirmed=avail_ctx["sides"]["dire"]["confirmed"],
        note="the same hero cannot be picked twice, so it is not offered; that is "
             "duplicate prevention, not a confirmation"))

    blank = dm.DraftModel("normal_ap", pool=pool(*range(20), 20, 21),
                          banned=[HEROES[0]], unavailable=[HEROES[1]])
    blank.submit("radiant", 0, HEROES[2])
    blank_ctx = blank.context()
    t3.append(case(
        "untouched_slots_are_unknown_not_guessed",
        blank_ctx["sides"]["dire"]["unknown_slots"] == [0, 1, 2, 3, 4]
        and blank_ctx["sides"]["dire"]["slots"][0]["presence_state"] == "Unknown"
        and blank_ctx["sides"]["dire"]["slots"][0]["hero_id"] == ""
        and blank_ctx["sides"]["dire"]["slots"][0]["position"] is None
        and blank_ctx["sides"]["dire"]["slots"][0]["position_source"] == "unknown",
        "synthetic",
        unknown_slots=blank_ctx["sides"]["dire"]["unknown_slots"],
        slot=blank_ctx["sides"]["dire"]["slots"][0]))

    t3.append(case(
        "banned_unavailable_and_picked_heroes_leave_the_pool",
        all(h not in blank_ctx["available"] for h in (HEROES[0], HEROES[1], HEROES[2]))
        and len(blank_ctx["available"]) == len(blank.pool) - 3
        and blank_ctx["banned"] == [HEROES[0]]
        and blank_ctx["unavailable"] == [HEROES[1]],
        "synthetic",
        available_size=len(blank_ctx["available"]), pool_size=len(blank.pool),
        banned=blank_ctx["banned"], unavailable=blank_ctx["unavailable"]))

    marked = dm.DraftModel("ranked_ap", pool=pool(*range(20)),
                           markers={"radiant": [1, 2, 3, 4, 5]})
    marked_slots = marked.context()["sides"]["radiant"]["slots"]
    override_raised, override_msg = _raises(marked.set_position, "radiant", 0, 4)
    guess_raised, guess_msg = _raises(marked.set_position, "radiant", 0, 1,
                                      source="inferred")
    t3.append(case(
        "queue_markers_are_facts_and_cannot_be_overridden",
        [s["position_source"] for s in marked_slots] == ["queue_marker"] * 5
        and [s["position"] for s in marked_slots] == [1, 2, 3, 4, 5]
        and override_raised and "outranks" in override_msg
        and guess_raised and "outranks" in guess_msg,
        "scenario",
        positions=[s["position"] for s in marked_slots],
        sources=[s["position_source"] for s in marked_slots],
        override=override_msg,
        note="the player's real queue position wins over any correction or guess"))

    guessed = dm.DraftModel("normal_ap", pool=pool(*range(20)), me=("radiant", 3))
    guessed.set_position("radiant", 2, 3, source="inferred")
    inferred_slot = guessed.context()["sides"]["radiant"]["slots"][2]
    over_me_raised, over_me_msg = _raises(guessed.set_position, "radiant", 3, 4,
                                          source="inferred")
    dup_raised, dup_msg = _raises(guessed.set_position, "radiant", 3, 3)
    t3.append(case(
        "an_inferred_position_is_always_flagged",
        inferred_slot["position_is_inference"] is True
        and inferred_slot["position_source"] == "inferred"
        and over_me_raised and "is the user's own slot" in over_me_msg
        and dup_raised and "already has a slot marked position 3" in dup_msg,
        "scenario",
        inferred_slot=inferred_slot,
        inference_over_own_slot=over_me_msg,
        duplicate_position=dup_msg,
        note="a guess about a team-mate is labelled; inference cannot reach the "
             "user's own slot at all, which is why a guess can never overwrite a "
             "manual correction -- the two sources cannot coexist on one slot"))

    # ---- T3 continued: availability and submission share one rule, and the
    # user's own slot is identifiable (POC-DRAFT-001-R1) --------------------
    sighted = dm.DraftModel("ranked_ap", pool=pool(*range(20)))
    sighted.observe("radiant", 0, HEROES[0], "Occupied")
    digest_seen = dm.digest(sighted.context())
    other_side_raised, other_side_msg = _raises(sighted.submit, "dire", 0, HEROES[0])
    same_side_raised, same_side_msg = _raises(sighted.submit, "radiant", 1, HEROES[0])
    t3.append(case(
        "a_hero_observed_on_another_slot_cannot_be_submitted",
        other_side_raised and same_side_raised
        and "already observed on radiant:0" in other_side_msg
        and "already observed on radiant:0" in same_side_msg
        and dm.digest(sighted.context()) == digest_seen
        and sighted.context()["sides"]["dire"]["tentative"] == [],
        "synthetic",
        other_side=other_side_msg, same_side=same_side_msg,
        state_unchanged=dm.digest(sighted.context()) == digest_seen,
        note="the pool already says the hero is gone; the state machine now refuses "
             "it too, and a refused submit leaves no trace"))

    own = dm.DraftModel("ranked_ap", pool=pool(*range(20)))
    own.observe("radiant", 0, HEROES[0], "Occupied")
    own.submit("radiant", 0, HEROES[0])
    own_tentative = own.context()["sides"]["radiant"]["slots"][0]
    own.submit("radiant", 1, HEROES[1])
    own.submit("dire", 0, HEROES[2])
    own.submit("dire", 1, HEROES[3])
    own.reveal()
    own_after = own.context()["sides"]["radiant"]["slots"][0]
    t3.append(case(
        "the_slot_that_observed_a_hero_may_still_submit_it",
        own_tentative["selection_confirmation"] == "Tentative"
        and own_tentative["hero_id"] == HEROES[0]
        and own_after["selection_confirmation"] == "Confirmed"
        and own_after["hero_id"] == HEROES[0],
        "scenario",
        tentative=own_tentative["selection_confirmation"],
        confirmed=own_after["selection_confirmation"],
        note="seeing a hero and picking it are different steps; the second is the "
             "only path from a sighting to a confirmed pick, and it is the slot's "
             "own sighting that it may submit"))

    probe = dm.DraftModel("ranked_ap", pool=pool(*range(20)))
    probe.observe("dire", 3, HEROES[5], "Occupied")
    anyone = probe.context()["available"]
    for_seeing_slot = probe.available_for("dire", 3)
    for_other_slot = probe.available_for("radiant", 0)
    agreement = []
    for side in dm.SIDES:
        for slot in range(dm.SLOTS_PER_SIDE):
            trial = dm.DraftModel("ranked_ap", pool=pool(*range(20)))
            trial.observe("dire", 3, HEROES[5], "Occupied")
            listed = HEROES[5] in trial.available_for(side, slot)
            accepted, _ = _raises(trial.submit, side, slot, HEROES[5])
            if listed == accepted:
                agreement.append("%s:%d" % (side, slot))
    t3.append(case(
        "availability_and_submission_share_one_rule",
        HEROES[5] not in anyone and HEROES[5] in for_seeing_slot
        and HEROES[5] not in for_other_slot and agreement == [],
        "synthetic",
        available_anyone=HEROES[5] in anyone,
        available_for_seeing_slot=HEROES[5] in for_seeing_slot,
        available_for_other_slot=HEROES[5] in for_other_slot,
        disagreements=agreement,
        note="checked on all ten slots: `available_for` listing a hero and `submit` "
             "accepting it never disagree; `available()` is the all-slots view"))

    me = ("radiant", 2)
    mine = dm.DraftModel("ranked_ap", pool=pool(*range(20)), me=me)
    own_ok, _ = _raises(mine.set_position, "radiant", 2, 4)
    teammate_raised, teammate_msg = _raises(mine.set_position, "radiant", 0, 4)
    mirrored_raised, mirrored_msg = _raises(mine.set_position, "dire", 2, 4)
    t3.append(case(
        "manual_is_only_for_the_users_own_slot",
        not own_ok and teammate_raised and mirrored_raised
        and "is not the user's slot (radiant:2)" in teammate_msg
        and "is not the user's slot (radiant:2)" in mirrored_msg,
        "synthetic",
        own_slot="accepted" if not own_ok else "refused",
        teammate=teammate_msg, mirrored_slot=mirrored_msg,
        note="a manual correction carries the user's authority, so a team-mate slot "
             "may not claim it -- not even by matching the slot index on the other side"))

    mine2 = dm.DraftModel("ranked_ap", pool=pool(*range(20)), me=me)
    guess_me_raised, guess_me_msg = _raises(mine2.set_position, "radiant", 2, 5,
                                            source="inferred")
    guess_other_ok, _ = _raises(mine2.set_position, "radiant", 1, 5, source="inferred")
    t3.append(case(
        "an_inference_may_not_describe_the_users_own_slot",
        guess_me_raised and not guess_other_ok
        and "is the user's own slot" in guess_me_msg,
        "synthetic",
        own_slot=guess_me_msg,
        teammate="accepted" if not guess_other_ok else "refused",
        note="the user's own position is never a team-mate guess: it stays unknown "
             "until a marker or a manual correction"))

    anonymous = dm.DraftModel("ranked_ap", pool=pool(*range(20)))
    no_me_raised, no_me_msg = _raises(anonymous.set_position, "radiant", 0, 2)
    inferred_ok, _ = _raises(anonymous.set_position, "radiant", 1, 2, source="inferred")
    t3.append(case(
        "without_a_known_user_slot_no_manual_position_is_accepted",
        no_me_raised and "no user slot is declared" in no_me_msg and not inferred_ok
        and anonymous.context()["me"] is None,
        "synthetic",
        manual=no_me_msg,
        inferred="accepted" if not inferred_ok else "refused",
        note="without `me` there is no slot whose correction could be the user's, "
             "so guesswork is still allowed and authority is not"))

    named = dm.DraftModel("ranked_ap", pool=pool(*range(20)), me={"side": "dire", "slot": 4})
    named_ctx = named.context()
    named_slots = [s for side in dm.SIDES for s in named_ctx["sides"][side]["slots"]]
    t3.append(case(
        "the_context_names_the_users_slot",
        named_ctx["me"] == {"side": "dire", "slot": 4, "slot_id": "dire:4"}
        and [s["slot_id"] for s in named_slots if s["is_me"]] == ["dire:4"]
        and len(named_slots) == 10,
        "structural",
        me=named_ctx["me"],
        flagged=[s["slot_id"] for s in named_slots if s["is_me"]],
        note="the consumer does not have to re-derive which slot is the player's"))

    fields_ok, fields_detail = _slot_fields_match_cv005()
    t3.append(case("roster_slots_speak_the_cv005_field_names", fields_ok,
                   "structural", **fields_detail))
    groups["T3_roster"] = t3

    # ---- T4: robustness ------------------------------------------------
    t4 = []
    obs = dm.DraftModel("ranked_ap", pool=pool(*range(20)))
    presence_raised, presence_msg = _raises(obs.observe, "radiant", 0, HEROES[0],
                                            "Selected")
    empty_raised, empty_msg = _raises(obs.observe, "radiant", 0, HEROES[0], "Empty")
    unknown_raised, unknown_msg = _raises(obs.observe, "radiant", 0,
                                          "npc_dota_hero_nope", "Occupied")
    t4.append(case(
        "invalid_observations_are_refused",
        presence_raised and empty_raised and unknown_raised
        and "presence_state" in presence_msg
        and "unoccupied slot cannot name a hero" in empty_msg
        and "not a hero this client knows" in unknown_msg,
        "synthetic",
        bad_presence=presence_msg, hero_on_empty=empty_msg,
        unknown_hero=unknown_msg))

    guard = dm.DraftModel("ranked_ap", pool=pool(*range(20)))
    guard.submit("radiant", 0, HEROES[0])
    overwrite_raised, overwrite_msg = _raises(guard.observe, "radiant", 0,
                                              HEROES[1], "Occupied")
    guard.submit("radiant", 1, HEROES[1])
    guard.submit("dire", 0, HEROES[2])
    guard.submit("dire", 1, HEROES[3])
    guard.reveal()
    decided_raised, decided_msg = _raises(guard.observe, "radiant", 0, HEROES[4],
                                          "Occupied")
    t4.append(case(
        "an_observation_cannot_overwrite_a_decided_slot",
        overwrite_raised and decided_raised
        and "open submission" in overwrite_msg
        and "is confirmed" in decided_msg,
        "synthetic",
        open_submission=overwrite_msg, confirmed_slot=decided_msg,
        note="a submission, and even more a confirmed pick, outranks an "
             "observation of the same slot"))

    fresh = dm.DraftModel("ranked_ap", pool=pool(*range(20)))
    side_raised, side_msg = _raises(fresh.submit, "mid", 0, HEROES[3])
    slot_raised, slot_msg = _raises(fresh.submit, "radiant", 5, HEROES[3])
    neg_raised, neg_msg = _raises(fresh.submit, "radiant", -1, HEROES[3])
    str_raised, str_msg = _raises(fresh.submit, "radiant", "0", HEROES[3])
    t4.append(case(
        "unknown_side_and_out_of_range_slots_are_refused",
        side_raised and slot_raised and neg_raised and str_raised
        and "unknown side" in side_msg and "0..4" in slot_msg
        and "0..4" in neg_msg and "0..4" in str_msg,
        "synthetic",
        side=side_msg, slot=slot_msg, negative=neg_msg, string=str_msg))

    rep = dm.DraftModel("ranked_ap", pool=pool(*range(20)))
    _play_plan(rep, [ROUND_ONE])
    first = dm.dump(rep.context())
    second = dm.dump(rep.context())
    twin = _play_plan(dm.DraftModel("ranked_ap", pool=pool(*range(20))), [ROUND_ONE])
    t4.append(case(
        "the_same_event_log_replays_to_the_same_state",
        first == second
        and dm.digest(json.loads(first)) == dm.digest(twin.context())
        and json.loads(first)["round"] == rep.context()["round"] == 2,
        "structural",
        digest=dm.digest(rep.context()), dump_bytes=len(first.encode()),
        note="dump is byte-identical across calls and across two independent "
             "replays; the digest survives a JSON round trip"))

    clean_ok, clean_detail = _no_image_stack()
    t4.append(case("the_model_does_not_import_the_image_stack", clean_ok,
                   "structural", **clean_detail))

    list_raised, list_msg = _raises(dm.confirmed_heroes, [{"slot_id": "radiant:0"}])
    kind_raised, kind_msg = _raises(dm.confirmed_heroes,
                                    {"kind": "player_bar_contract", "slots": []})
    t4.append(case(
        "the_roster_reader_fails_closed_on_foreign_input",
        list_raised and kind_raised
        and "not a roster_context document" in list_msg
        and "not a roster_context document" in kind_msg,
        "structural",
        list_input=list_msg, contract_input=kind_msg,
        note="a list of player-bar slots is not a roster, so it is refused rather "
             "than filtered"))
    groups["T4_robustness"] = t4

    return groups


def summarise(groups):
    cases = [c for group in groups.values() for c in group]
    by_evidence = {}
    for c in cases:
        bucket = by_evidence.setdefault(c["evidence"], {"passed": 0, "total": 0})
        bucket["total"] += 1
        if c["ok"]:
            bucket["passed"] += 1
    passed = sum(1 for c in cases if c["ok"])
    return {"passed": passed, "failed": len(cases) - passed, "total": len(cases),
            "by_evidence": by_evidence}


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--json", default=OUT)
    args = parser.parse_args(argv)

    groups = build_suites()
    for name in sorted(groups):
        print("== %s ==" % name)
        for c in groups[name]:
            print("  [%s] %s" % ("PASS" if c["ok"] else "FAIL", c["name"]))
            if not c["ok"]:
                detail = {k: v for k, v in c.items()
                          if k not in ("name", "ok", "evidence")}
                print("        %s" % json.dumps(detail, ensure_ascii=False)[:500])
    summary = summarise(groups)
    print("\n%d/%d passed (%d failed)" % (summary["passed"], summary["total"],
                                          summary["failed"]))

    dirty = [p for p in _git("status", "--porcelain").splitlines() if p.strip()]
    report = {
        "task": "POC-DRAFT-001",
        "generated_at": datetime.datetime.now().strftime("%Y-%m-%dT%H:%M:%S"),
        "commit": _git("rev-parse", "--short", "HEAD"),
        "commit_subject": _git("log", "-1", "--pretty=%s"),
        "worktree_dirty": bool(dirty),
        "dirty_paths": dirty,
        "baseline": "accepted-poc-cv-005 / cb9ba46",
        "model": {
            "kind": dm.MODEL_KIND,
            "schema_version": dm.SCHEMA_VERSION,
            "modes": list(dm.MODES),
            "mode_family": dict(dm.MODE_FAMILY),
            "round_shape": [list(q) for q in dm.ROUND_SHAPE],
            "picks_per_side": dm.PICKS_PER_SIDE,
            "presence_states": list(dm.PRESENCE_STATES),
            "confirmation_states": list(dm.CONFIRMATION_STATES),
            "position_sources": list(dm.POSITION_SOURCES),
            "roster_size": len(ROSTER),
        },
        "evidence_policy": {
            "structural": "shape, vocabulary, serialisation and refusal rules",
            "scenario": "a draft played through the real event path",
            "synthetic": "one hand-built input isolating a single rule",
            "what_a_pass_means": [
                "illegal transitions are refused instead of producing a roster",
                "an observed portrait never becomes a confirmed pick",
                "a submission becomes confirmed only through reveal()",
                "the same event log replays to a byte-identical context",
            ],
            "what_a_pass_does_not_mean": [
                "no claim about recognising a real BP screen (that is POC-CV-00x)",
                "no recommendation, scoring or hero-attribute model",
                "no faithful Random Draft turn order: RD shares the 2-2-1 machine "
                "by task decision, documented in the module",
                "team-mate positions are never verified, only labelled as inferred",
            ],
        },
        "summary": summary,
        "results": {name: groups[name] for name in sorted(groups)},
    }
    with open(args.json, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True) + "\n")
    print("report: %s" % args.json)
    return 0 if summary["failed"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
