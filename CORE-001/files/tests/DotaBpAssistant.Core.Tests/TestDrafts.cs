using DotaBpAssistant.Core.Draft;

namespace DotaBpAssistant.Core.Tests;

/// <summary>Shared vocabulary and a small driver, so tests read as draft events.</summary>
internal static class TestDrafts
{
    public static HeroId Hero(string shortName) => HeroId.Parse(HeroId.Prefix + shortName);

    public static readonly HeroId Axe = Hero("axe");
    public static readonly HeroId Bane = Hero("bane");
    public static readonly HeroId Chen = Hero("chen");
    public static readonly HeroId Drow = Hero("drow_ranger");
    public static readonly HeroId Earth = Hero("earthshaker");
    public static readonly HeroId Faceless = Hero("faceless_void");
    public static readonly HeroId Gyro = Hero("gyrocopter");
    public static readonly HeroId Hood = Hero("hoodwink");
    public static readonly HeroId Invoker = Hero("invoker");
    public static readonly HeroId Jakiro = Hero("jakiro");

    /// <summary>Ten heroes: exactly enough for a full five-a-side draft.</summary>
    public static readonly HeroId[] Roster = { Axe, Bane, Chen, Drow, Earth, Faceless, Gyro, Hood, Invoker, Jakiro };

    public static readonly SlotId Radiant0 = new(Side.Radiant, 0);
    public static readonly SlotId Radiant1 = new(Side.Radiant, 1);
    public static readonly SlotId Radiant4 = new(Side.Radiant, 4);
    public static readonly SlotId Dire0 = new(Side.Dire, 0);
    public static readonly SlotId Dire1 = new(Side.Dire, 1);
    public static readonly SlotId Dire2 = new(Side.Dire, 2);
    public static readonly SlotId Dire4 = new(Side.Dire, 4);

    public static DraftOptions Options(
        DraftMode mode = DraftMode.RankedAllPick,
        HeroPool? pool = null,
        IEnumerable<HeroId>? banned = null,
        IEnumerable<HeroId>? unavailable = null,
        IEnumerable<KeyValuePair<SlotId, LanePosition>>? markers = null,
        SlotId? me = null,
        IHeroCatalog? catalog = null)
        => new()
        {
            Mode = mode,
            Pool = pool ?? HeroPool.Known(Roster),
            Banned = banned?.ToArray() ?? Array.Empty<HeroId>(),
            Unavailable = unavailable?.ToArray() ?? Array.Empty<HeroId>(),
            QueueMarkers = markers is null
                ? new Dictionary<SlotId, LanePosition>()
                : new Dictionary<SlotId, LanePosition>(markers),
            Me = me,
            Catalog = catalog,
        };

    public static DraftSession Session(
        DraftMode mode = DraftMode.RankedAllPick,
        HeroPool? pool = null,
        IEnumerable<KeyValuePair<SlotId, LanePosition>>? markers = null,
        SlotId? me = null)
        => DraftSession.Start(Options(mode, pool, markers: markers, me: me));

    public static KeyValuePair<SlotId, LanePosition> Marker(Side side, int index, LanePosition position)
        => new(new SlotId(side, index), position);
}

/// <summary>
/// Drives a session through whole rounds, handing out heroes that have not been used.
/// </summary>
internal sealed class Board
{
    private readonly HeroId[] _pool;
    private int _next;

    public Board(DraftSession session, HeroId[]? pool = null)
    {
        Session = session;
        _pool = pool ?? TestDrafts.Roster;
    }

    public DraftSession Session { get; }

    public HeroId Take()
    {
        if (_next >= _pool.Length)
            throw new InvalidOperationException("the fixture pool is exhausted");
        return _pool[_next++];
    }

    /// <summary>Fills the open round for both sides, in slot order.</summary>
    public Board FillRound()
    {
        var quota = Session.OpenRoundQuota;
        foreach (var side in new[] { Side.Radiant, Side.Dire })
        {
            var firstSlot = Session.TotalSubmitted(side);
            for (var i = 0; i < quota; i++)
                Session.Submit(new SlotId(side, firstSlot + i), Take());
        }

        return this;
    }

    public Board Reveal()
    {
        Session.Reveal();
        return this;
    }

    public Board PlayRound() => FillRound().Reveal();

    public Board PlayToCompletion()
    {
        while (!Session.IsComplete)
            PlayRound();
        return this;
    }
}

/// <summary>A catalog that knows exactly the ten fixture heroes, to prove Core can stay roster-free.</summary>
internal sealed class FixedCatalog : IHeroCatalog
{
    private readonly HashSet<HeroId> _known;

    public FixedCatalog(IEnumerable<HeroId> heroes) => _known = new HashSet<HeroId>(heroes);

    public bool Contains(HeroId hero) => _known.Contains(hero);
}
