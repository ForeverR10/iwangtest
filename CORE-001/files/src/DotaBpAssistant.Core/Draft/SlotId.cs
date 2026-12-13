namespace DotaBpAssistant.Core.Draft;

/// <summary>
/// One player slot: a side plus an index 0..4. Wire form is <c>radiant:0</c>.
/// </summary>
/// <remarks>
/// A slot is a seat at the table, not a hero and not a position. The same seat keeps
/// its identity across rounds, which is what lets a pick be attributed to a player.
/// </remarks>
public readonly record struct SlotId
{
    public const int SlotsPerSide = 5;

    public Side Side { get; }

    public int Index { get; }

    public SlotId(Side side, int index)
    {
        if (!Enum.IsDefined(side))
            throw new ArgumentOutOfRangeException(nameof(side), side, "unknown side");
        if (index is < 0 or >= SlotsPerSide)
            throw new ArgumentOutOfRangeException(nameof(index), index, "slot index must be 0..4");

        Side = side;
        Index = index;
    }

    public override string ToString() => $"{Side.ToWire()}:{Index}";

    /// <summary>Parses <c>radiant:0</c>. Throws rather than guessing.</summary>
    public static SlotId Parse(string? text)
    {
        if (text is null) throw new ArgumentNullException(nameof(text));
        var colon = text.IndexOf(':');
        if (colon < 0) throw new FormatException($"slot must look like 'radiant:0', got '{text}'");

        var side = SideExtensions.FromWire(text[..colon])
                   ?? throw new FormatException($"unknown side in slot '{text}'");
        if (!int.TryParse(text[(colon + 1)..], out var index))
            throw new FormatException($"slot index in '{text}' is not a number");

        return new SlotId(side, index);
    }
}
