namespace DotaBpAssistant.Core.Draft;

/// <summary>
/// The set of heroes a mode allows, as an explicit input.
/// </summary>
/// <remarks>
/// Two states, and they are not the same thing:
/// <list type="bullet">
/// <item><c>Known</c> — these and only these heroes are selectable. An empty known pool is
/// legal and means "nothing is selectable right now".</item>
/// <item><c>Unknown</c> — the pool has not been supplied (Random Draft before the pool is
/// drawn, or a failed read). It is not an empty pool and it is not "everything".</item>
/// </list>
/// Core never derives the pool from the mode, the hero list, or the picks it has seen.
/// </remarks>
public sealed class HeroPool
{
    private readonly HashSet<HeroId> _known;

    public bool IsKnown { get; }

    /// <summary>Pool contents, ordinal-sorted so a snapshot is byte-stable.</summary>
    /// <remarks>
    /// Wrapped in a <see cref="ReadOnlyCollection{T}"/>, not handed out as the underlying
    /// array: <c>IReadOnlyList&lt;T&gt;</c> is only a promise, and a caller can cast a bare
    /// array straight back to <c>HeroId[]</c> (or to <c>IList&lt;T&gt;</c>) and write into the
    /// session's memory. The wrapper makes both of those throw instead.
    /// </remarks>
    public IReadOnlyList<HeroId> Heroes { get; }

    private HeroPool(bool isKnown, IReadOnlyList<HeroId> heroes)
    {
        IsKnown = isKnown;
        Heroes = heroes is HeroId[] array ? Array.AsReadOnly(array) : heroes;
        _known = new HashSet<HeroId>(heroes);
    }

    public static HeroPool Unknown { get; } = new(false, Array.Empty<HeroId>());

    public static HeroPool Known(IEnumerable<HeroId> heroes)
    {
        if (heroes is null) throw new ArgumentNullException(nameof(heroes));

        var list = heroes
            .Distinct()
            .OrderBy(h => h.Value, StringComparer.Ordinal)
            .ToArray();
        return new HeroPool(true, list);
    }

    public static HeroPool Known(params HeroId[] heroes) => Known((IEnumerable<HeroId>)heroes);

    /// <summary>
    /// <c>true</c> / <c>false</c> when the pool is known, <c>null</c> when it is not. The
    /// three-valued answer is the point: "we don't know" must not collapse into either
    /// "allowed" or "not allowed".
    /// </summary>
    public bool? Contains(HeroId hero)
    {
        if (hero is null) throw new ArgumentNullException(nameof(hero));
        return IsKnown ? _known.Contains(hero) : null;
    }

    public override string ToString() => IsKnown ? $"known({Heroes.Count})" : "unknown";
}

/// <summary>Whether the pool is supplied. Two states, both legal.</summary>
public enum HeroPoolState
{
    Known,
    Unknown,
}

/// <summary>Answer to "may this hero be picked right now", three-valued by design.</summary>
public enum HeroAvailability
{
    Available,
    Unavailable,
    Unknown,
}

/// <summary>An availability answer plus the reason it was given, for logs and for the UI.</summary>
public sealed record AvailabilityCheck(HeroAvailability Availability, string Reason)
{
    public static AvailabilityCheck Available { get; } = new(HeroAvailability.Available, "available");

    public static AvailabilityCheck Banned { get; } = new(HeroAvailability.Unavailable, "banned");

    public static AvailabilityCheck MarkedUnavailable { get; } = new(HeroAvailability.Unavailable, "unavailable");

    public static AvailabilityCheck AlreadyPicked { get; } = new(HeroAvailability.Unavailable, "already_picked");

    public static AvailabilityCheck NotInPool { get; } = new(HeroAvailability.Unavailable, "not_in_pool");

    public static AvailabilityCheck PoolUnknown { get; } = new(HeroAvailability.Unknown, "pool_unknown");

    public bool IsAvailable => Availability == HeroAvailability.Available;
}
