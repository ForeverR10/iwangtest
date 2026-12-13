namespace DotaBpAssistant.Core.Draft;

/// <summary>
/// A manual correction of one slot, with the observation it replaced.
/// </summary>
/// <remarks>
/// A correction changes the hero value and the presence of a slot. It does not change
/// confirmation: whether a pick is locked in is a fact about the draft, not something the
/// user asserts by fixing a misread. That is CORE-001 Q1, and it is why this type has no
/// confirmation field at all — the absence is the rule.
/// </remarks>
public sealed record SlotOverride
{
    /// <summary>Fixed token; there is exactly one source of corrections in this task.</summary>
    public const string ManualSource = "manual";

    public SlotId Target { get; }

    /// <summary>What the automatic layer said at the moment of the correction.</summary>
    public PresenceState ObservedPresenceBefore { get; }

    public HeroId? ObservedHeroBefore { get; }

    public PresenceState Presence { get; }

    public HeroId? Hero { get; }

    public string Source => ManualSource;

    /// <summary>Session revision this correction produced. Monotonic within a session.</summary>
    public long Revision { get; }

    /// <summary>Caller-supplied time. Core never reads a clock.</summary>
    public DateTimeOffset? RecordedAt { get; }

    /// <summary>True once revoked. Revoked corrections are kept for display, not applied.</summary>
    public bool Revoked { get; init; }

    public SlotOverride(
        SlotId target,
        PresenceState observedPresenceBefore,
        HeroId? observedHeroBefore,
        PresenceState presence,
        HeroId? hero,
        long revision,
        DateTimeOffset? recordedAt = null)
    {
        if (!Enum.IsDefined(presence))
            throw new ArgumentOutOfRangeException(nameof(presence), presence, "unknown presence state");
        if (!Enum.IsDefined(observedPresenceBefore))
            throw new ArgumentOutOfRangeException(nameof(observedPresenceBefore), observedPresenceBefore, "unknown presence state");
        if (revision < 1)
            throw new ArgumentOutOfRangeException(nameof(revision), revision, "revision starts at 1");
        if (hero is not null && presence != PresenceState.Occupied)
            throw new ArgumentException(
                $"a correction may only put a hero in an Occupied slot, not in {presence}", nameof(presence));

        Target = target;
        ObservedPresenceBefore = observedPresenceBefore;
        ObservedHeroBefore = observedHeroBefore;
        Presence = presence;
        Hero = hero;
        Revision = revision;
        RecordedAt = recordedAt;
    }
}
