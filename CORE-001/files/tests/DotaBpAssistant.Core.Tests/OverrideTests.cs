using DotaBpAssistant.Core.Draft;

namespace DotaBpAssistant.Core.Tests;

public class OverrideTests
{
    [Fact]
    public void A_correction_on_an_enemy_slot_takes_effect()
    {
        var session = TestDrafts.Session();
        session.Observe(TestDrafts.Dire1, SlotObservation.Occupied(TestDrafts.Axe, ConfirmationState.Tentative));

        session.CorrectSlot(TestDrafts.Dire1, PresenceState.Occupied, TestDrafts.Bane);

        Assert.Equal(TestDrafts.Bane, session.Effective(TestDrafts.Dire1).Hero);
    }

    [Fact]
    public void A_correction_on_your_own_slot_takes_effect()
    {
        var session = DraftSession.Start(TestDrafts.Options(me: TestDrafts.Radiant0));
        session.Observe(TestDrafts.Radiant0, SlotObservation.Occupied(TestDrafts.Axe, ConfirmationState.Tentative));

        session.CorrectSlot(TestDrafts.Radiant0, PresenceState.Occupied, TestDrafts.Chen);

        Assert.Equal(TestDrafts.Chen, session.Effective(TestDrafts.Radiant0).Hero);
        Assert.True(session.Effective(TestDrafts.Radiant0).IsOverridden);
    }

    [Fact]
    public void Automatic_observations_do_not_overwrite_a_correction()
    {
        var session = TestDrafts.Session();
        session.Observe(TestDrafts.Radiant0, SlotObservation.Occupied(TestDrafts.Axe, ConfirmationState.Tentative));
        session.CorrectSlot(TestDrafts.Radiant0, PresenceState.Occupied, TestDrafts.Bane);

        session.Observe(TestDrafts.Radiant0, SlotObservation.Occupied(TestDrafts.Chen, ConfirmationState.Confirmed));

        var slot = session.Effective(TestDrafts.Radiant0);
        Assert.Equal(TestDrafts.Bane, slot.Hero);
        Assert.Equal(ConfirmationState.Confirmed, slot.Confirmation);
        Assert.True(slot.IsOverridden);
    }

    [Fact]
    public void Revoking_falls_back_to_the_latest_observation()
    {
        var session = TestDrafts.Session();
        session.Observe(TestDrafts.Radiant0, SlotObservation.Occupied(TestDrafts.Axe, ConfirmationState.Tentative));
        session.CorrectSlot(TestDrafts.Radiant0, PresenceState.Occupied, TestDrafts.Bane);
        session.Observe(TestDrafts.Radiant0, SlotObservation.Occupied(TestDrafts.Chen, ConfirmationState.Tentative));

        session.RevokeCorrection(TestDrafts.Radiant0);

        var slot = session.Effective(TestDrafts.Radiant0);
        Assert.Equal(TestDrafts.Chen, slot.Hero);
        Assert.False(slot.IsOverridden);
    }

    [Fact]
    public void Revoking_without_a_correction_is_refused()
    {
        var session = TestDrafts.Session();

        var error = Assert.Throws<DraftRuleException>(() => session.RevokeCorrection(TestDrafts.Radiant0));

        Assert.Equal("no_active_override", error.Rule);
    }

    [Fact]
    public void A_correction_does_not_change_confirmation()
    {
        var session = TestDrafts.Session();
        session.Observe(TestDrafts.Dire0, SlotObservation.Occupied(TestDrafts.Axe, ConfirmationState.Tentative));

        session.CorrectSlot(TestDrafts.Dire0, PresenceState.Occupied, TestDrafts.Bane);

        Assert.Equal(ConfirmationState.Tentative, session.Effective(TestDrafts.Dire0).Confirmation);
    }

    [Fact]
    public void A_correction_on_a_confirmed_slot_keeps_it_confirmed()
    {
        var board = new Board(TestDrafts.Session());
        board.PlayRound();

        var revealed = board.Session.Effective(TestDrafts.Radiant0).Hero;
        Assert.NotNull(revealed);

        board.Session.CorrectSlot(TestDrafts.Radiant0, PresenceState.Occupied, TestDrafts.Jakiro);

        var slot = board.Session.Effective(TestDrafts.Radiant0);
        Assert.Equal(TestDrafts.Jakiro, slot.Hero);
        Assert.Equal(ConfirmationState.Confirmed, slot.Confirmation);
    }

    [Fact]
    public void The_correction_records_the_observation_it_replaced()
    {
        var session = TestDrafts.Session();
        session.Observe(TestDrafts.Dire2, SlotObservation.Occupied(TestDrafts.Axe, ConfirmationState.Tentative));

        var stamp = new DateTimeOffset(2026, 12, 14, 1, 0, 0, TimeSpan.FromHours(8));
        session.CorrectSlot(new SlotId(Side.Dire, 2), PresenceState.Occupied, TestDrafts.Bane, stamp);

        var over = session.LastOverride(new SlotId(Side.Dire, 2));
        Assert.NotNull(over);
        Assert.Equal(new SlotId(Side.Dire, 2), over!.Target);
        Assert.Equal(TestDrafts.Axe, over.ObservedHeroBefore);
        Assert.Equal(PresenceState.Occupied, over.ObservedPresenceBefore);
        Assert.Equal(TestDrafts.Bane, over.Hero);
        Assert.Equal(SlotOverride.ManualSource, over.Source);
        Assert.Equal(stamp, over.RecordedAt);
        Assert.False(over.Revoked);
    }

    [Fact]
    public void Correcting_twice_keeps_the_latest_and_reads_the_current_observation()
    {
        var session = TestDrafts.Session();
        session.Observe(TestDrafts.Radiant0, SlotObservation.Occupied(TestDrafts.Axe, ConfirmationState.Tentative));
        session.CorrectSlot(TestDrafts.Radiant0, PresenceState.Occupied, TestDrafts.Bane);

        session.Observe(TestDrafts.Radiant0, SlotObservation.Occupied(TestDrafts.Chen, ConfirmationState.Tentative));
        session.CorrectSlot(TestDrafts.Radiant0, PresenceState.Occupied, TestDrafts.Drow);

        Assert.Equal(TestDrafts.Drow, session.Effective(TestDrafts.Radiant0).Hero);
        Assert.Equal(TestDrafts.Chen, session.LastOverride(TestDrafts.Radiant0)!.ObservedHeroBefore);
    }

    [Fact]
    public void A_revoked_correction_is_kept_for_display_but_not_applied()
    {
        var session = TestDrafts.Session();
        session.Observe(TestDrafts.Radiant0, SlotObservation.Occupied(TestDrafts.Axe, ConfirmationState.Tentative));
        session.CorrectSlot(TestDrafts.Radiant0, PresenceState.Occupied, TestDrafts.Bane);
        session.RevokeCorrection(TestDrafts.Radiant0);

        var over = session.LastOverride(TestDrafts.Radiant0);
        Assert.NotNull(over);
        Assert.True(over!.Revoked);
        Assert.Equal(TestDrafts.Axe, session.Effective(TestDrafts.Radiant0).Hero);
        Assert.False(session.HasActiveOverride(TestDrafts.Radiant0));
    }

    [Fact]
    public void A_hero_correction_leaves_the_position_alone()
    {
        var session = DraftSession.Start(TestDrafts.Options(
            markers: new[] { TestDrafts.Marker(Side.Radiant, 0, LanePosition.Pos2) }));
        session.Observe(TestDrafts.Radiant0, SlotObservation.Occupied(TestDrafts.Axe, ConfirmationState.Tentative));

        session.CorrectSlot(TestDrafts.Radiant0, PresenceState.Occupied, TestDrafts.Bane);

        Assert.Equal(PositionSource.QueueMarker, session.Effective(TestDrafts.Radiant0).Position.Source);
        Assert.Equal(LanePosition.Pos2, session.Effective(TestDrafts.Radiant0).Position.Position);
    }

    [Fact]
    public void A_position_correction_leaves_the_hero_alone()
    {
        var session = TestDrafts.Session();
        session.Observe(TestDrafts.Radiant0, SlotObservation.Occupied(TestDrafts.Axe, ConfirmationState.Tentative));

        session.SetPosition(TestDrafts.Radiant0, LanePosition.Pos1, PositionSource.Manual);

        Assert.Equal(TestDrafts.Axe, session.Effective(TestDrafts.Radiant0).Hero);
        Assert.False(session.Effective(TestDrafts.Radiant0).IsOverridden);
    }

    [Fact]
    public void The_context_marks_an_overridden_slot()
    {
        var session = TestDrafts.Session();
        session.CorrectSlot(TestDrafts.Dire4, PresenceState.Occupied, TestDrafts.Hood);

        var context = session.BuildContext();
        var slot = context.Sides.Single(s => s.Side == Side.Dire).Slots[4];
        Assert.True(slot.IsOverridden);
        Assert.Equal(TestDrafts.Hood.Value, slot.HeroId);
        Assert.Equal(PresenceState.Occupied, slot.Presence);
    }
}
