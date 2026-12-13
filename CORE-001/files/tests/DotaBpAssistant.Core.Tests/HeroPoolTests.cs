using DotaBpAssistant.Core.Draft;

namespace DotaBpAssistant.Core.Tests;

public class HeroPoolTests
{
    [Fact]
    public void Random_draft_uses_the_restricted_pool()
    {
        var session = DraftSession.Start(TestDrafts.Options(
            DraftMode.NormalRandomDraft,
            HeroPool.Known(TestDrafts.Axe, TestDrafts.Bane, TestDrafts.Chen)));

        Assert.Equal(HeroAvailability.Available, session.CheckAvailability(TestDrafts.Bane).Availability);

        var outside = session.CheckAvailability(TestDrafts.Gyro);
        Assert.Equal(HeroAvailability.Unavailable, outside.Availability);
        Assert.Equal("not_in_pool", outside.Reason);

        var error = Assert.Throws<DraftRuleException>(
            () => session.Submit(TestDrafts.Radiant0, TestDrafts.Gyro));
        Assert.Equal("hero_unavailable", error.Rule);
    }

    [Fact]
    public void All_pick_also_refuses_a_hero_outside_its_pool()
    {
        var session = DraftSession.Start(TestDrafts.Options(
            pool: HeroPool.Known(TestDrafts.Axe, TestDrafts.Bane)));

        Assert.Equal(HeroAvailability.Unavailable, session.CheckAvailability(TestDrafts.Chen).Availability);
        Assert.Equal(HeroAvailability.Available, session.CheckAvailability(TestDrafts.Axe).Availability);
    }

    [Fact]
    public void A_banned_hero_is_unavailable_in_a_known_pool()
    {
        var session = DraftSession.Start(TestDrafts.Options(banned: new[] { TestDrafts.Axe }));

        var check = session.CheckAvailability(TestDrafts.Axe);
        Assert.Equal(HeroAvailability.Unavailable, check.Availability);
        Assert.Equal("banned", check.Reason);

        var error = Assert.Throws<DraftRuleException>(
            () => session.Submit(TestDrafts.Radiant0, TestDrafts.Axe));
        Assert.Contains("banned", error.Message);
    }

    [Fact]
    public void A_hero_marked_unavailable_is_refused()
    {
        var session = DraftSession.Start(TestDrafts.Options(unavailable: new[] { TestDrafts.Bane }));

        var check = session.CheckAvailability(TestDrafts.Bane);
        Assert.Equal(HeroAvailability.Unavailable, check.Availability);
        Assert.Equal("unavailable", check.Reason);
    }

    [Fact]
    public void An_unknown_pool_answers_unknown_rather_than_empty()
    {
        var session = DraftSession.Start(TestDrafts.Options(pool: HeroPool.Unknown));

        var check = session.CheckAvailability(TestDrafts.Axe);
        Assert.Equal(HeroAvailability.Unknown, check.Availability);
        Assert.Equal("pool_unknown", check.Reason);

        var context = session.BuildContext();
        Assert.Equal(HeroPoolState.Unknown, context.PoolState);
        Assert.Null(context.Available);
    }

    [Fact]
    public void A_pick_is_allowed_while_the_pool_is_unknown()
    {
        var session = DraftSession.Start(TestDrafts.Options(pool: HeroPool.Unknown));

        session.Submit(TestDrafts.Radiant0, TestDrafts.Axe);

        var slot = session.Effective(TestDrafts.Radiant0);
        Assert.Equal(TestDrafts.Axe, slot.Hero);
        Assert.Equal(ConfirmationState.Tentative, slot.Confirmation);
        Assert.Equal(1, session.SubmittedThisRound(Side.Radiant));
    }

    [Fact]
    public void A_banned_hero_is_still_refused_while_the_pool_is_unknown()
    {
        var session = DraftSession.Start(TestDrafts.Options(
            pool: HeroPool.Unknown, banned: new[] { TestDrafts.Axe }));

        var check = session.CheckAvailability(TestDrafts.Axe);
        Assert.Equal(HeroAvailability.Unavailable, check.Availability);
        Assert.Equal("banned", check.Reason);
    }

    [Fact]
    public void Supplying_the_pool_later_re_answers_availability()
    {
        var session = DraftSession.Start(TestDrafts.Options(pool: HeroPool.Unknown));
        Assert.Equal(HeroAvailability.Unknown, session.CheckAvailability(TestDrafts.Gyro).Availability);

        var revision = session.Revision;
        session.UpdatePool(HeroPool.Known(TestDrafts.Axe, TestDrafts.Bane));

        Assert.True(session.Revision > revision);
        Assert.Equal(HeroAvailability.Available, session.CheckAvailability(TestDrafts.Bane).Availability);
        Assert.Equal(HeroAvailability.Unavailable, session.CheckAvailability(TestDrafts.Gyro).Availability);
        Assert.Equal(new[] { TestDrafts.Axe.Value, TestDrafts.Bane.Value }, session.BuildContext().Available);
    }

    [Fact]
    public void An_empty_known_pool_means_nothing_is_selectable()
    {
        var session = DraftSession.Start(TestDrafts.Options(pool: HeroPool.Known(Array.Empty<HeroId>())));

        var context = session.BuildContext();
        Assert.Equal(HeroPoolState.Known, context.PoolState);
        Assert.NotNull(context.Available);
        Assert.Empty(context.Available!);

        Assert.Equal(HeroAvailability.Unavailable, session.CheckAvailability(TestDrafts.Axe).Availability);
    }

    [Fact]
    public void A_hero_already_on_the_board_is_reported_as_picked()
    {
        var session = TestDrafts.Session();
        session.Submit(TestDrafts.Radiant0, TestDrafts.Axe);

        var check = session.CheckAvailability(TestDrafts.Axe);
        Assert.Equal(HeroAvailability.Unavailable, check.Availability);
        Assert.Equal("already_picked", check.Reason);
    }

    [Fact]
    public void An_optional_catalog_can_reject_unknown_heroes()
    {
        var session = DraftSession.Start(TestDrafts.Options(catalog: new FixedCatalog(TestDrafts.Roster)));
        Assert.Equal(HeroAvailability.Available, session.CheckAvailability(TestDrafts.Axe).Availability);

        var stranger = TestDrafts.Hero("not_a_real_hero");
        Assert.Equal("not_in_pool", session.CheckAvailability(stranger).Reason);
    }
}
