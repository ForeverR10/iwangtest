namespace DotaBpAssistant.Core.Draft;

/// <summary>Which team a player sits on.</summary>
public enum Side
{
    Radiant,
    Dire,
}

public static class SideExtensions
{
    /// <summary>Lower-case token used in JSON and in <see cref="SlotId.ToString"/>.</summary>
    public static string ToWire(this Side side) => side switch
    {
        Side.Radiant => "radiant",
        Side.Dire => "dire",
        _ => throw new ArgumentOutOfRangeException(nameof(side), side, "unknown side"),
    };

    public static Side? FromWire(string? text) => text switch
    {
        "radiant" => Side.Radiant,
        "dire" => Side.Dire,
        _ => null,
    };
}
