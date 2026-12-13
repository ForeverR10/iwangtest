using DotaBpAssistant.Core.Serialization;

namespace DotaBpAssistant.Core.Draft;

/// <summary>
/// The two documents Core produces, and the one direction that is allowed.
/// </summary>
/// <remarks>
/// <c>session -&gt; roster context</c> is lossy by design (effective values only).
/// <c>session -&gt; snapshot -&gt; session</c> must be lossless. <c>context -&gt; session</c> is
/// deliberately not offered: a read model has no observation layer to restore from, and
/// pretending otherwise would fabricate data.
/// </remarks>
public sealed partial class DraftSession
{
    /// <summary>Builds the read model. Pure: no state change, no revision bump.</summary>
    public RosterContext BuildContext()
    {
        var sides = new List<SideContext>(2);

        foreach (var side in BothSides)
        {
            var slots = new List<SlotContext>(SlotId.SlotsPerSide);
            var confirmed = new List<string>();

            for (var i = 0; i < SlotId.SlotsPerSide; i++)
            {
                var state = Effective(new SlotId(side, i));
                slots.Add(new SlotContext
                {
                    Slot = i,
                    Presence = state.Presence,
                    HeroId = state.Hero?.Value,
                    SelectionConfirmation = state.Confirmation,
                    Position = state.Position.Position,
                    PositionSource = state.Position.Source,
                    PositionIsInference = state.Position.IsInference,
                    IsOverridden = state.IsOverridden,
                    IsMe = state.IsMe,
                });

                // Effective hero, not the raw revealed hero: if the user corrected a misread,
                // downstream consumers must see the corrected value.
                if (state.Confirmation == ConfirmationState.Confirmed && state.Hero is not null)
                    confirmed.Add(state.Hero.Value);
            }

            sides.Add(new SideContext { Side = side, Slots = slots, ConfirmedHeroes = confirmed });
        }

        return new RosterContext
        {
            SchemaVersion = DraftJson.SchemaVersion,
            Mode = _options.Mode,
            ModeFamily = Family,
            Phase = IsComplete ? DraftPhase.Complete : DraftPhase.Pick,
            Round = Round,
            RoundsTotal = DraftRounds.RoundsTotal,
            PicksPerSidePerRound = DraftRounds.PicksPerSidePerRound.ToArray(),
            OpenRoundPicksPerSide = OpenRoundQuota,
            Complete = IsComplete,
            PoolState = _pool.IsKnown ? HeroPoolState.Known : HeroPoolState.Unknown,
            Banned = _bannedList.Select(h => h.Value).ToArray(),
            Unavailable = _unavailableList.Select(h => h.Value).ToArray(),
            // null, not an empty list: "unknown" and "nothing available" are different facts.
            Available = _pool.IsKnown
                ? _pool.Heroes
                    .Where(h => CheckAvailability(h).Availability == HeroAvailability.Available)
                    .Select(h => h.Value)
                    .ToArray()
                : null,
            Sides = sides,
        };
    }

    /// <summary>Full-fidelity state for resuming later, including the observation layer.</summary>
    public DraftSnapshot ToSnapshot()
    {
        var slots = new List<SlotSnapshot>(SlotId.SlotsPerSide * 2);

        foreach (var slot in AllSlots())
        {
            _observed.TryGetValue(slot, out var observation);

            slots.Add(new SlotSnapshot
            {
                Side = slot.Side,
                Slot = slot.Index,
                HasObservation = observation is not null,
                Presence = observation?.Presence ?? PresenceState.NotDrawn,
                HeroId = observation?.Hero?.Value,
                Confirmation = observation?.Confirmation ?? ConfirmationState.Unknown,
                SubmittedRound = _submittedRound.TryGetValue(slot, out var round) ? round : null,
                SubmittedHero = _pickedHeroes.TryGetValue(slot, out var picked) ? picked.Value : null,
                Revealed = _revealed.Contains(slot),
                RevealedHero = _revealedHeroes.TryGetValue(slot, out var revealedHero) ? revealedHero.Value : null,
                Override = ToOverrideSnapshot(_overrides.GetValueOrDefault(slot)),
                LastRevoked = ToOverrideSnapshot(_lastRevoked.GetValueOrDefault(slot)),
                ManualPosition = _manualPositions.TryGetValue(slot, out var manual) ? manual : null,
                InferredPosition = _inferredPositions.TryGetValue(slot, out var inferred) ? inferred : null,
            });
        }

        return new DraftSnapshot
        {
            SchemaVersion = DraftJson.SchemaVersion,
            Mode = _options.Mode,
            Pool = new PoolSnapshot
            {
                State = _pool.IsKnown ? HeroPoolState.Known : HeroPoolState.Unknown,
                Heroes = _pool.Heroes.Select(h => h.Value).ToArray(),
            },
            Banned = _bannedList.Select(h => h.Value).ToArray(),
            Unavailable = _unavailableList.Select(h => h.Value).ToArray(),
            QueueMarkers = _markers.ToDictionary(pair => pair.Key.ToString(), pair => pair.Value),
            Me = _options.Me is SlotId me ? new SlotRef { Side = me.Side, Slot = me.Index } : null,
            Stage = _stage,
            Revision = _revision,
            Slots = slots,
        };
    }

    /// <summary>
    /// Rebuilds a session from a snapshot, refusing any document whose state is not a legal
    /// draft.
    /// </summary>
    /// <remarks>
    /// <para>
    /// Nothing is repaired and nothing is guessed. A snapshot that fails a check is rejected
    /// with <see cref="DraftDocumentException"/>, because a resumed draft that is quietly
    /// "fixed" would keep producing plausible but wrong picks.
    /// </para>
    /// <para>
    /// The checks run from the document's shape to the draft's history, each stage assuming
    /// the previous one: kind and version, then enums and ranges, then the ten slots, then
    /// what each slot says about itself, then whether the round structure could have been
    /// produced by playing 2-2-1. Only then is a session constructed.
    /// </para>
    /// </remarks>
    public static DraftSession Restore(DraftSnapshot snapshot)
    {
        if (snapshot is null) throw new ArgumentNullException(nameof(snapshot));

        RequireDocument(snapshot);

        var slots = ReadSlots(snapshot.Slots);
        var markers = ReadMarkers(snapshot.Mode, snapshot.QueueMarkers);
        var me = ReadMe(snapshot.Me);
        var pool = ReadPool(snapshot.Pool);

        ValidateSlots(slots, me);
        ValidateRounds(snapshot.Stage, slots);

        var options = new DraftOptions
        {
            Mode = snapshot.Mode,
            Pool = pool,
            Banned = ReadHeroes(snapshot.Banned, "banned"),
            Unavailable = ReadHeroes(snapshot.Unavailable, "unavailable"),
            QueueMarkers = markers,
            Me = me,
        };

        var session = new DraftSession(options, snapshot.Stage, snapshot.Revision);

        foreach (var slot in slots.Values)
        {
            if (slot.HasObservation)
                session._observed[slot.Id] = new SlotObservation(slot.Presence, slot.Hero, slot.Confirmation);

            if (slot.SubmittedHero is { } submitted) session._pickedHeroes[slot.Id] = submitted;
            if (slot.SubmittedRound is int round) session._submittedRound[slot.Id] = round;
            if (slot.Revealed) session._revealed.Add(slot.Id);
            if (slot.RevealedHero is { } revealed) session._revealedHeroes[slot.Id] = revealed;
            if (slot.Override is { } active) session._overrides[slot.Id] = active;
            if (slot.LastRevoked is { } revoked) session._lastRevoked[slot.Id] = revoked;
            if (slot.ManualPosition is LanePosition manual) session._manualPositions[slot.Id] = manual;
            if (slot.InferredPosition is LanePosition inferred) session._inferredPositions[slot.Id] = inferred;
        }

        return session;
    }

    // ------------------------------------------------------------------ restore: validation

    /// <summary>A snapshot slot after parsing: the same facts, with hero ids already checked.</summary>
    private sealed record ValidatedSlot(
        SlotId Id,
        bool HasObservation,
        PresenceState Presence,
        HeroId? Hero,
        ConfirmationState Confirmation,
        int? SubmittedRound,
        HeroId? SubmittedHero,
        bool Revealed,
        HeroId? RevealedHero,
        SlotOverride? Override,
        SlotOverride? LastRevoked,
        LanePosition? ManualPosition,
        LanePosition? InferredPosition);

    private static DraftDocumentException Invalid(string code, string message) => new(code, message);

    private static void RequireDocument(DraftSnapshot snapshot)
    {
        if (snapshot.Kind != DraftSnapshot.DocumentKind)
            throw Invalid("wrong_kind", $"expected kind '{DraftSnapshot.DocumentKind}', got '{snapshot.Kind}'");

        if (snapshot.SchemaVersion != DraftJson.SchemaVersion)
            throw Invalid(
                "unsupported_schema_version",
                $"the draft snapshot is schema_version {snapshot.SchemaVersion}; this build reads {DraftJson.SchemaVersion}");

        if (!Enum.IsDefined(snapshot.Mode))
            throw Invalid("invalid_mode", $"'{snapshot.Mode}' is not a draft mode");

        if (!Enum.IsDefined(snapshot.Stage))
            throw Invalid("invalid_stage", $"'{snapshot.Stage}' is not a draft stage");

        if (snapshot.Revision < 0)
            throw Invalid("invalid_revision", $"revision {snapshot.Revision} is negative");

        // A document this build writes always lists ten slots. Zero would otherwise pass as
        // "an empty draft", which is a different thing from a draft whose slots were lost.
        if (snapshot.Slots is null)
            throw Invalid("incomplete_slots", "the snapshot has no slot list at all");
    }

    private static Dictionary<SlotId, ValidatedSlot> ReadSlots(IReadOnlyList<SlotSnapshot>? list)
    {
        var map = new Dictionary<SlotId, ValidatedSlot>(SlotId.SlotsPerSide * 2);

        var entries = list ?? Array.Empty<SlotSnapshot>();
        for (var index = 0; index < entries.Count; index++)
        {
            var slot = entries[index];

            // A JSON array can carry null where an object was expected and the deserialiser
            // will hand it over as-is. This is a document this build never wrote, so it is a
            // document error — not a null reference two lines later.
            if (slot is null)
                throw Invalid(
                    "null_slot",
                    $"the snapshot's slot list has a null entry at position {index}; every entry must describe a slot");

            if (!Enum.IsDefined(slot.Side))
                throw Invalid("invalid_side", $"slot side '{slot.Side}' is not a side");

            if (slot.Slot is < 0 or >= SlotId.SlotsPerSide)
                throw Invalid("invalid_slot_index", $"slot index {slot.Slot} is outside 0..{SlotId.SlotsPerSide - 1}");

            var id = new SlotId(slot.Side, slot.Slot);
            if (map.ContainsKey(id))
                throw Invalid("duplicate_slot", $"{id} appears more than once in the snapshot");

            if (!Enum.IsDefined(slot.Presence))
                throw Invalid("invalid_presence", $"{id} has presence '{slot.Presence}'");

            if (!Enum.IsDefined(slot.Confirmation))
                throw Invalid("invalid_confirmation", $"{id} has confirmation '{slot.Confirmation}'");

            var hero = slot.HeroId is null ? null : ReadHero(slot.HeroId, $"{id} observation");
            var submittedHero = slot.SubmittedHero is null ? null : ReadHero(slot.SubmittedHero, $"{id} submitted hero");
            var revealedHero = slot.RevealedHero is null ? null : ReadHero(slot.RevealedHero, $"{id} revealed hero");

            map[id] = new ValidatedSlot(
                id,
                slot.HasObservation,
                slot.Presence,
                hero,
                slot.Confirmation,
                slot.SubmittedRound,
                submittedHero,
                slot.Revealed,
                revealedHero,
                RestoreOverride(id, slot.Override, expectedRevoked: false),
                RestoreOverride(id, slot.LastRevoked, expectedRevoked: true),
                ReadStoredPosition(slot.ManualPosition, id, "manual"),
                ReadStoredPosition(slot.InferredPosition, id, "inferred"));
        }

        var expected = SlotId.SlotsPerSide * 2;
        if (map.Count != expected)
            throw Invalid(
                "incomplete_slots",
                $"the snapshot describes {map.Count} slots; a draft has {expected} (5 per side, no duplicates)");

        return map;
    }

    private static void ValidateSlots(Dictionary<SlotId, ValidatedSlot> slots, SlotId? me)
    {
        foreach (var slot in slots.Values)
        {
            var id = slot.Id;

            // `has_observation` is the difference between "read as empty" and "never read".
            // A document that claims no reading but supplies presence, a hero or a
            // confirmation is trying to have it both ways.
            if (!slot.HasObservation)
            {
                if (slot.Presence != PresenceState.NotDrawn || slot.Hero is not null
                    || slot.Confirmation != ConfirmationState.Unknown)
                    throw Invalid(
                        "inconsistent_slot",
                        $"{id} has no observation, so it cannot carry presence '{slot.Presence}', a hero, or confirmation '{slot.Confirmation}'");
            }
            else if (slot.Hero is not null && slot.Presence != PresenceState.Occupied)
            {
                throw Invalid("inconsistent_slot", $"{id} carries a hero in a slot read as {slot.Presence}");
            }

            if (slot.SubmittedRound is int round)
            {
                if (round is < 1 or > DraftRounds.RoundsTotal)
                    throw Invalid("invalid_submitted_round", $"{id} was submitted in round {round}; rounds are 1..{DraftRounds.RoundsTotal}");

                if (slot.SubmittedHero is null)
                    throw Invalid("inconsistent_slot", $"{id} has a submitted round but no submitted hero");
            }
            else if (slot.SubmittedHero is not null)
            {
                throw Invalid("inconsistent_slot", $"{id} carries a submitted hero but no submitted round");
            }

            if (slot.Revealed)
            {
                if (slot.SubmittedRound is null)
                    throw Invalid("inconsistent_slot", $"{id} is marked revealed but has no submitted round");

                if (slot.RevealedHero is null)
                    throw Invalid("inconsistent_slot", $"{id} is revealed but names no hero");

                // Reveal copies the pick record, so the two can never disagree. A document
                // where they do was not produced by this machine.
                if (!slot.RevealedHero.Equals(slot.SubmittedHero))
                    throw Invalid(
                        "inconsistent_slot",
                        $"{id} was revealed with {slot.RevealedHero.Value} but its pick record says {slot.SubmittedHero!.Value}");
            }
            else if (slot.RevealedHero is not null)
            {
                throw Invalid("inconsistent_slot", $"{id} names a revealed hero but is not revealed");
            }

            ValidateOverride(id, slot.Override, expectedRevoked: false);
            ValidateOverride(id, slot.LastRevoked, expectedRevoked: true);

            if (slot.InferredPosition is not null && me is SlotId mine && mine.Equals(id))
                throw Invalid(
                    "inferred_not_allowed_for_me",
                    $"{id} is your own slot; a snapshot cannot put an inference there (Q4)");
        }
    }

    /// <summary>
    /// The only thing left to check once <see cref="RestoreOverride"/> has built the object:
    /// which of the two correction fields it came from.
    /// </summary>
    private static void ValidateOverride(SlotId id, SlotOverride? over, bool expectedRevoked)
    {
        if (over is null) return;

        if (over.Revoked != expectedRevoked)
            throw Invalid(
                "inconsistent_slot",
                expectedRevoked
                    ? $"{id} has an active correction in the 'last revoked' field"
                    : $"{id} has a revoked correction in the active correction field");
    }

    /// <summary>
    /// The 2-2-1 history check: a snapshot may only describe a draft that could have been
    /// played, not one that skipped a round or bought extra picks.
    /// </summary>
    private static void ValidateRounds(DraftStage stage, Dictionary<SlotId, ValidatedSlot> slots)
    {
        var current = DraftRounds.RoundNumber(stage);
        var complete = stage == DraftStage.Complete;

        foreach (var slot in slots.Values)
        {
            if (slot.SubmittedRound is int round && round > current)
                throw Invalid(
                    "round_out_of_order",
                    $"{slot.Id} is submitted for round {round} while the draft is in round {current}");
        }

        foreach (var side in BothSides)
        {
            for (var round = 1; round <= DraftRounds.RoundsTotal; round++)
            {
                var quota = DraftRounds.QuotaOfRound(round);
                var closed = round < current || (complete && round == current);

                var picks = slots.Values
                    .Where(s => s.Id.Side == side && s.SubmittedRound == round)
                    .ToList();

                if (closed && picks.Count != quota)
                    throw Invalid(
                        "round_history_inconsistent",
                        $"round {round} is closed, so {side.ToWire()} must hold {quota} picks in it, not {picks.Count}");

                if (!closed && picks.Count > quota)
                    throw Invalid(
                        "round_history_inconsistent",
                        $"{side.ToWire()} holds {picks.Count} picks in round {round}; the quota is {quota}");

                var revealed = picks.Count(s => s.Revealed);
                if (closed && revealed != picks.Count)
                    throw Invalid(
                        "round_history_inconsistent",
                        $"round {round} is closed, so all {picks.Count} of its {side.ToWire()} picks must be revealed, not {revealed}");

                if (!closed && revealed > 0)
                    throw Invalid(
                        "round_history_inconsistent",
                        $"round {round} is still open, but {revealed} of its {side.ToWire()} picks are already revealed");
            }
        }
    }

    private static Dictionary<SlotId, LanePosition> ReadMarkers(
        DraftMode mode, IReadOnlyDictionary<string, LanePosition>? markers)
    {
        var map = new Dictionary<SlotId, LanePosition>();
        if (markers is null) return map;

        foreach (var (key, position) in markers)
        {
            SlotId id;
            try
            {
                id = SlotId.Parse(key);
            }
            catch (Exception error) when (error is FormatException or ArgumentOutOfRangeException)
            {
                throw Invalid("invalid_marker", $"queue marker key '{key}' is not a slot: {error.Message}");
            }

            if (!Enum.IsDefined(position) || position == LanePosition.Unknown)
                throw Invalid("invalid_position", $"the queue marker for '{key}' is '{position}'; a marker needs a real position");

            if (!map.TryAdd(id, position))
                throw Invalid("duplicate_slot", $"two queue markers for {id}");
        }

        // The constructor would refuse this too, but a document error should read as a
        // document error rather than as a bad argument to a constructor.
        if (map.Count > 0 && !DraftModes.HasQueueMarkers(mode))
            throw Invalid("markers_not_allowed", $"{mode} has no queue position markers, but the snapshot carries {map.Count}");

        return map;
    }

    private static LanePosition? ReadStoredPosition(LanePosition? position, SlotId id, string layer)
    {
        if (position is not LanePosition value) return null;

        // `Unknown` is how a layer is cleared, so it is never stored. A snapshot that stores
        // it cannot be told apart from one where the caller forgot to null it out.
        if (!Enum.IsDefined(value) || value == LanePosition.Unknown)
            throw Invalid("invalid_position", $"{id} has '{value}' as its {layer} position");

        return value;
    }

    private static SlotId? ReadMe(SlotRef? me)
    {
        if (me is null) return null;

        if (!Enum.IsDefined(me.Side))
            throw Invalid("invalid_side", $"the 'me' slot has side '{me.Side}'");

        if (me.Slot is < 0 or >= SlotId.SlotsPerSide)
            throw Invalid("invalid_slot_index", $"the 'me' slot has index {me.Slot}, outside 0..{SlotId.SlotsPerSide - 1}");

        return new SlotId(me.Side, me.Slot);
    }

    private static HeroPool ReadPool(PoolSnapshot? pool)
    {
        if (pool is null) return HeroPool.Unknown;

        if (!Enum.IsDefined(pool.State))
            throw Invalid("invalid_pool_state", $"pool state '{pool.State}' is not a pool state");

        if (pool.State == HeroPoolState.Unknown)
        {
            if (pool.Heroes is { Count: > 0 })
                throw Invalid("inconsistent_pool", $"the pool is unknown but lists {pool.Heroes.Count} heroes");

            return HeroPool.Unknown;
        }

        return HeroPool.Known(ReadHeroes(pool.Heroes, "pool"));
    }

    private static HeroId[] ReadHeroes(IReadOnlyList<string>? heroes, string what)
        => (heroes ?? Array.Empty<string>()).Select(hero => ReadHero(hero, what)).ToArray();

    private static HeroId ReadHero(string? text, string what)
    {
        try
        {
            return HeroId.Parse(text);
        }
        catch (Exception error) when (error is FormatException or ArgumentNullException)
        {
            throw Invalid("invalid_hero_id", $"{what}: {error.Message}");
        }
    }

    private static OverrideSnapshot? ToOverrideSnapshot(SlotOverride? over) => over is null
        ? null
        : new OverrideSnapshot
        {
            Presence = over.Presence,
            HeroId = over.Hero?.Value,
            ObservedPresenceBefore = over.ObservedPresenceBefore,
            ObservedHeroBefore = over.ObservedHeroBefore?.Value,
            Source = over.Source,
            Revision = over.Revision,
            RecordedAt = over.RecordedAt,
            Revoked = over.Revoked,
        };

    /// <summary>
    /// Validates a correction snapshot before building the domain object, so a bad document
    /// is reported as a bad document rather than as an argument to a constructor.
    /// </summary>
    private static SlotOverride? RestoreOverride(SlotId target, OverrideSnapshot? snapshot, bool expectedRevoked)
    {
        if (snapshot is null) return null;

        if (!string.Equals(snapshot.Source, SlotOverride.ManualSource, StringComparison.Ordinal))
            throw Invalid(
                "invalid_override_source",
                $"{target} has a correction from source '{snapshot.Source}'; only '{SlotOverride.ManualSource}' exists");

        if (!Enum.IsDefined(snapshot.Presence) || !Enum.IsDefined(snapshot.ObservedPresenceBefore))
            throw Invalid("invalid_presence", $"{target} has a correction with an undefined presence state");

        if (snapshot.Revision < 1)
            throw Invalid("invalid_override_revision", $"{target} has a correction with revision {snapshot.Revision}; revisions start at 1");

        if (snapshot.HeroId is not null && snapshot.Presence != PresenceState.Occupied)
            throw Invalid("inconsistent_slot", $"{target} has a correction putting a hero in a {snapshot.Presence} slot");

        if (snapshot.ObservedHeroBefore is not null && snapshot.ObservedPresenceBefore != PresenceState.Occupied)
            throw Invalid(
                "inconsistent_slot",
                $"{target} has a correction whose 'before' hero sits in a {snapshot.ObservedPresenceBefore} slot");

        if (snapshot.Revoked != expectedRevoked)
            throw Invalid(
                "inconsistent_slot",
                expectedRevoked
                    ? $"{target} has an active correction in the 'last revoked' field"
                    : $"{target} has a revoked correction in the active correction field");

        return new SlotOverride(
            target,
            snapshot.ObservedPresenceBefore,
            snapshot.ObservedHeroBefore is null ? null : ReadHero(snapshot.ObservedHeroBefore, $"{target} correction 'before' hero"),
            snapshot.Presence,
            snapshot.HeroId is null ? null : ReadHero(snapshot.HeroId, $"{target} correction hero"),
            snapshot.Revision,
            snapshot.RecordedAt) { Revoked = snapshot.Revoked };
    }
}
