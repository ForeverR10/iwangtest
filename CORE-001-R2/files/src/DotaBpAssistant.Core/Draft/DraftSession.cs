using Stateless;

namespace DotaBpAssistant.Core.Draft;

/// <summary>
/// One draft in progress. The only mutable object in Core.
/// </summary>
/// <remarks>
/// <para>
/// Mutating methods either change state or throw <see cref="DraftRuleException"/>; nothing
/// is silently ignored. Read everything through <see cref="Effective(SlotId)"/> — the
/// precedence rules live in exactly one function.
/// </para>
/// <para>
/// Core does not read the clock, the disk, the network, or the game. Times and pools arrive
/// as arguments.
/// </para>
/// </remarks>
public sealed partial class DraftSession
{
    private static readonly Side[] BothSides = { Side.Radiant, Side.Dire };

    private readonly DraftOptions _options;
    private readonly HeroId[] _bannedList;
    private readonly HeroId[] _unavailableList;
    private readonly IReadOnlyCollection<HeroId> _bannedView;
    private readonly IReadOnlyCollection<HeroId> _unavailableView;
    private readonly HashSet<HeroId> _banned;
    private readonly HashSet<HeroId> _unavailable;
    private readonly Dictionary<SlotId, LanePosition> _markers;

    /// <summary>Latest automatic reading per slot. Replaced wholesale, never mutated.</summary>
    private readonly Dictionary<SlotId, SlotObservation> _observed = new();

    /// <summary>
    /// The hero each slot's pick registered. This is a record of what Core was told, not a
    /// reading of the board, and the two are kept apart: <see cref="Submit"/> writes here and
    /// nowhere else, so a reading can never be overwritten by a pick event (or vice versa).
    /// </summary>
    private readonly Dictionary<SlotId, HeroId> _pickedHeroes = new();

    /// <summary>Which round each slot's pick was submitted in. A slot appears at most once.</summary>
    private readonly Dictionary<SlotId, int> _submittedRound = new();

    /// <summary>Slots the draft has revealed. Confirmation comes from here, nowhere else.</summary>
    private readonly HashSet<SlotId> _revealed = new();

    /// <summary>The hero that was on the board when the slot was revealed.</summary>
    private readonly Dictionary<SlotId, HeroId> _revealedHeroes = new();

    private readonly Dictionary<SlotId, SlotOverride> _overrides = new();
    private readonly Dictionary<SlotId, SlotOverride> _lastRevoked = new();
    private readonly Dictionary<SlotId, LanePosition> _manualPositions = new();
    private readonly Dictionary<SlotId, LanePosition> _inferredPositions = new();

    private readonly StateMachine<DraftStage, DraftTrigger> _machine;

    /// <summary>
    /// The submit trigger carries the pick. Stateless 5.20 requires a parameterised trigger
    /// object; firing the bare enum does not compile, which is a useful nudge towards giving
    /// the guard something to judge.
    /// </summary>
    private readonly StateMachine<DraftStage, DraftTrigger>.TriggerWithParameters<PickRequest> _submitTrigger;

    private DraftStage _stage;
    private HeroPool _pool;
    private long _revision;

    private DraftSession(DraftOptions options, DraftStage stage, long revision)
    {
        _options = options ?? throw new ArgumentNullException(nameof(options));

        if (!Enum.IsDefined(options.Mode))
            throw new ArgumentOutOfRangeException(nameof(options), options.Mode, "unknown draft mode");

        _pool = options.Pool ?? throw new ArgumentNullException(nameof(options), "Pool must not be null");

        // Copied, sorted and kept as arrays: the session must not be affected by a caller
        // mutating the collection it passed in, and a reader must not be able to mutate the
        // session through the property it gets back. The properties expose read-only
        // wrappers, not the arrays, so `(HeroId[])session.Banned` throws instead of writing
        // into live state.
        _bannedList = (options.Banned ?? Array.Empty<HeroId>())
            .Distinct().OrderBy(h => h.Value, StringComparer.Ordinal).ToArray();
        _unavailableList = (options.Unavailable ?? Array.Empty<HeroId>())
            .Distinct().OrderBy(h => h.Value, StringComparer.Ordinal).ToArray();
        _bannedView = Array.AsReadOnly(_bannedList);
        _unavailableView = Array.AsReadOnly(_unavailableList);
        _banned = new HashSet<HeroId>(_bannedList);
        _unavailable = new HashSet<HeroId>(_unavailableList);
        _markers = new Dictionary<SlotId, LanePosition>();

        if (options.QueueMarkers is not null)
        {
            foreach (var (slot, position) in options.QueueMarkers)
            {
                if (!Enum.IsDefined(position))
                    throw new ArgumentOutOfRangeException(
                        nameof(options), position, $"{slot} has a queue marker with an undefined position");

                if (position == LanePosition.Unknown)
                    throw new DraftRuleException("marker_without_position", $"{slot} has a queue marker with no position");

                _markers[slot] = position;
            }
        }

        // A mode without declared positions cannot carry them. Accepting the dictionary and
        // ignoring it would make "the marker was applied" and "the marker was dropped" look
        // identical from the outside.
        if (_markers.Count > 0 && !DraftModes.HasQueueMarkers(options.Mode))
        {
            throw new DraftRuleException(
                "markers_not_allowed",
                $"{options.Mode} has no queue position markers, but {_markers.Count} were supplied");
        }

        _stage = stage;
        _revision = revision;

        _machine = new StateMachine<DraftStage, DraftTrigger>(() => _stage, s => _stage = s);
        _submitTrigger = _machine.SetTriggerParameters<PickRequest>(DraftTrigger.Submit);

        // Three-argument handler: `unmet` is null when the stage has no transition for the
        // trigger at all (Stateless 5.20 does that), so a bare unmet.Count would replace the
        // domain error with a NullReferenceException. Guarding here is what keeps "the draft
        // is over" readable.
        _machine.OnUnhandledTrigger((stageNow, trigger, unmet) =>
        {
            // `unmet` is null when the stage has no transition for this trigger at all
            // (Stateless 5.20 does that). Reading unmet.Count without a guard would turn
            // "the draft is over" into a NullReferenceException, so the detail is computed
            // for its own sake before the stage decides the message.
            var detail = unmet is { Count: > 0 }
                ? "unmet: " + string.Join("; ", unmet)
                : "no transition is defined";

            if (stageNow == DraftStage.Complete)
                throw new DraftRuleException(
                    "draft_complete", $"{trigger} is not accepted: the draft is complete");

            throw new DraftRuleException(
                "illegal_transition", $"{trigger} is not accepted in {stageNow} ({detail})");
        });

        ConfigureRound(DraftStage.Round1, DraftStage.Round2, DraftRounds.QuotaOfRound(1));
        ConfigureRound(DraftStage.Round2, DraftStage.Round3, DraftRounds.QuotaOfRound(2));
        ConfigureRound(DraftStage.Round3, DraftStage.Complete, DraftRounds.QuotaOfRound(3));
    }

    public static DraftSession Start(DraftOptions options) => new(options, DraftStage.Round1, 0);

    // ------------------------------------------------------------------ shape

    public DraftMode Mode => _options.Mode;

    public DraftFamily Family => DraftModes.FamilyOf(_options.Mode);

    public DraftStage Stage => _stage;

    /// <summary>The open round, 1..3. After completion this stays at 3, with <see cref="IsComplete"/> true.</summary>
    public int Round => DraftRounds.RoundNumber(_stage);

    public bool IsComplete => _stage == DraftStage.Complete;

    /// <summary>Picks each side must hold to close the open round.</summary>
    public int OpenRoundQuota => DraftRounds.QuotaOfRound(Round);

    public long Revision => _revision;

    public HeroPool Pool => _pool;

    public SlotId? Me => _options.Me;

    public IReadOnlyCollection<HeroId> Banned => _bannedView;

    public IReadOnlyCollection<HeroId> Unavailable => _unavailableView;

    /// <summary>
    /// What the state machine would accept right now. Reading this exercises the guards,
    /// including the library's null-argument probe of parameterised guards.
    /// </summary>
    public IReadOnlyCollection<DraftTrigger> PermittedTriggers =>
        _machine.PermittedTriggersAsync.GetAwaiter().GetResult().ToArray();

    public bool HasActiveOverride(SlotId slot) => _overrides.ContainsKey(slot);

    /// <summary>The most recent correction for a slot, revoked or not. Null if never corrected.</summary>
    public SlotOverride? LastOverride(SlotId slot)
        => _overrides.TryGetValue(slot, out var active) ? active
            : _lastRevoked.TryGetValue(slot, out var revoked) ? revoked
            : null;

    // ------------------------------------------------------------------ reads

    /// <summary>
    /// The effective state of a slot, computed from three layers.
    /// </summary>
    /// <remarks>
    /// <para>
    /// Hero value: manual correction, else the revealed pick, else the registered pick, else
    /// the latest observation. The registered pick outranks the reading because a pick is a
    /// commitment Core was told about and a reading is a hypothesis about a screen; putting
    /// the reading first would also make the displayed hero jump at reveal, when the
    /// confirmed value takes over.
    /// </para>
    /// <para>
    /// Presence: manual correction, else Occupied if a pick is registered, else the reading,
    /// else NotDrawn. A registered pick cannot be hidden by a stale "slot was empty" frame.
    /// </para>
    /// <para>
    /// Confirmation is bound to a hero, never to a slot. It is only ever reported for the
    /// hero the evidence actually named: a reading that says Confirmed confers that state on
    /// the hero it saw, so a pick record for a <em>different</em> hero does not inherit it.
    /// Without that rule, "vision saw Bane locked" would be reported as "Axe is confirmed",
    /// and the confirmed list downstream would name the wrong hero.
    /// </para>
    /// <para>
    /// In order: no effective hero means nothing to confirm (Unknown); a reveal confirms
    /// (see below); a manual correction carries the seat's standing confirmation over to the
    /// hero it names; a reading that says Confirmed confers it when it names the effective
    /// hero; a registered pick is Tentative; otherwise the reading's own value, which is
    /// about the hero being reported.
    /// </para>
    /// <para>
    /// Two deliberate asymmetries. A reveal stays Confirmed through a correction, and a
    /// correction carries the confirmation it replaced: both are Q1 — a correction decides
    /// <em>which hero</em> occupies the seat and never re-decides whether the seat's contents
    /// are settled, and the user is the authority on their own board. An automatic reading
    /// gets no such authority, so its Confirmed never transfers to another hero. The raw
    /// reading is still available through <see cref="ObservationOf"/> — nothing is hidden,
    /// the pick record simply wins.
    /// </para>
    /// Position: manual, else queue marker, else inference — and never an inference for
    /// your own slot.
    /// </remarks>
    public EffectiveSlot Effective(SlotId slot)
    {
        _observed.TryGetValue(slot, out var observed);
        _overrides.TryGetValue(slot, out var over);
        var picked = _pickedHeroes.TryGetValue(slot, out var registeredHero);

        PresenceState presence;
        if (over is not null) presence = over.Presence;
        else if (picked) presence = PresenceState.Occupied;
        else if (observed is not null) presence = observed.Presence;
        else presence = PresenceState.NotDrawn;

        HeroId? hero;
        if (over is not null)
            hero = over.Hero;
        else if (_revealedHeroes.TryGetValue(slot, out var revealedHero))
            hero = revealedHero;
        else if (picked)
            hero = registeredHero;
        else
            hero = observed?.Hero;

        ConfirmationState confirmation;
        if (hero is null)
        {
            // Nothing is there, so nothing there can be confirmed. A correction that empties a
            // seat drops whatever confirmation used to belong to the hero that left it.
            confirmation = ConfirmationState.Unknown;
        }
        else if (_revealed.Contains(slot))
        {
            // A reveal is Core's own record that this seat has been picked and locked in: a
            // fact about the seat, not about one portrait. Correcting which hero that is does
            // not withdraw it, and a later reading cannot downgrade it.
            confirmation = ConfirmationState.Confirmed;
        }
        else if (over is not null)
        {
            // Q1: the correction decides which hero occupies the seat; it does not re-decide
            // whether the seat's contents are settled. Hence no hero comparison here — the
            // confirmation standing for the seat moves to the hero the user named.
            confirmation = observed?.Confirmation
                           ?? (picked ? ConfirmationState.Tentative : ConfirmationState.Unknown);
        }
        else if (observed is not null && observed.Hero == hero
                 && observed.Confirmation == ConfirmationState.Confirmed)
        {
            // The identity check is the point: a reading of some other hero says nothing
            // about this one, so its Confirmed must not be reported as this hero's.
            confirmation = ConfirmationState.Confirmed;
        }
        else if (picked)
        {
            confirmation = ConfirmationState.Tentative;
        }
        else
        {
            // No correction, no pick: the effective hero is the observed hero, so the value
            // describes the hero being reported.
            confirmation = observed?.Confirmation ?? ConfirmationState.Unknown;
        }

        return new EffectiveSlot(
            slot, presence, hero, confirmation, EffectivePosition(slot), over is not null, IsMe(slot));
    }

    /// <summary>
    /// The latest automatic reading of a slot, or <c>null</c> if it was never read.
    /// </summary>
    /// <remarks>
    /// Exposed so the two layers stay distinguishable from outside: after a pick is
    /// registered, <see cref="Effective"/> reports the pick while this still reports what
    /// vision last said, even when they disagree.
    /// </remarks>
    public SlotObservation? ObservationOf(SlotId slot) => _observed.GetValueOrDefault(slot);

    public IReadOnlyList<EffectiveSlot> EffectiveSlots()
    {
        var all = new List<EffectiveSlot>(SlotId.SlotsPerSide * 2);
        foreach (var side in BothSides)
        {
            for (var i = 0; i < SlotId.SlotsPerSide; i++)
                all.Add(Effective(new SlotId(side, i)));
        }

        return all;
    }

    /// <summary>How many picks a side holds in the open round.</summary>
    public int SubmittedThisRound(Side side)
    {
        var round = Round;
        var count = 0;
        for (var i = 0; i < SlotId.SlotsPerSide; i++)
        {
            if (_submittedRound.TryGetValue(new SlotId(side, i), out var submitted) && submitted == round)
                count++;
        }

        return count;
    }

    public int TotalSubmitted(Side side)
    {
        var count = 0;
        for (var i = 0; i < SlotId.SlotsPerSide; i++)
        {
            if (_submittedRound.ContainsKey(new SlotId(side, i)))
                count++;
        }

        return count;
    }

    /// <summary>
    /// Whether a hero may be picked right now, with the reason.
    /// </summary>
    /// <param name="hero">The hero being considered.</param>
    /// <param name="forSlot">
    /// The slot the question is being asked for, if any. That slot is left out of the
    /// duplicate check: a pick cannot conflict with the seat it is being made for. This is
    /// not a way around the check — every other slot still counts, including slots that only
    /// carry a reading, because two heroes of the same name on the board is a contradiction
    /// no matter how Core learned about it.
    /// </param>
    /// <remarks>
    /// Explicit negative evidence is checked first: a banned hero is unavailable even when
    /// the pool is unknown, because that fact does not depend on the pool. Only after that
    /// does an unknown pool produce <see cref="HeroAvailability.Unknown"/> rather than a
    /// guess in either direction.
    /// </remarks>
    public AvailabilityCheck CheckAvailability(HeroId hero, SlotId? forSlot = null)
    {
        if (hero is null) throw new ArgumentNullException(nameof(hero));

        if (_banned.Contains(hero)) return AvailabilityCheck.Banned;
        if (_unavailable.Contains(hero)) return AvailabilityCheck.MarkedUnavailable;
        if (_options.Catalog is { } catalog && !catalog.Contains(hero))
            return AvailabilityCheck.NotInPool;

        var taken = forSlot is SlotId target
            ? IsTakenByAnotherSlot(target, hero)
            : IsTakenByAnySlot(hero);

        if (taken) return AvailabilityCheck.AlreadyPicked;

        return _pool.Contains(hero) switch
        {
            true => AvailabilityCheck.Available,
            false => AvailabilityCheck.NotInPool,
            null => AvailabilityCheck.PoolUnknown,
        };
    }

    // ------------------------------------------------------------------ commands

    /// <summary>
    /// Records an automatic reading of a slot. Allowed in every stage, including after the
    /// draft is complete: vision keeps seeing things, and Core keeps the latest reading.
    /// </summary>
    public void Observe(SlotId slot, SlotObservation observation)
    {
        if (observation is null) throw new ArgumentNullException(nameof(observation));

        _observed[slot] = observation;
        _revision++;
    }

    /// <summary>
    /// Declares that a player has picked a hero in the open round. The pick stays tentative
    /// until <see cref="Reveal"/>.
    /// </summary>
    /// <param name="roundIndex">
    /// Optional round the caller believes is open. A mismatch is refused rather than applied:
    /// a stale event is not the same as a current one.
    /// </param>
    /// <remarks>
    /// The pick is written to its own layer and nowhere else. In particular it does not
    /// touch <see cref="ObservationOf"/>: the normal order is "vision reads the board, then
    /// the pick is registered", and a reading the slot already holds must not make the pick
    /// look like a duplicate of itself, be overwritten by the event, or lose a
    /// <c>Confirmed</c> that vision reported.
    /// </remarks>
    public void Submit(SlotId slot, HeroId hero, int? roundIndex = null)
    {
        if (hero is null) throw new ArgumentNullException(nameof(hero));

        var round = Round;

        // No explicit "is the draft over" check: the machine has no transition out of
        // Complete, so letting it refuse keeps one authority for transitions instead of two.
        if (!IsComplete)
        {
            if (roundIndex is int declared && declared != round)
                throw new DraftRuleException(
                    "stale_round", $"{slot} was submitted for round {declared} while round {round} is open");

            if (_revealed.Contains(slot))
                throw new DraftRuleException("slot_already_confirmed", $"{slot} was already revealed in round {_submittedRound[slot]}");

            if (_submittedRound.TryGetValue(slot, out var previous))
                throw new DraftRuleException("slot_already_picked", $"{slot} already submitted a pick in round {previous}");

            var quota = DraftRounds.QuotaOfRound(round);
            var held = SubmittedThisRound(slot.Side);
            if (held >= quota)
                throw new DraftRuleException(
                    "round_quota_exceeded", $"{slot.Side.ToWire()} already holds {held} of {quota} picks in round {round}");

            var check = CheckAvailability(hero, slot);
            if (check.Availability == HeroAvailability.Unavailable)
                throw new DraftRuleException("hero_unavailable", $"{hero.Value} cannot be picked: {check.Reason}");
        }

        var request = new PickRequest(slot, hero, round);
        _machine.Fire(_submitTrigger, request);

        _pickedHeroes[slot] = hero;
        _submittedRound[slot] = round;
        _revision++;
    }

    /// <summary>
    /// Closes the open round: both sides must be full. Every pick of the round becomes
    /// confirmed and the draft moves on.
    /// </summary>
    public void Reveal(int? roundIndex = null)
    {
        var round = Round;

        if (!IsComplete)
        {
            if (roundIndex is int declared && declared != round)
                throw new DraftRuleException(
                    "stale_round", $"reveal was requested for round {declared} while round {round} is open");

            var quota = DraftRounds.QuotaOfRound(round);
            var shortSides = new List<string>();
            foreach (var side in BothSides)
            {
                var held = SubmittedThisRound(side);
                if (held != quota) shortSides.Add($"{side.ToWire()} {held}/{quota}");
            }

            if (shortSides.Count > 0)
                throw new DraftRuleException(
                    "round_incomplete", $"round {round} cannot be revealed yet: {string.Join(", ", shortSides)}");
        }

        _machine.Fire(DraftTrigger.Reveal);

        foreach (var (slot, submitted) in _submittedRound)
        {
            if (submitted != round) continue;

            _revealed.Add(slot);

            // The confirmed hero is the pick record, not the latest reading. Reveal is the
            // confirmation authority, not a second opinion on which hero was picked: if the
            // two disagreed, taking the reading here would change the hero at reveal time.
            if (_pickedHeroes.TryGetValue(slot, out var picked))
                _revealedHeroes[slot] = picked;
        }

        _revision++;
    }

    /// <summary>
    /// Sets a manual or inferred position. <see cref="LanePosition.Unknown"/> clears that
    /// layer.
    /// </summary>
    /// <remarks>
    /// The two layers are separate on purpose: setting a position never touches the hero
    /// value, and a hero correction never touches a position.
    /// </remarks>
    public void SetPosition(SlotId slot, LanePosition position, PositionSource source)
    {
        if (!Enum.IsDefined(position))
            throw new ArgumentOutOfRangeException(nameof(position), position, "unknown lane position");

        if (source is PositionSource.Unknown || !Enum.IsDefined(source))
            throw new ArgumentOutOfRangeException(nameof(source), source, "a position assignment needs a concrete source");

        if (source == PositionSource.QueueMarker)
            throw new DraftRuleException(
                "marker_not_assignable", "queue markers come from the match configuration; they are not a position command");

        // Q4: your own slot is never shown an inferred position. Refusing the write keeps the
        // rule visible at the call site instead of quietly filtering it out on read.
        if (source == PositionSource.Inferred && IsMe(slot))
            throw new DraftRuleException(
                "inferred_not_allowed_for_me",
                $"{slot} is your own slot; only a manual position or a queue marker may be used, never an inference");

        var layer = source == PositionSource.Manual ? _manualPositions : _inferredPositions;
        if (position == LanePosition.Unknown)
        {
            if (layer.Remove(slot)) _revision++;
            return;
        }

        layer[slot] = position;
        _revision++;
    }

    /// <summary>
    /// Overrides a slot's hero/presence by hand. Works on any slot with any side, and on
    /// slots that are already confirmed (Q1).
    /// </summary>
    public void CorrectSlot(SlotId slot, PresenceState presence, HeroId? hero, DateTimeOffset? recordedAt = null)
    {
        if (!Enum.IsDefined(presence))
            throw new ArgumentOutOfRangeException(nameof(presence), presence, "unknown presence state");

        _observed.TryGetValue(slot, out var observed);
        _revision++;

        _overrides[slot] = new SlotOverride(
            slot,
            observed?.Presence ?? PresenceState.NotDrawn,
            observed?.Hero,
            presence,
            hero,
            _revision,
            recordedAt);
    }

    /// <summary>
    /// Removes a manual correction. The slot falls back to the latest automatic reading, not
    /// to the reading that was current when the correction was made.
    /// </summary>
    public void RevokeCorrection(SlotId slot)
    {
        if (!_overrides.TryGetValue(slot, out var active))
            throw new DraftRuleException("no_active_override", $"{slot} has no manual correction to revoke");

        _overrides.Remove(slot);
        _revision++;
        _lastRevoked[slot] = active with { Revoked = true };
    }

    /// <summary>
    /// Supplies or replaces the hero pool. Late pools are the normal case in Random Draft, so
    /// this is a supported operation at any time; it re-answers availability questions and
    /// never retracts a pick that was already made.
    /// </summary>
    public void UpdatePool(HeroPool pool)
    {
        _pool = pool ?? throw new ArgumentNullException(nameof(pool));
        _revision++;
    }

    // ------------------------------------------------------------------ internals

    /// <summary>
    /// Stateless probes parameterised guards with a null argument when asked which triggers
    /// are permitted. Returning true for the probe keeps <c>Submit</c> listed; the null case
    /// never reaches the mutation path because <see cref="Submit"/> rejects it first.
    /// </summary>
    private bool SubmitAllowed(PickRequest request)
    {
        if (request is null) return true;
        if (_revealed.Contains(request.Slot)) return false;
        if (_submittedRound.ContainsKey(request.Slot)) return false;
        return SubmittedThisRound(request.Slot.Side) < DraftRounds.QuotaOfRound(Round);
    }

    private bool BothSidesFull(int quota)
    {
        foreach (var side in BothSides)
        {
            if (SubmittedThisRound(side) != quota) return false;
        }

        return true;
    }

    private void ConfigureRound(DraftStage stage, DraftStage next, int quota)
    {
        _machine.Configure(stage)
            .InternalTransitionIf(
                _submitTrigger,
                SubmitAllowed,
                (_, _) => { },
                "slot free, side has quota left in this round")
            .PermitIf(
                DraftTrigger.Reveal,
                next,
                () => BothSidesFull(quota),
                $"both sides must hold {quota} picks");
    }

    private PositionAssignment EffectivePosition(SlotId slot)
    {
        if (_manualPositions.TryGetValue(slot, out var manual))
            return new PositionAssignment(manual, PositionSource.Manual);

        if (_markers.TryGetValue(slot, out var marker))
            return new PositionAssignment(marker, PositionSource.QueueMarker);

        if (!IsMe(slot) && _inferredPositions.TryGetValue(slot, out var inferred))
            return new PositionAssignment(inferred, PositionSource.Inferred);

        return PositionAssignment.None;
    }

    private bool IsMe(SlotId slot) => _options.Me is SlotId me && me.Equals(slot);

    private bool IsTakenByAnySlot(HeroId hero)
    {
        foreach (var slot in AllSlots())
        {
            if (Effective(slot).Hero is { } taken && taken.Equals(hero))
                return true;
        }

        return false;
    }

    /// <summary>
    /// Whether a hero is on the board somewhere other than <paramref name="except"/>.
    /// </summary>
    /// <remarks>
    /// Effective values are used on purpose: a hero already picked and a hero merely read off
    /// the board both occupy a seat. Only the slot the pick is for is skipped, because a pick
    /// cannot be a duplicate of itself. A misread on another slot can be cleared with
    /// <see cref="CorrectSlot"/>, which is the documented way out.
    /// </remarks>
    private bool IsTakenByAnotherSlot(SlotId except, HeroId hero)
    {
        foreach (var slot in AllSlots())
        {
            if (slot.Equals(except)) continue;
            if (Effective(slot).Hero is { } taken && taken.Equals(hero))
                return true;
        }

        return false;
    }

    private static IEnumerable<SlotId> AllSlots()
    {
        foreach (var side in BothSides)
        {
            for (var i = 0; i < SlotId.SlotsPerSide; i++)
                yield return new SlotId(side, i);
        }
    }

    /// <summary>A submit request as it travels through the state machine.</summary>
    private sealed record PickRequest(SlotId Slot, HeroId Hero, int Round);
}
