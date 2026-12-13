using DotaBpAssistant.Core.Draft;

namespace DotaBpAssistant.Core.Tests;

public class IllegalTransitionTests
{
    [Fact]
    public void A_pick_after_completion_is_refused()
    {
        var board = new Board(TestDrafts.Session());
        board.PlayToCompletion();

        var error = Assert.Throws<DraftRuleException>(
            () => board.Session.Submit(new SlotId(Side.Radiant, 4), TestDrafts.Axe));

        Assert.Equal("draft_complete", error.Rule);
    }

    [Fact]
    public void A_reveal_after_completion_is_refused()
    {
        var board = new Board(TestDrafts.Session());
        board.PlayToCompletion();

        var error = Assert.Throws<DraftRuleException>(() => board.Session.Reveal());

        Assert.Equal("draft_complete", error.Rule);
    }

    [Fact]
    public void A_slot_cannot_pick_twice_in_the_same_round()
    {
        var session = TestDrafts.Session();
        session.Submit(TestDrafts.Radiant0, TestDrafts.Axe);

        var error = Assert.Throws<DraftRuleException>(
            () => session.Submit(TestDrafts.Radiant0, TestDrafts.Bane));

        Assert.Equal("slot_already_picked", error.Rule);
        Assert.Contains("radiant:0", error.Message);
    }

    [Fact]
    public void A_slot_that_was_revealed_cannot_pick_again()
    {
        var board = new Board(TestDrafts.Session());
        board.PlayRound();

        var error = Assert.Throws<DraftRuleException>(
            () => board.Session.Submit(TestDrafts.Radiant0, board.Take()));

        Assert.Equal("slot_already_confirmed", error.Rule);
    }

    [Fact]
    public void A_side_cannot_exceed_the_round_quota()
    {
        var session = TestDrafts.Session();
        session.Submit(TestDrafts.Radiant0, TestDrafts.Axe);
        session.Submit(TestDrafts.Radiant1, TestDrafts.Bane);

        var error = Assert.Throws<DraftRuleException>(
            () => session.Submit(new SlotId(Side.Radiant, 2), TestDrafts.Chen));

        Assert.Equal("round_quota_exceeded", error.Rule);
        Assert.Contains("radiant already holds 2 of 2", error.Message);
        Assert.Equal(2, session.SubmittedThisRound(Side.Radiant));
    }

    [Fact]
    public void A_stale_round_index_is_refused_on_submit()
    {
        var session = TestDrafts.Session();

        var error = Assert.Throws<DraftRuleException>(
            () => session.Submit(TestDrafts.Radiant0, TestDrafts.Axe, roundIndex: 2));

        Assert.Equal("stale_round", error.Rule);
        Assert.Contains("while round 1 is open", error.Message);
        Assert.Equal(0, session.SubmittedThisRound(Side.Radiant));
    }

    [Fact]
    public void A_stale_round_index_is_refused_on_reveal()
    {
        var board = new Board(TestDrafts.Session());
        board.FillRound();

        var error = Assert.Throws<DraftRuleException>(() => board.Session.Reveal(roundIndex: 2));

        Assert.Equal("stale_round", error.Rule);
        Assert.Equal(DraftStage.Round1, board.Session.Stage);
    }

    [Fact]
    public void The_same_hero_cannot_be_picked_by_both_sides()
    {
        var session = TestDrafts.Session();
        session.Submit(TestDrafts.Radiant0, TestDrafts.Axe);

        var error = Assert.Throws<DraftRuleException>(
            () => session.Submit(TestDrafts.Dire0, TestDrafts.Axe));

        Assert.Equal("hero_unavailable", error.Rule);
        Assert.Contains("already_picked", error.Message);
    }
}
