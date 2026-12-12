"""DATA-001: reproducible STRATZ GraphQL probes.

Reads the free Default Token from a location OUTSIDE the repository:
  env  STRATZ_API_KEY   or   ~/.workbuddy/secrets/stratz_token.txt
The token is never printed, logged or written into any artifact.

Usage:
  python tools/stratz_probe.py                # run every probe
  python tools/stratz_probe.py --only counter,weekly
  python tools/stratz_probe.py --list

Each probe writes samples/<name>.json (raw response body) and appends one row
to samples/_meta.json with HTTP status, byte count and the query text, so a
reviewer can replay every number without this script.
"""
import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)                 # poc/POC-DATA-001
SAMPLES = os.path.join(ROOT, "samples")
ENDPOINT = "https://api.stratz.com/graphql"
TOKEN_FILE = os.path.expanduser(os.path.join("~", ".workbuddy", "secrets", "stratz_token.txt"))
UA = "STRATZ_API"                            # required by https://stratz.com/api

HEROES = [1, 2, 8, 14, 44]                    # AM, Axe, Juggernaut, Pudge, Phantom Assassin
POSITIONS = ["POSITION_%d" % i for i in range(1, 6)]

# The `week` argument is the Unix second of a Thursday 00:00 UTC boundary, and
# the response echoes the same value divided by 604800 (a week ordinal).
#   2970 -> 1796256000 -> 2026-12-03
#   2971 -> 1796860800 -> 2026-12-10   (current week at the time of R2)
WEEK_2026_12_03 = 2970 * 604800
WEEK_2026_12_10 = 2971 * 604800

# ---------------------------------------------------------------------------
# probe definitions: name -> GraphQL text
# ---------------------------------------------------------------------------
QUERIES = {}


def probe(name):
    def deco(fn):
        QUERIES[name] = fn  # lazy: token / args are read at call time
        return fn
    return deco


@probe("weekly")
def _():
    """Per-position weekly win/pick counts, exact Immortal vs Divine."""
    for bracket in ("IMMORTAL", "DIVINE"):
        for p in POSITIONS:
            yield "weekly_%s_%s" % (bracket.lower(), p.lower()), (
                '{ heroStats { winWeek(heroIds:%s, bracketIds:[%s], positionIds:[%s],'
                ' groupBy:HERO_ID, take:50) { heroId week winCount matchCount } } }'
                % (json.dumps(HEROES), bracket, p))


@probe("weekly_allpos")
def _():
    """Same hero, no position filter: used to test whether the unfiltered
    aggregate equals the sum over positions (see report: hero 2 does not)."""
    for bracket in ("IMMORTAL", "DIVINE"):
        yield "weekly_%s_allpos" % bracket.lower(), (
            '{ heroStats { winWeek(heroIds:%s, bracketIds:[%s], groupBy:HERO_ID, take:50)'
            ' { heroId week winCount matchCount } } }' % (json.dumps(HEROES), bracket))


@probe("counter")
def _():
    """Hero-vs-hero from the opponent side (matchUp). take=200 returns all
    opponents, so the sample distribution can be measured, not just top-N."""
    for h in HEROES:
        yield "counter_%d" % h, (
            '{ heroStats { matchUp(heroId:%d, bracketBasicIds:[DIVINE_IMMORTAL], take:%d)'
            ' { heroId matchCountVs vs { heroId2 matchCount winCount winRateHeroId1'
            ' winRateHeroId2 synergy } } } }' % (h, 200))


@probe("synergy")
def _():
    """Hero-with-hero (same-team) pairs, same bracket bucket."""
    yield "synergy_1", (
        '{ heroStats { heroVsHeroMatchup(heroId:1, bracketBasicIds:[DIVINE_IMMORTAL], take:200)'
        ' { advantage { heroId matchCountWith matchCountVs'
        ' with { heroId2 matchCount winCount synergy }'
        ' vs { heroId2 matchCount winCount synergy } } } } }')


@probe("lane")
def _():
    """True lane outcome (win/loss/draw/stomp), keyed by the opponent's position."""
    yield "lane_safelane", (
        '{ heroStats { laneOutcome(heroId:1, isWith:false, bracketBasicIds:[DIVINE_IMMORTAL],'
        ' positionIds:[POSITION_1]) { heroId1 heroId2 week position bracketBasicIds'
        ' matchCount winCount lossCount drawCount stompWinCount stompLossCount csCount } } }')
    yield "lane_offlane", (
        '{ heroStats { laneOutcome(heroId:2, isWith:false, bracketBasicIds:[DIVINE_IMMORTAL],'
        ' positionIds:[POSITION_3]) { heroId1 heroId2 week position bracketBasicIds'
        ' matchCount winCount lossCount drawCount stompWinCount stompLossCount csCount } } }')
    yield "lane_with", (
        '{ heroStats { laneOutcome(heroId:1, isWith:true, bracketBasicIds:[DIVINE_IMMORTAL],'
        ' positionIds:[POSITION_1]) { heroId1 heroId2 week position bracketBasicIds'
        ' matchCount winCount lossCount drawCount } } }')


@probe("version")
def _():
    """Patch attribution: constant list plus per-version win/pick counts."""
    yield "game_versions", "{ constants { gameVersions { id name asOfDateTime } } }"
    yield "game_version_stats", (
        '{ heroStats { winGameVersion(heroIds:%s, bracketIds:[IMMORTAL], groupBy:HERO_ID, take:200)'
        ' { gameVersionId heroId winCount matchCount } } }' % json.dumps([1, 2, 8]))


@probe("modes")
def _():
    """Game-mode separation (ranked AP vs RD vs CM) inside one bracket."""
    yield "game_modes", "{ constants { gameModes { id name } } }"
    for mode in ("ALL_PICK_RANKED", "RANDOM_DRAFT", "CAPTAINS_MODE"):
        yield "mode_%s" % mode.lower(), (
            '{ heroStats { winWeek(heroIds:[1], bracketIds:[IMMORTAL], positionIds:[POSITION_1],'
            ' gameModeIds:[%s], groupBy:HERO_ID, take:3) { heroId week winCount matchCount } } }'
            % mode)


@probe("r1")
def _():
    """R1: the argument surface of the four statistical fields.

    Needed because the lane sample echoes `bracketBasicIds: UNCALIBRATED` while
    the request asked for DIVINE_IMMORTAL -- we must show, from the schema,
    which dimensions each field can actually be filtered by, instead of
    repeating the request text as if it were proof.
    """
    yield "type_herostatsquery", (
        '{ __type(name:"HeroStatsQuery") { name fields { name args { name'
        ' type { kind name ofType { kind name } } } } } }')


@probe("r1ctl")
def _():
    """R1 controls: four low-frequency queries that decide the scope questions
    instead of asserting them.

    lane_week_explicit   does `week` accept the same unix-seconds encoding winWeek
                         returns, i.e. is the lane statistic queryable per week?
    lane_bracket_low     same query with HERALD_GUARDIAN: if the totals do NOT
                         move, the bracket filter is not being applied at all.
    lane_no_bracket      same query without bracketBasicIds: shows what the
                         default bucket is.
    counter_week_explicit is Counter a weekly statistic too (schema says it has
                         a `week` arg; this checks the encoding and the row shape).
    """
    yield "lane_week_explicit", (
        '{ heroStats { laneOutcome(heroId:1, isWith:false, bracketBasicIds:[DIVINE_IMMORTAL],'
        ' positionIds:[POSITION_1], week:%d) { heroId2 week position bracketBasicIds'
        ' matchCount winCount lossCount drawCount } } }' % WEEK_2026_12_03)
    yield "lane_bracket_low", (
        '{ heroStats { laneOutcome(heroId:1, isWith:false, bracketBasicIds:[HERALD_GUARDIAN],'
        ' positionIds:[POSITION_1]) { heroId2 week bracketBasicIds matchCount } } }')
    yield "lane_no_bracket", (
        '{ heroStats { laneOutcome(heroId:1, isWith:false, positionIds:[POSITION_1])'
        ' { heroId2 week bracketBasicIds matchCount } } }')
    yield "counter_week_explicit", (
        '{ heroStats { matchUp(heroId:1, bracketBasicIds:[DIVINE_IMMORTAL], week:%d, take:200)'
        ' { heroId matchCountVs vs { heroId2 matchCount winCount } } } }' % WEEK_2026_12_03)


@probe("r1ctl2")
def _():
    """R1 controls, second round: pin down the `week` encoding for the two
    hero-vs-hero fields.

    laneOutcome accepted `week:1796256000` and answered week=2970, so it takes
    unix seconds and renders an ordinal. matchUp answered 116,390 pairs for the
    same value -- far above the 23,848 matches winWeek reports for that hero,
    bracket and week -- so it is not yet proven that matchUp reads the same
    encoding. These three queries settle it.
    """
    for w in (2970, 2971):
        yield "counter_week_ordinal_%d" % w, (
            '{ heroStats { matchUp(heroId:1, bracketBasicIds:[DIVINE_IMMORTAL], week:%d, take:200)'
            ' { heroId matchCountVs vs { heroId2 matchCount winCount } } } }' % w)
    yield "synergy_week_explicit", (
        '{ heroStats { heroVsHeroMatchup(heroId:1, bracketBasicIds:[DIVINE_IMMORTAL], week:%d,'
        ' take:200) { advantage { heroId matchCountWith with { heroId2 matchCount winCount } } } } }'
        % WEEK_2026_12_03)


@probe("r1ctl3")
def _():
    """R1 controls, third round: does matchUp honour bracketBasicIds at all?

    laneOutcome demonstrably does (4,563 / 8,681 / 65,987 for the same week at
    HERALD_GUARDIAN / DIVINE_IMMORTAL / unfiltered). matchUp has no such proof
    yet, and its 116,390 pairs for one week sit 3.3x above the 35,139 matches
    winWeek reports for the same hero, week and merged bracket. If the two
    controls below return the same number, the bracket argument is inert.
    """
    yield "counter_herald_week", (
        '{ heroStats { matchUp(heroId:1, bracketBasicIds:[HERALD_GUARDIAN], week:%d, take:200)'
        ' { heroId matchCountVs vs { heroId2 matchCount } } } }' % WEEK_2026_12_03)
    yield "counter_nobracket_week", (
        '{ heroStats { matchUp(heroId:1, week:%d, take:200)'
        ' { heroId matchCountVs vs { heroId2 matchCount } } } }' % WEEK_2026_12_03)


@probe("r2")
def _():
    """R2: paired same-week control for the residual-week claim.

    R1 compared a default query (which echoed week 2971) against an explicit
    `week:1796256000` query (week 2970) and published 0.198 as a "completion
    ratio". Those are two different week windows, so the ratio can only describe
    week-to-week volume, never how full the current bucket is.

    The honest test is paired inside one run: default vs explicit current week.
    If both echo 2971 and carry the same rows, then "the default is the current,
    still-filling bucket" is proven by the week ordinal itself -- no borrowed
    number from another week required.
    """
    yield "r2_lane_default", (
        '{ heroStats { laneOutcome(heroId:1, isWith:false, bracketBasicIds:[DIVINE_IMMORTAL],'
        ' positionIds:[POSITION_1]) { heroId2 week position matchCount winCount lossCount'
        ' drawCount } } }')
    yield "r2_lane_week_current", (
        '{ heroStats { laneOutcome(heroId:1, isWith:false, bracketBasicIds:[DIVINE_IMMORTAL],'
        ' positionIds:[POSITION_1], week:%d) { heroId2 week position matchCount winCount'
        ' lossCount drawCount } } }' % WEEK_2026_12_10)
    yield "r2_counter_default", (
        '{ heroStats { matchUp(heroId:1, bracketBasicIds:[DIVINE_IMMORTAL], take:200)'
        ' { heroId matchCountVs vs { heroId2 matchCount winCount } } } }')
    yield "r2_counter_week_current", (
        '{ heroStats { matchUp(heroId:1, bracketBasicIds:[DIVINE_IMMORTAL], take:200, week:%d)'
        ' { heroId matchCountVs vs { heroId2 matchCount winCount } } } }' % WEEK_2026_12_10)
    yield "r2_synergy_default", (
        '{ heroStats { heroVsHeroMatchup(heroId:1, bracketBasicIds:[DIVINE_IMMORTAL], take:200)'
        ' { advantage { heroId matchCountWith with { heroId2 matchCount winCount } } } } }')
    yield "r2_synergy_week_current", (
        '{ heroStats { heroVsHeroMatchup(heroId:1, bracketBasicIds:[DIVINE_IMMORTAL], take:200,'
        ' week:%d) { advantage { heroId matchCountWith with { heroId2 matchCount winCount } } }'
        ' } }' % WEEK_2026_12_10)


@probe("schema")
def _():
    """Enumerations and the draft/pickban types: what the API can express."""
    for name in ("RankBracket", "RankBracketBasicEnum", "MatchPlayerPositionType",
                 "GameModeEnumType"):
        yield "enum_%s" % name.lower(), (
            '{ __type(name:"%s") { name kind enumValues { name } } }' % name)
    yield "type_matchstats_pickban", (
        '{ __type(name:"MatchStatsPickBanType") { name fields { name } } }')
    yield "type_matchtype_draftfields", (
        '{ __type(name:"MatchType") { name fields { name } } }')


# ---------------------------------------------------------------------------
def load_token():
    tok = (os.environ.get("STRATZ_API_KEY") or "").strip()
    if not tok and os.path.isfile(TOKEN_FILE):
        with open(TOKEN_FILE, encoding="utf-8") as f:
            tok = f.read().strip()
    return tok


def gql(token, query, timeout=180, tries=3):
    body = json.dumps({"query": query}).encode("utf-8")
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    last = None
    for _ in range(tries):
        req = urllib.request.Request(
            ENDPOINT, data=body, method="POST",
            headers={"Content-Type": "application/json", "Accept": "application/json",
                     "User-Agent": UA, "Authorization": "Bearer " + token})
        try:
            with opener.open(req, timeout=timeout) as r:
                return r.status, r.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            return e.code, e.read().decode("utf-8", "replace")
        except Exception as e:      # noqa: BLE001 - timeout / reset are retried
            last = e
            time.sleep(2)
    raise last


def main():
    ap = argparse.ArgumentParser(description="STRATZ GraphQL probes for DATA-001")
    ap.add_argument("--only", default="", help="comma separated probe groups")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--timeout", type=int, default=180)
    a = ap.parse_args()

    if a.list:
        for name in QUERIES:
            print(name, "-", (QUERIES[name].__doc__ or "").splitlines()[0])
        return 0

    groups = [g for g in a.only.split(",") if g] or list(QUERIES)
    unknown = [g for g in groups if g not in QUERIES]
    if unknown:
        print("unknown probe group(s):", unknown)
        return 2

    token = load_token()
    if not token:
        print("NO_TOKEN: set STRATZ_API_KEY or create %s" % TOKEN_FILE)
        return 2

    os.makedirs(SAMPLES, exist_ok=True)
    meta_path = os.path.join(SAMPLES, "_meta.json")
    meta = {}
    if os.path.isfile(meta_path):
        with open(meta_path, encoding="utf-8") as f:
            meta = json.load(f)
    meta.setdefault("endpoint", ENDPOINT)
    meta.setdefault("user_agent", UA)
    meta.setdefault("probes", {})

    failed = 0
    for group in groups:
        for name, query in QUERIES[group]():
            status, text = gql(token, query, timeout=a.timeout)
            path = os.path.join(SAMPLES, name + ".json")
            try:
                body = json.loads(text)
            except json.JSONDecodeError:
                body = None
            ok = status == 200 and isinstance(body, dict) and "data" in body and "errors" not in body
            with open(path, "w", encoding="utf-8") as f:
                f.write(text if body is None else json.dumps(body, ensure_ascii=False, indent=1))
            meta["probes"][name] = {"http": status, "ok": ok,
                                    "bytes": len(text), "query": query,
                                    "fetched_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
            print("%-26s http=%s %s %6d B" % (name, status, "ok" if ok else "FAIL", len(text)))
            if not ok:
                failed += 1
    with open(meta_path, "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=1)

    print("\n%d probe(s) failed" % failed if failed else "\nall probes ok")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
