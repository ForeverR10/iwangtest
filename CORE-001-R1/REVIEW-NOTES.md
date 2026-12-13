# CORE-001-R1 — review notes

## 0. What the review said, and whether it was right

Both P1 findings were real, and I can state the failure precisely now that the code has been
changed around them.

**P1-1 — `Submit` collided with its own observation.** `Submit` called
`CheckAvailability(hero)`, which called `IsPicked(hero)`, which walked all ten slots
including the one being submitted, comparing against *effective* heroes. So
`Observe(radiant:0, Axe)` followed by `Submit(radiant:0, Axe)` threw
`hero_unavailable: already_picked` — the exact "vision sees it, then Core registers the pick"
order that the pipeline depends on. Independently, `Submit` ended with
`_observed[slot] = new SlotObservation(Occupied, hero, Tentative)`, which overwrote the
observation layer wholesale; a `Confirmed` reported by vision was silently downgraded.

**P1-2 — `Restore` was a field check, not a state check.** It verified kind, version,
duplicate slots, "hero without observation", "revealed without submitted round". It did not
look at `Stage` against the picks at all, so `Stage = Round3` with ten empty slots restored
cleanly; from there one pick a side reveals and the draft is `Complete`, with 2-2-1 skipped
entirely. `Stage = (DraftStage)9` and `Revision = -1` were accepted just as quietly.

The review's instruction was explicit: do not paper over the first one by excluding the
target slot from the scan. That instruction was right, because excluding the slot alone
leaves two of the three defects in place — the observation layer would still be written by
`Submit`, and `Reveal` would still take its hero from the reading.

## 1. How the two layers are separated now

A pick is its own state, not a write into the observation:

| | `Observe` | `Submit` |
|---|---|---|
| writes | `_observed[slot]` | `_pickedHeroes[slot]`, `_submittedRound[slot]` |
| reads at `Reveal` | never | `_revealedHeroes[slot] = _pickedHeroes[slot]` |
| affects rounds/quotas | no | yes |

`Effective(slot)` precedence: **manual correction > revealed > registered pick > latest
reading**. Presence: **manual > registered pick ⇒ Occupied > reading > NotDrawn**.
Confirmation: revealed ⇒ `Confirmed`; else a reading that says `Confirmed` is kept; else a
registered pick ⇒ `Tentative`; else the reading's own value; else `Unknown`.

`CheckAvailability(hero, forSlot)` now takes the slot the question is being asked for and
leaves **only that slot** out of the duplicate scan. Every other slot still counts, and it
counts whether the hero got there by a pick or by a reading, because two heroes with the same
name on one board is a contradiction regardless of how Core learned about it.

`ObservationOf(slot)` is new and public: the raw reading stays readable, so "the pick wins"
does not mean "the reading is hidden". `A_later_reading_does_not_override_a_registered_pick`
asserts both values at once.

## 2. How `Restore` validates now

The document is treated as untrusted input and checked in five stages before any domain
object is constructed: shape (kind, version, mode, stage, revision, slot list present) →
enums and ranges per slot → exactly ten slots, no duplicates → each slot's self-consistency →
whether the round history could have been played. Refusal is a `DraftDocumentException` with
a stable code; nothing is repaired, defaulted or guessed. The full code table is in the Core
README (`files/src/DotaBpAssistant.Core/README.md`, section 快照恢复的校验), and
`SnapshotValidationTests` has one case per code.

The round rule, stated once: **a closed round holds exactly its quota, all revealed; an open
round holds at most its quota, none revealed; no pick exists for a round that has not
started.** "Closed" means "before the current stage", plus round 3 when the stage is
`Complete`. That single rule covers the reviewer's example (Round3 with no history), Round2
with Round1 unfinished, over-quota sides and partially revealed closed rounds.

`A_completed_draft_round_trips_unchanged` is the counterweight: a completed draft must
restore to a byte-identical context, so the validator cannot be quietly over-strict.

## 3. P2 items

- `HeroPool.Heroes`, `DraftSession.Banned`, `DraftSession.Unavailable` and
  `DraftRounds.PicksPerSidePerRound` now return `ReadOnlyCollection<T>` wrappers. Casting to
  `T[]` throws `InvalidCastException`; `IList<T>.Add` throws `NotSupportedException`.
  `ImmutabilityTests` asserts both, for each collection.
- `QueueMarkers` now rejects any undefined `LanePosition`, not just `Unknown`.
- Added, not asked for: the JSON reader is configured with `allowIntegerValues: false`. By
  default `"stage": 9` deserializes into an undefined enum member and the failure surfaces
  much later inside a domain type. It now stops at the reader as `malformed_json`.

## 4. Decisions the review did not make (challenge these individually)

1. **A registered pick outranks a later reading** (before reveal). The alternative — reading
   wins — has two bad consequences: the displayed hero changes at `Reveal`, when the
   confirmed value takes over from the reading, and a single misread permanently hides a pick
   Core was explicitly told about. The reading is not discarded, only outranked.
2. **The duplicate check counts other slots' readings, not just their picks.** A misread on
   *another* slot can therefore block a legitimate pick. I chose the conservative side; the
   way out is `CorrectSlot` on the misread slot, which
   `A_hero_seen_on_another_slot_is_still_refused` demonstrates. If you would rather have
   picks-only duplicate detection, it is a one-line change in `IsTakenByAnotherSlot`.
3. **`Restore` does not check whether two slots hold the same hero.** This follows the
   already-accepted decision that `CorrectSlot` records facts instead of overruling the person
   looking at the screen: if a user may record an "impossible" board, a snapshot of that board
   must be restorable. The validator checks unconditional rules only.
4. **A reading that says `Unknown` becomes `Tentative` once a pick is registered.** A
   submitted pick is tentative by definition; reporting `Unknown` would understate it. A
   reading that says `Confirmed` is never downgraded — that is the review's requirement 3.
5. **`Submit` in the `Complete` stage still does not consult availability.** The state machine
   refuses the trigger first and its message names the reason. Checking availability first
   would replace "the draft is complete" with "this hero was already picked", which is a worse
   error message for the same refusal.

## 5. Schema version 2 → 3

Version 2 stored a pick's hero only inside the observation layer, because that is where
`Submit` put it. There is therefore no way to restore a v2 document faithfully: the pick
record cannot be reconstructed from a reading that has since changed. v2 is refused as
`unsupported_schema_version`. It was never accepted, has no consumers, and this task is
pre-acceptance, so a new version is cheaper than a compatibility shim that would have to
guess.

## 6. Test coverage

| | before | after |
|---|---|---|
| total cases | 102 | **143** |
| `PickRecordTests` | — | 11 |
| `SnapshotValidationTests` | — | 23 |
| `ImmutabilityTests` | — | 6 |
| `SerializationTests` | 10 | 14 (version assertions follow the constant; one new case refuses v2) |

The 102 earlier cases are unchanged in what they assert. Nothing was deleted or loosened to
make the new ones fit; the two edits in `SerializationTests` only stop hard-coding "2".

`negative-output.txt` is the negative test of the suite itself — three mutations, each
restored afterwards:

| mutation | red tests |
|---|---|
| duplicate check stops exempting the target slot | 3 (`PickRecordTests`) |
| `ValidateRounds` removed from `Restore` | 5 (`SnapshotValidationTests`) |
| `Reveal` takes the latest reading again | 5 (1 `PickRecordTests`, 2 `SerializationTests`, 2 `SnapshotValidationTests`) |

## 7. Still not done, on purpose

- **State graph export** is still not implemented. `UmlDotGraph.Format(sm.GetInfo())` works in
  a probe, but the state machine is documented as an ASCII diagram in the README. The review
  called this non-blocking; say the word and it is three lines.
- RD is still modelled as 2-2-1 per the task book, with the deviation written down.
- No persistence, no thread safety, no recommendation, no capture. All out of scope and
  unchanged.

## 8. Boundaries

No merge, no tag, no `accepted` label, no next task. `main` is still `c659a9b`;
`task/REC-001-FIX-003` is still `d764855`. The untracked `poc/POC-DATA-002-S0/` leftover is
still exactly as found. `CORE-001/` in the mirror was not rewritten, because it is the
artifact the review actually read.
