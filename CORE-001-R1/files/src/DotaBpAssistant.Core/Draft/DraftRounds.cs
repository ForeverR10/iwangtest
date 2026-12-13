namespace DotaBpAssistant.Core.Draft;

/// <summary>
/// Where the draft is. Four states, no more: three open rounds and a terminal one.
/// </summary>
public enum DraftStage
{
    Round1,
    Round2,
    Round3,
    Complete,
}

public enum DraftTrigger
{
    Submit,
    Reveal,
}

/// <summary>Coarse phase for consumers that only care whether the draft is still running.</summary>
public enum DraftPhase
{
    Pick,
    Complete,
}

/// <summary>
/// The 2-2-1 shape, in one place.
/// </summary>
/// <remarks>
/// Both sides pick simultaneously and the picks are revealed at the end of each round:
/// 2, then 2, then 1. This is the ordinary ranked flow, not Captain's Mode. Random Draft
/// uses the same shape by product decision (CORE-001 §3.2) even though the client's own
/// RD flow differs; that decision is recorded in the Core README rather than silently
/// "corrected" in code.
/// </remarks>
public static class DraftRounds
{
    public const int RoundsTotal = 3;

    public const int PicksPerSideTotal = 5;

    /// <summary>Picks each side must hold before a round can be revealed.</summary>
    /// <remarks>
    /// A read-only wrapper, not the array itself: this field is <c>static readonly</c>, so a
    /// caller who cast it back to <c>int[]</c> could change the shape of every draft in the
    /// process.
    /// </remarks>
    public static readonly IReadOnlyList<int> PicksPerSidePerRound =
        Array.AsReadOnly(new[] { 2, 2, 1 });

    public static int RoundNumber(DraftStage stage) => stage switch
    {
        DraftStage.Round1 => 1,
        DraftStage.Round2 => 2,
        DraftStage.Round3 => 3,
        // The draft is over; the last round is the one that just closed.
        DraftStage.Complete => 3,
        _ => throw new ArgumentOutOfRangeException(nameof(stage), stage, "unknown draft stage"),
    };

    public static DraftStage StageOfRound(int round) => round switch
    {
        1 => DraftStage.Round1,
        2 => DraftStage.Round2,
        3 => DraftStage.Round3,
        _ => throw new ArgumentOutOfRangeException(nameof(round), round, "round must be 1..3"),
    };

    public static int QuotaOfRound(int round) => round switch
    {
        1 or 2 => 2,
        3 => 1,
        _ => throw new ArgumentOutOfRangeException(nameof(round), round, "round must be 1..3"),
    };
}
