using DotaBpAssistant.Core.Draft;
using DotaBpAssistant.Core.Serialization;

namespace DotaBpAssistant.Core.Tests;

public class SerializationTests
{
    private static DraftSession Restore(DraftSession session)
        => DraftSession.Restore(DraftJson.ReadSnapshot(DraftJson.Write(session.ToSnapshot())));

    [Fact]
    public void A_snapshot_restores_the_stage_and_the_picks()
    {
        var board = new Board(TestDrafts.Session());
        board.PlayRound();
        board.Session.Submit(new SlotId(Side.Radiant, 2), board.Take());

        var restored = Restore(board.Session);

        Assert.Equal(board.Session.Stage, restored.Stage);
        Assert.Equal(board.Session.Round, restored.Round);
        Assert.Equal(board.Session.Revision, restored.Revision);
        Assert.Equal(board.Session.TotalSubmitted(Side.Radiant), restored.TotalSubmitted(Side.Radiant));
        Assert.Equal(board.Session.SubmittedThisRound(Side.Radiant), restored.SubmittedThisRound(Side.Radiant));
        Assert.Equal(TestDrafts.Axe, restored.Effective(TestDrafts.Radiant0).Hero);
        Assert.Equal(ConfirmationState.Confirmed, restored.Effective(TestDrafts.Radiant0).Confirmation);
    }

    [Fact]
    public void A_snapshot_restores_the_observation_layer()
    {
        var session = TestDrafts.Session();
        session.Observe(new SlotId(Side.Dire, 3), SlotObservation.Occupied(TestDrafts.Hood, ConfirmationState.Tentative));
        session.Observe(new SlotId(Side.Dire, 4), SlotObservation.Unreadable);

        var restored = Restore(session);

        Assert.Equal(TestDrafts.Hood, restored.Effective(new SlotId(Side.Dire, 3)).Hero);
        Assert.Equal(PresenceState.Unknown, restored.Effective(new SlotId(Side.Dire, 4)).Presence);
        Assert.Equal(PresenceState.NotDrawn, restored.Effective(TestDrafts.Dire0).Presence);
    }

    [Fact]
    public void A_snapshot_restores_a_locked_correction()
    {
        var session = TestDrafts.Session();
        session.Observe(TestDrafts.Radiant0, SlotObservation.Occupied(TestDrafts.Axe, ConfirmationState.Tentative));
        session.CorrectSlot(TestDrafts.Radiant0, PresenceState.Occupied, TestDrafts.Bane);

        var restored = Restore(session);

        Assert.True(restored.HasActiveOverride(TestDrafts.Radiant0));
        Assert.Equal(TestDrafts.Bane, restored.Effective(TestDrafts.Radiant0).Hero);

        var over = restored.LastOverride(TestDrafts.Radiant0);
        Assert.NotNull(over);
        Assert.Equal(TestDrafts.Radiant0, over!.Target);
        Assert.Equal(TestDrafts.Axe, over.ObservedHeroBefore);

        // The lock is part of the state, not a rendering detail: a fresh observation after
        // the restore must still not win.
        restored.Observe(TestDrafts.Radiant0, SlotObservation.Occupied(TestDrafts.Chen, ConfirmationState.Tentative));
        Assert.Equal(TestDrafts.Bane, restored.Effective(TestDrafts.Radiant0).Hero);
    }

    [Fact]
    public void A_snapshot_restores_a_revoked_correction()
    {
        var session = TestDrafts.Session();
        session.Observe(TestDrafts.Radiant0, SlotObservation.Occupied(TestDrafts.Axe, ConfirmationState.Tentative));
        session.CorrectSlot(TestDrafts.Radiant0, PresenceState.Occupied, TestDrafts.Bane);
        session.RevokeCorrection(TestDrafts.Radiant0);

        var restored = Restore(session);

        Assert.False(restored.HasActiveOverride(TestDrafts.Radiant0));
        Assert.Equal(TestDrafts.Axe, restored.Effective(TestDrafts.Radiant0).Hero);

        var over = restored.LastOverride(TestDrafts.Radiant0);
        Assert.NotNull(over);
        Assert.True(over!.Revoked);
    }

    [Fact]
    public void A_snapshot_restores_positions_and_markers()
    {
        var session = DraftSession.Start(TestDrafts.Options(
            markers: new[] { TestDrafts.Marker(Side.Radiant, 0, LanePosition.Pos1) }));
        session.SetPosition(TestDrafts.Radiant0, LanePosition.Pos3, PositionSource.Manual);
        session.SetPosition(new SlotId(Side.Dire, 2), LanePosition.Pos4, PositionSource.Inferred);

        var restored = Restore(session);

        Assert.Equal(PositionSource.Manual, restored.Effective(TestDrafts.Radiant0).Position.Source);
        Assert.Equal(LanePosition.Pos3, restored.Effective(TestDrafts.Radiant0).Position.Position);
        Assert.Equal(PositionSource.Inferred, restored.Effective(new SlotId(Side.Dire, 2)).Position.Source);

        // The marker is still underneath the manual position.
        restored.SetPosition(TestDrafts.Radiant0, LanePosition.Unknown, PositionSource.Manual);
        Assert.Equal(PositionSource.QueueMarker, restored.Effective(TestDrafts.Radiant0).Position.Source);
        Assert.Equal(LanePosition.Pos1, restored.Effective(TestDrafts.Radiant0).Position.Position);
    }

    [Fact]
    public void A_snapshot_restores_your_own_slot_and_its_inference_rule()
    {
        var session = DraftSession.Start(TestDrafts.Options(
            DraftMode.NormalAllPick, me: new SlotId(Side.Dire, 2)));

        var restored = Restore(session);

        Assert.Equal(new SlotId(Side.Dire, 2), restored.Me);
        Assert.True(restored.Effective(new SlotId(Side.Dire, 2)).IsMe);
        var error = Assert.Throws<DraftRuleException>(
            () => restored.SetPosition(new SlotId(Side.Dire, 2), LanePosition.Pos1, PositionSource.Inferred));
        Assert.Equal("inferred_not_allowed_for_me", error.Rule);
    }

    [Fact]
    public void A_restored_session_produces_an_identical_context()
    {
        var board = new Board(TestDrafts.Session(markers: new[]
        {
            TestDrafts.Marker(Side.Radiant, 0, LanePosition.Pos1),
        }));
        board.PlayRound();
        board.Session.Observe(new SlotId(Side.Dire, 4), SlotObservation.Occupied(TestDrafts.Jakiro, ConfirmationState.Tentative));
        board.Session.CorrectSlot(new SlotId(Side.Dire, 4), PresenceState.Occupied, TestDrafts.Hood);
        board.Session.SetPosition(new SlotId(Side.Dire, 1), LanePosition.Pos5, PositionSource.Manual);

        var restored = Restore(board.Session);

        Assert.Equal(
            DraftJson.Write(board.Session.BuildContext()),
            DraftJson.Write(restored.BuildContext()));
    }

    [Fact]
    public void A_snapshot_with_a_wrong_kind_is_refused()
    {
        var json = DraftJson.Write(TestDrafts.Session().ToSnapshot())
            .Replace("\"draft_snapshot\"", "\"roster_context\"");

        var error = Assert.Throws<DraftDocumentException>(() => DraftJson.ReadSnapshot(json));
        Assert.Equal("wrong_kind", error.Code);
    }

    [Fact]
    public void A_snapshot_from_another_schema_version_is_refused()
    {
        var current = DraftJson.SchemaVersion;
        var json = DraftJson.Write(TestDrafts.Session().ToSnapshot())
            .Replace($"\"schema_version\": {current}", $"\"schema_version\": {current + 1}");

        var error = Assert.Throws<DraftDocumentException>(() => DraftJson.ReadSnapshot(json));
        Assert.Equal("unsupported_schema_version", error.Code);
        Assert.Contains($"this build reads {current}", error.Message);
    }

    [Fact]
    public void A_snapshot_from_the_version_that_stored_picks_as_observations_is_refused()
    {
        // Version 2 described a pick only by its round, because Submit wrote the hero into
        // the observation layer. That bit of the state is gone, so the document cannot be
        // restored faithfully. Refusing it is the point: a "best effort" read would restore
        // a draft that looks fine and is wrong.
        var json = DraftJson.Write(TestDrafts.Session().ToSnapshot())
            .Replace($"\"schema_version\": {DraftJson.SchemaVersion}", "\"schema_version\": 2");

        var error = Assert.Throws<DraftDocumentException>(() => DraftJson.ReadSnapshot(json));
        Assert.Equal("unsupported_schema_version", error.Code);
    }

    [Fact]
    public void A_context_is_not_a_snapshot()
    {
        var json = DraftJson.Write(TestDrafts.Session().BuildContext());

        var error = Assert.Throws<DraftDocumentException>(() => DraftJson.ReadSnapshot(json));
        Assert.Equal("wrong_kind", error.Code);
    }

    [Fact]
    public void Malformed_json_is_refused()
    {
        var error = Assert.Throws<DraftDocumentException>(() => DraftJson.ReadSnapshot("{ this is not json"));
        Assert.Equal("malformed_json", error.Code);
    }

    [Fact]
    public void A_snapshot_whose_slot_contradicts_itself_is_refused()
    {
        var snapshot = TestDrafts.Session().ToSnapshot();
        var broken = snapshot with
        {
            Slots = snapshot.Slots
                .Select(s => s.Slot == 0 && s.Side == Side.Radiant
                    ? s with { Revealed = true, SubmittedRound = null }
                    : s)
                .ToArray(),
        };

        var error = Assert.Throws<DraftDocumentException>(() => DraftSession.Restore(broken));
        Assert.Equal("inconsistent_slot", error.Code);
    }

    [Fact]
    public void The_documents_speak_snake_case_and_string_enums()
    {
        var known = DraftJson.Write(TestDrafts.Session(DraftMode.RankedAllPick).BuildContext());

        Assert.Contains($"\"schema_version\": {DraftJson.SchemaVersion}", known);
        Assert.Contains("\"mode\": \"ranked_all_pick\"", known);
        Assert.Contains("\"mode_family\": \"all_pick\"", known);
        Assert.Contains("\"presence_state\": \"not_drawn\"", known);
        Assert.Contains("\"selection_confirmation\": \"unknown\"", known);
        Assert.Contains("\"position_source\": \"unknown\"", known);
        Assert.Contains("\"pool_state\": \"known\"", known);
        Assert.Contains("\"available\": [", known);

        // Same document shape, but an unknown pool must not claim an empty list.
        var unknown = DraftJson.Write(DraftSession.Start(TestDrafts.Options(pool: HeroPool.Unknown)).BuildContext());
        Assert.Contains("\"pool_state\": \"unknown\"", unknown);
        Assert.Contains("\"available\": null", unknown);
    }
}
