"""DATA-002-S0: reproducible probes for free per-match data feasibility.

The question is NOT "does the API return matches" -- it is "can the matches it
returns be turned into trustworthy statistics". Every probe below measures one
link of that chain, and stores the raw response so a reviewer can recompute any
number without this script.

Token: read from OUTSIDE the repository, never printed or written to artifacts.
  env  STRATZ_API_KEY   or   ~/.workbuddy/secrets/stratz_token.txt

Probe groups (run in this order; later groups read earlier groups' samples):
  limits    one smoke call -- records the free-tier rate-limit headers verbatim
  schema    introspection of the types/enums the pipeline depends on
  volume    weekly Immortal match volume from aggregated statistics
            (independent of any crawling, so it cannot be inflated by sampling)
  seeds     Immortal leaderboard per division (steam ids + population size)
  privacy   per seed: is the match history readable at all (take:5)
  harvest   per readable seed: 100 matches with the fields a per-match stat needs
  bfs       second wave seeded by players discovered in `harvest`
  crosstalk same match id fetched from OpenDota, to check field semantics
  denied    batch endpoint matches(ids:[...]) on the free token
  burst     14 back-to-back calls, to observe the 429 behaviour and its headers

Usage:
  python tools/s0_probe.py --list
  python tools/s0_probe.py                 # all groups, in order
  python tools/s0_probe.py --only volume   # one group
"""
import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)                        # poc/POC-DATA-002-S0
SAMPLES = os.path.join(ROOT, "samples")
ENDPOINT = "https://api.stratz.com/graphql"
OPENDOTA = "https://api.opendota.com/api"
TOKEN_FILE = os.path.expanduser(os.path.join("~", ".workbuddy", "secrets", "stratz_token.txt"))
UA = "STRATZ_API"
PROXY = os.environ.get("S0_PROXY", "http://127.0.0.1:7890")

DIVISIONS = ("AMERICAS", "SE_ASIA", "EUROPE", "CHINA")
# The fields a per-match statistic actually needs. Kept deliberately narrow so
# the stored samples stay reviewable; anything wider is fetched on demand.
MATCH_FIELDS = ("id startDateTime gameVersionId gameMode lobbyType rank bracket "
                "isStats didRadiantWin players { heroId position lane isRadiant steamAccountId }")


# ---------------------------------------------------------------------------
# transport
# ---------------------------------------------------------------------------
def load_token():
    tok = (os.environ.get("STRATZ_API_KEY") or "").strip()
    if not tok and os.path.isfile(TOKEN_FILE):
        with open(TOKEN_FILE, encoding="utf-8") as f:
            tok = f.read().strip()
    return tok


def _capture_limits(headers):
    keep = {}
    for k, v in headers.items():
        lk = k.lower()
        if "ratelimit" in lk or "rate-limit" in lk or "retry-after" in lk:
            keep[lk] = v
    return keep


def gql(token, query, timeout=240, tries=2):
    """POST one GraphQL document. Returns (status, text, headers, elapsed)."""
    body = json.dumps({"query": query}).encode("utf-8")
    # No proxy handler: api.stratz.com is reachable directly from this host.
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    last = None
    for attempt in range(tries):
        req = urllib.request.Request(
            ENDPOINT, data=body, method="POST",
            headers={"Content-Type": "application/json", "Accept": "application/json",
                     "User-Agent": UA, "Authorization": "Bearer " + token})
        t0 = time.time()
        try:
            with opener.open(req, timeout=timeout) as r:
                return r.status, r.read().decode("utf-8", "replace"), dict(r.headers.items()), time.time() - t0
        except urllib.error.HTTPError as e:
            return e.code, e.read().decode("utf-8", "replace"), dict(e.headers.items()), time.time() - t0
        except Exception as e:                       # timeout / reset: retry once
            last = e
            if attempt + 1 < tries:
                time.sleep(2)
    raise last


def http_get(url, timeout=120):
    """GET through the local proxy first, then directly. OpenDota only."""
    for proxy in (PROXY, ""):
        opener = urllib.request.build_opener(
            urllib.request.ProxyHandler({"http": proxy, "https": proxy} if proxy else {}))
        req = urllib.request.Request(url, headers={"User-Agent": "DotaBpAssistant/0.1 DATA-002-S0"})
        t0 = time.time()
        try:
            with opener.open(req, timeout=timeout) as r:
                return r.status, r.read().decode("utf-8", "replace"), dict(r.headers.items()), time.time() - t0
        except urllib.error.HTTPError as e:
            return e.code, e.read().decode("utf-8", "replace"), dict(e.headers.items()), time.time() - t0
        except Exception:
            continue
    return None, "", {}, 0.0


# ---------------------------------------------------------------------------
# sample store
# ---------------------------------------------------------------------------
class Store:
    def __init__(self):
        os.makedirs(SAMPLES, exist_ok=True)
        self.meta_path = os.path.join(SAMPLES, "_meta.json")
        self.meta = {}
        if os.path.isfile(self.meta_path):
            with open(self.meta_path, encoding="utf-8") as f:
                self.meta = json.load(f)
        self.meta.setdefault("endpoint", ENDPOINT)
        self.meta.setdefault("opendota_base", OPENDOTA)
        self.meta.setdefault("user_agent", UA)
        self.meta.setdefault("probes", {})

    def save(self, name, status, text, headers=None, source="", elapsed=0.0):
        path = os.path.join(SAMPLES, name + ".json")
        try:
            body = json.loads(text)
            payload = json.dumps(body, ensure_ascii=False, indent=1)
            ok = status == 200 and isinstance(body, dict) and "errors" not in body
            err = (body.get("errors") or [None])[0] if isinstance(body, dict) else None
        except json.JSONDecodeError:
            payload = text
            ok = False
            err = "not json"
        with open(path, "w", encoding="utf-8") as f:
            f.write(payload)
        self.meta["probes"][name] = {
            "source": source, "http": status, "ok": ok, "bytes": len(text),
            "elapsed_s": round(elapsed, 2), "rate_limit": _capture_limits(headers or {}),
            "first_error": (err.get("message") if isinstance(err, dict) else err),
            "fetched_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        }
        print("  %-30s http=%-3s %-4s %7d B %5.1fs %s" % (
            name, status, "ok" if ok else "ERR", len(text), elapsed,
            (self.meta["probes"][name]["first_error"] or "")[:60]))
        return ok

    def flush(self):
        with open(self.meta_path, "w", encoding="utf-8") as f:
            json.dump(self.meta, f, ensure_ascii=False, indent=1)

    def load(self, name):
        path = os.path.join(SAMPLES, name + ".json")
        if not os.path.isfile(path):
            raise SystemExit("missing sample %r -- run the earlier probe group first" % name)
        with open(path, encoding="utf-8") as f:
            return json.load(f)


# ---------------------------------------------------------------------------
# probe groups
# ---------------------------------------------------------------------------
def probe_limits(token, st, _):
    """One call, and the rate-limit headers it comes back with are the whole
    artifact: the free tier's numbers are quoted from here, not from memory."""
    status, text, headers, dt = gql(token, "{ __typename }")
    st.save("limits_smoke", status, text, headers=headers, source="stratz", elapsed=dt)
    return 0


def probe_schema(token, st, _):
    types = ["DotaQuery", "MatchType", "MatchPlayerType", "PlayerType",
             "PlayerMatchesRequestType", "PlayerLeaderBoardByHeroType",
             "MatchStatsLaneReportType", "MatchStatsLaneReportFactionObjectType",
             "SteamAccountSeasonActiveLeaderboardType",
             "SteamAccountSeasonActiveLeaderboardRankType"]
    enums = ["MatchLaneType", "MatchPlayerPositionType", "LobbyTypeEnum",
             "GameModeEnumType", "LaneOutcomeEnums", "LeaderboardDivision", "RankBracket"]
    for name in types:
        q = ('{ __type(name:"%s") { name kind inputFields { name type { kind name ofType { kind name } } }'
             ' fields { name args { name } type { kind name ofType { kind name ofType { kind name } } } } } }' % name)
        st.save("schema_%s" % name, *gql(token, q)[:2], source="stratz")
    for name in enums:
        q = '{ __type(name:"%s") { name kind enumValues { name } } }' % name
        st.save("enum_%s" % name, *gql(token, q)[:2], source="stratz")
    return 0


def _hero_ids(st):
    d = st.load("catalog_heroes")
    return [h["id"] for h in d["data"]["constants"]["heroes"]]


def probe_catalog(token, st, _):
    st.save("catalog_heroes", *gql(token, "{ constants { heroes { id name } } }")[:2], source="stratz")
    return 0


def probe_volume(token, st, _):
    """Weekly Immortal volume, from the aggregate table.

    winWeek(heroIds: all 128, bracket IMMORTAL) returns one row per hero per
    week. Every match contributes 10 hero appearances, so total matches in a
    window = sum(matchCount) / 10. A position-filtered query counts 2 per match
    (one such player on each team), so sum/2 -- the two routes must agree, and
    that agreement is checked in the report rather than assumed here.
    """
    ids = _hero_ids(st)
    q = ('{ heroStats { winWeek(heroIds:%s, bracketIds:[IMMORTAL], groupBy:HERO_ID, take:200)'
         ' { heroId week matchCount winCount } } }' % json.dumps(ids))
    st.save("volume_all_positions", *gql(token, q)[:2], source="stratz")
    for i in range(1, 6):
        q = ('{ heroStats { winWeek(heroIds:%s, bracketIds:[IMMORTAL], positionIds:[POSITION_%d],'
             ' groupBy:HERO_ID, take:200) { heroId week matchCount winCount } } }'
             % (json.dumps(ids), i))
        st.save("volume_position_%d" % i, *gql(token, q)[:2], source="stratz")
    return 0


def probe_seeds(token, st, _):
    for div in DIVISIONS:
        q = ('{ leaderboard { season(request:{leaderBoardDivision:%s})'
             ' { playerCount players { steamAccountId rank divisionId } } } }' % div)
        st.save("seed_leaderboard_%s" % div.lower(), *gql(token, q)[:2], source="stratz")
    return 0


def _seed_ids(st, limit=10):
    ids = []
    for div in DIVISIONS:
        d = st.load("seed_leaderboard_%s" % div.lower())
        season = ((d.get("data") or {}).get("leaderboard") or {}).get("season") or {}
        for row in (season.get("players") or [])[:limit]:
            sid = row.get("steamAccountId")
            if sid and sid not in ids:
                ids.append(sid)
    return ids


def probe_privacy(token, st, _):
    """Is the match history readable? A private profile answers with 0 rows.

    take:5 keeps this cheap; the point is presence/absence, not volume.
    """
    for sid in _seed_ids(st):
        q = ('{ player(steamAccountId:%d) { steamAccountId matches(request:{take:5, orderBy:DESC})'
             ' { id } } }' % sid)
        st.save("privacy_%d" % sid, *gql(token, q)[:2], source="stratz")
    return 0


def _readable_seeds(st):
    out = []
    for sid in _seed_ids(st):
        d = st.load("privacy_%d" % sid)
        ms = (((d.get("data") or {}).get("player") or {}).get("matches") or [])
        if ms:
            out.append(sid)
    return out


def probe_harvest(token, st, _):
    for sid in _readable_seeds(st)[:12]:
        q = ('{ player(steamAccountId:%d) { matches(request:{take:100, orderBy:DESC}) { %s } } }'
             % (sid, MATCH_FIELDS))
        st.save("harvest_%d" % sid, *gql(token, q)[:2], source="stratz")
    return 0


def _harvest_matches(st):
    """All matches seen in the harvest wave, plus where they came from."""
    seen = {}
    for sid in _readable_seeds(st)[:12]:
        d = st.load("harvest_%d" % sid)
        for m in (((d.get("data") or {}).get("player") or {}).get("matches") or []):
            seen.setdefault(m["id"], m)
    return seen


def probe_bfs(token, st, _):
    """Second wave: players discovered inside the first wave's matches.

    This is the actual crawler shape -- seeds come from co-players, not from a
    list of names -- so the marginal yield here is the number that matters for
    capacity, not the first wave's.
    """
    seeds = set(_readable_seeds(st)[:12])
    found = set()
    for m in _harvest_matches(st).values():
        for p in (m.get("players") or []):
            sid = p.get("steamAccountId")
            if sid and sid not in seeds:
                found.add(sid)
    pick = sorted(found)[::max(1, len(found) // 6)][:6]
    st.meta.setdefault("selection", {})["bfs_seeds"] = pick
    for sid in pick:
        q = ('{ player(steamAccountId:%d) { matches(request:{take:100, orderBy:DESC}) { %s } } }'
             % (sid, MATCH_FIELDS))
        st.save("bfs_%d" % sid, *gql(token, q)[:2], source="stratz")
    return 0


def _all_matches(st):
    seen = dict(_harvest_matches(st))
    for sid in (st.meta.get("selection", {}).get("bfs_seeds") or []):
        d = st.load("bfs_%d" % sid)
        for m in (((d.get("data") or {}).get("player") or {}).get("matches") or []):
            seen.setdefault(m["id"], m)
    return seen


OD_TOP = ("match_id", "lobby_type", "game_mode", "radiant_win", "version",
          "duration", "start_time", "leagueid", "series_id")
OD_PLAYER = ("player_slot", "hero_id", "lane", "lane_role", "is_roaming", "lane_pos")


def slim_opendota(body):
    """An OpenDota match document is ~300 KB, most of it chat, cosmetics and
    word counts. The lane question needs only the match-level lobby/mode and the
    ten players' lane / lane_role / lane_pos, so the rest is dropped and the
    source URL stays in _meta for anyone who wants the full document back.
    """
    if not isinstance(body, dict):
        return body
    out = {k: body.get(k) for k in OD_TOP if k in body}
    out["players"] = [{k: p.get(k) for k in OD_PLAYER if k in p}
                      for p in (body.get("players") or [])]
    out["_excerpt"] = "top-level lobby/mode/version + per-player lane/lane_role/lane_pos"
    return out


def probe_versions(token, st, _):
    """Version attribution, the same way DATA-001 had to settle it: the constant
    list gives id -> patch name, and winGameVersion shows whether the current
    patch actually has rows (DATA-001 found it did not for 7.42a)."""
    st.save("versions_constants", *gql(token, "{ constants { gameVersions { id name asOfDateTime } } }")[:2],
            source="stratz")
    q = ('{ heroStats { winGameVersion(heroIds:[1,2,8,14,44], bracketIds:[IMMORTAL],'
         ' groupBy:HERO_ID, take:200) { gameVersionId heroId winCount matchCount } } }')
    st.save("versions_winstats_immortal", *gql(token, q)[:2], source="stratz")
    return 0


def probe_crosstalk(token, st, _):
    """One match, two sources: the only way to tell whether a field means what
    its name suggests. Picks parsed All Pick rows so both sides have data."""
    ms = _all_matches(st)
    pick = [m for m in ms.values() if m.get("isStats") and m.get("gameMode") == "ALL_PICK_RANKED"]
    pick.sort(key=lambda m: -m["id"])                    # deterministic
    pick = pick[:3]
    st.meta.setdefault("selection", {})["crosstalk_matches"] = [m["id"] for m in pick]
    for m in pick:
        st.save("stratz_match_%d" % m["id"],
                *gql(token, '{ match(id:%d) { id gameVersionId gameMode lobbyType rank bracket '
                            'isStats didRadiantWin players { heroId position lane isRadiant } } }' % m["id"])[:2],
                source="stratz")
        status, text, headers, dt = http_get("%s/matches/%d" % (OPENDOTA, m["id"]))
        try:
            text = json.dumps(slim_opendota(json.loads(text)), ensure_ascii=False, indent=1)
        except json.JSONDecodeError:
            pass
        st.save("opendota_match_%d" % m["id"], status, text,
                headers=headers, source="opendota", elapsed=dt)
    return 0


def probe_denied(token, st, _):
    """Does the free token allow batch fetch by id? If it does, capacity is a
    different story entirely, so this is measured rather than assumed."""
    ids = list(_all_matches(st))[:2]
    q = '{ matches(ids:%s) { id gameMode players { heroId position lane } } }' % json.dumps(ids)
    st.save("denied_matches_by_ids", *gql(token, q)[:2], source="stratz")
    return 0


def probe_burst(token, st, _):
    """14 calls with no pause: the free tier allows 8/s, so this must produce
    429s. Recording what a throttled response looks like (status, body, headers)
    is part of the cost model, not an accident.
    """
    rows = []
    for i in range(14):
        status, text, headers, dt = gql(token, "{ __typename }")
        rows.append({"i": i, "http": status, "elapsed_s": round(dt, 2),
                     "rate_limit": _capture_limits(headers),
                     "body": text[:200]})
        if status == 429:
            time.sleep(1.0)                              # keep the run polite
    with open(os.path.join(SAMPLES, "burst.json"), "w", encoding="utf-8") as f:
        json.dump(rows, f, ensure_ascii=False, indent=1)
    st.meta["probes"]["burst"] = {"source": "stratz", "http": "series", "ok": True,
                                  "bytes": 0, "elapsed_s": sum(r["elapsed_s"] for r in rows),
                                  "codes": [r["http"] for r in rows],
                                  "fetched_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    print("  burst: codes %s" % [r["http"] for r in rows])
    return 0


def probe_burst_concurrent(token, st, _):
    """12 calls issued at once. A single-threaded loop never trips the 8/s limit
    (each round trip is slower than the budget), so the only way to see what
    throttling looks like -- and therefore what a crawler must handle -- is to
    exceed it on purpose, once, in a controlled way.
    """
    import threading
    rows = [None] * 12

    def one(i):
        status, text, headers, dt = gql(token, "{ __typename }", tries=1)
        rows[i] = {"i": i, "http": status, "elapsed_s": round(dt, 2),
                   "rate_limit": _capture_limits(headers), "body": text[:160]}

    threads = [threading.Thread(target=one, args=(i,)) for i in range(12)]
    t0 = time.time()
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    with open(os.path.join(SAMPLES, "burst_concurrent.json"), "w", encoding="utf-8") as f:
        json.dump({"wall_s": round(time.time() - t0, 2), "rows": rows}, f, ensure_ascii=False, indent=1)
    st.meta["probes"]["burst_concurrent"] = {
        "source": "stratz", "http": "series", "ok": True, "bytes": 0,
        "codes": [r["http"] if r else None for r in rows],
        "fetched_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    print("  burst_concurrent: codes %s" % [r["http"] if r else None for r in rows])
    return 0


GROUPS = [
    ("limits", probe_limits), ("schema", probe_schema), ("catalog", probe_catalog),
    ("volume", probe_volume), ("seeds", probe_seeds), ("privacy", probe_privacy),
    ("harvest", probe_harvest), ("bfs", probe_bfs), ("versions", probe_versions),
    ("crosstalk", probe_crosstalk),
    ("denied", probe_denied), ("burst", probe_burst), ("burst_concurrent", probe_burst_concurrent),
]


def main():
    ap = argparse.ArgumentParser(description="DATA-002-S0 probes")
    ap.add_argument("--only", default="", help="comma separated group names")
    ap.add_argument("--list", action="store_true")
    a = ap.parse_args()

    if a.list:
        for name, fn in GROUPS:
            first = (fn.__doc__ or "").strip().splitlines()
            print("%-10s %s" % (name, first[0] if first else ""))
        return 0

    wanted = [g.strip() for g in a.only.split(",") if g.strip()]
    todo = [(n, f) for n, f in GROUPS if not wanted or n in wanted]
    unknown = [g for g in wanted if g not in dict(GROUPS)]
    if unknown:
        print("unknown group(s):", unknown)
        return 2

    token = load_token()
    if not token:
        print("NO_TOKEN: set STRATZ_API_KEY or create %s" % TOKEN_FILE)
        return 2

    st = Store()
    print("DATA-002-S0 probes -> %s" % SAMPLES)
    for name, fn in todo:
        print("\n[%s]" % name)
        fn(token, st, None)
        st.flush()
    print("\ndone. meta: %s" % st.meta_path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
