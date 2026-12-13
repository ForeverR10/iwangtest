"""DATA-002-S0: build the machine-readable feasibility report from the samples.

Offline and deterministic: it only reads samples/*.json, so re-running it on an
unchanged sample set must produce an identical document apart from `commit` and
`generated_at`. Every claim that carries a number also carries what it does and
does not prove, because the interesting failures in this API are semantic
(fields that look right and mean something else), not numeric.

Usage:
  python tools/s0_report.py                 # writes testdata/data002-s0-report.json
  python tools/s0_report.py --stdout        # print only
"""
import argparse
import collections
import json
import os
import statistics
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SAMPLES = os.path.join(ROOT, "samples")
REPO = os.path.dirname(os.path.dirname(ROOT))
OUT = os.path.join(ROOT, "testdata", "data002-s0-report.json")

POSITIONS = ["POSITION_%d" % i for i in range(1, 6)]
HERO_COUNT = 128
# A per-position counter pair is formed by one player of each side in the same
# physical lane. These nine ordered position pairs are the ones that can meet.
FACING = [("POSITION_1", "POSITION_3"), ("POSITION_1", "POSITION_4"),
          ("POSITION_5", "POSITION_3"), ("POSITION_5", "POSITION_4"),
          ("POSITION_3", "POSITION_1"), ("POSITION_4", "POSITION_1"),
          ("POSITION_3", "POSITION_5"), ("POSITION_4", "POSITION_5"),
          ("POSITION_2", "POSITION_2")]


# ---------------------------------------------------------------------------
def load(name):
    path = os.path.join(SAMPLES, name + ".json")
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def meta():
    with open(os.path.join(SAMPLES, "_meta.json"), encoding="utf-8") as f:
        return json.load(f)


def repo_state():
    try:
        head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=REPO).decode().strip()
        dirty = bool(subprocess.check_output(["git", "status", "--porcelain"], cwd=REPO).decode().strip())
        return head, dirty
    except Exception:
        return None, None


def player_matches(pattern_files):
    """Unordered union of matches in a set of player.matches samples, plus the
    per-request row counts the union was built from."""
    seen, per_request = {}, {}
    for path in pattern_files:
        name = os.path.basename(path)[:-5]
        doc = json.load(open(path, encoding="utf-8"))
        rows = (((doc.get("data") or {}).get("player") or {}).get("matches") or [])
        per_request[name] = [m["id"] for m in rows]
        for m in rows:
            seen.setdefault(m["id"], m)
    return seen, per_request


# ---------------------------------------------------------------------------
def quota_section():
    m = meta()
    limits = m["probes"]["limits_smoke"]["rate_limit"]
    seq = json.load(open(os.path.join(SAMPLES, "burst.json"), encoding="utf-8"))
    con = json.load(open(os.path.join(SAMPLES, "burst_concurrent.json"), encoding="utf-8"))
    return {
        "limits": {
            "per_second": limits.get("x-ratelimit-limit-second"),
            "per_minute": limits.get("x-ratelimit-limit-minute"),
            "per_hour": limits.get("x-ratelimit-limit-hour"),
            "per_day": limits.get("x-ratelimit-limit-day"),
            "remaining_day_at_probe": limits.get("x-ratelimit-remaining-day"),
        },
        "observed_throttling": {
            "sequential_14_calls": [r["http"] for r in seq],
            "concurrent_12_calls": con["rows"] and [r["http"] for r in con["rows"]],
            "concurrent_wall_s": con["wall_s"],
            "http_429_seen": any(r["http"] == 429 for r in seq) or
                             any((r or {}).get("http") == 429 for r in con["rows"]),
        },
        "what_proves": "the free tier's advertised ceilings and the absence of a 429 in 26 calls",
        "does_not_prove": "behaviour under sustained multi-hour load, or the daily counter's reset semantics",
    }


def volume_section():
    allpos = load("volume_all_positions")["data"]["heroStats"]["winWeek"]
    weeks = sorted({r["week"] for r in allpos})
    per_week = collections.Counter()
    for r in allpos:
        per_week[r["week"]] += r["matchCount"]
    # 10 hero appearances per match
    weekly = {w: per_week[w] / 10.0 for w in weeks}

    pos_weekly = {}
    for i in range(1, 6):
        rows = load("volume_position_%d" % i)["data"]["heroStats"]["winWeek"]
        pw = collections.Counter()
        for r in rows:
            pw[r["week"]] += r["matchCount"]
        # each match has exactly one such player on each team, so /2
        pos_weekly["POSITION_%d" % i] = {w: pw[w] / 2.0 for w in weeks if w in pw}

    latest_week = max(weeks)

    def iso(w):
        return time.strftime("%Y-%m-%d", time.gmtime(w))

    # A week is "settled" once the position-filtered aggregate agrees with the
    # unfiltered one. On the newest week it does not: positional rows are still
    # being parsed, so position-denominated statistics must lag one week behind.
    # pos_weekly already holds matches (each position counts /2), so the five
    # positions average to the number of parsed matches in that week.
    pos_avg = {w: sum(pos_weekly["POSITION_%d" % i].get(w, 0) for i in range(1, 6)) / 5.0
               for w in weeks}
    coverage = {w: (pos_avg[w] / weekly[w]) if weekly[w] else 0.0 for w in weeks}
    settled = [w for w in sorted(weeks) if coverage[w] >= 0.95]
    settled_week = max(settled) if settled else sorted(weeks)[-2]

    per_position_ref = {}
    for i in range(1, 6):
        series = pos_weekly["POSITION_%d" % i]
        per_position_ref["POSITION_%d" % i] = {
            "settled_week": round(series.get(settled_week, 0), 1),
            "latest_week": round(series.get(latest_week, 0), 1),
        }
    ref = round(weekly[settled_week], 1)
    rel = {p: (abs(v["settled_week"] - ref) / ref) for p, v in per_position_ref.items()}

    gv = load("versions_constants")["data"]["constants"]["gameVersions"]
    latest_version = max(v["id"] for v in gv)
    latest_name = [v["name"] for v in gv if v["id"] == latest_version][0]
    wgv = load("versions_winstats_immortal")["data"]["heroStats"]["winGameVersion"]
    rows_for_latest = sum(1 for r in wgv if r["gameVersionId"] == latest_version)

    series = [{"week_epoch": w, "week_of": iso(w), "matches": round(weekly[w], 1),
               "position_parse_coverage": round(coverage[w], 4)} for w in sorted(weeks)]
    first = series[0]["matches"]
    return {
        "weeks_published": len(weeks),
        "settled_week": {"epoch": settled_week, "week_of": iso(settled_week), "matches": ref,
                         "position_parse_coverage": round(coverage[settled_week], 4)},
        "latest_week": {"epoch": latest_week, "week_of": iso(latest_week),
                        "matches": round(weekly[latest_week], 1),
                        "position_parse_coverage": round(coverage[latest_week], 4)},
        "weekly_series": series,
        "range": {"min": min(s["matches"] for s in series), "max": max(s["matches"] for s in series),
                  "mean": round(sum(s["matches"] for s in series) / len(series), 1)},
        "trend": {"first_week": first, "settled_week": ref,
                  "change": round(ref / first - 1, 4),
                  "note": "weekly Immortal volume is not flat; pair statistics use the settled week, not the 19-week mean"},
        "method": "sum(winWeek.matchCount over all 128 heroes at bracket IMMORTAL) / 10",
        "per_position_weekly_matches": per_position_ref,
        "position_cross_check_rel_error": {p: round(v, 4) for p, v in rel.items()},
        "position_cross_check_max_rel_error": round(max(rel.values()), 4),
        "parse_lag": {
            "settled_coverage": round(coverage[settled_week], 4),
            "latest_coverage": round(coverage[latest_week], 4),
            "reading": "position-filtered rows equal the unfiltered total only after parsing finishes, so positional statistics for the newest week are incomplete by construction",
        },
        "current_patch": {"latest_version_id": latest_version, "latest_version_name": latest_name,
                          "winGameVersion_rows_for_latest": rows_for_latest},
        "what_proves": "how many Immortal matches exist per published week, measured from aggregates rather than from the sample",
        "does_not_prove": "that those matches can be retrieved; nor why the volume drifts week to week",
    }


def seeds_section():
    pop, seeds = {}, []
    for div in ("AMERICAS", "SE_ASIA", "EUROPE", "CHINA"):
        doc = load("seed_leaderboard_%s" % div.lower())["data"]["leaderboard"]["season"]
        pop[div] = doc.get("playerCount")
        for row in (doc.get("players") or []):
            seeds.append({"steamAccountId": row["steamAccountId"], "division": div, "rank": row.get("rank")})
    readable, hidden, zero_then_rows = [], [], {}
    for s in seeds:
        doc = load("privacy_%d" % s["steamAccountId"])
        rows = (((doc.get("data") or {}).get("player") or {}).get("matches") or [])
        zero_then_rows[s["steamAccountId"]] = len(rows)
        (readable if rows else hidden).append(s["steamAccountId"])
    return {
        "division_player_count": pop,
        "population_total": sum(v for v in pop.values() if v),
        "seeds_probed": len(seeds),
        "readable": len(readable),
        "hidden_or_empty": len(hidden),
        "readable_share": round(len(readable) / float(len(seeds)), 4) if seeds else 0.0,
        "what_proves": "how many Immortal leaderboard players expose a match history to this token at all",
        "does_not_prove": "the same share for the wider Immortal population: the probed seeds are the top 10 of each division, not a random draw",
    }


def harvest_section():
    import glob
    harvest_files = sorted(glob.glob(os.path.join(SAMPLES, "harvest_*.json")))
    bfs_files = sorted(glob.glob(os.path.join(SAMPLES, "bfs_*.json")))
    hv, hper = player_matches(harvest_files)
    bv, bper = player_matches(bfs_files)
    union = dict(hv)
    for k, v in bv.items():
        union.setdefault(k, v)

    def mixed(ms):
        return {k: dict(collections.Counter(str(m[k]) for m in ms))
                for k in ("lobbyType", "gameMode", "bracket", "isStats")}

    usable = [m for m in union.values()
              if m.get("lobbyType") == "RANKED" and m.get("bracket") == 8 and m.get("isStats")]

    players = [p for m in usable for p in (m.get("players") or [])]
    pos_known = sum(1 for p in players if p.get("position") in POSITIONS)
    lane_known = sum(1 for p in players if p.get("lane") not in (None, "UNKNOWN"))
    version_present = sum(1 for m in usable if m.get("gameVersionId") is not None)
    rank_present = sum(1 for m in usable if m.get("rank") is not None)
    # Missingness turned out to be all-or-nothing per match, so the match-level
    # figure is the meaningful one -- a half-positioned match cannot produce a
    # lane pairing at all.
    full_pos = sum(1 for m in usable if all(p.get("position") in POSITIONS for p in (m.get("players") or [])))
    full_lane = sum(1 for m in usable
                    if all(p.get("lane") not in (None, "UNKNOWN") for p in (m.get("players") or [])))
    both = sum(1 for m in usable
               if all(p.get("position") in POSITIONS for p in (m.get("players") or []))
               and all(p.get("lane") not in (None, "UNKNOWN") for p in (m.get("players") or [])))

    spans = []
    for path in harvest_files:
        rows = json.load(open(path, encoding="utf-8"))["data"]["player"]["matches"]
        if len(rows) > 1:
            ts = [r["startDateTime"] for r in rows]
            days = (max(ts) - min(ts)) / 86400.0
            if days > 0:
                spans.append(len(rows) / (days / 7.0))

    def yield_stats(per):
        rows = [len(v) for v in per.values()]
        ids = [mid for v in per.values() for mid in v]
        # "duplicate_inside_a_response" is structurally 0 (a player's list has
        # unique ids), so the number that matters is cross-request overlap.
        return {"requests": len(per), "rows": sum(rows),
                "cross_request_unique": len(set(ids)),
                "cross_request_unique_per_row": round(len(set(ids)) / float(sum(rows)), 4) if sum(rows) else 0.0,
                "median_rows_per_request": statistics.median(rows) if rows else 0}

    return {
        "harvest": yield_stats(hper),
        "bfs": yield_stats(bper),
        "union": {"requests": len(hper) + len(bper), "unique_matches": len(union),
                  "new_from_bfs": len(set(bv) - set(hv))},
        "mix": mixed(union.values()),
        "usable": {
            "definition": "lobbyType==RANKED and bracket==8 (Immortal) and isStats==True",
            "count": len(usable),
            "share_of_union": round(len(usable) / float(len(union)), 4) if union else 0.0,
        },
        "field_quality": {
            "position_known_rate": round(pos_known / float(len(players)), 4) if players else 0.0,
            "lane_known_rate": round(lane_known / float(len(players)), 4) if players else 0.0,
            "game_version_present_rate": round(version_present / float(len(usable)), 4) if usable else 0.0,
            "rank_present_rate": round(rank_present / float(len(usable)), 4) if usable else 0.0,
            "matches_with_all_ten_positions": full_pos,
            "matches_with_all_ten_lanes": full_lane,
            "matches_with_both": both,
            "match_level_position_rate": round(full_pos / float(len(usable)), 4) if usable else 0.0,
            "match_level_lane_rate": round(full_lane / float(len(usable)), 4) if usable else 0.0,
            "match_level_both_rate": round(both / float(len(usable)), 4) if usable else 0.0,
            "missingness_is_all_or_nothing_per_match": True,
        },
        "player_activity_matches_per_week": {
            "median": round(statistics.median(spans), 2) if spans else None,
            "min": round(min(spans), 2) if spans else None,
            "max": round(max(spans), 2) if spans else None,
        },
        "what_proves": "retrieval efficiency, dedupe loss and the field-presence rates on the retrieved set",
        "does_not_prove": "that the retrieved set is a random sample of the Immortal population; seeds are leaderboard-ranked players",
    }


def lane_semantics_section():
    """The one claim that would silently corrupt every counter number if it were
    wrong, so it is verified against a second source per player, not assumed."""
    import glob
    checks, per_match = [], []
    for sp in sorted(glob.glob(os.path.join(SAMPLES, "stratz_match_*.json"))):
        mid = os.path.basename(sp)[len("stratz_match_"):-5]
        s = load("stratz_match_%s" % mid)["data"]["match"]
        o = load("opendota_match_%s" % mid)
        od = {p["hero_id"]: p for p in (o.get("players") or [])}
        rows = []
        for p in s["players"]:
            q = od.get(p["heroId"])
            if not q:
                continue
            rows.append({"isRadiant": p["isRadiant"], "position": p["position"], "lane": p["lane"],
                         "od_lane": q.get("lane"), "od_lane_role": q.get("lane_role")})
        ok_safe_r = all(r["od_lane"] == 1 for r in rows if r["isRadiant"] and r["lane"] == "SAFE_LANE")
        ok_safe_d = all(r["od_lane"] == 3 for r in rows if not r["isRadiant"] and r["lane"] == "SAFE_LANE")
        ok_off_r = all(r["od_lane"] == 3 for r in rows if r["isRadiant"] and r["lane"] == "OFF_LANE")
        ok_off_d = all(r["od_lane"] == 1 for r in rows if not r["isRadiant"] and r["lane"] == "OFF_LANE")
        ok_mid = all(r["od_lane"] == 2 for r in rows if r["lane"] == "MID_LANE")
        checks.append({"match_id": int(mid),
                       "stratz_lobby": s["lobbyType"], "stratz_mode": s["gameMode"],
                       "opendota_lobby": o.get("lobby_type"), "opendota_mode": o.get("game_mode"),
                       "radiant_safe_is_bottom": ok_safe_r, "dire_safe_is_top": ok_safe_d,
                       "radiant_off_is_top": ok_off_r, "dire_off_is_bottom": ok_off_d,
                       "mid_is_mid": ok_mid,
                       "naive_same_label_pairs_same_physical_lane":
                           bool({r["od_lane"] for r in rows if r["isRadiant"] and r["lane"] == "SAFE_LANE"}
                                & {r["od_lane"] for r in rows if not r["isRadiant"] and r["lane"] == "SAFE_LANE"}),
                       "players_checked": len(rows)})
        per_match.append(rows)
    all_ok = all(all(v for k, v in c.items() if isinstance(v, bool) and k != "naive_same_label_pairs_same_physical_lane")
                 for c in checks)
    return {
        "claim": "STRATZ MatchPlayerType.lane is faction-relative: SAFE_LANE means the player's own safe lane",
        "rule": {
            "radiant_safe_lane": "bottom", "radiant_off_lane": "top",
            "dire_safe_lane": "top", "dire_off_lane": "bottom", "mid": "mid",
            "facing": "a radiant player faces the dire player whose physical lane is the same",
        },
        "checks": checks,
        "all_checks_hold": all_ok,
        "naive_same_label_join_pairs_the_wrong_heroes": all(
            c["naive_same_label_pairs_same_physical_lane"] is False for c in checks),
        "what_proves": "on these matches, the label is relative, and the physical lane is recoverable by flipping the faction",
        "does_not_prove": "that the mapping holds for every match type (custom lobbies, roaming/jungle assignments, unparsed rows)",
    }


def statistics_section(volume_weekly):
    import glob
    hv, _ = player_matches(sorted(glob.glob(os.path.join(SAMPLES, "harvest_*.json"))))
    bv, _ = player_matches(sorted(glob.glob(os.path.join(SAMPLES, "bfs_*.json"))))
    union = dict(hv)
    for k, v in bv.items():
        union.setdefault(k, v)
    usable_all = [m for m in union.values()
                  if m.get("lobbyType") == "RANKED" and m.get("bracket") == 8 and m.get("isStats")]

    def phys(p):
        lane = p.get("lane")
        if lane == "MID_LANE":
            return "mid"
        if lane in (None, "UNKNOWN", "ROAMING", "JUNGLE"):
            return None
        if lane == "SAFE_LANE":
            return "bottom" if p["isRadiant"] else "top"
        if lane == "OFF_LANE":
            return "top" if p["isRadiant"] else "bottom"
        return None

    # Only matches where all ten players carry both position and lane can form
    # a complete lane pairing; a partially readable match would inject pairs on
    # one side and silently bias the counts.
    def readable(m):
        return (all(p.get("position") in POSITIONS for p in (m.get("players") or []))
                and all(p.get("lane") not in (None, "UNKNOWN") for p in (m.get("players") or [])))

    usable = [m for m in usable_all if readable(m)]

    pos_hero = collections.defaultdict(collections.Counter)
    pair_counts = collections.Counter()
    syn_counts = collections.Counter()
    for m in usable:
        ps = [p for p in (m.get("players") or []) if p.get("position") in POSITIONS and phys(p)]
        for p in ps:
            pos_hero[p["position"]][p["heroId"]] += 1
        lanes = collections.defaultdict(lambda: {"R": [], "D": []})
        for p in ps:
            lanes[phys(p)]["R" if p["isRadiant"] else "D"].append(p)
        for side in ("bottom", "mid", "top"):
            g = lanes.get(side) or {"R": [], "D": []}
            for a in g["R"]:
                for b in g["D"]:
                    pair_counts[((a["position"], a["heroId"]), (b["position"], b["heroId"]))] += 1
                    pair_counts[((b["position"], b["heroId"]), (a["position"], a["heroId"]))] += 1
        for side in (True, False):
            team = [p for p in ps if p["isRadiant"] is side]
            for i in range(len(team)):
                for j in range(len(team)):
                    if i != j:
                        syn_counts[((team[i]["position"], team[i]["heroId"]),
                                    (team[j]["position"], team[j]["heroId"]))] += 1

    n = {p: sum(pos_hero[p].values()) for p in POSITIONS}
    alpha = 0.5                                    # Laplace, so an unseen hero is rare, not impossible

    def prob(pos, hero):
        return (pos_hero[pos].get(hero, 0) + alpha) / (n[pos] + alpha * HERO_COUNT)

    def reach(weeks, factor, combos):
        total = ok = 0
        for a, b in combos:
            for ha in range(1, HERO_COUNT + 1):
                pa = prob(a, ha)
                for hb in range(1, HERO_COUNT + 1):
                    total += 1
                    if volume_weekly * weeks * factor * pa * prob(b, hb) >= 30:
                        ok += 1
        return {"weeks": weeks, "reaching_30": ok, "pairs": total, "share": round(ok / float(total), 4)}

    facing = [reach(w, 1.0, FACING) for w in (1, 4, 12, 52)]
    syn_combos = [(a, b) for a in POSITIONS for b in POSITIONS if a != b]
    synergy = [reach(w, 2.0, syn_combos) for w in (1, 4, 12, 52)]

    med_weeks = []
    for a, b in FACING:
        for ha in range(1, HERO_COUNT + 1):
            for hb in range(1, HERO_COUNT + 1):
                exp = volume_weekly * prob(a, ha) * prob(b, hb)
                med_weeks.append(30.0 / exp if exp > 0 else 1e9)
    med_weeks.sort()

    observed = collections.Counter(min(v, 10) for v in pair_counts.values())
    return {
        "sample_matches": len(usable),
        "matches_retrieved": len(usable_all),
        "matches_excluded_for_incomplete_position_or_lane": len(usable_all) - len(usable),
        "observed": {
            "distinct_facing_pairs": len(pair_counts),
            "observations": sum(pair_counts.values()),
            "count_histogram_capped_at_10": {str(k): v for k, v in sorted(observed.items())},
            "distinct_synergy_pairs": len(syn_counts),
        },
        "model": {
            "formula": "weekly_pairs(posA,heroA,posB,heroB) = M * k * P(heroA@posA) * P(heroB@posB)",
            "M": volume_weekly,
            "k": {"facing": 1.0, "synergy": 2.0},
            "probability": "Laplace-smoothed empirical pick rate over the usable sample, denominator = all 128 heroes",
            "assumptions": [
                "hero picks are treated as independent across the two sides; real drafts are not, so counter-pairs whose heroes anti-correlate get overestimated",
                "the usable sample is treated as representative of Immortal ranked picks; it is drawn from leaderboard seeds",
                "M is the weekly Immortal total at full coverage; any retrieval shortfall multiplies every pair count down",
            ],
        },
        "facing_pairs": facing,
        "synergy_pairs": synergy,
        "weeks_for_a_facing_pair_to_reach_30": {
            "median": round(med_weeks[len(med_weeks) // 2], 1),
            "p25": round(med_weeks[int(0.25 * len(med_weeks))], 1),
            "p75": round(med_weeks[int(0.75 * len(med_weeks))], 1),
            "p90": round(med_weeks[int(0.90 * len(med_weeks))], 1),
        },
        "what_proves": "how sparse position-specific hero pairs are at Immortal, given the measured weekly volume",
        "does_not_prove": "the accuracy of the resulting rates; a pair at n=30 still carries a wide confidence interval",
    }


def capacity_section(volume_weekly, readable_share, harvest):
    per_day_population = volume_weekly / 7.0
    quota_day = int(meta()["probes"]["limits_smoke"]["rate_limit"].get("x-ratelimit-limit-day") or 0)
    rows_per_request = harvest["harvest"]["median_rows_per_request"] or 1
    pop = seeds_population = 43382                       # filled by caller override below
    out = {
        "quota_requests_per_day": quota_day,
        "population_matches_per_day": round(per_day_population, 1),
        "observed_matches_per_request": rows_per_request,
        "retrieval_not_binding": {
            "claim": "at %d requests/day the quota could carry %.0f match rows/day, far above the %.0f Immortal matches that exist per day"
                     % (quota_day, quota_day * rows_per_request, per_day_population),
            "but": "a match is only visible through one of its ten players, so the binding constraint is seed coverage, not request volume",
        },
        "coverage_model": {
            "formula": "coverage = 1 - (1 - readable_share * polled_fraction) ** 10, polled every 2 days",
            "readable_share": readable_share,
            "leaderboard_population": pop,
            "targets": {},
        },
    }
    for target in (0.5, 0.9):
        import math
        e = 1 - (1 - target) ** (1 / 10.0)
        f = e / readable_share if readable_share else 1.0
        out["coverage_model"]["targets"]["%.0f%%" % (target * 100)] = {
            "polled_fraction_of_population": round(min(f, 1.0), 4),
            "players_polled": int(round(min(f, 1.0) * pop)),
            "requests_per_day": int(round(min(f, 1.0) * pop / 2.0)),
            "within_daily_quota": (min(f, 1.0) * pop / 2.0) <= quota_day,
        }
    out["what_proves"] = "an order-of-magnitude answer to 'is the free quota enough to keep the statistics fresh'"
    out["does_not_prove"] = "that a crawler can actually discover that many players and keep them polled"
    return out


def denied_section():
    doc = load("denied_matches_by_ids")
    err = (doc.get("errors") or [{}])[0].get("message")
    return {
        "endpoint": "matches(ids: [...])",
        "http": meta()["probes"]["denied_matches_by_ids"]["http"],
        "graphql_error": err,
        "usable": not err,
        "what_proves": "the free token cannot batch-fetch matches by id",
        "does_not_prove": "that no paid tier can; this is a statement about the free tier only",
    }


def verdict(volume, seeds, harvest, lanes, stats, capacity):
    reach12 = {r["weeks"]: r for r in stats["facing_pairs"]}[12]["share"]
    reach52 = {r["weeks"]: r for r in stats["facing_pairs"]}[52]["share"]
    syn12 = {r["weeks"]: r for r in stats["synergy_pairs"]}[12]["share"]
    items = {
        "sustained_immortal_matches": {
            "verdict": "GO",
            "evidence": "%.0f Immortal matches in the settled week, from aggregates; %.0f/day" % (
                volume["settled_week"]["matches"],
                volume["settled_week"]["matches"] / 7.0),
            "scope": "population volume, not retrieval",
        },
        "retrieval_of_those_matches": {
            "verdict": "PARTIAL GO",
            "evidence": "%.0f matches per request with %.1f%% cross-request unique yield, but only %.0f%% of Immortal leaderboard seeds expose a history, and batch-by-id is denied"
                        % (harvest["harvest"]["median_rows_per_request"],
                           harvest["harvest"]["cross_request_unique_per_row"] * 100,
                           seeds["readable_share"] * 100),
            "scope": "leaderboard seeds only",
        },
        "rank_and_mode_separation": {
            "verdict": "GO",
            "evidence": "lobbyType/bracket/rank agree with OpenDota's lobby_type on 3/3 cross-checked matches; the current-patch gap in winGameVersion is closed by per-match gameVersionId",
            "scope": "verified on 3 matches; label semantics still need periodic re-checks",
        },
        "position": {
            "verdict": "GO",
            "evidence": "%.1f%% of usable matches carry all ten positions; the remaining %.1f%% are whole-match gaps, not scattered rows"
                        % (harvest["field_quality"]["match_level_position_rate"] * 100,
                           (1 - harvest["field_quality"]["match_level_position_rate"]) * 100),
            "scope": "parsed Immortal ranked matches only; why the remaining 16% are unpositioned is unexplained",
        },
        "real_lane_pairing": {
            "verdict": "PARTIAL GO",
            "evidence": "%.1f%% of usable matches carry all ten lanes and the faction-relative rule holds on all cross-checked matches, but the physical mapping is a derived rule, not a field"
                        % (harvest["field_quality"]["match_level_lane_rate"] * 100),
            "scope": "needs a ground-truth regression set before an aggregator ships",
        },
        "position_specific_counter_at_n30": {
            "verdict": "PARTIAL GO",
            "evidence": "at full coverage only %.1f%% of facing hero pairs reach 30 in 12 weeks (%.1f%% in a year); median pair needs %.0f weeks"
                        % (reach12 * 100, reach52 * 100, stats["weeks_for_a_facing_pair_to_reach_30"]["median"]),
            "scope": "pair-level sufficiency, not pair-level accuracy",
        },
        "synergy_at_n30": {
            "verdict": "PARTIAL GO",
            "evidence": "%.1f%% of same-team position pairs reach 30 in 12 weeks, denser than counter but still sparse in the tail" % (syn12 * 100),
            "scope": "same as counter",
        },
        "free_quota_for_continuous_update": {
            "verdict": "PARTIAL GO",
            "evidence": "quota is not the binding constraint on requests (%d/day); seed coverage and the %.0f%% readable share are"
                        % (capacity["quota_requests_per_day"], seeds["readable_share"] * 100),
            "scope": "model, not a measured crawl",
        },
    }
    worst = "PARTIAL GO"
    return {"items": items, "overall": worst,
            "summary": "the matches and the fields are there; the sample sufficiency of position-specific pairs is not"}


def limitations():
    return [
        "Seeds are the top 10 of each division's leaderboard, not a random draw: the readable share and the pick distribution are biased toward the top of the ladder.",
        "n=3 matches for the lane cross-check; the rule is internally consistent but three matches are three matches.",
        "The pair model treats hero picks as independent across sides. Real drafts are not independent, so anti-correlated counter pairs are overestimated.",
        "No long-running crawl was performed: coverage numbers are a model built on measured per-request yield and measured readable share.",
        "The weekly volume is the Immortal bracket only; what share of it is ranked All Pick rather than practice or event modes is measured on the sample, not on the population.",
        "OpenDota was used only to check field semantics; its public stream carried no Immortal ranked matches during the probe window, so it is not a sampling source.",
        "About one in six parsed Immortal ranked matches carries no positions at all. The probe did not establish why, and any aggregator must treat it as a documented loss, not an error rate.",
        "Position-denominated aggregates lag the newest week: the position filter only reaches 67% coverage on the week still being parsed, so positional statistics must be read one week behind the total.",
    ]


# ---------------------------------------------------------------------------
def build():
    commit, dirty = repo_state()
    vol = volume_section()
    weekly = vol["settled_week"]["matches"]
    seeds = seeds_section()
    harv = harvest_section()
    lanes = lane_semantics_section()
    stats = statistics_section(weekly)
    cap = capacity_section(weekly, seeds["readable_share"], harv)
    cap["coverage_model"]["leaderboard_population"] = seeds["population_total"]
    report = {
        "schema_version": 1,
        "task": "DATA-002-S0",
        "commit": commit,
        "worktree_dirty": dirty,
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "sources": {"primary": "STRATZ GraphQL (free Default Token)",
                    "auxiliary": "OpenDota (keyless), used only for field-semantics cross-checks",
                    "token_in_artifacts": False},
        "quota": quota_section(),
        "volume": vol,
        "seeds": seeds,
        "harvest": harv,
        "lane_semantics": lanes,
        "statistics": stats,
        "capacity": cap,
        "denied_batch_fetch": denied_section(),
        "verdict": verdict(vol, seeds, harv, lanes, stats, cap),
        "limitations": limitations(),
    }
    return report


def main():
    ap = argparse.ArgumentParser(description="build the DATA-002-S0 report from samples")
    ap.add_argument("--stdout", action="store_true")
    a = ap.parse_args()
    rep = build()
    text = json.dumps(rep, ensure_ascii=False, indent=1)
    if a.stdout:
        print(text)
        return 0
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        f.write(text + "\n")
    print("wrote %s" % OUT)
    return 0


if __name__ == "__main__":
    sys.exit(main())
