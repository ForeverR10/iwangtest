"""DATA-001: reproducible OpenDota probes (no API key required).

Writes compact, sanitised excerpts plus the response headers that carry the
live rate-limit counters. OpenDota allows keyless access with lower limits;
this script never sends a key, so the numbers below are the anonymous limits.

Usage:
  python tools/opendota_probe.py --proxy http://127.0.0.1:7890
  python tools/opendota_probe.py --direct
"""
import argparse
import json
import os
import time
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
SAMPLES = os.path.join(os.path.dirname(HERE), "samples")
BASE = "https://api.opendota.com/api"
HEROES = [1, 2, 8, 14, 44]
PARSED_MATCH = 9137539677          # has_parsed == true, checked in the report


def get(url, proxy, timeout=60):
    opener = urllib.request.build_opener(
        urllib.request.ProxyHandler({"http": proxy, "https": proxy} if proxy
                                    else {}))
    req = urllib.request.Request(url, headers={"User-Agent": "DotaBpAssistant/0.1 DATA-001"})
    try:
        with opener.open(req, timeout=timeout) as r:
            return r.status, {k.lower(): v for k, v in r.headers.items()}, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, {k.lower(): v for k, v in e.headers.items()}, e.read().decode("utf-8", "replace")


def limits(headers):
    keep = ("x-rate-limit-remaining-minute", "x-rate-limit-remaining-day",
            "x-rate-limit-remaining-month", "x-ip-address", "cf-cache-status")
    return {k: headers.get(k) for k in keep if headers.get(k) is not None}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--proxy", default=os.environ.get("DATA001_PROXY", ""))
    ap.add_argument("--direct", action="store_true")
    a = ap.parse_args()
    proxy = "" if a.direct else a.proxy

    os.makedirs(SAMPLES, exist_ok=True)
    meta = {"url_base": BASE, "proxy_used": bool(proxy), "probes": {}}

    # 1) heroStats: bracket ladder 1..8 per hero
    st, hd, body = get(BASE + "/heroStats", proxy)
    meta["probes"]["heroStats"] = {"http": st, "limits": limits(hd), "bytes": len(body),
                                   "fetched_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    if st == 200:
        raw = json.loads(body)
        keep = ["id", "name", "localized_name", "pub_pick", "pub_win", "pro_pick", "pro_win"]
        keep += ["%d_%s" % (b, k) for b in range(1, 9) for k in ("pick", "win")]
        sub = {"note": "excerpt of /api/heroStats; every bracket field kept verbatim",
               "heroes": [{k: x.get(k) for k in keep} for x in raw if x["id"] in HEROES],
               "bracket_totals": {
                   str(b): {"pick": sum(x["%d_pick" % b] for x in raw),
                            "win": sum(x["%d_win" % b] for x in raw)}
                   for b in range(1, 9)},
               "hero_count": len(raw)}
        with open(os.path.join(SAMPLES, "opendota_herostats_subset.json"), "w",
                  encoding="utf-8") as f:
            json.dump(sub, f, ensure_ascii=False, indent=1)
        print("heroStats ok, %d heroes, B8 pick=%d" % (len(raw), sub["bracket_totals"]["8"]["pick"]))

    # 2) per-hero matchups: how large are the counter samples?
    st, hd, body = get(BASE + "/heroes/1/matchups", proxy)
    meta["probes"]["matchups_1"] = {"http": st, "limits": limits(hd), "bytes": len(body)}
    if st == 200:
        rows = json.loads(body)
        sub = {"note": "verbatim excerpt: opponent counter rows for hero 1",
               "rows": sorted(rows, key=lambda r: -r["games_played"])[:20],
               "opponents": len(rows),
               "games_total": sum(r["games_played"] for r in rows),
               "games_min": min(r["games_played"] for r in rows),
               "games_max": max(r["games_played"] for r in rows)}
        with open(os.path.join(SAMPLES, "opendota_matchups_1.json"), "w", encoding="utf-8") as f:
            json.dump(sub, f, ensure_ascii=False, indent=1)
        print("matchups ok, opponents=%d total=%d" % (sub["opponents"], sub["games_total"]))

    # 3) one parsed match: lane / lane_role / rank_tier / lane_pos
    st, hd, body = get(BASE + "/matches/%d" % PARSED_MATCH, proxy)
    meta["probes"]["match_%d" % PARSED_MATCH] = {"http": st, "limits": limits(hd), "bytes": len(body)}
    if st == 200:
        m = json.loads(body)
        sub = {"match_id": m.get("match_id"), "version": m.get("version"),
               "od_data": m.get("od_data"), "picks_bans": len(m.get("picks_bans") or []),
               "players": [{k: p.get(k) for k in
                            ("hero_id", "lane", "lane_role", "is_roaming", "rank_tier")}
                           | {"lane_pos_non_empty": bool(p.get("lane_pos"))}
                           for p in (m.get("players") or [])]}
        with open(os.path.join(SAMPLES, "opendota_parsed_match.json"), "w", encoding="utf-8") as f:
            json.dump(sub, f, ensure_ascii=False, indent=1)
        print("match ok, players=%d has_parsed=%s" % (len(sub["players"]), sub["od_data"]))

    with open(os.path.join(SAMPLES, "opendota_meta.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=1)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
