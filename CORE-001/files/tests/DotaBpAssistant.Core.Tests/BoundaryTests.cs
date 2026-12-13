using DotaBpAssistant.Core.Draft;

namespace DotaBpAssistant.Core.Tests;

public class BoundaryTests
{
    [Theory]
    [InlineData(5)]
    [InlineData(-1)]
    [InlineData(99)]
    public void A_slot_index_outside_the_five_is_refused(int index)
    {
        Assert.Throws<ArgumentOutOfRangeException>(() => new SlotId(Side.Radiant, index));
    }

    [Fact]
    public void A_slot_round_trips_through_its_wire_form()
    {
        var slot = new SlotId(Side.Dire, 3);

        Assert.Equal("dire:3", slot.ToString());
        Assert.Equal(slot, SlotId.Parse("dire:3"));
    }

    [Fact]
    public void A_slot_with_an_unknown_side_is_refused()
    {
        Assert.Throws<FormatException>(() => SlotId.Parse("blue:0"));
        Assert.Throws<FormatException>(() => SlotId.Parse("radiant"));
        Assert.Throws<FormatException>(() => SlotId.Parse("radiant:nine"));
        Assert.Throws<ArgumentOutOfRangeException>(() => SlotId.Parse("radiant:9"));
    }

    [Theory]
    [InlineData("axe")]
    [InlineData("npc_dota_hero_")]
    [InlineData("npc_dota_hero_Axe")]
    [InlineData("npc_dota_hero_axe-2")]
    [InlineData("npc_dota_hero_axe ")]
    public void A_malformed_hero_id_is_refused(string text)
    {
        Assert.Throws<FormatException>(() => HeroId.Parse(text));
        Assert.False(HeroId.TryParse(text, out _));
    }

    [Fact]
    public void A_well_formed_hero_id_keeps_its_value_and_short_name()
    {
        var hero = HeroId.Parse("npc_dota_hero_queenofpain");

        Assert.Equal("npc_dota_hero_queenofpain", hero.Value);
        Assert.Equal("queenofpain", hero.ShortName);
        Assert.Equal(hero, HeroId.Parse("npc_dota_hero_queenofpain"));
        Assert.NotEqual(hero, TestDrafts.Axe);
    }

    [Fact]
    public void A_duplicate_in_the_pool_is_collapsed()
    {
        var pool = HeroPool.Known(TestDrafts.Axe, TestDrafts.Axe, TestDrafts.Bane);
        var session = DraftSession.Start(TestDrafts.Options(pool: pool));

        Assert.Equal(2, pool.Heroes.Count);
        Assert.Equal(HeroAvailability.Available, session.CheckAvailability(TestDrafts.Axe).Availability);
    }

    [Fact]
    public void A_null_hero_is_refused()
    {
        var session = TestDrafts.Session();

        Assert.Throws<ArgumentNullException>(() => session.Submit(TestDrafts.Radiant0, null!));
        Assert.Throws<ArgumentNullException>(() => session.CheckAvailability(null!));
    }

    [Fact]
    public void An_undefined_presence_state_is_refused()
    {
        Assert.Throws<ArgumentOutOfRangeException>(
            () => new SlotObservation((PresenceState)99, null, ConfirmationState.Unknown));
        Assert.Throws<ArgumentOutOfRangeException>(
            () => new SlotObservation(PresenceState.Occupied, null, (ConfirmationState)99));
    }

    [Fact]
    public void A_correction_that_puts_a_hero_in_an_empty_slot_is_refused()
    {
        var session = TestDrafts.Session();

        Assert.Throws<ArgumentException>(
            () => session.CorrectSlot(TestDrafts.Radiant0, PresenceState.Empty, TestDrafts.Axe));
    }
}
