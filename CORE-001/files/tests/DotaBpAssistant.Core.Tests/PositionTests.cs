using DotaBpAssistant.Core.Draft;

namespace DotaBpAssistant.Core.Tests;

public class PositionTests
{
    [Fact]
    public void Manual_beats_a_queue_marker()
    {
        var session = DraftSession.Start(TestDrafts.Options(
            markers: new[] { TestDrafts.Marker(Side.Radiant, 0, LanePosition.Pos1) }));

        session.SetPosition(TestDrafts.Radiant0, LanePosition.Pos3, PositionSource.Manual);

        var slot = session.Effective(TestDrafts.Radiant0);
        Assert.Equal(LanePosition.Pos3, slot.Position.Position);
        Assert.Equal(PositionSource.Manual, slot.Position.Source);
    }

    [Fact]
    public void A_queue_marker_beats_an_inference()
    {
        var session = DraftSession.Start(TestDrafts.Options(
            markers: new[] { TestDrafts.Marker(Side.Radiant, 0, LanePosition.Pos2) }));

        session.SetPosition(TestDrafts.Radiant0, LanePosition.Pos4, PositionSource.Inferred);

        var slot = session.Effective(TestDrafts.Radiant0);
        Assert.Equal(LanePosition.Pos2, slot.Position.Position);
        Assert.Equal(PositionSource.QueueMarker, slot.Position.Source);
    }

    [Fact]
    public void The_source_priority_is_the_documented_one()
    {
        var order = new[]
        {
            PositionSource.Unknown, PositionSource.Inferred, PositionSource.QueueMarker, PositionSource.Manual,
        };

        var priorities = order.Select(PositionSources.Priority).ToArray();
        Assert.Equal(priorities.OrderBy(p => p), priorities);
        Assert.Equal(4, priorities.Distinct().Count());
    }

    [Fact]
    public void An_inference_is_used_when_nothing_else_exists()
    {
        var session = TestDrafts.Session(DraftMode.NormalAllPick);
        session.SetPosition(TestDrafts.Dire0, LanePosition.Pos5, PositionSource.Inferred);

        var slot = session.Effective(TestDrafts.Dire0);
        Assert.Equal(LanePosition.Pos5, slot.Position.Position);
        Assert.Equal(PositionSource.Inferred, slot.Position.Source);
        Assert.True(slot.Position.IsInference);
    }

    [Fact]
    public void Your_own_slot_refuses_an_inference()
    {
        var session = TestDrafts.Session(DraftMode.NormalAllPick, me: TestDrafts.Radiant0);

        var error = Assert.Throws<DraftRuleException>(
            () => session.SetPosition(TestDrafts.Radiant0, LanePosition.Pos2, PositionSource.Inferred));

        Assert.Equal("inferred_not_allowed_for_me", error.Rule);
        Assert.Equal(PositionAssignment.None, session.Effective(TestDrafts.Radiant0).Position);
    }

    [Fact]
    public void Your_own_slot_stays_unknown_without_a_marker()
    {
        var session = TestDrafts.Session(DraftMode.NormalAllPick, me: TestDrafts.Radiant0);

        var slot = session.Effective(TestDrafts.Radiant0);
        Assert.Equal(PositionAssignment.None, slot.Position);
        Assert.True(slot.IsMe);
        Assert.False(session.Effective(TestDrafts.Dire0).IsMe);
    }

    [Fact]
    public void Your_own_slot_still_accepts_a_manual_position()
    {
        var session = TestDrafts.Session(DraftMode.NormalAllPick, me: TestDrafts.Radiant0);
        session.SetPosition(TestDrafts.Radiant0, LanePosition.Pos4, PositionSource.Manual);

        var slot = session.Effective(TestDrafts.Radiant0);
        Assert.Equal(LanePosition.Pos4, slot.Position.Position);
        Assert.Equal(PositionSource.Manual, slot.Position.Source);
    }

    [Fact]
    public void Setting_unknown_clears_that_layer()
    {
        var session = DraftSession.Start(TestDrafts.Options(
            markers: new[] { TestDrafts.Marker(Side.Dire, 3, LanePosition.Pos5) }));
        session.SetPosition(new SlotId(Side.Dire, 3), LanePosition.Pos1, PositionSource.Manual);
        Assert.Equal(PositionSource.Manual, session.Effective(new SlotId(Side.Dire, 3)).Position.Source);

        session.SetPosition(new SlotId(Side.Dire, 3), LanePosition.Unknown, PositionSource.Manual);

        var slot = session.Effective(new SlotId(Side.Dire, 3));
        Assert.Equal(PositionSource.QueueMarker, slot.Position.Source);
        Assert.Equal(LanePosition.Pos5, slot.Position.Position);
    }

    [Fact]
    public void A_position_never_changes_the_hero_value()
    {
        var session = TestDrafts.Session();
        session.Observe(TestDrafts.Radiant0, SlotObservation.Occupied(TestDrafts.Axe, ConfirmationState.Tentative));

        session.SetPosition(TestDrafts.Radiant0, LanePosition.Pos5, PositionSource.Manual);

        var slot = session.Effective(TestDrafts.Radiant0);
        Assert.Equal(TestDrafts.Axe, slot.Hero);
        Assert.Equal(ConfirmationState.Tentative, slot.Confirmation);
        Assert.False(slot.IsOverridden);
    }

    [Fact]
    public void A_queue_marker_cannot_be_assigned_by_command()
    {
        var session = TestDrafts.Session();

        var error = Assert.Throws<DraftRuleException>(
            () => session.SetPosition(TestDrafts.Radiant0, LanePosition.Pos1, PositionSource.QueueMarker));

        Assert.Equal("marker_not_assignable", error.Rule);
    }

    [Fact]
    public void The_context_labels_an_inference()
    {
        var session = TestDrafts.Session(DraftMode.NormalAllPick);
        session.SetPosition(TestDrafts.Dire2, LanePosition.Pos3, PositionSource.Inferred);

        var context = session.BuildContext();
        var slot = context.Sides.Single(s => s.Side == Side.Dire).Slots[2];
        Assert.Equal(LanePosition.Pos3, slot.Position);
        Assert.Equal(PositionSource.Inferred, slot.PositionSource);
        Assert.True(slot.PositionIsInference);
        Assert.False(slot.IsMe);
    }
}
