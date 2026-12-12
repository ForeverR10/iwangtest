"""DATA-002-S0-R1: probes that the S0 denominator question actually needs.

S0 modelled the weekly pair volume on the *whole* Immortal bracket. R1 asks
whether the target mode -- ranked All Pick -- can be isolated in the aggregate
tables at all, and if so what the volume is. That is a property of the schema,
so it is answered by introspection first and by one query per cell second.

Everything here reuses s0_probe's transport, token handling and sample store;
no S0 sample is rewritten, and no new crawl is started.

Groups:
  r1_schema  the argument list of the aggregate fields, so the presence or
             absence of a lobby/mode filter is a quote, not a memory
  r1_target  Immortal + gameMode ALL_PICK_RANKED, whole bracket and per
             position, weekly and per game version

Usage:
  python tools/r1_probe.py --only r1_schema,r1_target
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import s0_probe as P                                    # noqa: E402  (same directory)

TARGET_MODE = "ALL_PICK_RANKED"


def _hero_ids(st):
    d = st.load("catalog_heroes")
    return [h["id"] for h in d["data"]["constants"]["heroes"]]


def _save(st, token, name, query):
    """Record status, body, headers and wall time. S0's volume group dropped the
    last two and left `elapsed_s: 0.0` in the meta, which reads like a fact --
    passing them explicitly keeps the artifact honest."""
    status, text, headers, dt = P.gql(token, query)
    return st.save(name, status, text, headers=headers, source="stratz", elapsed=dt)


def probe_r1_schema(token, st, _):
    """The aggregate fields S0 used, with their full argument lists. The point
    is what is *absent*: if winWeek had a lobbyType filter the denominator
    question would not exist."""
    names = ["HeroStatsQuery"]
    for name in names:
        q = ('{ __type(name:"%s") { name kind fields { name args { name type { kind name ofType { kind name } } }'
             ' type { kind name ofType { kind name } } } } }' % name)
        _save(st, token, "r1_schema_herostats", q)
    q = '{ __type(name:"FilterHeroWinRequestGroupBy") { name kind enumValues { name } } }'
    _save(st, token, "r1_enum_groupby", q)
    return 0


def probe_r1_target(token, st, _):
    """Immortal, gameMode = ALL_PICK_RANKED: how much of the bracket is the
    target mode, and is the position filter still coherent on top of it."""
    ids = _hero_ids(st)
    base = ("heroIds:%s, bracketIds:[IMMORTAL], gameModeIds:[%s]" % (json.dumps(ids), TARGET_MODE))
    q = ('{ heroStats { winWeek(%s, groupBy:HERO_ID, take:200) { heroId week matchCount winCount } } }' % base)
    _save(st, token, "r1_alp_all", q)
    for i in range(1, 6):
        q = ('{ heroStats { winWeek(%s, positionIds:[POSITION_%d], groupBy:HERO_ID, take:200)'
             ' { heroId week matchCount winCount } } }' % (base, i))
        _save(st, token, "r1_alp_pos%d" % i, q)
    q = ('{ heroStats { winGameVersion(%s, groupBy:HERO_ID, take:200)'
         ' { gameVersionId heroId matchCount winCount } } }' % base)
    _save(st, token, "r1_alp_gameversion", q)
    return 0


GROUPS = [("r1_schema", probe_r1_schema), ("r1_target", probe_r1_target)]


def main():
    ap = argparse.ArgumentParser(description="DATA-002-S0-R1 probes")
    ap.add_argument("--only", default="")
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
    token = P.load_token()
    if not token:
        print("NO_TOKEN: set STRATZ_API_KEY or create %s" % P.TOKEN_FILE)
        return 2
    st = P.Store()
    print("DATA-002-S0-R1 probes -> %s" % P.SAMPLES)
    for name, fn in todo:
        print("\n[%s]" % name)
        fn(token, st, None)
        st.flush()
    print("\ndone. meta: %s" % st.meta_path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
