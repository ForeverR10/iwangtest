using DotaBpAssistant.Core.Draft;

namespace DotaBpAssistant.Core.Tests;

public class SlotStateTests
{
    [Fact]
    public void A_slot_that_was_never_observed_is_not_drawn()
    {
        var session = TestDrafts.Session();

        var slot = session.Effective(TestDrafts.Radiant0);
        Assert.Equal(PresenceState.NotDrawn, slot.Presence);
        Assert.Null(slot.Hero);
        Assert.Equal(ConfirmationState.Unknown, slot.Confirmation);
        Assert.False(slot.IsOverridden);
    }

    [Fact]
    public void An_occupied_slot_is_not_a_confirmed_pick()
    {
        var session = TestDrafts.Session();
        session.Observe(TestDrafts.Radiant0, SlotObservation.Occupied(TestDrafts.Axe, ConfirmationState.Tentative));

        var slot = session.Effective(TestDrafts.Radiant0);
        Assert.Equal(PresenceState.Occupied, slot.Presence);
        Assert.Equal(TestDrafts.Axe, slot.Hero);
        Assert.Equal(ConfirmationState.Tentative, slot.Confirmation);
        Assert.NotEqual(ConfirmationState.Confirmed, slot.Confirmation);
    }

    [Fact]
    public void An_occupied_slot_may_carry_no_identified_hero()
    {
        var session = TestDrafts.Session();
        session.Observe(TestDrafts.Dire1, SlotObservation.Occupied(null, ConfirmationState.Unknown));

        var slot = session.Effective(TestDrafts.Dire1);
        Assert.Equal(PresenceState.Occupied, slot.Presence);
        Assert.Null(slot.Hero);
    }

    [Fact]
    public void A_hero_cannot_be_observed_in_an_empty_slot()
    {
        var error = Assert.Throws<ArgumentException>(
            () => new SlotObservation(PresenceState.Empty, TestDrafts.Axe, ConfirmationState.Confirmed));

        Assert.Contains("Occupied", error.Message);
    }

    [Fact]
    public void The_latest_observation_wins()
    {
        var session = TestDrafts.Session();
        session.Observe(TestDrafts.Radiant0, SlotObservation.Occupied(TestDrafts.Axe, ConfirmationState.Tentative));
        session.Observe(TestDrafts.Radiant0, SlotObservation.Empty);

        var slot = session.Effective(TestDrafts.Radiant0);
        Assert.Equal(PresenceState.Empty, slot.Presence);
        Assert.Null(slot.Hero);
    }

    [Fact]
    public void An_unreadable_slot_is_left_unknown_rather_than_filled_in()
    {
        var session = TestDrafts.Session();
        session.Observe(TestDrafts.Dire0, SlotObservation.Unreadable);

        var slot = session.Effective(TestDrafts.Dire0);
        Assert.Equal(PresenceState.Unknown, slot.Presence);
        Assert.Equal(ConfirmationState.Unknown, slot.Confirmation);
        Assert.Equal(PositionAssignment.None, slot.Position);
    }

    [Fact]
    public void Vision_may_report_a_locked_pick()
    {
        var session = TestDrafts.Session();
        session.Observe(TestDrafts.Dire1, SlotObservation.Occupied(TestDrafts.Bane, ConfirmationState.Confirmed));

        Assert.Equal(ConfirmationState.Confirmed, session.Effective(TestDrafts.Dire1).Confirmation);
    }
}
