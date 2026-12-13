namespace DotaBpAssistant.Core.Draft;

/// <summary>
/// A lane position, 1..5. <c>Unknown</c> is a legitimate value, not a missing one: for most
/// modes the game simply does not publish positions.
/// </summary>
public enum LanePosition
{
    Unknown = 0,
    Pos1 = 1,
    Pos2 = 2,
    Pos3 = 3,
    Pos4 = 4,
    Pos5 = 5,
}

/// <summary>
/// Where a position came from. The product rule (CORE-001 Q2) is
/// <c>Manual &gt; QueueMarker &gt; Inferred &gt; Unknown</c>.
/// </summary>
/// <remarks>
/// This is a deliberate change from the accepted POC-DRAFT-001, which made
/// <c>queue_marker</c> unoverridable. The four tokens are unchanged, so documents written
/// against the old model still parse; what changed is which one wins. See the Core README
/// for the mapping table and for what v1 documents can and cannot be re-derived into.
/// </remarks>
public enum PositionSource
{
    Unknown,
    QueueMarker,
    Manual,
    Inferred,
}

public static class PositionSources
{
    /// <summary>
    /// Priority of a source, higher wins. Encoded in one place so the effective-position
    /// function and the tests cannot drift apart.
    /// </summary>
    public static int Priority(PositionSource source) => source switch
    {
        PositionSource.Manual => 3,
        PositionSource.QueueMarker => 2,
        PositionSource.Inferred => 1,
        PositionSource.Unknown => 0,
        _ => throw new ArgumentOutOfRangeException(nameof(source), source, "unknown position source"),
    };
}

/// <summary>A position together with the evidence behind it. Never a bare number.</summary>
public readonly record struct PositionAssignment(LanePosition Position, PositionSource Source)
{
    public static readonly PositionAssignment None = new(LanePosition.Unknown, PositionSource.Unknown);

    public bool IsInference => Source == PositionSource.Inferred;
}
