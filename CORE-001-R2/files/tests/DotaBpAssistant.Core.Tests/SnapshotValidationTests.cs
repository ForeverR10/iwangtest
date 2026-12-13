using DotaBpAssistant.Core.Draft;
using DotaBpAssistant.Core.Serialization;

namespace DotaBpAssistant.Core.Tests;

/// <summary>
/// <see cref="DraftSession.Restore"/> is the resume path: a client that quit mid-draft comes
/// back through it. These tests drive it directly, with hand-built snapshots, because
/// "the JSON parses" says nothing about whether the state is a draft. Every case is a state
/// that cannot be reached by playing 2-2-1, and every one of them must be refused rather than
/// repaired.
/// </summary>
public class SnapshotValidationTests
{
    private static DraftSnapshot Fresh() => TestDrafts.Session().ToSnapshot();

    private static SlotSnapshot Slot(DraftSnapshot snapshot, Side side, int index)
        => snapshot.Slots.Single(s => s.Side == side && s.Slot == index);

    private static DraftSnapshot Edit(DraftSnapshot snapshot, Side side, int index, Func<SlotSnapshot, SlotSnapshot> change)
        => snapshot with
        {
            Slots = snapshot.Slots
                .Select(s => s.Side == side && s.Slot == index ? change(s) : s)
                .ToArray(),
        };

    /// <summary>A pick recorded for one slot, without any observation behind it.</summary>
    private static SlotSnapshot Picked(SlotSnapshot slot, int round, HeroId hero)
        => slot with { SubmittedRound = round, SubmittedHero = hero.Value };

    private static DraftDocumentException Refused(DraftSnapshot snapshot)
        => Assert.Throws<DraftDocumentException>(() => DraftSession.Restore(snapshot));

    [Fact]
    public void A_stage_that_is_not_a_stage_is_refused()
    {
        var error = Refused(Fresh() with { Stage = (DraftStage)9 });

        Assert.Equal("invalid_stage", error.Code);
    }

    [Fact]
    public void A_negative_revision_is_refused()
    {
        var error = Refused(Fresh() with { Revision = -1 });

        Assert.Equal("invalid_revision", error.Code);
    }

    [Fact]
    public void A_snapshot_that_skips_to_the_final_round_is_refused()
    {
        // The reviewer's case: Round 3, nothing submitted. Accepting it would let two picks
        // per side reveal through to Complete, skipping four picks that were never made.
        var error = Refused(Fresh() with { Stage = DraftStage.Round3 });

        Assert.Equal("round_history_inconsistent", error.Code);
    }

    [Fact]
    public void A_snapshot_that_claims_round_two_without_finishing_round_one_is_refused()
    {
        var error = Refused(Fresh() with { Stage = DraftStage.Round2 });

        Assert.Equal("round_history_inconsistent", error.Code);
    }

    [Fact]
    public void A_pick_in_a_round_that_has_not_started_is_refused()
    {
        var error = Refused(Edit(Fresh(), Side.Radiant, 0, slot => Picked(slot, 2, TestDrafts.Axe)));

        Assert.Equal("round_out_of_order", error.Code);
    }

    [Fact]
    public void A_submitted_round_outside_one_to_three_is_refused()
    {
        var error = Refused(Edit(Fresh(), Side.Radiant, 0, slot => Picked(slot, 4, TestDrafts.Axe)));

        Assert.Equal("invalid_submitted_round", error.Code);
    }

    [Fact]
    public void A_pick_record_without_a_hero_is_refused()
    {
        var error = Refused(Edit(Fresh(), Side.Radiant, 0, slot => slot with { SubmittedRound = 1, SubmittedHero = null }));

        Assert.Equal("inconsistent_slot", error.Code);
    }

    [Fact]
    public void A_revealed_slot_without_a_pick_record_is_refused()
    {
        var error = Refused(Edit(Fresh(), Side.Radiant, 0, slot => slot with { Revealed = true, SubmittedRound = null }));

        Assert.Equal("inconsistent_slot", error.Code);
    }

    [Fact]
    public void A_revealed_hero_that_disagrees_with_the_pick_record_is_refused()
    {
        var snapshot = Fresh() with { Stage = DraftStage.Round2 };
        snapshot = Edit(snapshot, Side.Radiant, 0, slot => Picked(slot, 1, TestDrafts.Axe) with { Revealed = true, RevealedHero = TestDrafts.Bane.Value });

        var error = Refused(snapshot);

        Assert.Equal("inconsistent_slot", error.Code);
        Assert.Contains("pick record", error.Message);
    }

    [Fact]
    public void A_snapshot_that_drops_a_slot_is_refused()
    {
        var snapshot = Fresh();
        var missing = snapshot with { Slots = snapshot.Slots.Take(9).ToArray() };

        var error = Refused(missing);

        Assert.Equal("incomplete_slots", error.Code);
    }

    [Fact]
    public void A_snapshot_with_a_duplicate_slot_is_refused()
    {
        var snapshot = Fresh();
        var doubled = snapshot with { Slots = snapshot.Slots.Append(Slot(snapshot, Side.Radiant, 0)).ToArray() };

        var error = Refused(doubled);

        Assert.Equal("duplicate_slot", error.Code);
    }

    [Fact]
    public void A_side_that_holds_more_picks_than_the_round_allows_is_refused()
    {
        var snapshot = Fresh();
        for (var index = 0; index < 3; index++)
            snapshot = Edit(snapshot, Side.Radiant, index, slot => Picked(slot, 1, TestDrafts.Roster[index]));

        var error = Refused(snapshot);

        Assert.Equal("round_history_inconsistent", error.Code);
    }

    [Fact]
    public void A_closed_round_that_is_not_fully_revealed_is_refused()
    {
        // Round 1 is closed by moving to Round 2, but only one of the two picks was revealed.
        var snapshot = Fresh() with { Stage = DraftStage.Round2 };
        snapshot = Edit(snapshot, Side.Radiant, 0, slot => Picked(slot, 1, TestDrafts.Axe) with { Revealed = true, RevealedHero = TestDrafts.Axe.Value });
        snapshot = Edit(snapshot, Side.Radiant, 1, slot => Picked(slot, 1, TestDrafts.Bane));
        snapshot = Edit(snapshot, Side.Dire, 0, slot => Picked(slot, 1, TestDrafts.Chen) with { Revealed = true, RevealedHero = TestDrafts.Chen.Value });
        snapshot = Edit(snapshot, Side.Dire, 1, slot => Picked(slot, 1, TestDrafts.Drow) with { Revealed = true, RevealedHero = TestDrafts.Drow.Value });

        var error = Refused(snapshot);

        Assert.Equal("round_history_inconsistent", error.Code);
    }

    [Fact]
    public void An_undefined_presence_state_is_refused()
    {
        var error = Refused(Edit(Fresh(), Side.Dire, 0, slot => slot with { HasObservation = true, Presence = (PresenceState)9 }));

        Assert.Equal("invalid_presence", error.Code);
    }

    [Fact]
    public void A_slot_that_says_it_was_never_read_cannot_carry_a_reading()
    {
        var error = Refused(Edit(Fresh(), Side.Dire, 0, slot => slot with { HasObservation = false, Presence = PresenceState.Occupied }));

        Assert.Equal("inconsistent_slot", error.Code);
    }

    [Fact]
    public void A_marker_that_is_not_a_position_is_refused()
    {
        var snapshot = Fresh() with
        {
            QueueMarkers = new Dictionary<string, LanePosition> { ["radiant:0"] = (LanePosition)9 },
        };

        var error = Refused(snapshot);

        Assert.Equal("invalid_position", error.Code);
    }

    [Fact]
    public void A_marker_key_that_is_not_a_slot_is_refused()
    {
        var snapshot = Fresh() with
        {
            QueueMarkers = new Dictionary<string, LanePosition> { ["blue:0"] = LanePosition.Pos1 },
        };

        var error = Refused(snapshot);

        Assert.Equal("invalid_marker", error.Code);
    }

    [Fact]
    public void An_unknown_pool_that_lists_heroes_is_refused()
    {
        var snapshot = Fresh() with
        {
            Pool = new PoolSnapshot { State = HeroPoolState.Unknown, Heroes = new[] { TestDrafts.Axe.Value } },
        };

        var error = Refused(snapshot);

        Assert.Equal("inconsistent_pool", error.Code);
    }

    [Fact]
    public void An_inferred_position_on_your_own_slot_is_refused()
    {
        var session = DraftSession.Start(TestDrafts.Options(me: TestDrafts.Radiant0));
        var snapshot = Edit(session.ToSnapshot(), Side.Radiant, 0, slot => slot with { InferredPosition = LanePosition.Pos1 });

        var error = Refused(snapshot);

        // Q4 is a rule about the state, not about one command: a snapshot cannot smuggle in
        // what SetPosition refuses.
        Assert.Equal("inferred_not_allowed_for_me", error.Code);
    }

    [Fact]
    public void A_correction_with_an_unknown_source_is_refused()
    {
        var session = TestDrafts.Session();
        session.Observe(TestDrafts.Radiant0, SlotObservation.Occupied(TestDrafts.Axe, ConfirmationState.Tentative));
        session.CorrectSlot(TestDrafts.Radiant0, PresenceState.Occupied, TestDrafts.Bane);

        var snapshot = Edit(session.ToSnapshot(), Side.Radiant, 0, slot => slot with
        {
            Override = slot.Override! with { Source = "vision" },
        });

        var error = Refused(snapshot);

        Assert.Equal("invalid_override_source", error.Code);
    }

    [Fact]
    public void An_active_correction_in_the_revoked_field_is_refused()
    {
        var session = TestDrafts.Session();
        session.CorrectSlot(TestDrafts.Radiant0, PresenceState.Occupied, TestDrafts.Bane);

        var snapshot = Edit(session.ToSnapshot(), Side.Radiant, 0, slot => slot with
        {
            LastRevoked = slot.Override! with { Revoked = false },
        });

        var error = Refused(snapshot);

        Assert.Equal("inconsistent_slot", error.Code);
    }

    [Fact]
    public void A_restored_round_two_snapshot_still_finishes_two_two_one()
    {
        // The positive case the negatives are there to protect: a legal snapshot resumes and
        // the machine keeps its shape, so the validator is not simply refusing everything.
        var board = new Board(TestDrafts.Session());
        board.PlayRound();

        var restored = DraftSession.Restore(DraftJson.ReadSnapshot(DraftJson.Write(board.Session.ToSnapshot())));
        new Board(restored, TestDrafts.Roster.Skip(4).ToArray()).PlayToCompletion();

        Assert.True(restored.IsComplete);
        Assert.Equal(5, restored.TotalSubmitted(Side.Radiant));
        Assert.Equal(5, restored.TotalSubmitted(Side.Dire));
        Assert.Equal(2, DraftRounds.QuotaOfRound(1));
        Assert.Equal(1, DraftRounds.QuotaOfRound(3));
    }

    [Fact]
    public void A_completed_draft_round_trips_unchanged()
    {
        // Every state the machine can reach must be restorable, or the validator is too
        // strict in a way the negative tests would never show.
        var board = new Board(TestDrafts.Session());
        board.PlayToCompletion();

        var restored = DraftSession.Restore(DraftJson.ReadSnapshot(DraftJson.Write(board.Session.ToSnapshot())));

        Assert.Equal(DraftStage.Complete, restored.Stage);
        Assert.Equal(
            DraftJson.Write(board.Session.BuildContext()),
            DraftJson.Write(restored.BuildContext()));
    }

    [Fact]
    public void A_null_entry_in_the_slot_list_is_a_document_error_when_built_in_memory()
    {
        // Restore is the entry point for documents Core did not write. A null entry must come
        // back as a refusal, not as a null reference escaping from the middle of a loop.
        var broken = Fresh() with { Slots = new SlotSnapshot[] { null!, Slot(Fresh(), Side.Radiant, 1) } };

        var error = Refused(broken);

        Assert.Equal("null_slot", error.Code);
        Assert.Contains("position 0", error.Message);
    }

    [Fact]
    public void A_null_entry_later_in_the_slot_list_names_its_position()
    {
        var fresh = Fresh();
        var entries = fresh.Slots.ToArray();
        entries[^1] = null!;

        var error = Refused(fresh with { Slots = entries });

        Assert.Equal("null_slot", error.Code);
        Assert.Contains($"position {entries.Length - 1}", error.Message);
    }

    [Fact]
    public void A_null_entry_that_came_from_json_is_refused_with_the_same_code()
    {
        // The deserialiser hands null array elements over as-is, so this is the path a real
        // malformed file takes. Parsing must not be where it turns into a crash.
        var json = DraftJson.Write(Fresh()).Replace("\"slots\": [", "\"slots\": [ null,", StringComparison.Ordinal);
        Assert.Contains("\"slots\": [ null,", json);

        var parsed = DraftJson.ReadSnapshot(json);
        var error = Refused(parsed);

        Assert.Equal("null_slot", error.Code);
    }
}
