"""Draft state and roster input model (POC-DRAFT-001).

Where this sits in the data flow the project needs:

    standardised recognition input   heroes, player slots, positions, pool
        -> draft state               mode, rounds, picks, both rosters
        -> roster context            confirmed / observed / unknown / available
        -> (later) recommendation engine

Nothing here reads an image, a screenshot, a threshold or a client file.  The
model takes plain values so it can be exercised without DOTA2 running, and so
the visual layer only has to hand over results instead of buying into this
model's rules.

Why the model exists at all.  POC-CV-005 already fixed what one player-bar
record means: `presence_state`, `hero_id`, `selection_confirmation`, with
`Occupied` explicitly *not* meaning "this pick is locked".  What was still
missing is the layer that owns the draft itself -- which round is open, how many
picks each side may still submit, what is confirmed versus merely visible, and
what may still be picked.  Without it every consumer would re-derive those rules
and each would derive them slightly differently.

The rules this module is built around, each enforced rather than documented:

1. **An observation never becomes a confirmation.**  `observe()` writes into a
   separate map; `selection_confirmation` stays `Unknown` no matter how good the
   portrait match was.  Only `reveal()` promotes a pick, and it promotes a
   *submission*, never an observation.
2. **A submission is `Tentative`, not `Confirmed`.**  In a 2-2-1 round both sides
   pick simultaneously and nothing is published until the round is revealed, so
   a submitted pick is exactly what the vocabulary already had: tentative.
3. **Availability is not confirmation.**  An identified hero is removed from the
   candidate pool because the same hero cannot be picked twice -- that is a fact
   about duplicates, not a claim that the pick is locked.

Position handling follows the same discipline.  A queue marker is a fact
(`queue_marker`), a user's explicit correction is a fact (`manual`), and
anything guessed about team-mates is `inferred` with `position_is_inference:
true` -- it is never written as if it were observed.  The user's own position,
when marked, cannot be overridden.

`manual` is only accepted for the slot the caller declares as the user's own
(`me=(side, slot)`), because "the user corrected their position" and "somebody
guessed a team-mate's position" must not be the same field value: a manual
correction carries authority, an inference does not.  With no `me` declared, no
slot may claim that authority, and guessing the user's own slot is refused too
-- an unknown own position stays unknown until it is marked or corrected.

Availability follows one rule, used by both callers.  A hero is unavailable to
a slot when it is out of the pool, banned, unavailable, already picked, or
already *observed on a different slot*.  The slot that saw the hero is the one
exception: submitting exactly what that slot showed is the normal path from
"sighting" to "pick", so it stays available there.  `available()` is the
anyone view (the sighting removes the hero everywhere else), `available_for()`
is the per-slot view, and `submit()` refuses with the same predicate -- two
views may differ, the rule behind them may not.

Modes.  `ranked_ap`, `normal_ap` and `immortal_draft` share the AP flow (all
pick, no limited pool); `immortal_draft` is AP without position markers, which
is why it is a mode rather than a separate machine.  `normal_rd` uses the same
machine with a restricted pool.  Mode is an input and is never inferred from the
pool: a short pool does not make a draft RD.

Known, deliberate limits:

* RD uses the shared 2-2-1 machine as the task specifies; a real Random Draft
  alternates single picks from one shared pool, so this model is *not* a
  faithful RD simulator.  It is the AP-shaped machine with an RD pool, and the
  difference is recorded here rather than hidden.
* there is no bans-phase state machine: bans and unavailable heroes arrive as
  validated input, because the current project has no ban-recognition evidence
  to drive a phase.
* no recommendation, no scoring, no hero attributes beyond the roster check.

Run:  python tools/draft_model.py --mode ranked_ap --json out.json
"""
import hashlib
import json
import os

MODEL_KIND = "roster_context"
SCHEMA_VERSION = 1

MODES = ("ranked_ap", "normal_ap", "immortal_draft", "normal_rd")
MODE_FAMILY = {"ranked_ap": "ap", "normal_ap": "ap", "immortal_draft": "ap",
               "normal_rd": "rd"}
SIDES = ("radiant", "dire")
SLOTS_PER_SIDE = 5

# 2-2-1: per round, how many picks each side submits before the reveal.  Both
# sides move simultaneously, so one number per side, not an alternating order.
ROUND_SHAPE = ((2, 2), (2, 2), (1, 1))
PICKS_PER_SIDE = sum(quota[0] for quota in ROUND_SHAPE)

# Vocabulary copied from the POC-CV-005 contract on purpose: the roster context
# speaks the same three fields, so a consumer needs no translation layer.  A
# test asserts the two vocabularies stay identical instead of trusting a comment.
PRESENCE_STATES = ("NotDrawn", "Empty", "Occupied", "Unknown")
CONFIRMATION_STATES = ("Confirmed", "Tentative", "Unknown")
POSITION_SOURCES = ("queue_marker", "manual", "inferred", "unknown")
PHASES = ("pick", "complete")

HERO_PREFIX = "npc_dota_hero_"
ROSTER_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                           "..", "POC-CV-001", "data", "heroes.json")


class DraftError(ValueError):
    """The input or the event cannot be applied to this draft state."""


def load_roster(path=None):
    """Return the set of `npc_dota_hero_*` ids the client knows.

    Reused from POC-CV-001 rather than duplicated: that file was extracted from
    the local client (read-only) and is already the project's hero list.  Without
    it the model can still run on the `npc_dota_hero_` prefix alone, but a typo
    would then be accepted, so every entry point defaults to the real list.
    """
    path = path or ROSTER_PATH
    with open(path, encoding="utf-8") as fh:
        doc = json.load(fh)
    return {h["hero_id"] for h in doc["heroes"]}


def _check_hero(hero_id, roster, where):
    if not isinstance(hero_id, str) or not hero_id.startswith(HERO_PREFIX):
        raise DraftError("%s: %r is not a %s* hero id" % (where, hero_id, HERO_PREFIX))
    if roster is not None and hero_id not in roster:
        raise DraftError("%s: %r is not a hero this client knows (%d in roster)"
                         % (where, hero_id, len(roster)))


def _check_unique(values, where):
    seen = set()
    for v in values:
        if v in seen:
            raise DraftError("%s: %r appears twice" % (where, v))
        seen.add(v)


class DraftModel:
    """One draft.  Deterministic: the same events in the same order, same state."""

    def __init__(self, mode, pool, banned=(), unavailable=(), roster=None,
                 markers=None, me=None):
        if mode not in MODES:
            raise DraftError("unknown mode %r; expected one of %s"
                             % (mode, ", ".join(MODES)))
        self.mode = mode
        self.family = MODE_FAMILY[mode]
        self.roster = set(roster) if roster is not None else load_roster()
        self.me = self._check_me(me)

        pool = list(pool)
        if not pool:
            raise DraftError("pool must not be empty: the candidate pool is an "
                             "input, never inferred from the mode")
        _check_unique(pool, "pool")
        for hero in pool:
            _check_hero(hero, self.roster, "pool")

        self.pool = pool
        self.banned = list(banned)
        self.unavailable = list(unavailable)
        _check_unique(self.banned, "banned")
        _check_unique(self.unavailable, "unavailable")
        for hero in self.banned + self.unavailable:
            _check_hero(hero, self.roster, "banned/unavailable")

        self._positions = {side: [None] * SLOTS_PER_SIDE for side in SIDES}
        self._position_source = {side: ["unknown"] * SLOTS_PER_SIDE for side in SIDES}
        self._apply_markers(markers or {})

        self._round = 0
        self._phase = "pick"
        self._submitted = {side: {} for side in SIDES}
        self._confirmed = {side: {} for side in SIDES}
        # Observations live in their own map and never gain a confirmation.
        self._observed = {side: {} for side in SIDES}

    # ---- input handling -------------------------------------------------

    def _check_me(self, me):
        """Normalise and validate the caller's own slot, or None if not declared."""
        if me is None:
            return None
        if isinstance(me, dict):
            if set(me) != {"side", "slot"}:
                raise DraftError("me: expected keys side and slot, got %s"
                                 % ", ".join(sorted(me)))
            me = (me["side"], me["slot"])
        if not isinstance(me, (tuple, list)) or len(me) != 2:
            raise DraftError("me: expected a (side, slot) pair or "
                             "{'side': ..., 'slot': ...}, got %r" % (me,))
        side, slot = me
        self._check_side(side)
        self._check_slot(slot)
        return (side, slot)

    def _apply_markers(self, markers):
        for side, values in markers.items():
            if side not in SIDES:
                raise DraftError("markers: unknown side %r" % side)
            if len(values) != SLOTS_PER_SIDE:
                raise DraftError("markers[%s]: expected %d positions, got %d"
                                 % (side, SLOTS_PER_SIDE, len(values)))
            seen = set()
            for index, value in enumerate(values):
                if value is None:
                    continue
                if not isinstance(value, int) or not 1 <= value <= SLOTS_PER_SIDE:
                    raise DraftError("markers[%s][%d]: %r is not a position 1..%d"
                                     % (side, index, value, SLOTS_PER_SIDE))
                if value in seen:
                    raise DraftError("markers[%s]: position %d appears twice"
                                     % (side, value))
                seen.add(value)
                self._positions[side][index] = value
                self._position_source[side][index] = "queue_marker"

    def set_position(self, side, slot, position, source="manual"):
        """Assign a slot's position explicitly.

        `manual` is the user correcting their own slot, so it is accepted only
        for the slot declared as `me`; `inferred` is a guess about a team-mate
        and is always flagged as such.  A queue marker is evidence and outranks
        both -- the task says the player's actual queue position wins, so
        overriding it is refused instead of silently replaced.

        Because `manual` exists only on the user's own slot and inference is
        refused there, a guess can never sit on top of a correction: the pair is
        mutually exclusive by construction rather than by a separate check.
        """
        self._check_side(side)
        self._check_slot(slot)
        if source not in ("manual", "inferred"):
            raise DraftError("position source %r is not one of manual/inferred; "
                             "queue markers come from input, not from this call"
                             % source)
        if not isinstance(position, int) or not 1 <= position <= SLOTS_PER_SIDE:
            raise DraftError("position %r is not 1..%d" % (position, SLOTS_PER_SIDE))
        current = self._position_source[side][slot]
        if current == "queue_marker":
            raise DraftError("slot %s:%d already carries a queue marker (%d); a "
                             "marker outranks a manual or inferred position"
                             % (side, slot, self._positions[side][slot]))
        self._check_position_authority(side, slot, source)
        if position in self._positions[side]:
            raise DraftError("%s already has a slot marked position %d"
                             % (side, position))
        self._positions[side][slot] = position
        self._position_source[side][slot] = source

    def _check_position_authority(self, side, slot, source):
        """Who may say what about this slot.

        `manual` carries the user's own authority, so it is refused for any slot
        that is not the declared user slot -- with no declaration there is no
        slot it may describe.  The converse is refused too: guessing the user's
        own position is not a team-mate inference, and an unknown own position
        must stay unknown until a marker or a correction says otherwise.
        """
        is_me = self.me is not None and (side, slot) == self.me
        if source == "manual" and not is_me:
            if self.me is None:
                raise DraftError("manual position refused: no user slot is declared "
                                 "(me=...), so %s:%d cannot be corrected by the user"
                                 % (side, slot))
            raise DraftError("manual position refused: slot %s:%d is not the user's "
                             "slot (%s:%d); a team-mate's position may only be "
                             "inferred" % (side, slot, self.me[0], self.me[1]))
        if source == "inferred" and is_me:
            raise DraftError("inferred position refused: slot %s:%d is the user's "
                             "own slot; an unknown own position stays unknown until "
                             "a marker or a manual correction" % (side, slot))

    # ---- events ---------------------------------------------------------

    def observe(self, side, slot, hero_id="", presence_state="Occupied"):
        """Record what the visual layer saw.  Never touches confirmation."""
        self._check_side(side)
        self._check_slot(slot)
        if presence_state not in PRESENCE_STATES:
            raise DraftError("presence_state %r is not one of %s"
                             % (presence_state, ", ".join(PRESENCE_STATES)))
        if presence_state in ("NotDrawn", "Empty") and hero_id:
            raise DraftError("an unoccupied slot cannot name a hero (%r)" % hero_id)
        if hero_id:
            _check_hero(hero_id, self.roster, "observe")
        if slot in self._confirmed[side]:
            raise DraftError("slot %s:%d is confirmed; an observation cannot "
                             "overwrite a decided pick" % (side, slot))
        if slot in self._submitted[side]:
            raise DraftError("slot %s:%d has an open submission; a submission "
                             "outranks an observation" % (side, slot))
        self._observed[side][slot] = {"hero_id": hero_id,
                                      "presence_state": presence_state}

    def submit(self, side, slot, hero_id, round_index=None):
        """Submit one pick inside the open round."""
        if self._phase != "pick":
            raise DraftError("cannot submit in phase %r" % self._phase)
        self._check_side(side)
        self._check_slot(slot)
        if round_index is not None and round_index != self.round_number():
            raise DraftError("event is for round %r, but round %d is open: stale "
                             "and future events are refused, never applied"
                             % (round_index, self.round_number()))
        _check_hero(hero_id, self.roster, "submit")
        if hero_id not in self.pool:
            raise DraftError("submit: %r is not in the candidate pool" % hero_id)
        if hero_id in self._blocked_for(side, slot):
            raise DraftError(self._blocked_message(side, slot, hero_id))
        if slot in self._confirmed[side]:
            raise DraftError("submit: slot %s:%d is already confirmed"
                             % (side, slot))
        if slot in self._submitted[side]:
            raise DraftError("submit: slot %s:%d already has a submission this "
                             "round" % (side, slot))
        quota = self.round_shape()[0]
        if len(self._submitted[side]) >= quota:
            raise DraftError("submit: %s already submitted %d pick(s) in round %d; "
                             "the round quota is %d"
                             % (side, len(self._submitted[side]),
                                self.round_number(), quota))
        self._submitted[side][slot] = hero_id
        # An observation on the same slot is now redundant, not contradictory.
        self._observed[side].pop(slot, None)

    def reveal(self, round_index=None):
        """Publish the open round: submissions become confirmed."""
        if self._phase != "pick":
            raise DraftError("cannot reveal in phase %r" % self._phase)
        if round_index is not None and round_index != self.round_number():
            raise DraftError("reveal is for round %r, but round %d is open"
                             % (round_index, self.round_number()))
        quota = self.round_shape()[0]
        for side in SIDES:
            done = len(self._submitted[side])
            if done != quota:
                raise DraftError("round %d cannot be revealed: %s submitted %d of "
                                 "%d picks" % (self.round_number(), side, done, quota))
        for side in SIDES:
            self._confirmed[side].update(self._submitted[side])
            self._submitted[side] = {}
        self._round += 1
        if self._round >= len(ROUND_SHAPE):
            self._phase = "complete"

    # ---- state queries --------------------------------------------------

    def round_number(self):
        """1-based index of the open round; the last round once complete."""
        return min(self._round + 1, len(ROUND_SHAPE))

    def round_shape(self):
        return ROUND_SHAPE[min(self._round, len(ROUND_SHAPE) - 1)]

    def _taken(self):
        taken = set()
        for side in SIDES:
            taken.update(self._confirmed[side].values())
            taken.update(self._submitted[side].values())
        return taken

    def _check_side(self, side):
        if side not in SIDES:
            raise DraftError("unknown side %r; expected %s" % (side, "/".join(SIDES)))

    def _check_slot(self, slot):
        if not isinstance(slot, int) or not 0 <= slot < SLOTS_PER_SIDE:
            raise DraftError("slot %r is not an index 0..%d"
                             % (slot, SLOTS_PER_SIDE - 1))

    def _observed_on_another_slot(self, side, slot, hero_id):
        """Return the slot id that already shows this hero, ignoring `slot` itself."""
        for name in SIDES:
            for index, obs in self._observed[name].items():
                if (name, index) == (side, slot):
                    continue
                if obs["hero_id"] and obs["hero_id"] == hero_id:
                    return "%s:%d" % (name, index)
        return ""

    def _blocked_message(self, side, slot, hero_id):
        """Name the reason for the refusal; the decision itself came from _blocked_for."""
        if hero_id in self.banned:
            return "submit: %r is banned" % hero_id
        if hero_id in self.unavailable:
            return "submit: %r is unavailable" % hero_id
        if hero_id in self._taken():
            return "submit: %r is already picked by a side" % hero_id
        seen_on = self._observed_on_another_slot(side, slot, hero_id)
        return ("submit: %r is already observed on %s; a hero seen on another slot "
                "cannot be picked twice (only the slot that saw it may submit it)"
                % (hero_id, seen_on))

    def _blocked_for(self, side, slot):
        """The one availability predicate, shared by `available_for` and `submit`.

        Everything picked, banned or declared unavailable is out for every slot;
        a hero observed on some slot is out for every *other* slot, because it is
        already on the board, but stays in for the slot that saw it -- that slot
        submitting exactly what it showed is the sighting being confirmed, which
        is the one path from `observe` to a pick.
        """
        blocked = set(self.banned) | set(self.unavailable) | self._taken()
        for name in SIDES:
            for index, obs in self._observed[name].items():
                if (name, index) == (side, slot) or not obs["hero_id"]:
                    continue
                blocked.add(obs["hero_id"])
        return blocked

    def available(self):
        """Pool minus banned, unavailable, and every hero already spoken for.

        Observed-but-unconfirmed heroes are excluded too: the same hero cannot
        be picked twice, so offering it would be wrong.  Exclusion here is not a
        confirmation -- `context()["sides"][side]["confirmed"]` stays empty.

        This is the anyone view, computed as the intersection of every slot's
        view rather than by a second copy of the rule: a hero only counts as
        available if it is available to all ten slots.  `available_for(side,
        slot)` is one slot's view and `submit` applies that same predicate, so
        the views cannot drift; they differ only for the slot that saw a hero,
        which may still submit it.
        """
        everyone = set(self.pool)
        for side in SIDES:
            for index in range(SLOTS_PER_SIDE):
                everyone &= set(self.available_for(side, index))
        return [hero for hero in self.pool if hero in everyone]

    def available_for(self, side, slot):
        """What this particular slot may still pick, by the rule `submit` applies."""
        self._check_side(side)
        self._check_slot(slot)
        blocked = self._blocked_for(side, slot)
        return [hero for hero in self.pool if hero not in blocked]

    def context(self):
        sides = {}
        for side in SIDES:
            slots = []
            for index in range(SLOTS_PER_SIDE):
                confirmed = self._confirmed[side].get(index)
                tentative = self._submitted[side].get(index)
                observation = self._observed[side].get(index)
                if confirmed:
                    presence, hero, confirmation = "Occupied", confirmed, "Confirmed"
                elif tentative:
                    presence, hero, confirmation = "Occupied", tentative, "Tentative"
                elif observation:
                    presence = observation["presence_state"]
                    hero = observation["hero_id"]
                    confirmation = "Unknown"
                else:
                    presence, hero, confirmation = "Unknown", "", "Unknown"
                source = self._position_source[side][index]
                slots.append({
                    "slot_id": "%s:%d" % (side, index),
                    "index": index,
                    "presence_state": presence,
                    "hero_id": hero,
                    "selection_confirmation": confirmation,
                    "position": self._positions[side][index],
                    "position_source": source,
                    "position_is_inference": source == "inferred",
                    "is_me": self.me is not None and (side, index) == self.me,
                })
            sides[side] = {
                "slots": slots,
                "confirmed": [{"slot_index": i, "hero_id": self._confirmed[side][i]}
                              for i in sorted(self._confirmed[side])],
                "tentative": [{"slot_index": i, "hero_id": self._submitted[side][i]}
                              for i in sorted(self._submitted[side])],
                "observed": [{"slot_index": i,
                              "hero_id": v["hero_id"],
                              "presence_state": v["presence_state"]}
                             for i, v in sorted(self._observed[side].items())
                             if v["hero_id"]],
                "unknown_slots": [i for i in range(SLOTS_PER_SIDE)
                                  if slots[i]["selection_confirmation"] == "Unknown"],
            }

        quota = 0 if self._phase == "complete" else self.round_shape()[0]
        return {
            "kind": MODEL_KIND,
            "schema_version": SCHEMA_VERSION,
            "mode": self.mode,
            "mode_family": self.family,
            "me": None if self.me is None else {"side": self.me[0], "slot": self.me[1],
                                                "slot_id": "%s:%d" % self.me},
            "phase": self._phase,
            "round": self.round_number(),
            "rounds_total": len(ROUND_SHAPE),
            "picks_per_side_per_round": [q[0] for q in ROUND_SHAPE],
            "open_round_picks_per_side": quota,
            "complete": self._phase == "complete",
            "sides": sides,
            "confirmed_heroes": {side: [v for _, v in sorted(self._confirmed[side].items())]
                                 for side in SIDES},
            "available": self.available(),
            "banned": list(self.banned),
            "unavailable": list(self.unavailable),
            "pool_size": len(self.pool),
        }


def confirmed_heroes(context, side=None):
    """The only roster reader: returns `Confirmed` slot ids, nothing else.

    Fails closed on anything that is not a roster context, so a bare list of
    player-bar slots cannot be passed off as a roster.  Like its POC-CV-005
    counterpart this is a structural guarantee, not access control.
    """
    if not isinstance(context, dict) or context.get("kind") != MODEL_KIND:
        raise DraftError("not a %s document (kind=%r)"
                         % (MODEL_KIND, context.get("kind") if isinstance(context, dict)
                            else type(context).__name__))
    sides = context.get("sides")
    if not isinstance(sides, dict):
        raise DraftError("roster context has no sides")
    want = [side] if side else list(SIDES)
    out = []
    for name in want:
        if name not in sides:
            raise DraftError("unknown side %r in roster context" % name)
        for slot in sides[name]["slots"]:
            if slot["selection_confirmation"] == "Confirmed":
                out.append(slot["hero_id"])
    return out


def dump(context):
    return json.dumps(context, ensure_ascii=False, indent=2, sort_keys=True) + "\n"


def digest(context):
    """Stable hash of a context, so two event logs can be compared exactly."""
    canonical = json.dumps(context, ensure_ascii=False, sort_keys=True,
                           separators=(",", ":"))
    return hashlib.sha256(canonical.encode()).hexdigest()


def main(argv=None):
    import argparse

    parser = argparse.ArgumentParser(description="Draft state model demo")
    parser.add_argument("--mode", default="ranked_ap", choices=MODES)
    parser.add_argument("--json", default="", help="write the context here")
    args = parser.parse_args(argv)

    roster = load_roster()
    pool = sorted(roster)[:10]
    model = DraftModel(args.mode, pool=pool, banned=[pool[0]],
                       unavailable=[pool[1]], me=("radiant", 0))
    model.set_position("radiant", 0, 2, source="manual")
    model.set_position("radiant", 1, 3, source="inferred")
    model.submit("radiant", 0, pool[2])
    model.submit("dire", 0, pool[3])
    context = model.context()
    text = dump(context)
    if args.json:
        with open(args.json, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text)
        print("wrote %s (%d bytes) digest=%s" % (args.json, len(text.encode()),
                                                 digest(context)))
    else:
        print(text, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
