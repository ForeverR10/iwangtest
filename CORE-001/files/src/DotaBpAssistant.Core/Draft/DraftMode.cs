namespace DotaBpAssistant.Core.Draft;

/// <summary>The four draft modes the product targets.</summary>
public enum DraftMode
{
    /// <summary>Ranked All Pick: positions are declared before the draft.</summary>
    RankedAllPick,

    /// <summary>Normal All Pick: the same 2-2-1 flow, no declared positions.</summary>
    NormalAllPick,

    /// <summary>
    /// Immortal Draft: after players are assigned, the pick flow is All Pick without
    /// declared positions. Modelled as All Pick by product decision, not by guessing.
    /// </summary>
    ImmortalDraft,

    /// <summary>Normal Random Draft: All Pick flow over a restricted pool.</summary>
    NormalRandomDraft,
}

/// <summary>Which pick rule set a mode follows. Derived from the mode, never from the pool.</summary>
public enum DraftFamily
{
    AllPick,
    RandomDraft,
}

public static class DraftModes
{
    public static DraftFamily FamilyOf(DraftMode mode) => mode switch
    {
        DraftMode.RankedAllPick or DraftMode.NormalAllPick or DraftMode.ImmortalDraft => DraftFamily.AllPick,
        DraftMode.NormalRandomDraft => DraftFamily.RandomDraft,
        _ => throw new ArgumentOutOfRangeException(nameof(mode), mode, "unknown draft mode"),
    };

    /// <summary>Only ranked All Pick carries a queue position marker per player.</summary>
    public static bool HasQueueMarkers(DraftMode mode) => mode switch
    {
        DraftMode.RankedAllPick => true,
        DraftMode.NormalAllPick or DraftMode.ImmortalDraft or DraftMode.NormalRandomDraft => false,
        _ => throw new ArgumentOutOfRangeException(nameof(mode), mode, "unknown draft mode"),
    };
}
