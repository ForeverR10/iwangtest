namespace DotaBpAssistant.Core.Draft;

/// <summary>
/// A hero identifier in the game's own naming, e.g. <c>npc_dota_hero_axe</c>.
/// </summary>
/// <remarks>
/// Core deliberately does not ship a hero list. It can only tell whether a string is
/// shaped like a hero id; whether the hero exists is the caller's business (see
/// <see cref="IHeroCatalog"/>, which is optional). This keeps the hero roster out of the
/// Core and lets it change without a new Core build.
/// </remarks>
public sealed class HeroId : IEquatable<HeroId>
{
    public const string Prefix = "npc_dota_hero_";

    /// <summary>Cap on the suffix; the longest real hero key is well under this.</summary>
    public const int MaxSuffixLength = 64;

    public string Value { get; }

    private HeroId(string value) => Value = value;

    public static HeroId Parse(string? text)
        => TryParse(text, out var hero)
            ? hero!
            : throw new FormatException(
                $"'{text}' is not a hero id: expected '{Prefix}' followed by 1..{MaxSuffixLength} of [a-z0-9_]");

    public static bool TryParse(string? text, out HeroId? hero)
    {
        hero = null;
        if (text is null || !text.StartsWith(Prefix, StringComparison.Ordinal))
            return false;

        var suffix = text.AsSpan(Prefix.Length);
        if (suffix.Length is 0 or > MaxSuffixLength)
            return false;

        foreach (var c in suffix)
        {
            if (c is not ((>= 'a' and <= 'z') or (>= '0' and <= '9') or '_'))
                return false;
        }

        hero = new HeroId(text);
        return true;
    }

    /// <summary>The part after <c>npc_dota_hero_</c>, for display and for logs.</summary>
    public string ShortName => Value[Prefix.Length..];

    public bool Equals(HeroId? other) => other is not null && string.Equals(Value, other.Value, StringComparison.Ordinal);

    public override bool Equals(object? obj) => obj is HeroId other && Equals(other);

    public override int GetHashCode() => StringComparer.Ordinal.GetHashCode(Value);

    public override string ToString() => Value;

    public static bool operator ==(HeroId? left, HeroId? right) => Equals(left, right);

    public static bool operator !=(HeroId? left, HeroId? right) => !Equals(left, right);
}

/// <summary>
/// Optional existence check for hero ids. Core never requires one; when a caller supplies
/// one, <c>DraftSession</c> uses it only to reject ids that do not exist, never to infer
/// positions or pools.
/// </summary>
public interface IHeroCatalog
{
    bool Contains(HeroId hero);
}
