using DotaBpAssistant.Core.Draft;

namespace DotaBpAssistant.Core.Tests;

/// <summary>
/// The two Stateless 5.20 behaviours the probe found, pinned so a package upgrade that
/// changes either one fails here instead of inside a running draft.
/// </summary>
public class StatelessBehaviourTests
{
    [Fact]
    public void Reading_the_permitted_set_never_throws_in_any_stage()
    {
        var board = new Board(TestDrafts.Session());

        // Round 1: empty, then full.
        Assert.NotNull(board.Session.PermittedTriggers);
        board.FillRound();
        Assert.NotNull(board.Session.PermittedTriggers);
        board.Reveal();
        board.PlayToCompletion();

        // Complete: the state with no outgoing transition.
        Assert.NotNull(board.Session.PermittedTriggers);
        Assert.Empty(board.Session.PermittedTriggers);
    }

    [Fact]
    public void Reveal_is_not_permitted_until_both_sides_are_full()
    {
        var session = TestDrafts.Session();

        Assert.DoesNotContain(DraftTrigger.Reveal, session.PermittedTriggers);

        new Board(session).FillRound();

        Assert.Contains(DraftTrigger.Reveal, session.PermittedTriggers);
    }

    [Fact]
    public void The_submit_guard_is_probed_without_an_argument()
    {
        // Stateless asks "which triggers are permitted" by invoking parameterised guards with
        // the default value — null. A guard that dereferenced its argument would throw here,
        // so this call is the regression test for that trap.
        var session = TestDrafts.Session();

        var triggers = session.PermittedTriggers;

        Assert.Contains(DraftTrigger.Submit, triggers);
    }

    [Fact]
    public void A_trigger_with_no_transition_reports_a_rule_error_not_a_null_reference()
    {
        var board = new Board(TestDrafts.Session());
        board.PlayToCompletion();

        // In Stateless 5.20 the third handler argument is null when the stage has no such
        // trigger at all. A bare unmet.Count would surface as a NullReferenceException here.
        var error = Record.Exception(() => board.Session.Submit(new SlotId(Side.Dire, 4), TestDrafts.Axe));

        Assert.IsType<DraftRuleException>(error);
        Assert.Contains("complete", error!.Message);
    }

    [Fact]
    public void Completing_a_draft_twice_does_not_corrupt_the_state()
    {
        var board = new Board(TestDrafts.Session());
        board.PlayToCompletion();

        Assert.Throws<DraftRuleException>(() => board.Session.Reveal());

        Assert.Equal(DraftStage.Complete, board.Session.Stage);
        Assert.Equal(5, board.Session.TotalSubmitted(Side.Radiant));
        Assert.Equal(5, board.Session.TotalSubmitted(Side.Dire));
    }
}
