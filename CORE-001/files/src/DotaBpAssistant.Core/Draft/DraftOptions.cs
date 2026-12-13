namespace DotaBpAssistant.Core.Draft;

/// <summary>What a session needs to start. Everything here is an input, never inferred.</summary>
public sealed class DraftOptions
{
    private static readonly IReadOnlyDictionary<SlotId, LanePosition> NoMarkers =
        new Dictionary<SlotId, LanePosition>();

    public required DraftMode Mode { get; init; }

    /// <summary>Defaults to <see cref="HeroPool.Unknown"/> — never to "all heroes".</summary>
    public HeroPool Pool { get; init; } = HeroPool.Unknown;

    /// <summary>Heroes disabled for this match by the game.</summary>
    public IReadOnlyCollection<HeroId> Banned { get; init; } = Array.Empty<HeroId>();

    /// <summary>Heroes the caller has determined to be unavailable for other reasons.</summary>
    public IReadOnlyCollection<HeroId> Unavailable { get; init; } = Array.Empty<HeroId>();

    /// <summary>Declared positions, ranked All Pick only.</summary>
    public IReadOnlyDictionary<SlotId, LanePosition> QueueMarkers { get; init; } = NoMarkers;

    /// <summary>
    /// The slot the user occupies. Used for display and for the Q4 rule (your own slot may
    /// not carry an inferred position). It grants no other privilege: corrections are
    /// allowed on every slot.
    /// </summary>
    public SlotId? Me { get; init; }

    /// <summary>Optional existence check for hero ids; Core works without one.</summary>
    public IHeroCatalog? Catalog { get; init; }
}
