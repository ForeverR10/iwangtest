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
    /// Rebuilds a session from a snapshot. Validates the document before using any of it, and
    /// refuses documents whose slots contradict themselves.
    /// </summary>
    public static DraftSession Restore(DraftSnapshot snapshot)
    {
        if (snapshot is null) throw new ArgumentNullException(nameof(snapshot));

        if (snapshot.Kind != DraftSnapshot.DocumentKind)
            throw new DraftDocumentException(
                "wrong_kind", $"expected kind '{DraftSnapshot.DocumentKind}', got '{snapshot.Kind}'");

        if (snapshot.SchemaVersion != DraftJson.SchemaVersion)
            throw new DraftDocumentException(
                "unsupported_schema_version",
                $"the draft snapshot is schema_version {snapshot.SchemaVersion}; this build reads {DraftJson.SchemaVersion}");

        var markers = new Dictionary<SlotId, LanePosition>();
        foreach (var (key, position) in snapshot.QueueMarkers ?? new Dictionary<string, LanePosition>())
            markers[SlotId.Parse(key)] = position;

        var options = new DraftOptions
        {
            Mode = snapshot.Mode,
            Pool = snapshot.Pool is { State: HeroPoolState.Known } known
                ? HeroPool.Known((known.Heroes ?? Array.Empty<string>()).Select(HeroId.Parse))
                : HeroPool.Unknown,
            Banned = (snapshot.Banned ?? Array.Empty<string>()).Select(HeroId.Parse).ToArray(),
            Unavailable = (snapshot.Unavailable ?? Array.Empty<string>()).Select(HeroId.Parse).ToArray(),
            QueueMarkers = markers,
            Me = snapshot.Me is SlotRef me ? new SlotId(me.Side, me.Slot) : null,
        };

        var session = new DraftSession(options, snapshot.Stage, snapshot.Revision);
        var seen = new HashSet<SlotId>();

        foreach (var slot in snapshot.Slots ?? Array.Empty<SlotSnapshot>())
        {
            var id = new SlotId(slot.Side, slot.Slot);
            if (!seen.Add(id))
                throw new DraftDocumentException("duplicate_slot", $"{id} appears more than once in the snapshot");

            if (!slot.HasObservation && slot.HeroId is not null)
                throw new DraftDocumentException(
                    "inconsistent_slot", $"{id} carries a hero but no observation to hold it");

            if (slot.Revealed && slot.SubmittedRound is null)
                throw new DraftDocumentException(
                    "inconsistent_slot", $"{id} is marked revealed but has no submitted round");

            if (slot.HasObservation)
            {
                session._observed[id] = new SlotObservation(
                    slot.Presence,
                    slot.HeroId is null ? null : HeroId.Parse(slot.HeroId),
                    slot.Confirmation);
            }

            if (slot.SubmittedRound is int round)
                session._submittedRound[id] = round;
            if (slot.Revealed)
                session._revealed.Add(id);
            if (slot.RevealedHero is not null)
                session._revealedHeroes[id] = HeroId.Parse(slot.RevealedHero);
            if (RestoreOverride(id, slot.Override) is { } active)
                session._overrides[id] = active;
            if (RestoreOverride(id, slot.LastRevoked) is { } revoked)
                session._lastRevoked[id] = revoked;
            if (slot.ManualPosition is LanePosition manual)
                session._manualPositions[id] = manual;
            if (slot.InferredPosition is LanePosition inferred)
                session._inferredPositions[id] = inferred;
        }

        return session;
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

    private static SlotOverride? RestoreOverride(SlotId target, OverrideSnapshot? snapshot) => snapshot is null
        ? null
        : new SlotOverride(
            target,
            snapshot.ObservedPresenceBefore,
            snapshot.ObservedHeroBefore is null ? null : HeroId.Parse(snapshot.ObservedHeroBefore),
            snapshot.Presence,
            snapshot.HeroId is null ? null : HeroId.Parse(snapshot.HeroId),
            snapshot.Revision,
            snapshot.RecordedAt) { Revoked = snapshot.Revoked };
}
