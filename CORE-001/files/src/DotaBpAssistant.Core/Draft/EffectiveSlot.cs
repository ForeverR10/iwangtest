namespace DotaBpAssistant.Core.Draft;

/// <summary>
/// The single answer to "what is true about this slot right now".
/// </summary>
/// <remarks>
/// Every consumer — the read model, the recommendation handoff, the UI — asks this one
/// function. Precedence is computed in <see cref="DraftSession"/>, never re-implemented by
/// callers, because two copies of a precedence rule is how a product ends up disagreeing
/// with itself.
/// </remarks>
public sealed record EffectiveSlot(
    SlotId Slot,
    PresenceState Presence,
    HeroId? Hero,
    ConfirmationState Confirmation,
    PositionAssignment Position,
    bool IsOverridden,
    bool IsMe);
