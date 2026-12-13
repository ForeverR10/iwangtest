using DotaBpAssistant.Core.Draft;

namespace DotaBpAssistant.Core.Tests;

public class RoundFlowTests
{
    [Fact]
    public void A_round_cannot_be_revealed_while_a_side_is_short()
    {
        var session = TestDrafts.Session();
        session.Submit(TestDrafts.Radiant0, TestDrafts.Axe);
        session.Submit(TestDrafts.Radiant1, TestDrafts.Bane);

        var error = Assert.Throws<DraftRuleException>(() => session.Reveal());

        Assert.Equal("round_incomplete", error.Rule);
        // Only the sides that are short are named: the message is a to-do list, not a table.
        Assert.Contains("dire 0/2", error.Message);
        Assert.DoesNotContain("radiant", error.Message);
        Assert.Equal(DraftStage.Round1, session.Stage);
    }

    [Fact]
    public void A_partly_filled_side_also_blocks_the_reveal()
    {
        var session = TestDrafts.Session();
        session.Submit(TestDrafts.Radiant0, TestDrafts.Axe);
        session.Submit(TestDrafts.Dire0, TestDrafts.Bane);

        var error = Assert.Throws<DraftRuleException>(() => session.Reveal());

        Assert.Equal("round_incomplete", error.Rule);
        Assert.Contains("radiant 1/2", error.Message);
        Assert.Contains("dire 1/2", error.Message);
    }

    [Fact]
    public void A_pick_stays_tentative_until_the_round_is_revealed()
    {
        var board = new Board(TestDrafts.Session());
        board.FillRound();

        var before = board.Session.Effective(TestDrafts.Radiant0);
        Assert.Equal(ConfirmationState.Tentative, before.Confirmation);
        Assert.Equal(TestDrafts.Axe, before.Hero);

        board.Reveal();

        var after = board.Session.Effective(TestDrafts.Radiant0);
        Assert.Equal(ConfirmationState.Confirmed, after.Confirmation);
    }

    [Fact]
    public void A_reveal_confirms_every_pick_of_the_round()
    {
        var session = TestDrafts.Session();
        new Board(session).FillRound().Reveal();

        foreach (var slot in session.EffectiveSlots().Where(s => s.Hero is not null))
            Assert.Equal(ConfirmationState.Confirmed, slot.Confirmation);

        Assert.Equal(4, session.EffectiveSlots().Count(s => s.Confirmation == ConfirmationState.Confirmed));
    }

    [Fact]
    public void The_rounds_run_two_two_one()
    {
        var board = new Board(TestDrafts.Session());

        Assert.Equal(2, board.Session.OpenRoundQuota);
        board.PlayRound();
        Assert.Equal(2, board.Session.OpenRoundQuota);
        board.PlayRound();
        Assert.Equal(1, board.Session.OpenRoundQuota);
        board.PlayRound();

        Assert.True(board.Session.IsComplete);
        Assert.Equal(DraftStage.Complete, board.Session.Stage);
    }

    [Fact]
    public void Three_rounds_leave_each_side_with_five_confirmed_picks()
    {
        var board = new Board(TestDrafts.Session());
        board.PlayToCompletion();

        foreach (var side in new[] { Side.Radiant, Side.Dire })
        {
            Assert.Equal(5, board.Session.TotalSubmitted(side));

            var context = board.Session.BuildContext();
            var sideContext = context.Sides.Single(s => s.Side == side);
            Assert.Equal(5, sideContext.ConfirmedHeroes.Count);
            Assert.All(sideContext.Slots, slot => Assert.Equal(ConfirmationState.Confirmed, slot.SelectionConfirmation));
        }
    }

    [Fact]
    public void The_context_reports_the_open_round_and_its_quota()
    {
        var board = new Board(TestDrafts.Session());
        board.PlayRound();

        var context = board.Session.BuildContext();
        Assert.Equal(2, context.Round);
        Assert.Equal(2, context.OpenRoundPicksPerSide);
        Assert.Equal(DraftPhase.Pick, context.Phase);
        Assert.Equal(2, context.Sides[0].ConfirmedHeroes.Count);
    }

    [Fact]
    public void A_completed_draft_reports_complete_and_stops_claiming_an_open_round()
    {
        var board = new Board(TestDrafts.Session());
        board.PlayToCompletion();

        var context = board.Session.BuildContext();
        Assert.True(context.Complete);
        Assert.Equal(DraftPhase.Complete, context.Phase);
        Assert.Equal(3, context.Round);
    }

    [Fact]
    public void Picks_are_not_attributed_to_the_next_round_after_a_reveal()
    {
        var board = new Board(TestDrafts.Session());
        board.PlayRound();

        Assert.Equal(0, board.Session.SubmittedThisRound(Side.Radiant));
        Assert.Equal(2, board.Session.TotalSubmitted(Side.Radiant));

        board.Session.Submit(new SlotId(Side.Radiant, 2), board.Take());
        Assert.Equal(1, board.Session.SubmittedThisRound(Side.Radiant));
    }
}
