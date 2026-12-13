using DotaBpAssistant.Core.Draft;
using DotaBpAssistant.Core.Serialization;

namespace DotaBpAssistant.Core.Tests;

/// <summary>
/// Confirmation belongs to a hero, not to a seat. A reading that says "locked" names the hero
/// it saw locked; Core must not report that state for a different hero — otherwise the
/// confirmed list it hands downstream names someone who was never confirmed.
/// </summary>
public class ConfirmationBindingTests
{
    private static IReadOnlyList<string> ConfirmedOn(DraftSession session, Side side)
        => session.BuildContext().Sides.Single(s => s.Side == side).ConfirmedHeroes;

    [Fact]
    public void A_reading_of_another_hero_does_not_confirm_the_registered_pick()
    {
        var session = TestDrafts.Session();
        session.Submit(TestDrafts.Radiant0, TestDrafts.Axe);

        // Vision now reports a completely different hero, and says it is locked.
        session.Observe(TestDrafts.Radiant0, SlotObservation.Occupied(TestDrafts.Bane, ConfirmationState.Confirmed));

        var slot = session.Effective(TestDrafts.Radiant0);

        // The pick still decides who is in the seat...
        Assert.Equal(TestDrafts.Axe, slot.Hero);

        // ...but Bane's lock is Bane's, so the pick is only the commitment it always was.
        Assert.Equal(ConfirmationState.Tentative, slot.Confirmation);
        Assert.Equal(TestDrafts.Bane, session.ObservationOf(TestDrafts.Radiant0)!.Hero);
        Assert.Equal(ConfirmationState.Confirmed, session.ObservationOf(TestDrafts.Radiant0)!.Confirmation);
    }

    [Fact]
    public void A_reading_of_another_hero_keeps_the_wrong_hero_out_of_the_confirmed_list()
    {
        var session = TestDrafts.Session();
        session.Submit(TestDrafts.Radiant0, TestDrafts.Axe);
        session.Observe(TestDrafts.Radiant0, SlotObservation.Occupied(TestDrafts.Bane, ConfirmationState.Confirmed));

        // This is the harm the rule prevents: a consumer reading ConfirmedHeroes would field
        // Axe as a locked pick on the strength of a lock vision reported for Bane.
        var confirmed = ConfirmedOn(session, Side.Radiant);
        Assert.DoesNotContain(TestDrafts.Axe.Value, confirmed);
        Assert.DoesNotContain(TestDrafts.Bane.Value, confirmed);

        var slot = session.BuildContext().Sides.Single(s => s.Side == Side.Radiant).Slots[0];
        Assert.Equal(TestDrafts.Axe.Value, slot.HeroId);
        Assert.Equal(ConfirmationState.Tentative, slot.SelectionConfirmation);
    }

    [Fact]
    public void A_reading_that_names_the_registered_pick_still_confirms_it()
    {
        var session = TestDrafts.Session();
        session.Submit(TestDrafts.Radiant0, TestDrafts.Axe);
        session.Observe(TestDrafts.Radiant0, SlotObservation.Occupied(TestDrafts.Axe, ConfirmationState.Confirmed));

        // The identity rule must not turn into "a pick is never confirmed".
        var slot = session.Effective(TestDrafts.Radiant0);
        Assert.Equal(TestDrafts.Axe, slot.Hero);
        Assert.Equal(ConfirmationState.Confirmed, slot.Confirmation);
        Assert.Contains(TestDrafts.Axe.Value, ConfirmedOn(session, Side.Radiant));
    }

    [Fact]
    public void A_conflicting_tentative_reading_leaves_the_pick_tentative()
    {
        var session = TestDrafts.Session();
        session.Submit(TestDrafts.Radiant0, TestDrafts.Axe);
        session.Observe(TestDrafts.Radiant0, SlotObservation.Occupied(TestDrafts.Bane, ConfirmationState.Tentative));

        var slot = session.Effective(TestDrafts.Radiant0);
        Assert.Equal(TestDrafts.Axe, slot.Hero);
        Assert.Equal(ConfirmationState.Tentative, slot.Confirmation);
        Assert.Empty(ConfirmedOn(session, Side.Radiant));
    }

    [Fact]
    public void The_confirmation_returns_once_the_reading_agrees_again()
    {
        var session = TestDrafts.Session();
        session.Submit(TestDrafts.Radiant0, TestDrafts.Axe);
        session.Observe(TestDrafts.Radiant0, SlotObservation.Occupied(TestDrafts.Bane, ConfirmationState.Confirmed));
        Assert.Equal(ConfirmationState.Tentative, session.Effective(TestDrafts.Radiant0).Confirmation);

        session.Observe(TestDrafts.Radiant0, SlotObservation.Occupied(TestDrafts.Axe, ConfirmationState.Confirmed));

        // A reading replaces the previous one wholesale, so the conflict does not linger.
        Assert.Equal(ConfirmationState.Confirmed, session.Effective(TestDrafts.Radiant0).Confirmation);
        Assert.Contains(TestDrafts.Axe.Value, ConfirmedOn(session, Side.Radiant));
    }

    [Fact]
    public void An_unregistered_reading_confirms_the_hero_it_names()
    {
        var session = TestDrafts.Session();
        var seat = new SlotId(Side.Dire, 3);
        session.Observe(seat, SlotObservation.Occupied(TestDrafts.Chen, ConfirmationState.Confirmed));

        // No pick, no correction: the reading is the only evidence and it does confirm.
        var slot = session.Effective(seat);
        Assert.Equal(TestDrafts.Chen, slot.Hero);
        Assert.Equal(ConfirmationState.Confirmed, slot.Confirmation);
        Assert.Contains(TestDrafts.Chen.Value, ConfirmedOn(session, Side.Dire));
    }

    [Fact]
    public void A_correction_that_empties_a_seat_leaves_nothing_confirmed()
    {
        var session = TestDrafts.Session();
        session.Observe(TestDrafts.Radiant0, SlotObservation.Occupied(TestDrafts.Axe, ConfirmationState.Confirmed));

        session.CorrectSlot(TestDrafts.Radiant0, PresenceState.Empty, null);

        // Q1 keeps a correction from re-deciding confirmation, but "confirmed" needs a hero
        // to be about, and the seat is now claimed empty.
        var slot = session.Effective(TestDrafts.Radiant0);
        Assert.Null(slot.Hero);
        Assert.Equal(ConfirmationState.Unknown, slot.Confirmation);
        Assert.Empty(ConfirmedOn(session, Side.Radiant));
    }

    [Fact]
    public void A_correction_that_renames_a_confirmed_seat_reports_the_new_hero_as_confirmed()
    {
        var session = TestDrafts.Session();
        session.Observe(TestDrafts.Radiant0, SlotObservation.Occupied(TestDrafts.Axe, ConfirmationState.Confirmed));

        session.CorrectSlot(TestDrafts.Radiant0, PresenceState.Occupied, TestDrafts.Bane);

        // Q1, the other half: the user correcting a misread hero is not re-deciding whether
        // the seat is settled — they are saying which hero is settled in it.
        var slot = session.Effective(TestDrafts.Radiant0);
        Assert.Equal(TestDrafts.Bane, slot.Hero);
        Assert.Equal(ConfirmationState.Confirmed, slot.Confirmation);
        Assert.Contains(TestDrafts.Bane.Value, ConfirmedOn(session, Side.Radiant));
    }

    [Fact]
    public void A_pick_whose_reading_disagrees_survives_a_snapshot_round_trip()
    {
        var session = TestDrafts.Session();
        session.Submit(TestDrafts.Radiant0, TestDrafts.Axe);
        session.Observe(TestDrafts.Radiant0, SlotObservation.Occupied(TestDrafts.Bane, ConfirmationState.Confirmed));

        var restored = DraftSession.Restore(DraftJson.ReadSnapshot(DraftJson.Write(session.ToSnapshot())));

        // Both layers, both values, and the same binding verdict: the round trip must not be
        // where the conflict gets resolved "accidentally".
        var slot = restored.Effective(TestDrafts.Radiant0);
        Assert.Equal(TestDrafts.Axe, slot.Hero);
        Assert.Equal(ConfirmationState.Tentative, slot.Confirmation);
        Assert.Equal(TestDrafts.Bane, restored.ObservationOf(TestDrafts.Radiant0)!.Hero);
        Assert.Equal(ConfirmationState.Confirmed, restored.ObservationOf(TestDrafts.Radiant0)!.Confirmation);
        Assert.DoesNotContain(TestDrafts.Axe.Value, ConfirmedOn(restored, Side.Radiant));
    }

    [Fact]
    public void A_pick_whose_reading_agrees_survives_a_snapshot_round_trip()
    {
        var session = TestDrafts.Session();
        session.Submit(TestDrafts.Radiant0, TestDrafts.Axe);
        session.Observe(TestDrafts.Radiant0, SlotObservation.Occupied(TestDrafts.Axe, ConfirmationState.Confirmed));

        var restored = DraftSession.Restore(DraftJson.ReadSnapshot(DraftJson.Write(session.ToSnapshot())));

        Assert.Equal(ConfirmationState.Confirmed, restored.Effective(TestDrafts.Radiant0).Confirmation);
        Assert.Contains(TestDrafts.Axe.Value, ConfirmedOn(restored, Side.Radiant));
    }

    [Fact]
    public void A_revealed_seat_stays_confirmed_even_if_a_late_reading_names_someone_else()
    {
        var session = TestDrafts.Session();
        var board = new Board(session);
        board.FillRound();

        var revealedHero = session.Effective(TestDrafts.Radiant0).Hero;
        Assert.NotNull(revealedHero);

        // Not one of the four heroes this round picked, so it cannot appear in the confirmed
        // list for any other reason.
        var other = TestDrafts.Hood;

        session.Observe(TestDrafts.Radiant0, SlotObservation.Occupied(other, ConfirmationState.Confirmed));
        session.Reveal();

        // A reveal is Core's own record that this seat is locked in, so it survives both a
        // misread and the reveal itself; the hero named is the pick record's.
        var slot = session.Effective(TestDrafts.Radiant0);
        Assert.Equal(revealedHero, slot.Hero);
        Assert.Equal(ConfirmationState.Confirmed, slot.Confirmation);
        Assert.Contains(revealedHero.Value, ConfirmedOn(session, Side.Radiant));
        Assert.DoesNotContain(other.Value, ConfirmedOn(session, Side.Radiant));
    }
}
