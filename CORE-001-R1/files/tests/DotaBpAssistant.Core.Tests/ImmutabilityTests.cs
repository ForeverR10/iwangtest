using System.Text.RegularExpressions;
using DotaBpAssistant.Core.Draft;
using DotaBpAssistant.Core.Serialization;

namespace DotaBpAssistant.Core.Tests;

/// <summary>
/// Core owns some collections and a static round shape. <c>IReadOnlyList&lt;T&gt;</c> is only a
/// promise: an array handed out through it can be cast back and written to. These tests hold
/// the properties to the stronger claim, and check the one enum input that used to accept any
/// number.
/// </summary>
public class ImmutabilityTests
{
    [Fact]
    public void The_pool_does_not_expose_a_writable_array()
    {
        var pool = HeroPool.Known(TestDrafts.Axe, TestDrafts.Bane);

        Assert.Throws<InvalidCastException>(() => { _ = (HeroId[])pool.Heroes; });
        Assert.Throws<NotSupportedException>(() => ((IList<HeroId>)pool.Heroes).Add(TestDrafts.Chen));
        Assert.Equal(2, pool.Heroes.Count);
    }

    [Fact]
    public void The_banned_list_does_not_expose_a_writable_array()
    {
        var session = DraftSession.Start(TestDrafts.Options(banned: new[] { TestDrafts.Axe }));

        Assert.Throws<InvalidCastException>(() => { _ = (HeroId[])session.Banned; });
        Assert.Throws<NotSupportedException>(() => ((IList<HeroId>)session.Banned).Clear());
        Assert.Single(session.Banned);
    }

    [Fact]
    public void The_unavailable_list_does_not_expose_a_writable_array()
    {
        var session = DraftSession.Start(TestDrafts.Options(unavailable: new[] { TestDrafts.Bane }));

        Assert.Throws<InvalidCastException>(() => { _ = (HeroId[])session.Unavailable; });
        Assert.Throws<NotSupportedException>(() => ((IList<HeroId>)session.Unavailable).Clear());
        Assert.Single(session.Unavailable);
    }

    [Fact]
    public void The_round_shape_cannot_be_edited_through_its_property()
    {
        // static readonly: a writable reference here would reshape every draft in the process.
        Assert.Throws<InvalidCastException>(() => { _ = (int[])DraftRounds.PicksPerSidePerRound; });
        Assert.Throws<NotSupportedException>(() => { ((IList<int>)DraftRounds.PicksPerSidePerRound)[0] = 9; });
        Assert.Equal(new[] { 2, 2, 1 }, DraftRounds.PicksPerSidePerRound);
    }

    [Fact]
    public void A_queue_marker_with_an_undefined_position_is_refused()
    {
        var error = Assert.Throws<ArgumentOutOfRangeException>(() => DraftSession.Start(TestDrafts.Options(
            markers: new[] { new KeyValuePair<SlotId, LanePosition>(TestDrafts.Radiant0, (LanePosition)9) })));

        Assert.Contains("undefined", error.Message);
    }

    [Fact]
    public void An_enum_that_arrives_as_a_number_or_an_unknown_name_is_refused()
    {
        // System.Text.Json accepts numbers for string enums by default, which would turn
        // "stage": 9 into an undefined member; an unknown name is the same hole from the
        // other side. Both must stop at the reader, not inside a domain object later.
        var json = DraftJson.Write(TestDrafts.Session().ToSnapshot());

        // Located rather than hard-coded: the point is the refusal, not the exact token the
        // naming policy happens to produce for DraftStage.
        var stage = Regex.Match(json, "\"stage\": \"[a-z0-9_]+\"");
        Assert.True(stage.Success, "the snapshot no longer carries a string 'stage' field");

        var numeric = Assert.Throws<DraftDocumentException>(
            () => DraftJson.ReadSnapshot(json.Replace(stage.Value, "\"stage\": 9")));
        Assert.Equal("malformed_json", numeric.Code);

        var unknownName = Assert.Throws<DraftDocumentException>(
            () => DraftJson.ReadSnapshot(json.Replace(stage.Value, "\"stage\": \"round_four\"")));
        Assert.Equal("malformed_json", unknownName.Code);
    }
}
