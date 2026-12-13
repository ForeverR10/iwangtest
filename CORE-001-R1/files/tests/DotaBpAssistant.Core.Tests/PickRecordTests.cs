using DotaBpAssistant.Core.Draft;
using DotaBpAssistant.Core.Serialization;

namespace DotaBpAssistant.Core.Tests;

/// <summary>
/// A pick event and a reading of the board are two different facts, and the normal pipeline
/// produces them in that order: vision sees a hero, then the pick is registered. These tests
/// pin the separation — a pick cannot be a duplicate of the reading that preceded it, cannot
/// erase that reading, and cannot lose a lock vision reported.
/// </summary>
public class PickRecordTests
{
    [Fact]
    public void A_pick_can_be_registered_after_vision_has_already_seen_it()
    {
        var session = TestDrafts.Session();
        session.Observe(TestDrafts.Radiant0, SlotObservation.Occupied(TestDrafts.Axe, ConfirmationState.Tentative));

        // The regression: the duplicate check used to scan the target slot too, so this threw
        // "already_picked" and the pick that vision had just seen could never be registered.
        session.Submit(TestDrafts.Radiant0, TestDrafts.Axe);

        var slot = session.Effective(TestDrafts.Radiant0);
        Assert.Equal(TestDrafts.Axe, slot.Hero);
        Assert.Equal(PresenceState.Occupied, slot.Presence);
        Assert.Equal(ConfirmationState.Tentative, slot.Confirmation);
        Assert.Equal(1, session.SubmittedThisRound(Side.Radiant));
    }

    [Fact]
    public void A_submit_does_not_create_a_reading_of_its_own()
    {
        var session = TestDrafts.Session();

        session.Submit(TestDrafts.Radiant0, TestDrafts.Axe);

        // Nothing has been seen yet. Registering a pick must not fabricate the evidence for
        // it — otherwise "Core saw this" and "Core was told this" become the same thing.
        Assert.Null(session.ObservationOf(TestDrafts.Radiant0));
        Assert.Equal(TestDrafts.Axe, session.Effective(TestDrafts.Radiant0).Hero);
    }

    [Fact]
    public void A_submit_leaves_the_reading_it_was_made_on_top_of()
    {
        var session = TestDrafts.Session();
        var reading = SlotObservation.Occupied(TestDrafts.Axe, ConfirmationState.Confirmed);
        session.Observe(TestDrafts.Radiant0, reading);

        session.Submit(TestDrafts.Radiant0, TestDrafts.Axe);

        Assert.Same(reading, session.ObservationOf(TestDrafts.Radiant0));
    }

    [Fact]
    public void A_submit_does_not_downgrade_a_reading_that_says_confirmed()
    {
        var session = TestDrafts.Session();
        session.Observe(TestDrafts.Radiant0, SlotObservation.Occupied(TestDrafts.Axe, ConfirmationState.Confirmed));

        session.Submit(TestDrafts.Radiant0, TestDrafts.Axe);

        // Submitting used to overwrite the observation with Tentative, silently turning a
        // locked pick into a guess.
        Assert.Equal(ConfirmationState.Confirmed, session.Effective(TestDrafts.Radiant0).Confirmation);
        Assert.Equal(ConfirmationState.Confirmed, session.ObservationOf(TestDrafts.Radiant0)!.Confirmation);
    }

    [Fact]
    public void A_hero_registered_for_another_slot_is_still_refused()
    {
        var session = TestDrafts.Session();
        session.Submit(TestDrafts.Radiant0, TestDrafts.Axe);

        var error = Assert.Throws<DraftRuleException>(() => session.Submit(TestDrafts.Dire0, TestDrafts.Axe));

        Assert.Equal("hero_unavailable", error.Rule);
        Assert.Contains("already_picked", error.Message);
    }

    [Fact]
    public void A_hero_seen_on_another_slot_is_still_refused()
    {
        var session = TestDrafts.Session();
        session.Observe(TestDrafts.Dire1, SlotObservation.Occupied(TestDrafts.Axe, ConfirmationState.Tentative));

        // Only the target slot is exempt, not the board: two of the same hero cannot coexist
        // no matter how Core learned about them.
        var error = Assert.Throws<DraftRuleException>(() => session.Submit(TestDrafts.Radiant0, TestDrafts.Axe));
        Assert.Contains("already_picked", error.Message);

        // And the documented way out is a correction on the slot that was misread.
        session.CorrectSlot(TestDrafts.Dire1, PresenceState.Empty, null);
        session.Submit(TestDrafts.Radiant0, TestDrafts.Axe);

        Assert.Equal(TestDrafts.Axe, session.Effective(TestDrafts.Radiant0).Hero);
    }

    [Fact]
    public void A_later_reading_does_not_override_a_registered_pick()
    {
        var session = TestDrafts.Session();
        session.Submit(TestDrafts.Radiant0, TestDrafts.Axe);

        session.Observe(TestDrafts.Radiant0, SlotObservation.Occupied(TestDrafts.Bane, ConfirmationState.Tentative));

        // The pick is a commitment, the reading is a hypothesis; the commitment wins. The
        // reading is not thrown away, it is still there and still readable.
        Assert.Equal(TestDrafts.Axe, session.Effective(TestDrafts.Radiant0).Hero);
        Assert.Equal(TestDrafts.Bane, session.ObservationOf(TestDrafts.Radiant0)!.Hero);
    }

    [Fact]
    public void Reveal_confirms_the_pick_record_not_the_reading()
    {
        var session = TestDrafts.Session();
        new Board(session).FillRound();

        // A late misread of an already-registered pick.
        session.Observe(TestDrafts.Radiant0, SlotObservation.Occupied(TestDrafts.Chen, ConfirmationState.Tentative));

        session.Reveal();

        var slot = session.Effective(TestDrafts.Radiant0);
        Assert.Equal(TestDrafts.Axe, slot.Hero);
        Assert.Equal(ConfirmationState.Confirmed, slot.Confirmation);

        var context = session.BuildContext();
        var confirmed = context.Sides.Single(s => s.Side == Side.Radiant).ConfirmedHeroes;
        Assert.Contains(TestDrafts.Axe.Value, confirmed);
        Assert.DoesNotContain(TestDrafts.Chen.Value, confirmed);
    }

    [Fact]
    public void A_registered_pick_survives_a_correction_and_its_revocation()
    {
        var session = TestDrafts.Session();
        session.Submit(TestDrafts.Radiant0, TestDrafts.Axe);

        session.CorrectSlot(TestDrafts.Radiant0, PresenceState.Occupied, TestDrafts.Bane);
        Assert.Equal(TestDrafts.Bane, session.Effective(TestDrafts.Radiant0).Hero);

        session.RevokeCorrection(TestDrafts.Radiant0);

        // Back to the pick record — not to "nothing", which is what a slot with no reading
        // and no pick would show.
        Assert.Equal(TestDrafts.Axe, session.Effective(TestDrafts.Radiant0).Hero);
        Assert.Equal(PresenceState.Occupied, session.Effective(TestDrafts.Radiant0).Presence);
    }

    [Fact]
    public void A_stale_empty_reading_does_not_hide_a_registered_pick()
    {
        var session = TestDrafts.Session();
        session.Observe(TestDrafts.Radiant0, SlotObservation.Empty);

        session.Submit(TestDrafts.Radiant0, TestDrafts.Axe);

        var slot = session.Effective(TestDrafts.Radiant0);
        Assert.Equal(PresenceState.Occupied, slot.Presence);
        Assert.Equal(TestDrafts.Axe, slot.Hero);
    }

    [Fact]
    public void The_pick_record_survives_a_snapshot_round_trip()
    {
        var session = TestDrafts.Session();
        session.Submit(TestDrafts.Radiant0, TestDrafts.Axe);
        session.Observe(TestDrafts.Radiant0, SlotObservation.Occupied(TestDrafts.Bane, ConfirmationState.Tentative));

        var restored = DraftSession.Restore(DraftJson.ReadSnapshot(DraftJson.Write(session.ToSnapshot())));

        // Both layers, each with its own value: the round trip must not collapse them.
        Assert.Equal(TestDrafts.Axe, restored.Effective(TestDrafts.Radiant0).Hero);
        Assert.Equal(TestDrafts.Bane, restored.ObservationOf(TestDrafts.Radiant0)!.Hero);
        Assert.Equal(1, restored.SubmittedThisRound(Side.Radiant));
    }
}
