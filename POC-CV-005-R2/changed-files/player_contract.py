"""Player-bar output contract: presence, identity, and selection confirmation.

Why this module exists (POC-CV-005).  `player_slots.read_frame` answers a
*visual* question -- "is this slot drawn, and whose portrait is on it".  That is
deliberately not the same question as "this player has locked in this hero"
(docs/16 §2): an `Occupied` slot proves an identifiable portrait, and the same
player can still change an unconfirmed pick.  Downstream logic -- the
recommendation engine first of all -- must never turn the first into the second
by accident, so the two are separated here instead of being left to convention.

Three fields carry the contract, one meaning each:

    presence_state          NotDrawn / Empty / Occupied / Unknown
    hero_id                 `npc_dota_hero_*` of the identified portrait, or ""
    selection_confirmation  Confirmed / Tentative / Unknown

`Confirmed` and `Tentative` are **reserved**: no rule produces them today, and
nothing may infer them.  Every slot built from current `read_frame` output is
`Unknown`, so `confirmed_heroes()` returns `[]` on every archived frame -- that
empty list is the correct answer, not a missing feature.

Why a separate layer instead of new fields on the recogniser's records.  S1
froze the player-bar record vocabulary, and `test_cv004s1` asserts that no raw
record key even hints at confirmation.  The contract is therefore built *from*
those records: `build()` maps `state` to `presence_state` and adds the
confirmation, and the raw records stay untouched.

**A raw record is never a source of confirmation.**  `build()` sets
`selection_confirmation` to `Unknown` unconditionally; it does not read the key,
so a record that happens to carry `Confirmed` still produces an unconfirmed
slot.  That is deliberate: `read_frame` answers "is a portrait drawn here", and
letting it also answer "this pick is locked" would put the unverified half back
inside the recogniser.  A future confirmation rule must update an *already
built* document through its own authorised path, not through a recogniser
record.  (A raw record carrying such a key is also caught independently by S1's
`raw_records_stay_free_of_confirmation_fields`, which scans the record keys.)

The one accessor, and what it does not guarantee.  A consumer that needs "the
confirmed roster" calls `confirmed_heroes(doc)`.  It validates whatever it is
given and returns the `Confirmed` slots; a bare list of `read_frame` records is
not a document and fails closed instead of yielding a roster that was never
confirmed.  This is a **structural** guarantee, not an access-control one:
there is no provenance authentication, so any dict that satisfies the contract
is a document, and nothing stops a consumer from walking `doc["slots"]` itself
-- `hero_id` has to stay readable for display, diagnostics and manual
correction.  `test_cv005` additionally scans the string literals of every other
module in `tools/` and fails if one compares `selection_confirmation` or spells
`Confirmed`; that is convention enforcement at review time.  It covers the
literal spellings it knows and cannot see a computed bypass (for instance
filtering raw records on `state == "Occupied"`).  Making the bypass impossible
needs an architectural boundary at recommendation-engine integration, where a
real call chain exists to verify -- not a wrapper added in advance of one.

Scope limits, so this is not read as more than it is:

* it implements no confirmation rule -- `Tentative`/`Disconnected` need real
  samples that do not exist (docs/15 §7), and guessing from the client's CSS was
  ruled out in S0;
* it changes no threshold, no slot geometry, and no state emitted by
  `player_slots`;
* it does not add a player-bar `Unavailable`; that label belongs to the grid.

Run:  python tools/player_contract.py --frame testdata/raw/steam-ap-02.jpg
"""
import json

PRESENCE_STATES = ("NotDrawn", "Empty", "Occupied", "Unknown")
CONFIRMATION_STATES = ("Confirmed", "Tentative", "Unknown")

CONTRACT_KIND = "player_bar_contract"
CONTRACT_VERSION = 1

# The whole of a contract slot.  Diagnostics (confidence, score_margin,
# candidate, slot_mean ...) stay in the raw records on purpose: a consumer that
# needs them is doing analysis, not building a roster.
SLOT_FIELDS = ("slot_id", "side", "index", "presence_state", "hero_id",
               "selection_confirmation")
DOCUMENT_FIELDS = ("kind", "contract_version", "frame", "slots")
FRAME_FIELDS = ("source", "size", "scale", "scale_source")
SIDES = ("radiant", "dire")

# Presence states that mean "nobody is standing here in a way we can name".
# A confirmation claim on one of these is a producer bug, not a roster.
UNOCCUPIED = ("NotDrawn", "Empty")


class ContractError(ValueError):
    """The input cannot be read as a player-bar contract document."""


def _require_exact(obj, allowed, where):
    """Refuse a field set that is not exactly `allowed`.

    Exact means both directions, and each one fails for its own reason:

    * a **missing** key would let the rest of the module (or a consumer) read
      `None` as if the producer had said something -- an absent `scale_source`
      is not the same claim as `scale_source: null`, so the producer has to say;
    * an **extra** key is how a decision signal the contract never agreed to
      would creep in.

    A genuine new field is a `contract_version` bump, which `load` already
    refuses to read as v1.
    """
    missing = [k for k in allowed if k not in obj]
    if missing:
        raise ContractError("%s is missing required field(s) %s; the field set is "
                            "exact in both directions (%s)"
                            % (where, ", ".join(missing), ", ".join(allowed)))
    extra = sorted(set(obj) - set(allowed))
    if extra:
        raise ContractError("%s carries field(s) %s outside the contract; the field "
                            "set is exact (%s), so a new field needs a "
                            "contract_version bump"
                            % (where, ", ".join(extra), ", ".join(allowed)))


def _check_slot(s):
    """Validate one contract slot in place and return it.

    Used by both `build` (after mapping raw records) and `load` (after JSON), so
    a hand-written document cannot carry a state the builder would have
    rejected.
    """
    _require_exact(s, SLOT_FIELDS, "slot %r" % (s.get("slot_id"),))
    if not isinstance(s["slot_id"], str) or not s["slot_id"]:
        raise ContractError("slot_id must be a non-empty string")
    if s["side"] not in SIDES:
        raise ContractError("side %r is not one of %s" % (s["side"], SIDES))
    if not isinstance(s["index"], int) or isinstance(s["index"], bool) \
            or not 0 <= s["index"] <= 4:
        raise ContractError("index %r is not an integer 0..4" % (s["index"],))

    presence = s["presence_state"]
    if presence not in PRESENCE_STATES:
        raise ContractError("presence_state %r is not one of %s"
                            % (presence, PRESENCE_STATES))
    hero = s["hero_id"]
    if not isinstance(hero, str):
        raise ContractError("hero_id must be a string (\"\" when unknown)")
    conf = s["selection_confirmation"]
    if conf not in CONFIRMATION_STATES:
        raise ContractError("selection_confirmation %r is not one of %s"
                            % (conf, CONFIRMATION_STATES))

    # Presence and identity must agree.  Anything else is a contradiction the
    # contract refuses to paper over, because a consumer cannot tell which half
    # of it to believe.
    if presence in UNOCCUPIED or presence == "Unknown":
        if hero:
            raise ContractError("%s slot carries hero_id %r; only an Occupied "
                                "slot has an identified portrait"
                                % (presence, hero))
    if presence == "Occupied" and not hero:
        raise ContractError("Occupied slot has no hero_id")

    # A confirmation is a claim about a pick.  It needs a picked hero behind it.
    if conf != "Unknown":
        if presence != "Occupied" or not hero:
            raise ContractError("%s on a %s slot with hero_id %r; a confirmation "
                                "requires an Occupied slot carrying an identity"
                                % (conf, presence, hero))
    return s


def _slot(record):
    """Map one raw `player_slots.read_frame` record onto the contract.

    The confirmation is `Unknown` by construction.  A `selection_confirmation`
    key on the record is not read at all -- not as a default, not as an override
    -- because the recogniser is not an authority on whether a pick is locked;
    accepting one here would let the unverified half back in through a field.
    """
    raw_state = record.get("state")
    if raw_state not in PRESENCE_STATES:
        raise ContractError("raw record state %r is not one of %s"
                            % (raw_state, PRESENCE_STATES))
    slot = {
        "slot_id": record.get("slot_id"),
        "side": record.get("side"),
        "index": record.get("index"),
        "presence_state": raw_state,
        "hero_id": record.get("hero_id") or "",
        "selection_confirmation": "Unknown",
    }
    return _check_slot(slot)


def _check_frame(frame):
    """Validate the provenance block.

    All four fields are required -- `source`, `size`, `scale`, `scale_source` --
    and nothing else may appear.  `{"frame": {}}` used to pass here while every
    other level checked both directions; a provenance block with no provenance
    is not a weaker document, it is a different one, so it is refused rather
    than read as four `None`s.
    """
    if not isinstance(frame, dict):
        raise ContractError("frame must be a dict")
    _require_exact(frame, FRAME_FIELDS, "frame")
    return frame


def _check_document(doc):
    """Validate a whole document; return it unchanged."""
    if not isinstance(doc, dict):
        raise ContractError("contract document must be a dict, got %s"
                            % type(doc).__name__)
    _require_exact(doc, DOCUMENT_FIELDS, "document")
    if doc.get("kind") != CONTRACT_KIND:
        raise ContractError("not a %s document (kind=%r)"
                            % (CONTRACT_KIND, doc.get("kind")))
    if doc.get("contract_version") != CONTRACT_VERSION:
        raise ContractError("contract_version %r is not %r"
                            % (doc.get("contract_version"), CONTRACT_VERSION))
    slots = doc.get("slots")
    if not isinstance(slots, list) or not slots:
        raise ContractError("slots must be a non-empty list")
    _check_frame(doc.get("frame"))
    ids = [s.get("slot_id") for s in slots if isinstance(s, dict)]
    if len(ids) != len(slots):
        raise ContractError("every slot must be a dict")
    if len(set(ids)) != len(ids):
        raise ContractError("duplicate slot_id in document")
    for s in slots:
        _check_slot(s)
    return doc


def _frame(info, source=None):
    """Provenance of the frame the slots came from; never used for decisions."""
    info = info or {}
    size = info.get("size") or []
    return {"source": source,
            "size": [int(v) for v in size],
            "scale": info.get("scale"),
            "scale_source": info.get("scale_source")}


def build(records, frame=None, source=None):
    """Build a contract document from `read_frame` records + its info dict.

    `records` is the first element of `read_frame`'s return value, `frame` the
    second.  Every slot comes out `selection_confirmation == "Unknown"`: a raw
    record cannot supply a confirmation, so a record carrying one is mapped to
    `Unknown` rather than believed.
    """
    slots = [_slot(r) for r in records]
    doc = {"kind": CONTRACT_KIND, "contract_version": CONTRACT_VERSION,
           "frame": _frame(frame, source), "slots": slots}
    return _check_document(doc)


def dump(doc, indent=2):
    """Serialise a contract document.  Deterministic: keys are sorted."""
    _check_document(doc)
    return json.dumps(doc, indent=indent, ensure_ascii=False, sort_keys=True)


def load(text):
    """Parse and validate a contract document; never infers a field.

    A JSON object that says `Occupied` + `hero_id` but omits
    `selection_confirmation` is rejected rather than promoted to `Confirmed` or
    silently downgraded to `Unknown`: the producer has to say what it means.
    Unknown, missing or extra fields are refused too -- validation here is
    structural.  It does not authenticate where the document came from.
    """
    try:
        doc = json.loads(text)
    except ValueError as exc:
        raise ContractError("not JSON: %s" % exc)
    return _check_document(doc)


def confirmed_heroes(doc):
    """The supported way to read a confirmed roster.

    Returns the hero ids of `Confirmed` slots in slot order.  Empty is a valid,
    expected answer: with current recognition nothing is ever confirmed.

    `doc` must satisfy the contract (`_check_document`); a bare list of
    `read_frame` records is not a document and raises `ContractError` instead of
    yielding a roster that was never confirmed.  Because the check is structural
    and not provenance-based, a hand-built dict that validates is accepted --
    this function is the single accessor, not a gate on who may call it.
    """
    _check_document(doc)
    return [s["hero_id"] for s in doc["slots"]
            if s["selection_confirmation"] == "Confirmed"]


def summary(doc):
    """Counts for reports/diagnostics.  Not a roster and not for consumers."""
    _check_document(doc)
    out = {"slots": len(doc["slots"]), "confirmed": 0, "tentative": 0, "unknown": 0}
    for s in doc["slots"]:
        out[s["selection_confirmation"].lower()] += 1
    return out


def main(argv=None):
    import argparse
    import os
    import sys

    ap = argparse.ArgumentParser(description="print the player-bar contract for one frame")
    ap.add_argument("--frame", required=True, help="screenshot path")
    ap.add_argument("--json", default=None, help="write here instead of stdout")
    a = ap.parse_args(argv)

    import cv2
    import numpy as np
    import player_slots

    img = cv2.imdecode(np.fromfile(a.frame, dtype=np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        raise SystemExit("cannot read %s" % a.frame)
    recs, info = player_slots.read_frame(img)
    doc = build(recs, frame=info, source=os.path.basename(a.frame))
    text = dump(doc)
    if a.json:
        with open(a.json, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text + "\n")
        print("wrote %s (%d slots, %d confirmed)"
              % (a.json, len(doc["slots"]), len(confirmed_heroes(doc))),
              file=sys.stderr)
    else:
        print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
