"""POC-CV-006: rebuild the version-pinned data for client 7029, and show the
guards still refuse the wrong thing.

The task is not "make the old numbers green".  Before this change the R2 / CV-002
/ CV-003 suites were red because the data was stamped for client 7026 and the
strict guard refused it -- correct behaviour, not a code bug.  What has to be
shown instead is:

1. the rebuilt data really belongs to 7029 (`provenance`);
2. the data was *re-derived* from the client and the archive, not re-stamped and
   hoped for (`provenance`: the vote is recomputed and compared, entry by entry);
3. a stale table is still refused, under every policy (`negative`);
4. a table that is stamped correctly but internally incoherent is refused too --
   duplicate hero, wrong attribute group, a cell the lattice does not draw, a
   hero the client does not ship with picker art (`integrity`);
5. the table is the consensus of its scenes and is not shifted relative to them;
   an entry no scene ever observed is refused rather than skipped, and a shifted
   table would be caught (`order`);
6. the recogniser obeys the verdicts rather than just the validators
   (`runtime`).

Evidence labels:

    provenance    a fact read off the installed client / the archived frames
    integrity     structural refusal rules, on hand-mutated tables
    order         consensus and alignment against the archived frames
    negative      a stale or wrong table is refused
    runtime       the recognition entry point acts on the verdict

Scope, stated plainly: this suite proves the *data* is coherent for 7029 and
that the guards fire.  It does not measure real-game accuracy -- the frames in
`testdata/` are the same development set that was already accepted, and no frame
captured on a 7029 client exists.  Synthetic and mutated tables prove refusal
logic, never recognition quality.

Run:  python tools/test_cv006.py [--json PATH]
"""
import argparse
import collections
import contextlib
import copy
import datetime
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile

import cv2
import numpy as np

import asset_check as ac
import client_assets as ca
import grid_integrity as gi
from asset_index import AssetIndex
from extract_local_assets import DEFAULT_DOTA, Vpk
from grid_table import GridTable
from recognizer import recognize_frame

ROOT = os.environ.get("POC_CV001_DIR") or os.path.dirname(
    os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")
GRID = os.path.join(DATA, "grid_order.json")
INDEX = os.path.join(DATA, "client_assets_index.json")
HEROES = os.path.join(DATA, "heroes.json")
SEL_PNG = os.path.join(DATA, "_vtex", "sel_png")
DIAG = os.path.join(ROOT, "testdata", "diag-out")
RAW = os.path.join(ROOT, "testdata", "raw")
RAW_HIRES = os.path.join(ROOT, "testdata", "raw-hires")
OUT = os.path.join(ROOT, "testdata", "cv006-report.json")

# The build this task rebuilds for, and the build the data was stamped for
# before it.  Both are facts about the installed client, not preferences.
TARGET = {"ClientVersion": 7029, "SourceRevision": 11336523}
PREVIOUS = {"ClientVersion": 7026, "SourceRevision": 11333096}

FRAMES = [
    ("steam-ap-01.jpg", os.path.join(RAW, "steam-ap-01.jpg")),
    ("steam-ap-02.jpg", os.path.join(RAW, "steam-ap-02.jpg")),
    ("lobby-ap-picker-01.jpg", os.path.join(RAW, "lobby-ap-picker-01.jpg")),
    ("lobby-ap-picker-02.jpg", os.path.join(RAW, "lobby-ap-picker-02.jpg")),
    ("hires:native-1440p-01.png", os.path.join(RAW_HIRES, "native-1440p-01.png")),
]


def case(name, ok, evidence, **detail):
    return {"name": name, "ok": bool(ok), "evidence": evidence, **detail}


def load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def dump(obj, tag):
    """Write a mutated fixture into a scratch dir; caller owns the dir."""
    tmp = tempfile.mkdtemp(prefix=f"cv006-{tag}-")
    path = os.path.join(tmp, f"{tag}.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f)
    return tmp, path


def failed(res):
    return [c["name"] for c in res["checks"] if not c["ok"]]


# ---------------------------------------------------------------- provenance --
def _rebuild_slots():
    """Re-derive the slot table from the archive, exactly as the build does.

    Reuse, not reimplementation: `build_grid_table.main()` is run with its ROOT
    redirected into a scratch dir so the real `data/grid_order.json` is never
    touched.  The returned dict is what the votes produce *today*.
    """
    import build_grid_table as b

    tmp = tempfile.mkdtemp(prefix="cv006-rebuild-")
    try:
        os.makedirs(os.path.join(tmp, "data"))
        shutil.copy(HEROES, os.path.join(tmp, "data", "heroes.json"))
        old_root, old_out = b.ROOT, b.OUT
        b.ROOT, b.OUT = tmp, DIAG
        argv = sys.argv
        try:
            sys.argv = ["build_grid_table.py", "--write"]
            with contextlib.redirect_stdout(io.StringIO()):
                b.main()
        finally:
            b.ROOT, b.OUT, sys.argv = old_root, old_out, argv
        return load(os.path.join(tmp, "data", "grid_order.json"))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def t1_provenance(vpk):
    out = []
    live = ac.read_steam_inf()
    grid, idx = load(GRID), load(INDEX)
    gm = grid["meta"]

    out.append(case(
        "grid_is_stamped_from_the_installed_client",
        gm["client"]["ClientVersion"] == live["ClientVersion"]
        and gm["client"]["SourceRevision"] == live["SourceRevision"]
        and gm["client"]["ClientVersion"] == TARGET["ClientVersion"]
        and gm["client"]["SourceRevision"] == TARGET["SourceRevision"],
        "provenance",
        stamp={k: gm["client"].get(k) for k in ("ClientVersion", "SourceRevision")},
        live={k: live.get(k) for k in ("ClientVersion", "SourceRevision")},
        note="the stamp is the live client's, and it is the build this task targets"))

    out.append(case(
        "asset_index_is_stamped_from_the_installed_client",
        idx["client"]["steam_inf"]["ClientVersion"] == live["ClientVersion"]
        and idx["client"]["steam_inf"]["SourceRevision"] == live["SourceRevision"]
        and idx["client"]["steam_inf"]["ClientVersion"] == TARGET["ClientVersion"],
        "provenance",
        stamp=idx["client"]["steam_inf"],
        manifest=idx["client"]["vpk"]["manifest_sha256"][:16]))

    out.append(case(
        "grid_and_index_describe_the_same_build",
        gm["client"]["ClientVersion"] == idx["client"]["steam_inf"]["ClientVersion"]
        and gm["client"]["SourceRevision"] == idx["client"]["steam_inf"]["SourceRevision"]
        and gm["selection_cards"]["sha256"] == idx["client"]["selection_fingerprint"]["sha256"],
        "provenance",
        note="two provenance sources; the index gate also enforces this, here it is "
             "asserted directly"))

    fp = ac.selection_fingerprint(DEFAULT_DOTA, vpk=vpk)
    out.append(case(
        "hero_card_fingerprint_matches_the_installed_client",
        fp.get("available") and fp["sha256"] == gm["selection_cards"]["sha256"]
        and fp["count"] == gm["selection_cards"]["count"] == 128,
        "provenance", live=fp.get("sha256"), stamped=gm["selection_cards"]["sha256"],
        count=fp.get("count")))

    tfp = ac.template_fingerprint(SEL_PNG)
    out.append(case(
        "template_bank_matches_the_one_the_table_was_voted_with",
        tfp.get("available") and tfp["sha256"] == gm["templates"]["sha256"]
        and tfp["count"] == gm["templates"]["count"] == 143,
        "provenance", live=tfp.get("sha256"), stamped=gm["templates"]["sha256"],
        count=tfp.get("count")))

    # The client's own roster, not the local tables: every hero the index lists
    # must still have a card in the installed VPK.
    cards = {n for n, _ in ac.selection_cards(vpk)}
    idx_short = {gi.short(h["hero_id"]) for h in idx["heroes"]}
    out.append(case(
        "every_indexed_hero_still_has_a_card_in_the_client",
        idx_short <= cards and len(idx_short) == 128,
        "provenance", indexed=len(idx_short), cards=len(cards),
        missing=sorted(idx_short - cards)[:5]))

    rebuilt = _rebuild_slots()
    stored = grid["slots"]
    diff = [k for k in set(stored) | set(rebuilt["slots"])
            if stored.get(k) != rebuilt["slots"].get(k)]
    out.append(case(
        "the_stored_table_is_what_the_votes_produce_today",
        not diff and set(stored) == set(rebuilt["slots"]),
        "provenance", entries=len(stored), differing=len(diff),
        example=diff[:3],
        note="build_grid_table.main() is re-run into a scratch root; this is "
             "re-derivation, not a re-stamp.  It reproduces because the template "
             "bank and the archived frames are unchanged, both asserted above"))
    out.append(case(
        "rebuild_keeps_the_same_scenes_and_exclusions",
        rebuilt["scenes"] == grid["scenes"]
        and rebuilt["excluded_frames"] == grid["excluded_frames"]
        and rebuilt["conflicts"] == grid["conflicts"],
        "provenance", scenes=grid["scenes"], conflicts=len(grid["conflicts"]),
        excluded=len(grid["excluded_frames"])))
    return out


# ------------------------------------------------------------------ negative --
def t2_stale_is_refused(vpk):
    out = []
    grid = load(GRID)

    stale = copy.deepcopy(grid)
    stale["meta"]["client"].update(PREVIOUS)
    tmp, path = dump(stale, "stale")
    try:
        res = ac.validate(path, DEFAULT_DOTA, SEL_PNG, "strict", vpk=vpk)
        out.append(case(
            "the_7026_stamped_table_is_refused_on_the_7029_client",
            res["status"] == "version_mismatch" and res["action"] == "fallback_scan",
            "negative", status=res["status"], action=res["action"],
            version_check=[c for c in res["checks"]
                           if c["name"] == "steam_inf.ClientVersion"],
            note="exactly the state the repository shipped in before this task"))

        res = ac.validate(path, DEFAULT_DOTA, SEL_PNG, "fingerprint", vpk=vpk)
        out.append(case(
            "the_7026_table_cannot_be_rescued_by_policy",
            res["status"] == "version_mismatch"
            and res["action"] == "fallback_scan"
            and res["policy_effective"] == "strict",
            "negative", status=res["status"],
            policy_effective=res["policy_effective"]))

        table = GridTable(path, DEFAULT_DOTA, SEL_PNG, "strict", vpk=vpk)
        out.append(case(
            "a_stale_table_never_reaches_the_accessor",
            table.trusted is False and table.action == "fallback_scan"
            and table.entries == 0 and table.hero_for("agi:0:0") is None,
            "negative", status=table.status, entries=table.entries))

        unversioned = copy.deepcopy(grid)
        unversioned.pop("meta", None)
        t2, p2 = dump(unversioned, "unversioned")
        try:
            res = ac.validate(p2, DEFAULT_DOTA, SEL_PNG, "strict", vpk=vpk)
            out.append(case(
                "an_unversioned_table_is_refused",
                res["status"] == "mapping_unversioned"
                and res["action"] == "fallback_scan",
                "negative", status=res["status"]))
        finally:
            shutil.rmtree(t2, ignore_errors=True)

        bad_cards = copy.deepcopy(grid)
        bad_cards["meta"]["selection_cards"]["sha256"] = "0" * 64
        t3, p3 = dump(bad_cards, "cards")
        try:
            res = ac.validate(p3, DEFAULT_DOTA, SEL_PNG, "strict", vpk=vpk)
            out.append(case(
                "a_changed_card_fingerprint_blocks_the_table",
                res["status"] == "fingerprint_mismatch"
                and res["action"] == "fallback_scan",
                "negative", status=res["status"]))
        finally:
            shutil.rmtree(t3, ignore_errors=True)

        res = ac.validate(GRID, DEFAULT_DOTA, os.path.join(tmp, "no-bank"),
                          "strict", vpk=vpk)
        out.append(case(
            "a_missing_template_bank_blocks_the_table",
            res["status"] == "templates_mismatch"
            and res["action"] == "fallback_scan",
            "negative", status=res["status"],
            note="the table's identities were corroborated with this bank; without "
                 "it the process cannot reproduce the evidence"))

        res = ac.validate(GRID, os.path.join(tmp, "no-client"), SEL_PNG,
                          "strict", vpk=vpk)
        out.append(case(
            "no_installed_client_blocks_the_table",
            res["status"] == "client_missing" and res["action"] == "fallback_scan",
            "negative", status=res["status"]))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    # The index has its own version gate; a stale index must degrade to the
    # local tables rather than answer with hero ids it can no longer justify.
    idx = load(INDEX)
    stale_idx = copy.deepcopy(idx)
    stale_idx["client"]["steam_inf"].update(PREVIOUS)
    ti, pi = dump(stale_idx, "stale-index")
    try:
        gate = AssetIndex(path=pi, vpk=vpk, grid_path=GRID)
        out.append(case(
            "the_7026_index_is_refused_and_recognition_uses_the_local_tables",
            gate.status == "version_mismatch"
            and gate.action == "use_local_tables" and not gate.trusted,
            "negative", status=gate.status, action=gate.action))
    finally:
        shutil.rmtree(ti, ignore_errors=True)

    stale_grid = copy.deepcopy(grid)
    stale_grid["meta"]["client"].update(PREVIOUS)
    tg, pg = dump(stale_grid, "stale-grid")
    try:
        gate = AssetIndex(path=INDEX, vpk=vpk, grid_path=pg)
        out.append(case(
            "the_index_refuses_a_grid_table_from_another_build",
            gate.status == "grid_meta_mismatch" and not gate.trusted,
            "negative", status=gate.status))
    finally:
        shutil.rmtree(tg, ignore_errors=True)

    gate = AssetIndex(path=INDEX, vpk=vpk, grid_path=GRID)
    out.append(case(
        "the_rebuilt_pair_passes_both_gates",
        gate.trusted and gate.status == "ok"
        and GridTable(GRID, DEFAULT_DOTA, SEL_PNG, "strict", vpk=vpk).trusted,
        "negative", index_status=gate.status,
        failed=gate.failed() or None))
    return out


# ----------------------------------------------------------------- integrity --
def t3_integrity(vpk):
    out = []
    grid = load(GRID)
    real = gi.structure(GRID)
    out.append(case(
        "the_rebuilt_table_passes_every_integrity_check",
        real["ok"] and all(c["ok"] for c in real["checks"])
        and len(real["checks"]) == 8,
        "integrity", status=real["status"], checks=[c["name"] for c in real["checks"]],
        slots=real["slots"], heroes=real["heroes"]))

    cases = []

    dup = copy.deepcopy(grid)
    hero, slot = dup["slots"]["agi:0:0"]["hero_id"], "agi:1:0"
    dup["slots"][slot] = copy.deepcopy(dup["slots"]["agi:0:0"])
    cases.append(("duplicate_hero_is_refused", dup, {"integrity.heroes_unique"}))

    ghost = copy.deepcopy(grid)
    ghost["slots"]["agi:0:0"]["hero_id"] = "npc_dota_hero_does_not_exist"
    # Two checks fire and both are right: a hero the roster does not know cannot
    # have picker art either.  The expectation is written out rather than
    # loosened to "roster failed somehow".
    cases.append(("hero_outside_the_roster_is_refused", ghost,
                  {"integrity.roster", "integrity.client_art"}))

    wrong = copy.deepcopy(grid)
    # `primary_attr` lives only in the local roster; the index deliberately
    # does not carry it (asset_index.LOCAL_ONLY_FIELDS).
    roster = load(HEROES)["heroes"]
    in_table = {e["hero_id"] for e in wrong["slots"].values()}
    other = next(h for h in roster
                 if h["primary_attr"] == "str" and h["hero_id"] not in in_table)
    wrong["slots"]["agi:0:0"] = {"hero_id": other["hero_id"],
                                 "primary_attr": other["primary_attr"],
                                 "support": 2, "best_conf": 0.9, "mean_conf": 0.88}
    cases.append(("hero_in_the_wrong_attribute_group_is_refused", wrong,
                  {"integrity.attr_consistency"}))

    outside = copy.deepcopy(grid)
    # A hero the table does not already place, and of the `all` group, so this
    # fixture exercises exactly one rule instead of colliding with uniqueness or
    # attribute agreement.
    unused_all = next(h for h in roster
                      if h["primary_attr"] == "all" and h["hero_id"] not in in_table)
    outside["slots"]["all:0:4"] = {"hero_id": unused_all["hero_id"],
                                   "primary_attr": "all",
                                   "support": 2, "best_conf": 0.9, "mean_conf": 0.88}
    cases.append(("a_cell_the_lattice_does_not_draw_is_refused", outside,
                  {"integrity.slot_lattice"}))

    malformed = copy.deepcopy(grid)
    malformed["slots"]["agi:0"] = malformed["slots"].pop("agi:0:5")
    cases.append(("a_malformed_slot_id_is_refused", malformed, {"integrity.slot_ids"}))

    impossible = copy.deepcopy(grid)
    impossible["slots"]["agi:0:0"]["best_conf"] = 1.75
    cases.append(("an_impossible_confidence_is_refused", impossible,
                  {"integrity.entry_fields"}))

    for name, data, expect in cases:
        tmp, path = dump(data, name)
        try:
            res = gi.structure(path)
            out.append(case(name, set(res["problems"]) == set(expect),
                            "integrity", problems=res["problems"],
                            status=res["status"]))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    # A hero with no picker art: structurally fine, but nothing can score it.
    idx = load(INDEX)
    no_art = copy.deepcopy(idx)
    victim = next(h for h in no_art["heroes"]
                  if h["art"].get("selection"))
    victim["art"]["selection"] = None
    ti, pi = dump(no_art, "no-art")
    try:
        res = gi.structure(GRID, index_path=pi)
        out.append(case(
            "a_hero_with_no_picker_art_is_refused",
            res["problems"] == ["integrity.client_art"], "integrity",
            problems=res["problems"],
            note=f"removed selection art for {gi.short(victim['hero_id'])}"))
    finally:
        shutil.rmtree(ti, ignore_errors=True)

    # The accessor must obey the structural verdict, not just report it.
    dup = copy.deepcopy(grid)
    dup["slots"]["agi:1:0"] = copy.deepcopy(dup["slots"]["agi:0:0"])
    tmp, path = dump(dup, "wiring")
    try:
        table = GridTable(path, DEFAULT_DOTA, SEL_PNG, "strict", vpk=vpk)
        out.append(case(
            "an_incoherent_table_is_refused_at_the_accessor",
            table.trusted is False and table.status == "table_integrity_failed"
            and table.action == "fallback_scan" and table.entries == 0,
            "integrity", status=table.status, failed=table.failed))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return out


# --------------------------------------------------------------------- order --
def t4_order():
    out = []
    real = gi.order_consistency(GRID)
    names = {c["name"] for c in real["checks"]}
    out.append(case(
        "the_table_is_the_strict_plurality_of_its_scenes",
        real["ok"] and "order.evidence_present" in names,
        "order", status=real["status"], scenes=real["scenes"],
        per_scene=real["per_scene"],
        note="all four order checks pass on the rebuilt 107-slot table, including "
             "the evidence rule: every entry has at least one vote"))
    ratios = [s["ratio"] for s in real["per_scene"]]
    out.append(case(
        "every_scene_agrees_with_the_table_on_the_slots_they_share",
        bool(ratios) and min(ratios) >= gi.MIN_SCENE_AGREEMENT,
        "order", min_ratio=min(ratios) if ratios else None,
        threshold=gi.MIN_SCENE_AGREEMENT))
    shifted_hits = {s["scene"]: sum(int(v.split("/")[0]) for v in s["shift"].values())
                    for s in real["per_scene"]}
    out.append(case(
        "no_scene_is_shifted_by_one_cell_relative_to_the_table",
        all(v == 0 for v in shifted_hits.values()),
        "order", shift_matches=shifted_hits,
        note="a table shifted by one cell scores high on adjacency and low on "
             "direct agreement; measured 0 on every scene here"))

    grid = load(GRID)

    edited = copy.deepcopy(grid)
    # Replace one entry with a hero that has no votes for that slot at all.
    used = {e["hero_id"] for e in edited["slots"].values()}
    spare = next(h["hero_id"] for h in load(INDEX)["heroes"]
                 if h["hero_id"] not in used)
    edited["slots"]["agi:0:0"]["hero_id"] = spare
    tmp, path = dump(edited, "edited")
    try:
        res = gi.order_consistency(path)
        out.append(case(
            "an_entry_that_no_scene_votes_for_is_caught",
            "order.table_is_the_consensus" in res["problems"], "order",
            problems=res["problems"]))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    # A table entry no scene ever observed.  Placed at a free `all` cell with a
    # hero the table does not otherwise use, so the only thing wrong with it is
    # that the evidence never mentions it.  This is the boundary the consensus
    # check used to skip: zero votes is not "unopposed", it is no assertion at
    # all, and it must be refused rather than waved through.
    unseen = copy.deepcopy(grid)
    roster = load(HEROES)["heroes"]
    in_table = {e["hero_id"] for e in unseen["slots"].values()}
    spare_all = next(h for h in roster
                     if h["primary_attr"] == "all" and h["hero_id"] not in in_table)
    unseen["slots"]["all:5:3"] = {"hero_id": spare_all["hero_id"],
                                  "primary_attr": "all",
                                  "support": 1, "best_conf": 0.9, "mean_conf": 0.9}
    tmp, path = dump(unseen, "unseen")
    try:
        res = gi.order_consistency(path)
        out.append(case(
            "a_slot_no_scene_observed_is_refused",
            res["problems"] == ["order.evidence_present"], "order",
            problems=res["problems"], slot="all:5:3",
            hero=gi.short(spare_all["hero_id"]),
            note="the entry has no vote at all; the consensus check has nothing to "
                 "compare against, so the separate evidence rule is what must fire"))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    shifted = copy.deepcopy(grid)
    moved = {}
    for sid, e in shifted["slots"].items():
        attr, row, col = gi.parse_slot(sid)
        if attr == "agi" and col < 5:
            moved[f"{attr}:{row}:{col + 1}"] = e
        else:
            moved[sid] = e
    shifted["slots"] = moved
    tmp, path = dump(shifted, "shifted")
    try:
        res = gi.order_consistency(path)
        out.append(case(
            "a_grid_shifted_by_one_cell_is_caught",
            "order.scene_agreement" in res["problems"]
            and "order.no_shift_signature" in res["problems"],
            "order", problems=res["problems"],
            per_scene=res["per_scene"],
            note="this is the failure docs/07 recorded when `bex` landed: every "
                 "later int slot moved one cell and the old table answered "
                 "confidently wrong"))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return out


# ------------------------------------------------------------------- runtime --
def t5_runtime(vpk):
    out = []
    trusted = GridTable(GRID, DEFAULT_DOTA, SEL_PNG, "strict", vpk=vpk)
    grid = load(GRID)
    incoherent = copy.deepcopy(grid)
    incoherent["slots"]["agi:1:0"] = copy.deepcopy(incoherent["slots"]["agi:0:0"])
    tmp, path = dump(incoherent, "runtime")
    try:
        untrusted = GridTable(path, DEFAULT_DOTA, SEL_PNG, "strict", vpk=vpk)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    name, fpath = FRAMES[0]
    img = cv2.imdecode(np.fromfile(fpath, dtype=np.uint8), cv2.IMREAD_COLOR)
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    rec_t, info_t = recognize_frame(gray, table=trusted)
    rec_u, info_u = recognize_frame(gray, table=untrusted)

    out.append(case(
        "the_rebuilt_table_is_actually_used_by_recognition",
        info_t["guard"]["action"] == "use_table"
        and info_t["fallback_executed"] is False
        and info_t["identity_source"].get("table", 0) > 0,
        "runtime", guard=info_t["guard"], identity=info_t["identity_source"]))
    out.append(case(
        "an_incoherent_table_is_not_used_by_recognition",
        info_u["guard"]["action"] == "fallback_scan"
        and info_u["fallback_executed"] is True
        and info_u["identity_source"].get("table", 0) == 0
        and info_u["identity_source"].get("scan", 0) > 0,
        "runtime", guard=info_u["guard"], identity=info_u["identity_source"]))

    a = {r["slot_id"]: (r["hero_id"], r["state"]) for r in rec_t}
    b = {r["slot_id"]: (r["hero_id"], r["state"]) for r in rec_u}
    diffs = [f"{sid}: table={a.get(sid)} scan={b.get(sid)}"
             for sid in sorted(set(a) | set(b)) if a.get(sid) != b.get(sid)]
    out.append(case(
        "dropping_the_table_changes_no_identity_on_this_frame",
        not diffs, "runtime", frame=name, compared=len(a), mismatches=diffs[:5],
        note="the scan path must reproduce the table path on a frame the table "
             "itself was voted from"))
    return out


def _git(*args):
    try:
        return subprocess.run(["git", *args], cwd=ROOT, capture_output=True,
                              text=True, encoding="utf-8").stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", default=OUT)
    a = ap.parse_args()

    for _name, path in FRAMES:
        if not os.path.exists(path):
            raise SystemExit(f"missing archive frame: {path}")

    vpk = Vpk(DEFAULT_DOTA)          # parsed once; ~0.7 s each time otherwise

    results = collections.OrderedDict()
    results["T1_provenance"] = t1_provenance(vpk)
    results["T2_stale_is_refused"] = t2_stale_is_refused(vpk)
    results["T3_integrity"] = t3_integrity(vpk)
    results["T4_order"] = t4_order()
    results["T5_runtime"] = t5_runtime(vpk)

    flat = [c for group in results.values() for c in group]
    bad = [c for c in flat if not c["ok"]]
    by_evidence = collections.Counter(c["evidence"] for c in flat)
    commit = _git("rev-parse", "--short", "HEAD") or "n/a"
    dirty = _git("status", "--porcelain").splitlines()

    grid, idx = load(GRID), load(INDEX)
    structure = gi.structure(GRID)
    order = gi.order_consistency(GRID)

    report = {
        "task": "POC-CV-006",
        "generated_at": datetime.datetime.now().isoformat(timespec="seconds"),
        "commit": commit,
        "commit_subject": _git("log", "-1", "--pretty=%s"),
        "worktree_dirty": bool(dirty),
        "dirty_paths": dirty[:20],
        "baseline": "accepted-poc-draft-001 / 6f2a019",
        "target_client": TARGET,
        "previous_stamp": PREVIOUS,
        "rebuild": {
            "generator": {
                "grid_order": "tools/build_grid_table.py --write",
                "provenance_stamp": "tools/asset_check.py --stamp",
                "asset_index": "tools/client_assets.py",
            },
            "grid": {
                "client": {k: grid["meta"]["client"].get(k)
                           for k in ("ClientVersion", "SourceRevision")},
                "selection_cards": grid["meta"]["selection_cards"],
                "templates": grid["meta"]["templates"],
                "entries": len(grid["slots"]),
                "scenes": grid["scenes"],
                "excluded_frames": grid["excluded_frames"],
                "conflicts": grid["conflicts"],
            },
            "index": {
                "client": {k: idx["client"]["steam_inf"].get(k)
                           for k in ("ClientVersion", "SourceRevision")},
                "manifest_sha256": idx["client"]["vpk"]["manifest_sha256"],
                "heroes": len(idx["heroes"]),
                "art_only_extras": len(idx["art_only_extras"]),
            },
            "what_changed_in_the_client": {
                "build": {"ClientVersion": "7026 -> 7029",
                          "SourceRevision": "11333096 -> 11336523",
                          "manifest_sha256": "32d9f239fd5ad440 -> 150d2c7d28586fb2"},
                "hero_set": "unchanged (128)",
                "hero_order_role_cm_enabled": "unchanged for all 128 heroes",
                "art_crcs": "unchanged in all three families",
                "panorama_layout_and_state_css": "unchanged",
                "measured_by": "tools/client_assets.py --diff on the previous index",
                "conclusion": "the patch did not touch any file that decides grid "
                              "identity; the version bump was the only blocking "
                              "difference, which is why the frozen table still "
                              "describes this client's grid",
            },
            "structure": {"status": structure["status"],
                          "checks": [{"name": c["name"], "ok": c["ok"],
                                      "actual": c["actual"]}
                                     for c in structure["checks"]]},
            "order": {"status": order["status"], "per_scene": order["per_scene"],
                      "checks": [{"name": c["name"], "ok": c["ok"]}
                                 for c in order["checks"]]},
        },
        "evidence_policy": {
            "provenance": "a fact read off the installed client or the archived "
                          "frames, comparable only on this machine",
            "integrity": "refusal rules exercised on hand-mutated tables; proves "
                         "the guard fires, not that recognition is accurate",
            "order": "consensus and alignment measured against the archived frames",
            "negative": "a stale, unversioned or mismatched table is refused",
            "runtime": "the recognition entry point acts on the verdict",
            "real_game_accuracy": "NOT in scope and NOT established: no frame was "
                                  "captured on a 7029 client, and the five archived "
                                  "captures are the same development set that was "
                                  "already accepted",
            "what_a_pass_means": "the 7029 data is coherent, re-derivable, and the "
                                 "guards refuse stale or incoherent tables",
            "what_a_pass_does_not_mean": "that recognition is accurate on 7029 "
                                         "frames, or that the roster/grid cannot "
                                         "change again next patch",
        },
        "summary": {"passed": len(flat) - len(bad), "failed": len(bad),
                    "total": len(flat), "by_evidence": dict(by_evidence)},
        "results": results,
    }
    os.makedirs(os.path.dirname(a.json), exist_ok=True)
    json.dump(report, open(a.json, "w", encoding="utf-8"), indent=2, ensure_ascii=False)

    for group, cases in results.items():
        print(f"\n== {group} ==")
        for c in cases:
            flag = "PASS" if c["ok"] else "FAIL"
            extra = {k: v for k, v in c.items()
                     if k not in ("name", "ok", "evidence")}
            print(f"  [{flag}] {c['name']}"
                  + (f"  {extra}" if extra and not c["ok"] else ""))
    print(f"\n{len(flat) - len(bad)}/{len(flat)} passed -> {a.json}")
    print(f"evidence: {dict(by_evidence)}")
    print(f"commit={commit} worktree_dirty={bool(dirty)}")
    if dirty:
        print("[warn] report was generated from a dirty worktree; the commit above "
              "does not describe this code -- commit, then re-run", file=sys.stderr)
    return 0 if not bad else 1


if __name__ == "__main__":
    sys.exit(main())
