using System.Text.Json;
using System.Text.Json.Serialization;
using DotaBpAssistant.Core.Draft;

namespace DotaBpAssistant.Core.Serialization;

/// <summary>
/// JSON for the two Core documents.
/// </summary>
/// <remarks>
/// <para>
/// One set of options, used for writing and for reading, so a document this build writes is
/// a document this build reads. Property names are snake_case, enums are strings.
/// </para>
/// <para>
/// Versions fail closed. A document from a future (or older, incompatible) schema is refused
/// with <see cref="DraftDocumentException"/> instead of being half-read: a draft resumed from
/// a misread snapshot would keep producing plausible but wrong picks.
/// </para>
/// </remarks>
public static class DraftJson
{
    /// <summary>
    /// 3 is the first version produced by Core. It is not 1 because the document is not
    /// DRAFT-001's v1: the observation/correction split, <c>pool_state</c> and
    /// <c>is_overridden</c> are new fields. It is not 2 either: version 2 described a pick
    /// only by its round, because submitting wrote the hero into the observation layer. The
    /// pick record is now its own layer (<c>submitted_hero</c>), so a version 2 snapshot
    /// cannot be restored without inventing what it did not store — and a half-restored
    /// draft is worse than a refused one. See the Core README for the v1 and v2 mappings.
    /// </summary>
    public const int SchemaVersion = 3;

    public static JsonSerializerOptions Options { get; } = CreateOptions();

    private static JsonSerializerOptions CreateOptions() => new()
    {
        PropertyNamingPolicy = JsonNamingPolicy.SnakeCaseLower,
        WriteIndented = true,
        ReadCommentHandling = JsonCommentHandling.Skip,
        AllowTrailingCommas = true,

        // Nulls are written, not omitted: `available: null` (pool unknown) and
        // `available: []` (known, nothing left) are different statements and both must be
        // visible in the file.
        //
        // Integer enum values are refused on read (`allowIntegerValues: false`). The default
        // accepts them, which is how `"presence_state": 9` would become an undefined enum
        // member instead of a parse error — the sort of value that only fails much later,
        // inside a domain type.
        Converters = { new JsonStringEnumConverter(JsonNamingPolicy.SnakeCaseLower, allowIntegerValues: false) },
    };

    public static string Write(RosterContext context)
    {
        if (context is null) throw new ArgumentNullException(nameof(context));
        return JsonSerializer.Serialize(context, Options);
    }

    public static string Write(DraftSnapshot snapshot)
    {
        if (snapshot is null) throw new ArgumentNullException(nameof(snapshot));
        return JsonSerializer.Serialize(snapshot, Options);
    }

    public static RosterContext ReadContext(string json)
    {
        var document = Deserialize<RosterContext>(json, "roster context");
        if (document.Kind != RosterContext.DocumentKind)
            throw new DraftDocumentException(
                "wrong_kind", $"expected kind '{RosterContext.DocumentKind}', got '{document.Kind}'");

        RequireVersion(document.SchemaVersion, "roster context");
        return document;
    }

    public static DraftSnapshot ReadSnapshot(string json)
    {
        var document = Deserialize<DraftSnapshot>(json, "draft snapshot");
        if (document.Kind != DraftSnapshot.DocumentKind)
            throw new DraftDocumentException(
                "wrong_kind", $"expected kind '{DraftSnapshot.DocumentKind}', got '{document.Kind}'");

        RequireVersion(document.SchemaVersion, "draft snapshot");
        return document;
    }

    private static T Deserialize<T>(string json, string what)
    {
        if (json is null) throw new ArgumentNullException(nameof(json));

        try
        {
            return JsonSerializer.Deserialize<T>(json, Options)
                   ?? throw new DraftDocumentException("empty_document", $"the {what} is empty");
        }
        catch (JsonException error)
        {
            throw new DraftDocumentException("malformed_json", $"the {what} is not valid JSON: {error.Message}");
        }
    }

    private static void RequireVersion(int version, string what)
    {
        if (version != SchemaVersion)
            throw new DraftDocumentException(
                "unsupported_schema_version",
                $"the {what} is schema_version {version}; this build reads {SchemaVersion}");
    }
}
