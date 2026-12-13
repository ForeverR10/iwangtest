using DotaBpAssistant.Core.Draft;

namespace DotaBpAssistant.Core.Serialization;

/// <summary>
/// Read-only view of a draft for downstream consumers: recognition, UI, and later the
/// recommendation engine.
/// </summary>
/// <remarks>
/// This is the document that leaves Core. It carries effective values only — a consumer
/// cannot tell a corrected hero from an observed one, which is intended, except for the
/// <c>is_overridden</c> flag. To resume a draft, use <see cref="DraftSnapshot"/>; a roster
/// context cannot be restored into a session because it has thrown away the observation
/// and correction layers.
/// </remarks>
public sealed class RosterContext
{
    public const string DocumentKind = "roster_context";

    public string Kind { get; init; } = DocumentKind;

    public int SchemaVersion { get; init; } = DraftJson.SchemaVersion;

    public DraftMode Mode { get; init; }

    public DraftFamily ModeFamily { get; init; }

    public DraftPhase Phase { get; init; }

    public int Round { get; init; }

    public int RoundsTotal { get; init; }

    public IReadOnlyList<int> PicksPerSidePerRound { get; init; } = Array.Empty<int>();

    public int OpenRoundPicksPerSide { get; init; }

    public bool Complete { get; init; }

    public HeroPoolState PoolState { get; init; }

    public IReadOnlyList<string> Banned { get; init; } = Array.Empty<string>();

    public IReadOnlyList<string> Unavailable { get; init; } = Array.Empty<string>();

    /// <summary>
    /// Heroes that may be picked right now. <c>null</c> when the pool is unknown — never an
    /// empty list, because "nothing is available" and "availability is unknown" are different
    /// facts and conflating them would silently stall or corrupt a draft.
    /// </summary>
    public IReadOnlyList<string>? Available { get; init; }

    public IReadOnlyList<SideContext> Sides { get; init; } = Array.Empty<SideContext>();
}

public sealed class SideContext
{
    public Side Side { get; init; }

    public IReadOnlyList<SlotContext> Slots { get; init; } = Array.Empty<SlotContext>();

    /// <summary>Effective heroes of the slots that are confirmed, in slot order.</summary>
    public IReadOnlyList<string> ConfirmedHeroes { get; init; } = Array.Empty<string>();
}

public sealed class SlotContext
{
    /// <summary>Index within the side, 0..4.</summary>
    public int Slot { get; init; }

    [System.Text.Json.Serialization.JsonPropertyName("presence_state")]
    public PresenceState Presence { get; init; }

    public string? HeroId { get; init; }

    public ConfirmationState SelectionConfirmation { get; init; }

    public LanePosition Position { get; init; }

    public PositionSource PositionSource { get; init; }

    public bool PositionIsInference { get; init; }

    public bool IsOverridden { get; init; }

    public bool IsMe { get; init; }
}

/// <summary>
/// Everything needed to resume a draft, including what the roster context throws away: the
/// observation layer, revoked corrections, and the round each pick came from.
/// </summary>
public sealed record DraftSnapshot
{
    public const string DocumentKind = "draft_snapshot";

    public string Kind { get; init; } = DocumentKind;

    public int SchemaVersion { get; init; } = DraftJson.SchemaVersion;

    public DraftMode Mode { get; init; }

    public PoolSnapshot Pool { get; init; } = new();

    public IReadOnlyList<string> Banned { get; init; } = Array.Empty<string>();

    public IReadOnlyList<string> Unavailable { get; init; } = Array.Empty<string>();

    /// <summary>Keyed by <c>side:index</c>, e.g. <c>radiant:0</c>.</summary>
    public IReadOnlyDictionary<string, LanePosition> QueueMarkers { get; init; } =
        new Dictionary<string, LanePosition>();

    public SlotRef? Me { get; init; }

    public DraftStage Stage { get; init; }

    public long Revision { get; init; }

    public IReadOnlyList<SlotSnapshot> Slots { get; init; } = Array.Empty<SlotSnapshot>();
}

public sealed class PoolSnapshot
{
    public HeroPoolState State { get; init; } = HeroPoolState.Unknown;

    public IReadOnlyList<string> Heroes { get; init; } = Array.Empty<string>();
}

public sealed class SlotRef
{
    public Side Side { get; init; }

    public int Slot { get; init; }
}

public sealed record SlotSnapshot
{
    public Side Side { get; init; }

    public int Slot { get; init; }

    /// <summary>False when the slot has never been observed; presence is then a default, not a reading.</summary>
    public bool HasObservation { get; init; }

    public PresenceState Presence { get; init; }

    public string? HeroId { get; init; }

    public ConfirmationState Confirmation { get; init; }

    public int? SubmittedRound { get; init; }

    /// <summary>
    /// The hero this slot's pick registered, kept apart from the observation layer on
    /// purpose. A reading describes the board; a pick is an event Core was told about. They
    /// can disagree, and when they do the snapshot must still be able to say which is which.
    /// </summary>
    public string? SubmittedHero { get; init; }

    public bool Revealed { get; init; }

    public string? RevealedHero { get; init; }

    public OverrideSnapshot? Override { get; init; }

    public OverrideSnapshot? LastRevoked { get; init; }

    public LanePosition? ManualPosition { get; init; }

    public LanePosition? InferredPosition { get; init; }
}

public sealed record OverrideSnapshot
{
    public PresenceState Presence { get; init; }

    public string? HeroId { get; init; }

    public PresenceState ObservedPresenceBefore { get; init; }

    public string? ObservedHeroBefore { get; init; }

    public string Source { get; init; } = SlotOverride.ManualSource;

    public long Revision { get; init; }

    public DateTimeOffset? RecordedAt { get; init; }

    public bool Revoked { get; init; }
}
