using DotaBpAssistant.Core.Draft;
using DotaBpAssistant.Core.Serialization;

namespace DotaBpAssistant.Core.Tests;

public class ModeTests
{
    [Fact]
    public void Ranked_all_pick_carries_declared_positions()
    {
        var session = DraftSession.Start(TestDrafts.Options(
            markers: new[] { TestDrafts.Marker(Side.Radiant, 0, LanePosition.Pos1) }));

        Assert.Equal(DraftFamily.AllPick, session.Family);

        var slot = session.Effective(TestDrafts.Radiant0);
        Assert.Equal(LanePosition.Pos1, slot.Position.Position);
        Assert.Equal(PositionSource.QueueMarker, slot.Position.Source);
        Assert.False(slot.Position.IsInference);
    }

    [Fact]
    public void Normal_all_pick_is_all_pick_without_positions()
    {
        var session = TestDrafts.Session(DraftMode.NormalAllPick);

        Assert.Equal(DraftFamily.AllPick, session.Family);
        Assert.Equal(PositionAssignment.None, session.Effective(TestDrafts.Radiant0).Position);
    }

    [Fact]
    public void Immortal_draft_reuses_the_all_pick_flow_without_positions()
    {
        var session = TestDrafts.Session(DraftMode.ImmortalDraft);

        Assert.Equal(DraftFamily.AllPick, session.Family);
        Assert.Equal(PositionAssignment.None, session.Effective(TestDrafts.Radiant0).Position);
        Assert.Equal(2, session.OpenRoundQuota);
    }

    [Fact]
    public void Random_draft_is_its_own_family()
    {
        var session = TestDrafts.Session(DraftMode.NormalRandomDraft);

        Assert.Equal(DraftFamily.RandomDraft, session.Family);
        // Same 2-2-1 machine: the family changes the pool, not the flow.
        Assert.Equal(DraftRounds.PicksPerSidePerRound, new[] { 2, 2, 1 });
    }

    [Theory]
    [InlineData(DraftMode.NormalAllPick)]
    [InlineData(DraftMode.ImmortalDraft)]
    [InlineData(DraftMode.NormalRandomDraft)]
    public void A_mode_without_declared_positions_refuses_markers(DraftMode mode)
    {
        var options = TestDrafts.Options(
            mode, markers: new[] { TestDrafts.Marker(Side.Radiant, 0, LanePosition.Pos1) });

        var error = Assert.Throws<DraftRuleException>(() => DraftSession.Start(options));
        Assert.Equal("markers_not_allowed", error.Rule);
        Assert.Contains("no queue position markers", error.Message);
    }

    [Fact]
    public void A_marker_without_a_position_is_refused()
    {
        var options = TestDrafts.Options(
            markers: new[] { TestDrafts.Marker(Side.Dire, 2, LanePosition.Unknown) });

        var error = Assert.Throws<DraftRuleException>(() => DraftSession.Start(options));
        Assert.Equal("marker_without_position", error.Rule);
    }

    [Fact]
    public void A_new_session_starts_in_round_one_with_two_picks_per_side()
    {
        var session = TestDrafts.Session();

        Assert.Equal(DraftStage.Round1, session.Stage);
        Assert.Equal(1, session.Round);
        Assert.Equal(2, session.OpenRoundQuota);
        Assert.False(session.IsComplete);
        Assert.Equal(0, session.SubmittedThisRound(Side.Radiant));
        Assert.Equal(0, session.SubmittedThisRound(Side.Dire));
        Assert.Equal(0, session.TotalSubmitted(Side.Radiant));
    }

    [Fact]
    public void The_context_describes_the_mode_and_the_round_shape()
    {
        var session = TestDrafts.Session(DraftMode.NormalRandomDraft);
        var context = DraftJson.ReadContext(DraftJson.Write(session.BuildContext()));

        Assert.Equal(RosterContext.DocumentKind, context.Kind);
        Assert.Equal(DraftJson.SchemaVersion, context.SchemaVersion);
        Assert.Equal(DraftMode.NormalRandomDraft, context.Mode);
        Assert.Equal(DraftFamily.RandomDraft, context.ModeFamily);
        Assert.Equal(DraftPhase.Pick, context.Phase);
        Assert.Equal(1, context.Round);
        Assert.Equal(3, context.RoundsTotal);
        Assert.Equal(new[] { 2, 2, 1 }, context.PicksPerSidePerRound);
        Assert.Equal(2, context.OpenRoundPicksPerSide);
        Assert.False(context.Complete);
        Assert.Equal(2, context.Sides.Count);
        Assert.Equal(5, context.Sides[0].Slots.Count);
    }
}
