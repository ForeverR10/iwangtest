# CORE-001 — review notes

Product commit `d7c1b08` (branch `task/CORE-001`, base `main` = `c659a9b`).
102 tests, `dotnet build` clean with `TreatWarningsAsErrors`.

## 1. What was built

The first product code in this repository: a `net10.0` Core with one dependency,
Stateless 5.20.1 (Apache-2.0), and no WPF, network, file or clock access. A draft can be
driven and asserted entirely in memory, which is what the tests do — no Dota process, no
captured frames, no fixtures.

```
src/DotaBpAssistant.Core/          the Core
  Draft/                            model, machine, rulings
  Serialization/                    two documents and a version gate
tests/DotaBpAssistant.Core.Tests/   102 cases, xunit 2.9.3
DotaBpAssistant.slnx               one entry point for build and test
.gitignore                         + bin/ obj/ TestResults/
```

The state machine is four states and two triggers:

```
Round1 --Submit(guard: slot free, side has quota)--> Round1
Round1 --Reveal(guard: both sides at 2)--> Round2 --(2)--> Round3 --(1)--> Complete
```

`Complete` has no outgoing edge. Nothing decides that a draft ended because time passed.

## 2. Where each ruling is implemented

| Ruling | Code | Test |
|---|---|---|
| **Q1** corrections reach confirmed slots; confirmation untouched | `DraftSession.CorrectSlot` writes only `_overrides`; `Effective` derives confirmation from `_revealed`/observation, never from an override. `SlotOverride` has **no** confirmation field. | `OverrideTests.A_correction_on_a_confirmed_slot_keeps_it_confirmed`, `A_correction_does_not_change_confirmation` |
| **Q2** `Manual > QueueMarker > Inferred > Unknown` | `EffectivePosition()` tries the layers in order; `PositionSources.Priority()` encodes the order once | `PositionTests.Manual_beats_a_queue_marker`, `A_queue_marker_beats_an_inference`, `The_source_priority_is_the_documented_one` |
| **Q3** unknown pool permits a pick; availability is `Unknown` | `Submit` does not consult the pool state for permission; `CheckAvailability` returns three values; context emits `available: null` | `HeroPoolTests.A_pick_is_allowed_while_the_pool_is_unknown`, `An_unknown_pool_answers_unknown_rather_than_empty`, `Supplying_the_pool_later_re_answers_availability` |
| **Q4** no inferred position on your own slot | `SetPosition` throws `inferred_not_allowed_for_me`; `EffectivePosition` also skips it | `PositionTests.Your_own_slot_refuses_an_inference`, `Your_own_slot_stays_unknown_without_a_marker` |

Corrections work on **any** side and any slot. `Me` only affects display and Q4; it confers
no permission.

## 3. Stateless 5.20.1: the boundary, and three things the docs do not say

It owns stage transitions and stage-level guards. It does not own slots, quotas, availability,
positions or persistence — those raise `DraftRuleException` with the offending slot or hero
named, because "riot:3 already holds 2 of 2 picks in round 1" is a message a UI can show and
"transition not permitted" is not.

The probe findings are now regression tests:

1. `PermittedTriggersAsync` is a **property**, and it evaluates parameterised guards with
   **no argument**. `SubmitAllowed` therefore starts with `if (request is null) return true;`.
2. `OnUnhandledTrigger`'s `unmet` is **null** when the stage has no transition for that
   trigger at all. Reading `unmet.Count` there would replace "the draft is complete" with a
   `NullReferenceException`, so the detail string is computed defensively — and the test
   asserts the exception type, not just that something failed.
3. A parameterised trigger needs `SetTriggerParameters<TArg>` and `Fire(trigger, arg)`; the
   bare enum does not compile.

Consequence worth knowing: because the machine, not a pre-check, is the authority on
"the draft is over", `Submit` and `Reveal` deliberately skip their own completion check and
let the state machine refuse. One authority, one message.

## 4. Q2 compatibility with POC-DRAFT-001 (schema v1)

The four source tokens are **unchanged** (`manual`, `queue_marker`, `inferred`, `unknown`).
What changed is which one wins. That has three consequences, all documented in the Core
README:

- A v1 document **parses**. It cannot be **re-derived**: v1 stored only the final position,
  with no layers, so "who outranked whom" is unrecoverable. `RosterContext` is therefore
  read-only and there is no `context -> session` entry point. That is deliberate, not an
  omission: fabricating a layer would be worse than refusing.
- `DraftSnapshot` is a different shape (it stores both layers plus observations), so it is
  version 2 and a v1 snapshot is rejected with `unsupported_schema_version`. No
  "best-effort" reading — a half-restored draft keeps producing plausible wrong picks.
- No POC branch was touched, merged or reformatted.

## 5. Calls I made where the task book was silent

Listed so they can be challenged individually rather than discovered later.

1. **Explicit negatives outrank an unknown pool.** A banned hero answers `Unavailable` even
   when the pool is `Unknown`. Q3 says an unknown pool must not masquerade as available or
   unavailable; a ban is positive evidence, not an inference from absence. If you read Q3 as
   "unknown pool ⇒ always `Unknown`", `CheckAvailability` needs one reordering.
2. **Duplicate detection uses the effective hero.** Correcting a slot from A to B frees A and
   occupies B, because that is what the board now shows. The alternative — remembering every
   hero ever observed — would make a misread permanently block a hero.
3. **`SetPosition(Inferred)` on your own slot throws** instead of storing a value it would
   never use. Silent filtering would make "we recorded your guess" and "we dropped it" look
   identical from outside.
4. **`RevokeCorrection` with nothing to revoke throws** (`no_active_override`) rather than
   succeeding quietly.
5. **`Submit` writes `Tentative` even if vision had reported `Confirmed`.** A submitted pick is
   tentative by definition; the reveal is the confirmation authority. A vision-reported
   `Confirmed` survives until the pick is submitted, and is restored on `RevokeCorrection`
   only if vision still says so.
6. **`confirmed_heroes` in the context is effective, not raw.** If the user corrected a
   misread, downstream must see the corrected hero. The raw revealed hero stays in the
   snapshot (`revealed_hero`).
7. **`has_observation` exists** so "never observed" and "observed as not drawn" do not
   collapse; without it a snapshot round trip would lose the distinction.
8. **`schema_version = 2`,** not 1. The document is not DRAFT-001's v1: it adds the
   observation/correction split, `pool_state` and `is_overridden`.
9. **`CorrectSlot` does not validate hero uniqueness.** A user may need to record a board Core
   believes impossible (two of the same hero, a hero already taken). Core records facts; it
   does not overrule the person looking at the screen. Say the word if you want it strict.
10. **`OpenRoundQuota` at `Complete` reports the last round's quota (1),** and `Round` stays 3
    with `complete: true`. The alternative — 0/`null` — would make the context's `round` field
    change type after completion.

## 6. Test coverage, and what it does not cover

102 cases in ten groups: modes and families (including markers being refused in the three
non-ranked modes), the 2-2-1 flow and reveals, illegal transitions and stale round indices,
slot presence/confirmation, hero pool and three-valued availability, positions and the Q4
rule, corrections and revocation, snapshot round trips and document version gates, argument
boundaries, and the three Stateless behaviours.

Deliberately **not** covered, because it is not in this task: recommendations, capture,
recognition, persistence to disk, concurrency, and the RD flow the client actually uses
(see below).

## 7. Known limits

- **Random Draft is modelled as 2-2-1.** That is the product decision in §3.2. The client's
  real RD is a single shared pool with rotating single picks. The code follows the task book
  and the deviation is written down rather than silently "fixed".
- **No hero roster.** `HeroId` validates shape only; existence is the caller's business or an
  optional `IHeroCatalog`.
- **`PermittedTriggers` blocks on a task internally.** Fine for a UI question, not for a
  per-frame loop.
- **No thread safety.** One session, one thread.

## 8. Boundaries observed

No merge, no tag, no accepted label, no next task. `main` is still `c659a9b`; `task/REC-001-FIX-003`
is still `d764855`. No POC file was modified.

One thing to know about the working tree: `poc/POC-DATA-002-S0/testdata/*.json` (five files)
is untracked on disk, left over from the earlier DATA-002 task — it is not part of `main` and
not part of this commit. I left it exactly as found rather than deleting someone else's
evidence.
