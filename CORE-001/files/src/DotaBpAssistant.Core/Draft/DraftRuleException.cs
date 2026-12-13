namespace DotaBpAssistant.Core.Draft;

/// <summary>
/// A refused command, carrying the rule that refused it.
/// </summary>
/// <remarks>
/// Every refusal is a thrown exception, never a silent no-op: a caller that submits after
/// the draft is over must find out, because a silently dropped pick looks exactly like a
/// pick that was accepted.
/// </remarks>
public sealed class DraftRuleException : Exception
{
    public DraftRuleException(string rule, string message) : base(message) => Rule = rule;

    /// <summary>Stable machine-readable code, e.g. <c>round_quota_exceeded</c>.</summary>
    public string Rule { get; }

    public override string ToString() => $"{Rule}: {Message}";
}

/// <summary>A document that cannot be read: wrong kind, wrong version, or malformed.</summary>
public sealed class DraftDocumentException : Exception
{
    public DraftDocumentException(string code, string message) : base(message) => Code = code;

    public string Code { get; }

    public override string ToString() => $"{Code}: {Message}";
}
