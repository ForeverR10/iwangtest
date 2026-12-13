namespace DotaBpAssistant.Core.Draft;

/// <summary>
/// What the board shows for a slot. Names match the POC-CV-004/005 vocabulary on purpose:
/// <c>NotDrawn</c>, <c>Empty</c>, <c>Occupied</c>, <c>Unknown</c>. There is no
/// <c>Unavailable</c> here — that word belongs to the hero grid, not to a player slot.
/// </summary>
public enum PresenceState
{
    /// <summary>Nothing has been drawn yet; the slot has not entered an observable stage.</summary>
    NotDrawn,

    /// <summary>The slot is drawn and visibly empty.</summary>
    Empty,

    /// <summary>Something is drawn in the slot — an avatar, a card, a glow. Not a pick.</summary>
    Occupied,

    /// <summary>The slot cannot be read.</summary>
    Unknown,
}

/// <summary>
/// Whether a hero in a slot counts as locked in. Independent of <see cref="PresenceState"/>:
/// an <c>Occupied</c> slot is routinely <c>Tentative</c>.
/// </summary>
public enum ConfirmationState
{
    Confirmed,
    Tentative,
    Unknown,
}

/// <summary>
/// One automatic reading of one slot. Immutable: every observation replaces the previous
/// one instead of mutating it, so a snapshot can record exactly what was seen.
/// </summary>
public sealed record SlotObservation
{
    public PresenceState Presence { get; }

    public HeroId? Hero { get; }

    public ConfirmationState Confirmation { get; }

    public SlotObservation(PresenceState presence, HeroId? hero, ConfirmationState confirmation)
    {
        if (!Enum.IsDefined(presence))
            throw new ArgumentOutOfRangeException(nameof(presence), presence, "unknown presence state");
        if (!Enum.IsDefined(confirmation))
            throw new ArgumentOutOfRangeException(nameof(confirmation), confirmation, "unknown confirmation state");

        // A hero can only be read out of an occupied slot. This is the "avatar is not a
        // pick" rule expressed as an invariant: an empty slot carrying a hero id would let
        // a caller smuggle a pick past the state machine.
        if (hero is not null && presence != PresenceState.Occupied)
            throw new ArgumentException(
                $"a hero ({hero}) can only be observed in an Occupied slot, not in {presence}", nameof(presence));

        Presence = presence;
        Hero = hero;
        Confirmation = confirmation;
    }

    public static SlotObservation NotDrawn { get; } = new(PresenceState.NotDrawn, null, ConfirmationState.Unknown);

    public static SlotObservation Empty { get; } = new(PresenceState.Empty, null, ConfirmationState.Unknown);

    public static SlotObservation Unreadable { get; } = new(PresenceState.Unknown, null, ConfirmationState.Unknown);

    /// <summary>An occupied slot. <paramref name="hero"/> may be null when the avatar is not identified yet.</summary>
    public static SlotObservation Occupied(HeroId? hero, ConfirmationState confirmation)
        => new(PresenceState.Occupied, hero, confirmation);
}
