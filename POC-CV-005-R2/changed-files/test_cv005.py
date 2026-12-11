"""POC-CV-005: the player-bar output contract, and how far its guarantee reaches.

S1 fixed what the states mean (docs/16).  This suite fixes what a *program* may
read: three fields with one meaning each, a serialiser that cannot invent a
confirmation, and a single accessor for "the confirmed roster" that fails closed
when it is handed raw recognition records.

What a pass means, and exactly where it stops:

* the project exposes one accessor for a confirmed roster, and it validates its
  input structurally, so a bare list of `read_frame` records is refused;
* no slot built from current recognition carries anything but `Unknown`, and on
  the archive the roster is empty because nothing is confirmed -- not because
  nothing was recognised;
* every other module in `tools/` is scanned for the literal spellings
  `selection_confirmation` / `Confirmed`, so a second roster door written the
  obvious way is caught at review time.  That scan is convention enforcement,
  not runtime access control: it cannot see a computed bypass (filtering raw
  records on `state == "Occupied"` for instance), and nothing here prevents a
  consumer from walking `doc["slots"]` -- `hero_id` must stay readable.

It does **not** mean confirmation can be detected (`Confirmed`/`Tentative` are
reserved vocabulary, no rule produces them, docs/15 §7), it does **not** verify a
real downstream call chain (none exists yet: no roster builder, no recommendation
engine in this repository), and it changes no recognition -- `player_slots` is
untouched, re-checked by one case.

Evidence is labelled per case:

    dev_regression   the five archived captures (development set)
    structural       contract shape, enums, refusal rules, module-level scans
    synthetic        hand-built records that isolate one contract rule

Run:  python tools/test_cv005.py [--json PATH]
"""
import argparse
import ast
import collections
import datetime
import glob
import json
import os
import subprocess
import sys

import cv2
import numpy as np

import player_contract as pc
import player_slots as ps

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOLS = os.path.join(ROOT, "tools")
RAW = os.path.join(ROOT, "testdata", "raw")
RAW_HIRES = os.path.join(ROOT, "testdata", "raw-hires")
OUT = os.path.join(ROOT, "testdata", "cv005-report.json")

FRAMES = [
    ("steam-ap-01.jpg", os.path.join(RAW, "steam-ap-01.jpg")),
    ("steam-ap-02.jpg", os.path.join(RAW, "steam-ap-02.jpg")),
    ("lobby-ap-picker-01.jpg", os.path.join(RAW, "lobby-ap-picker-01.jpg")),
    ("lobby-ap-picker-02.jpg", os.path.join(RAW, "lobby-ap-picker-02.jpg")),
    ("native-1440p-01.png", os.path.join(RAW_HIRES, "native-1440p-01.png")),
]

SLOT_IDS = [f"{side}:{i}" for side in ("radiant", "dire") for i in range(5)]

# A raw record may not carry a confirmation-looking key; S1 checks this against
# `player_slots` output and this suite re-checks it after the contract layer was
# added, because the obvious mistake would be to stuff the new field into the
# recogniser instead of mapping it on top.
CONFIRMATION_HINTS = ("confirm", "tentative", "locked", "picked", "final")


def imread(path):
    img = cv2.imdecode(np.fromfile(path, dtype=np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        raise IOError(path)
    return img


def case(name, ok, evidence, **detail):
    return {"name": name, "ok": bool(ok), "evidence": evidence, **detail}


def _git(*args):
    try:
        return subprocess.run(["git"] + list(args), cwd=ROOT, capture_output=True,
                              text=True, timeout=20).stdout.strip()
    except Exception:
        return ""


def _raises(fn, *args, **kwargs):
    """Return (raised, message) so a case can assert *which* rule fired."""
    try:
        fn(*args, **kwargs)
    except pc.ContractError as exc:
        return True, str(exc)
    except Exception as exc:                      # noqa: BLE001 - report, don't hide
        return False, "%s: %s" % (type(exc).__name__, exc)
    return False, ""


def _slot(slot_id="radiant:0", side="radiant", index=0,
          presence="Occupied", hero="npc_dota_hero_axe", conf="Unknown"):
    return {"slot_id": slot_id, "side": side, "index": index,
            "presence_state": presence, "hero_id": hero,
            "selection_confirmation": conf}


def _doc(*slots):
    return {"kind": pc.CONTRACT_KIND, "contract_version": pc.CONTRACT_VERSION,
            "frame": {"source": "synthetic", "size": [1920, 1080], "scale": 1.0,
                      "scale_source": "synthetic"},
            "slots": list(slots) or [_slot()]}


def _raw(presence="Occupied", hero="npc_dota_hero_axe", slot_id="radiant:0",
         index=0, side="radiant"):
    return {"slot_id": slot_id, "side": side, "index": index, "state": presence,
            "hero_id": hero, "present": presence not in ("NotDrawn",),
            "hero_name": hero.replace("npc_dota_hero_", "") if hero else "",
            "confidence": 0.6}


def _read_all():
    runs = collections.OrderedDict()
    for name, path in FRAMES:
        recs, info = ps.read_frame(imread(path))
        runs[name] = (recs, info)
    return runs


def _docs(runs):
    return collections.OrderedDict(
        (name, pc.build(recs, frame=info, source=name))
        for name, (recs, info) in runs.items())


def _public_functions(path):
    tree = ast.parse(open(path, encoding="utf-8").read())
    return [n.name for n in ast.walk(tree)
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
            and not n.name.startswith("_")]


def _string_constants(path):
    tree = ast.parse(open(path, encoding="utf-8").read())
    docs = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef,
                             ast.ClassDef)):
            body = getattr(node, "body", [])
            if (body and isinstance(body[0], ast.Expr)
                    and isinstance(body[0].value, ast.Constant)
                    and isinstance(body[0].value.value, str)):
                docs.add(id(body[0].value))
    return [n.value for n in ast.walk(tree)
            if isinstance(n, ast.Constant) and isinstance(n.value, str)
            and id(n) not in docs]


def _sources():
    """Every tool module that is neither the contract itself nor a test."""
    out = []
    for path in sorted(glob.glob(os.path.join(TOOLS, "*.py"))):
        base = os.path.basename(path)
        if base == "player_contract.py" or base.startswith("test_"):
            continue
        out.append(path)
    return out


def _confirmation_offenders(paths):
    """Modules that compare the confirmation field or spell `Confirmed`.

    Shared with the self-test below so the guard cannot pass vacuously.
    """
    out = []
    for path in paths:
        bad = [s for s in _string_constants(path)
               if s == "Confirmed" or "selection_confirmation" in s]
        if bad:
            out.append({"module": os.path.basename(path), "literals": bad[:5]})
    return out


# --------------------------------------------------------------- contract ---
def t1_contract(runs, docs):
    out = []

    top = sorted({k for d in docs.values() for k in d})
    slot_keys = sorted({k for d in docs.values() for s in d["slots"] for k in s})
    out.append(case(
        "contract_document_shape_is_fixed",
        top == ["contract_version", "frame", "kind", "slots"]
        and slot_keys == sorted(pc.SLOT_FIELDS)
        and all(d["kind"] == pc.CONTRACT_KIND for d in docs.values()),
        "structural",
        document_keys=top, slot_keys=slot_keys, expected_slot_keys=sorted(pc.SLOT_FIELDS),
        note="exactly three decision fields plus slot identity; diagnostics stay in "
             "the raw records so nothing extra can be read as a pick signal"))

    out.append(case(
        "enums_are_closed",
        pc.PRESENCE_STATES == ("NotDrawn", "Empty", "Occupied", "Unknown")
        and pc.CONFIRMATION_STATES == ("Confirmed", "Tentative", "Unknown"),
        "structural",
        presence=list(pc.PRESENCE_STATES), confirmation=list(pc.CONFIRMATION_STATES),
        note="no player-bar Unavailable, and no fourth confirmation label"))

    # presence must mirror recognition one-for-one: the contract maps, it does
    # not re-decide.
    drift, slots_seen = [], 0
    for name, (recs, _info) in runs.items():
        doc = docs[name]
        if len(doc["slots"]) != len(recs):
            drift.append(f"{name}:len {len(doc['slots'])}!={len(recs)}")
            continue
        for raw, s in zip(recs, doc["slots"]):
            slots_seen += 1
            if raw["slot_id"] != s["slot_id"] or raw["state"] != s["presence_state"]:
                drift.append(f"{name}:{raw['slot_id']} {raw['state']}"
                             f"->{s['presence_state']}")
            if (raw.get("hero_id") or "") != s["hero_id"]:
                drift.append(f"{name}:{raw['slot_id']} hero mismatch")
    out.append(case(
        "presence_state_mirrors_the_recogniser",
        not drift and slots_seen == 5 * len(SLOT_IDS),
        "dev_regression",
        slots_compared=slots_seen, drift=drift[:8],
        note="the contract maps `state` to `presence_state` and copies hero_id; it "
             "never re-classifies a slot"))

    confs = collections.Counter(s["selection_confirmation"]
                                for d in docs.values() for s in d["slots"])
    occupied = sum(1 for d in docs.values() for s in d["slots"]
                   if s["presence_state"] == "Occupied")
    out.append(case(
        "confirmation_is_unknown_on_every_archived_slot",
        confs == {"Unknown": 5 * len(SLOT_IDS)} and occupied == 9,
        "dev_regression",
        confirmation=dict(confs), occupied_slots=occupied,
        note="9 slots carry an identified portrait and none of them is a confirmed "
             "pick; that is the S1 semantics, now expressed in the output"))

    rosters = {name: pc.confirmed_heroes(d) for name, d in docs.items()}
    out.append(case(
        "confirmed_roster_is_empty_on_every_archived_frame",
        all(v == [] for v in rosters.values()),
        "dev_regression",
        rosters=rosters,
        note="empty is the correct answer: with no confirmation rule, nothing may "
             "be promoted to the roster"))

    keys = sorted({k for recs, _ in runs.values() for r in recs for k in r})
    suspicious = [k for k in keys if any(h in k.lower() for h in CONFIRMATION_HINTS)]
    out.append(case(
        "raw_records_stay_free_of_confirmation_fields",
        not suspicious,
        "structural",
        record_keys=keys, offending=suspicious,
        note="the field was added on top, not inside the recogniser; S1 froze the "
             "raw record vocabulary and it must not grow a pick flag"))

    # ---- the presence/identity matrix, all eight combinations
    legal = {("NotDrawn", ""): True, ("NotDrawn", "h"): False,
             ("Empty", ""): True, ("Empty", "h"): False,
             ("Occupied", ""): False, ("Occupied", "h"): True,
             ("Unknown", ""): True, ("Unknown", "h"): False}
    got, wrong = {}, []
    for (presence, hero), want in legal.items():
        raised, why = _raises(pc.build, [_raw(presence=presence,
                                              hero="npc_dota_hero_axe" if hero else "")])
        got[f"{presence}+{'hero' if hero else 'none'}"] = not raised
        if raised == want:
            wrong.append(f"{presence}/{hero or '-'}: {why}")
    out.append(case(
        "presence_and_identity_matrix_is_enforced",
        not wrong and len(got) == 8,
        "synthetic",
        accepted=got, unexpected=wrong,
        note="only Occupied may carry a hero_id, and every other presence must "
             "carry an empty one; contradictions are refused, not repaired"))

    # ---- a raw record cannot supply a confirmation
    #
    # `read_frame` answers "is a portrait drawn here".  If a record could also
    # answer "this pick is locked", the unverified half would be back inside the
    # recogniser.  Two ways to check it: the key is ignored on the way in, and
    # the accessor still returns nothing.
    injected, accepted = {}, []
    for conf in ("Confirmed", "Tentative", "Unknown"):
        rec = _raw(presence="Occupied", hero="npc_dota_hero_axe")
        rec["selection_confirmation"] = conf
        doc = pc.build([rec], frame={"size": [1920, 1080]}, source="synthetic")
        got = doc["slots"][0]["selection_confirmation"]
        injected[conf] = got
        if got != "Unknown" or pc.confirmed_heroes(doc):
            accepted.append(f"{conf}->{got}")
    out.append(case(
        "raw_records_cannot_supply_a_confirmation",
        injected == {"Confirmed": "Unknown", "Tentative": "Unknown",
                     "Unknown": "Unknown"} and not accepted,
        "synthetic",
        injected=injected, leaked=accepted,
        note="build() does not read the key at all, so an Occupied slot whose raw "
             "record claims Confirmed still yields Unknown and an empty roster; "
             "S1 separately forbids the key from existing on the record"))

    # ---- confirmation requires an occupied, identified slot
    #
    # Reaching this rule now goes through `load`, which is the only path that can
    # carry a non-Unknown value: an authorised producer writes it into a built
    # document.  `build` used to be able to test it by passing the field through
    # a raw record -- that is exactly the door this revision closes.
    tried, accepted = {}, []
    for presence, hero in (("Occupied", "npc_dota_hero_axe"), ("Unknown", ""),
                           ("Empty", ""), ("NotDrawn", "")):
        for conf in ("Confirmed", "Tentative"):
            raised, _why = _raises(pc.load,
                                   json.dumps(_doc(_slot(presence=presence, hero=hero,
                                                         conf=conf))))
            key = f"{presence}+{conf}"
            tried[key] = not raised
            if not raised:
                accepted.append(key)
    out.append(case(
        "confirmation_requires_an_occupied_identified_slot",
        sorted(accepted) == ["Occupied+Confirmed", "Occupied+Tentative"],
        "synthetic",
        accepted=accepted, all_combinations=tried,
        note="a pick confirmation behind an Empty or a not-yet-identified slot is a "
             "producer bug; the contract refuses it instead of choosing a side"))

    # ---- malformed slot identity
    bad = []
    for kwargs, label in (({"side": "Dire"}, "side"),
                          ({"index": 5}, "index"),
                          ({"slot_id": ""}, "slot_id"),
                          ({"index": True}, "bool index")):
        raised, _why = _raises(pc.build, [dict(_slot(), **kwargs)])
        if not raised:
            bad.append(label)
    raised_dup, why_dup = _raises(pc.build, [_slot(), _slot()])
    out.append(case(
        "slot_identity_is_validated_and_unique",
        not bad and raised_dup,
        "structural",
        unguarded=bad, duplicate_refused=raised_dup, duplicate_message=why_dup,
        note="a roster needs stable slot ids; duplicates would silently collapse "
             "two players into one entry"))

    raised_src, why_src = _raises(pc.build, [dict(_raw(hero=""), state="Available")])
    out.append(case(
        "unknown_raw_state_is_refused",
        raised_src and "state" in why_src,
        "structural", message=why_src,
        note="the contract does not map a novel label to the nearest known one"))
    return out


# ---------------------------------------------------------- serialisation ---
def t2_serialisation(docs):
    out = []

    diffs = []
    for name, d in docs.items():
        back = pc.load(pc.dump(d))
        if back != d:
            diffs.append(name)
    out.append(case(
        "round_trip_preserves_every_field",
        not diffs,
        "structural",
        frames=len(docs), mismatched=diffs,
        note="presence, identity and confirmation survive dump/load unchanged"))

    a = pc.dump(docs["steam-ap-02.jpg"])
    recs, info = _rebuild(docs["steam-ap-02.jpg"])
    b = pc.dump(pc.build(recs, frame=info, source=docs["steam-ap-02.jpg"]["frame"]["source"]))
    out.append(case(
        "dump_is_deterministic",
        a == b and list(json.loads(a)) == sorted(json.loads(a)),
        "structural", bytes=len(a.encode()),
        note="sorted keys, no timestamps: two identical inputs give identical bytes, "
             "so a contract diff is meaningful in review"))

    crafted = _doc(_slot())
    del crafted["slots"][0]["selection_confirmation"]
    raised, why = _raises(pc.load, json.dumps(crafted))
    out.append(case(
        "load_refuses_to_infer_confirmation",
        raised and "selection_confirmation" in why,
        "structural", message=why,
        note="Occupied + hero_id without a confirmation is rejected, not promoted to "
             "Confirmed and not silently downgraded: the producer must say"))

    for field, value, label in (("presence_state", "Available", "presence"),
                                ("selection_confirmation", "Locked", "confirmation")):
        bad = _doc(_slot())
        bad["slots"][0][field] = value
        raised, why = _raises(pc.load, json.dumps(bad))
        if not raised:
            out.append(case(f"load_refuses_unknown_{label}", False, "structural",
                            message="accepted %r" % value))
            continue
        out.append(case(f"load_refuses_unknown_{label}", True, "structural",
                        message=why))

    bad = _doc(_slot())
    bad["contract_version"] = pc.CONTRACT_VERSION + 1
    raised_v, why_v = _raises(pc.load, json.dumps(bad))
    out.append(case(
        "load_refuses_a_foreign_contract_version",
        raised_v and "contract_version" in why_v,
        "structural", message=why_v,
        note="a newer producer's document is not read as if it were v1"))

    raw_list = [_raw()]
    raised_l, why_l = _raises(pc.load, json.dumps(raw_list))
    raised_n, why_n = _raises(pc.load, json.dumps({"slots": []}))
    out.append(case(
        "load_refuses_input_that_is_not_a_document",
        raised_l and raised_n,
        "structural", raw_list_message=why_l, empty_message=why_n))

    # `load` runs the same slot rules as `build`, so a hand-written document
    # cannot smuggle in a combination the builder would have rejected.  The
    # frame block is complete on purpose: a partial one would be refused by the
    # field-set rule first and the slot rule under test would never run.
    crafted = {"kind": pc.CONTRACT_KIND, "contract_version": pc.CONTRACT_VERSION,
               "frame": {"source": "synthetic", "size": [1920, 1080], "scale": 1.0,
                         "scale_source": "synthetic"}, "slots": [
                   {"slot_id": "radiant:0", "side": "radiant", "index": 0,
                    "presence_state": "NotDrawn", "hero_id": "npc_dota_hero_axe",
                    "selection_confirmation": "Unknown"}]}
    raised_nd, why_nd = _raises(pc.load, json.dumps(crafted))
    crafted["slots"][0].update(presence_state="Occupied", hero_id="")
    raised_oh, why_oh = _raises(pc.load, json.dumps(crafted))
    crafted["slots"][0].update(presence_state="Occupied", hero_id="npc_dota_hero_axe")
    crafted["slots"].append(dict(crafted["slots"][0]))
    raised_dup, why_dup = _raises(pc.load, json.dumps(crafted))
    out.append(case(
        "load_enforces_the_same_rules_as_build",
        raised_nd and raised_oh and raised_dup,
        "structural", hero_on_notdrawn=why_nd, empty_occupied=why_oh,
        duplicate=why_dup,
        note="editing JSON by hand cannot create a state the builder refuses"))

    # The field set is exact in both directions, and R1 only checked one.  An
    # extra key was refused; a missing one was not, so `{"frame": {}}` read as a
    # provenance block of four absent values.  Every field is required now, and
    # dropping any single one must fail naming that field.
    refused, survived = {}, []
    for field in pc.FRAME_FIELDS:
        bad = _doc(_slot())
        bad["frame"].pop(field)
        raised, why = _raises(pc.load, json.dumps(bad))
        refused[field] = raised
        if not raised or field not in why:
            survived.append(field)
    built_frame = pc.build([_raw()], frame={"size": [1920, 1080]},
                           source="synthetic")["frame"]
    empty_frame, why_empty = _raises(pc.load, json.dumps(dict(_doc(_slot()),
                                                              frame={})))
    out.append(case(
        "load_refuses_missing_frame_fields",
        all(refused.values()) and not survived and empty_frame
        and sorted(built_frame) == sorted(pc.FRAME_FIELDS),
        "structural",
        refused=refused, undetected=survived, empty_frame_message=why_empty,
        build_frame_keys=sorted(built_frame),
        note="each of the four provenance fields is required, so a frame cannot be "
             "silently read as four Nones -- including the empty `{\"frame\": {}}` "
             "that passed in R1.  build() still fills all four from a sparse info "
             "dict, which is why normal output is unaffected"))

    # The field set is exact at all three levels -- document, slot and the frame
    # provenance block -- and in both directions: a missing key would be read as
    # `None`, an extra key is how a signal the contract never agreed to creeps
    # in.  A new field is a version bump, not a free extension that consumers
    # start reading.
    for where, patch in (
            ("document", lambda d: d.update(picked_heroes=["npc_dota_hero_axe"])),
            ("slot", lambda d: d["slots"][0].update(is_pick=True)),
            ("frame", lambda d: d["frame"].update(captured_at="2026-12-11"))):
        bad = _doc(_slot())
        patch(bad)
        raised, why = _raises(pc.load, json.dumps(bad))
        out.append(case(
            f"load_refuses_extra_{where}_fields",
            raised and "outside the contract" in why,
            "structural", level=where, message=why,
            note="the field set is exact at this level in both directions; a new "
                 "field is a contract_version bump, not a free extension that "
                 "consumers start reading"))
    return out


def _rebuild(doc):
    """Reconstruct the raw records a document came from, for determinism.

    No `selection_confirmation`: `build` does not read one, and a real
    `read_frame` record does not have one.
    """
    recs = [{"slot_id": s["slot_id"], "side": s["side"], "index": s["index"],
             "state": s["presence_state"], "hero_id": s["hero_id"]}
            for s in doc["slots"]]
    return recs, doc["frame"]


# ------------------------------------------------------------- consumers ---
def t3_consumers(runs, docs):
    out = []

    recs0 = runs["steam-ap-02.jpg"][0]
    raised_raw, why_raw = _raises(pc.confirmed_heroes, recs0)
    raised_bare, why_bare = _raises(pc.confirmed_heroes, [s for s in docs["steam-ap-02.jpg"]["slots"]])
    out.append(case(
        "raw_recognition_records_cannot_be_read_as_a_roster",
        raised_raw and raised_bare,
        "structural", raw_records_message=why_raw, bare_slot_list_message=why_bare,
        note="handing the accessor a read_frame list fails closed because it is not a "
             "document.  It says nothing about a consumer that filters those records "
             "itself -- that bypass is not detectable from here, see the scan case"))

    offenders = _confirmation_offenders(_sources())
    out.append(case(
        "no_other_module_touches_the_confirmation_field",
        not offenders,
        "structural",
        modules_scanned=len(_sources()), offenders=offenders,
        note="a scan of string literals in tools/*.py: no module outside the contract "
             "compares selection_confirmation or spells Confirmed.  This is a review-"
             "time convention check, not runtime access control, and it sees only the "
             "literal spellings listed above"))

    # The scan above is only worth having if it fires.  Paint the forbidden line
    # into a copy of a real module and put it back through the same function.
    import tempfile
    src = os.path.join(TOOLS, "audit_states.py")
    with tempfile.TemporaryDirectory() as td:
        probe_path = os.path.join(td, "audit_states.py")
        body = open(src, encoding="utf-8").read()
        body = body.replace(
            "import player_slots as ps",
            "import player_slots as ps\n"
            "BYPASS = [r for r in [] if r.get(\"selection_confirmation\") == \"Confirmed\"]")
        open(probe_path, "w", encoding="utf-8", newline="\n").write(body)
        caught = _confirmation_offenders([probe_path])
    out.append(case(
        "the_bypass_scan_actually_fires",
        len(caught) == 1 and set(caught[0]["literals"]) == {"Confirmed",
                                                           "selection_confirmation"},
        "structural",
        planted="selection_confirmation == Confirmed in a copy of audit_states.py",
        caught=caught,
        note="a guard that never fires proves nothing; this plants the exact bypass "
             "the rule forbids and expects the same scan to report it"))

    dup, funcs = [], {}
    for path in _sources() + [os.path.join(TOOLS, "player_contract.py")]:
        base = os.path.basename(path)
        for fn in _public_functions(path):
            if "confirm" in fn:
                funcs.setdefault(base, []).append(fn)
                if base != "player_contract.py" or fn != "confirmed_heroes":
                    dup.append(f"{base}:{fn}")
    out.append(case(
        "there_is_exactly_one_public_confirmed_roster_function",
        dup == [] and funcs == {"player_contract.py": ["confirmed_heroes"]},
        "structural", entries=funcs, extra=dup,
        note="one public function returns confirmed hero ids, and it lives in the "
             "contract module.  Being one function is a naming fact; it does not stop "
             "a caller from reading the slots itself"))

    # The accessor, on every archived frame.  Note this is the accessor, not a
    # real downstream consumer: the repository has none (no roster builder, no
    # recommendation engine), so nothing here exercises a production call chain.
    seen = {name: pc.confirmed_heroes(d) for name, d in docs.items()}
    occupied = {name: sum(1 for s in d["slots"] if s["presence_state"] == "Occupied")
                for name, d in docs.items()}
    out.append(case(
        "the_accessor_returns_an_empty_roster_on_the_archive",
        all(v == [] for v in seen.values()) and sum(occupied.values()) == 9,
        "dev_regression",
        rosters=seen, occupied_per_frame=occupied,
        note="9 identified portraits reach the accessor and none becomes a pick; the "
             "empty roster is the semantics working, not the detector failing.  No "
             "production consumer exists yet, so this is the accessor's own output"))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", default=OUT)
    a = ap.parse_args()

    for _name, path in FRAMES:
        if not os.path.exists(path):
            raise SystemExit(f"missing archive frame: {path}")

    runs = _read_all()
    docs = _docs(runs)

    results = collections.OrderedDict()
    results["T1_contract"] = t1_contract(runs, docs)
    results["T2_serialisation"] = t2_serialisation(docs)
    results["T3_consumers"] = t3_consumers(runs, docs)

    flat = [c for group in results.values() for c in group]
    failed = [c for c in flat if not c["ok"]]
    by_evidence = collections.Counter(c["evidence"] for c in flat)
    commit = _git("rev-parse", "--short", "HEAD") or "n/a"
    dirty = _git("status", "--porcelain").splitlines()

    report = {
        "task": "POC-CV-005",
        "generated_at": datetime.datetime.now().isoformat(timespec="seconds"),
        "commit": commit,
        "commit_subject": _git("log", "-1", "--pretty=%s"),
        "worktree_dirty": bool(dirty),
        "dirty_paths": dirty[:20],
        "baseline": "accepted-poc-cv-004-s1 / 676b7b7",
        "contract": {"kind": pc.CONTRACT_KIND, "version": pc.CONTRACT_VERSION,
                     "presence_states": list(pc.PRESENCE_STATES),
                     "confirmation_states": list(pc.CONFIRMATION_STATES),
                     "document_fields": list(pc.DOCUMENT_FIELDS),
                     "slot_fields": list(pc.SLOT_FIELDS),
                     "frame_fields": list(pc.FRAME_FIELDS),
                     "field_set": "exact in both directions at document, slot and "
                                  "frame level: a missing field is refused, an extra "
                                  "field is refused, and a new field requires a "
                                  "contract_version bump",
                     "field_set_evidence": {
                         "missing_fields": ["load_refuses_missing_frame_fields"],
                         "extra_fields": ["load_refuses_extra_document_fields",
                                          "load_refuses_extra_slot_fields",
                                          "load_refuses_extra_frame_fields"]},
                     "confirmation_source": "build() sets Unknown unconditionally and "
                                            "never reads the key from a raw record",
                     "accessor": "player_contract.confirmed_heroes"},
        "evidence_policy": {
            "dev_regression": "the five archived captures; the only real frames that "
                              "exist, all part of the development set",
            "structural": "contract shape, enum closure, refusal rules, and scans over "
                          "every other tools module",
            "synthetic": "hand-built records isolating one contract rule; they prove "
                         "the contract, not real-game confirmation detection",
            "independent_acceptance_set": "absent -- no frame outside the dev set exists",
            "guarantee_scope": {
                "established": [
                    "one public accessor returns confirmed hero ids",
                    "it validates structure, so raw read_frame lists and contradictory "
                    "slots are refused",
                    "no slot built from current recognition is anything but Unknown",
                    "a string-literal scan over tools/*.py flags a second roster door "
                    "written the obvious way",
                    "a non-Unknown confirmation cannot originate in a raw record",
                ],
                "not_established": [
                    "runtime access control: any dict that validates is a document, "
                    "and a consumer may walk doc['slots'] itself",
                    "that a real downstream call chain was exercised -- the repository "
                    "has no roster builder and no recommendation engine",
                    "that a computed bypass is caught; the scan reads literal spellings "
                    "only (e.g. filtering raw records on state == 'Occupied' is invisible)",
                ],
                "deferred_to": "recommendation-engine integration, where a real call "
                               "chain exists to constrain",
            },
            "what_a_pass_means": "the contract is exported, it cannot produce a "
                                 "confirmation, and its single accessor returns an empty "
                                 "roster on the archive",
            "what_a_pass_does_not_mean": "that a production consumer is constrained, or "
                                         "that tentative/confirmed picks can be detected",
        },
        "summary": {"passed": len(flat) - len(failed), "failed": len(failed),
                    "total": len(flat), "by_evidence": dict(by_evidence)},
        "results": results,
    }
    os.makedirs(os.path.dirname(a.json), exist_ok=True)
    json.dump(report, open(a.json, "w", encoding="utf-8"), indent=2, ensure_ascii=False)

    for group, cases in results.items():
        print(f"\n== {group} ==")
        for c in cases:
            flag = "PASS" if c["ok"] else "FAIL"
            extra = {k: v for k, v in c.items() if k not in ("name", "ok", "evidence")}
            print(f"  [{flag}] {c['name']}" + (f"  {extra}" if extra and not c["ok"] else ""))
    print(f"\n{len(flat) - len(failed)}/{len(flat)} passed -> {a.json}")
    print(f"evidence: {dict(by_evidence)}")
    print(f"commit={commit} worktree_dirty={bool(dirty)}")
    if dirty:
        print("[warn] report was generated from a dirty worktree; the commit above "
              "does not describe this code -- commit, then re-run", file=sys.stderr)
    return 0 if not failed else 1


if __name__ == "__main__":
    sys.exit(main())
