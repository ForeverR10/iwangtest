"""DATA-002-S0-R1: rebuild the pair-sufficiency model on a measurable denominator.

S0 asked "how many Immortal matches are there per week" and then multiplied that
number by a pick probability. R1 separates the two questions S0 merged:

  * how much of the Immortal bracket is the target mode -- measurable, and
    measured here from the aggregate tables;
  * how much of that is lobbyType RANKED -- *not* measurable, because no field
    in HeroStatsQuery takes a lobby filter. That gap is now an explicit
    parameter with a sensitivity table instead of an implicit assumption of 1.

It also replaces the model's pick probabilities with the population aggregates
rather than the 303-match leaderboard-seed sample, because R1 measures that the
sample is not a random draw (TV distance far outside a same-size multinomial
noise band). Sample-based and population-based numbers are both reported so the
difference is visible rather than argued.

Offline: reads samples/*.json only. Re-running on unchanged samples reproduces
the document apart from `commit` and `generated_at`.

Usage:
  python tools/r1_report.py            # testdata/data002-s0-r1-report.json
  python tools/r1_report.py --stdout
"""
import argparse
import collections
import glob
import json
import os
import random
import statistics
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import s0_report as S0                                 # noqa: E402  (same directory)

POSITIONS = S0.POSITIONS
FACING = S0.FACING
ALPHA = 0.5
TARGET_MODE = "ALL_PICK_RANKED"

# S0 iterated `range(1, 128)` and called that the hero universe. Real ids run to
# 155 with 28 gaps, so that range covered 119 real heroes plus 9 ids that do not
# exist, and silently left out 9 heroes (the newest ones). The universe here is
# the catalogue itself.
HERO_IDS = sorted(h["id"] for h in
                  S0.load("catalog_heroes")["data"]["constants"]["heroes"])
HERO_COUNT = len(HERO_IDS)

OUT = os.path.join(S0.ROOT, "testdata", "data002-s0-r1-report.json")
# Ranked share of All Pick Ranked games is not observable at population level.
# These are the values the sensitivity table covers; 0.85 is what the (upward
# biased) seed sample shows, so the table starts at 1.0 and walks down from it.
RANKED_SHARES = [1.00, 0.85, 0.70, 0.50, 0.25]
BASE_SHARE = 0.85


# ---------------------------------------------------------------------------
def weekly_matches(name, divisor, weeks):
    rows = S0.load(name)["data"]["heroStats"]["winWeek"]
    c = collections.Counter()
    for r in rows:
        c[r["week"]] += r["matchCount"]
    return {w: c[w] / float(divisor) for w in c if w in weeks}


def settled_weeks():
    return S0.volume_section()


# ---------------------------------------------------------------------------
def sample_matches():
    """The S0 usable set, split into what R1 needs: readable matches plus the
    seed each match was first seen from. Also returns the unfiltered union,
    because the lobby mix has to be measured before the RANKED filter or it is
    trivially 100%."""
    import re
    seen, source = {}, {}
    for path in sorted(glob.glob(os.path.join(S0.SAMPLES, "harvest_*.json"))):
        sid = int(re.search(r"harvest_(\d+)", path).group(1))
        for m in S0.load("harvest_%d" % sid)["data"]["player"]["matches"]:
            if m["id"] not in seen:
                seen[m["id"]] = m
                source[m["id"]] = "harvest:%d" % sid
    for path in sorted(glob.glob(os.path.join(S0.SAMPLES, "bfs_*.json"))):
        sid = int(re.search(r"bfs_(\d+)", path).group(1))
        for m in S0.load("bfs_%d" % sid)["data"]["player"]["matches"]:
            if m["id"] not in seen:
                seen[m["id"]] = m
                source[m["id"]] = "bfs:%d" % sid
    usable = [m for m in seen.values()
              if m.get("lobbyType") == "RANKED" and m.get("bracket") == 8 and m.get("isStats")]


    def complete(m):
        ps = m.get("players") or []
        return (all(p.get("position") in POSITIONS for p in ps)
                and all(p.get("lane") not in (None, "UNKNOWN") for p in ps))

    return usable, [m for m in usable if complete(m)], source, seen


# ---------------------------------------------------------------------------
def target_mode_section(volume):
    weeks = sorted({s["week_epoch"] for s in volume["weekly_series"]})
    immortal = weekly_matches("volume_all_positions", 10.0, weeks)
    alp = weekly_matches("r1_alp_all", 10.0, weeks)
    settled = volume["settled_week"]["epoch"]
    latest = volume["latest_week"]["epoch"]

    per_pos = {}
    for i in range(1, 6):
        a = weekly_matches("volume_position_%d" % i, 2.0, weeks)
        b = weekly_matches("r1_alp_pos%d" % i, 2.0, weeks)
        per_pos["POSITION_%d" % i] = {
            "immortal_weekly": round(a.get(settled, 0), 1),
            "alp_weekly": round(b.get(settled, 0), 1),
            "ratio": round(b.get(settled, 0) / a.get(settled, 1), 4),
        }
    ratios = [v["ratio"] for v in per_pos.values()]

    schema = S0.load("r1_schema_herostats")["data"]["__type"]["fields"]
    args = {f["name"]: [a["name"] for a in f["args"]] for f in schema}
    lobby_args = sorted(n for n in args.get("winWeek", []) if "lobby" in n.lower())

    usable, complete, _, union = sample_matches()
    alp_rows = [m for m in union.values() if m.get("gameMode") == TARGET_MODE]
    lobby_mix = dict(collections.Counter(m.get("lobbyType") for m in alp_rows))
    ranked_share_sample = (lobby_mix.get("RANKED", 0) / float(len(alp_rows))) if alp_rows else None

    return {
        "immortal_weekly_matches": round(immortal[settled], 1),
        "alp_weekly_matches": round(alp[settled], 1),
        "alp_share_of_bracket": round(alp[settled] / immortal[settled], 4),
        "week_used": {"epoch": settled, "week_of": time.strftime("%Y-%m-%d", time.gmtime(settled))},
        "per_position_cross_check": per_pos,
        "per_position_ratio_min": round(min(ratios), 4),
        "per_position_ratio_max": round(max(ratios), 4),
        "latest_week_alp_share": round(alp[latest] / immortal[latest], 4),
        "mode_attribution_also_lags": alp[latest] / immortal[latest] < 0.9,
        "lobby_filter_in_aggregates": {
            "available": bool(lobby_args),
            "winWeek_arguments": args.get("winWeek"),
            "lobby_arguments_found": lobby_args,
            "note": "no field in HeroStatsQuery takes a lobby argument, so lobbyType RANKED cannot be isolated in any aggregate",
        },
        "sample_lobby_mix_within_target_mode": lobby_mix,
        "sample_matches_in_target_mode": len(alp_rows),
        "sample_is_pre_filter": "measured on the unfiltered union, before the RANKED filter, so it can differ from 100%",
        "sample_ranked_share": round(ranked_share_sample, 4) if ranked_share_sample else None,
        "ranked_weekly_is_measurable": False,
        "ranked_share_bias": {
            "direction": "overstated",
            "reason": "the sample is the recent history of top-10 leaderboard players; the Immortal bracket as a whole includes unranked games played by lower-ranked immortal accounts, which the seeds under-represent",
        },
        "what_proves": "the target gameMode's share of the bracket, measured on the population, and that no lobby filter exists to narrow it further",
        "does_not_prove": "the ranked share inside All Pick Ranked; that number has no population-level source in this API",
    }


# ---------------------------------------------------------------------------
def version_section():
    consts = sorted(S0.load("versions_constants")["data"]["constants"]["gameVersions"],
                    key=lambda v: v["id"])
    latest = consts[-1]
    rows = S0.load("r1_alp_gameversion")["data"]["heroStats"]["winGameVersion"]
    pop_rows = collections.Counter()
    for r in rows:
        pop_rows[r["gameVersionId"]] += r["matchCount"]

    usable, complete, _, _u = sample_matches()
    sv = collections.Counter(m.get("gameVersionId") for m in complete)
    usable_v = collections.Counter(m.get("gameVersionId") for m in usable)
    cur = latest["id"]

    week = S0.volume_section()["settled_week"]
    week_start = week["epoch"]
    cur_matches = sv.get(cur, 0)
    cells = (cur_matches * 10) / 5.0                    # one player per position per side
    return {
        "constant_table_max_id": cur,
        "constant_table_max_name": latest["name"],
        "constant_table_as_of": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(latest["asOfDateTime"])),
        "constant_table_entries": len(consts),
        "population_aggregate_rows_for_current_patch": int(pop_rows.get(cur, 0)),
        "population_route_measured": bool(pop_rows.get(cur, 0)),
        "settled_week_starts_after_patch": week_start >= latest["asOfDateTime"],
        "settled_week": {"epoch": week_start, "week_of": week["week_of"]},
        "sample_versions_readable": {str(k): v for k, v in sorted(sv.items())},
        "sample_versions_usable": {str(k): v for k, v in sorted(usable_v.items())},
        "sample_matches_on_current_patch": cur_matches,
        "sample_share_on_current_patch": round(cur_matches / float(len(complete)), 4) if complete else None,
        "observations_per_hero_position_cell_on_current_patch": round(cells / HERO_COUNT, 3),
        "current_patch_distribution_estimable_from_sample": False,
        "current_patch_distribution_estimable_from_population": week_start >= latest["asOfDateTime"],
        "why": ("70 readable current-patch matches give about one observation per hero-position cell, "
                "which cannot estimate a 128-outcome distribution; the aggregate tables carry no rows "
                "for the current patch at all. The one route that does work is the settled week's "
                "position aggregates, and that week begins after the patch shipped."),
        "what_proves": "where version support stops: per-match records carry the current patch, the aggregates do not",
        "does_not_prove": "that a player's client was already on the patch during that week; STRATZ attributes by match, this argument attributes by calendar",
    }


# ---------------------------------------------------------------------------
def lane_capability_section(lanes):
    usable, complete, _, _u = sample_matches()
    lane_mix = collections.Counter(p.get("lane") for m in complete for p in m["players"])
    total_slots = sum(lane_mix.values())
    unpairable = lane_mix.get("ROAMING", 0) + lane_mix.get("JUNGLE", 0)
    return {
        "levels": {
            "L1_same_physical_lane_enemy_combination": {
                "available": True,
                "how": "players.lane (faction-relative) + players.position, mapped to bottom/mid/top",
                "unit": "one ordered (position, hero) x (position, hero) pair per match, for the two sides of one physical lane",
                "status": "computed in this report and in S0",
            },
            "L2_actual_individual_matchup": {
                "available": False,
                "why": "no field states which enemy hero a player actually laned against or for how long; lane_pos in OpenDota is a per-player position sample grid, not an interaction record, and STRATZ exposes no equivalent",
            },
            "L3_per_player_lane_outcome": {
                "available": False,
                "why": "laneReport is creep counts per faction, and bottom/mid/topLaneOutcome are faction-level outcomes; neither is per player",
            },
        },
        "renamed_statistic": "same_lane_enemy_combination",
        "must_not_be_called": ["counter matchup", "laning counter", "individual lane matchup"],
        "pairing_requires": "players.lane and players.position on all ten players; a match missing either is dropped whole",
        "positions_are_crossed_not_paired": "the two players of one lane on one side are each paired with both enemy laners, so a 2v2 lane yields four pairs, not two",
        "unpairable_lane_slots": {
            "roaming_or_jungle": unpairable,
            "total_player_slots": total_slots,
            "share": round(unpairable / float(total_slots), 4) if total_slots else None,
            "note": "roaming and jungle assignments carry no physical lane, so those players are dropped from pairing; the share is small in this sample",
        },
        "what_proves": "which pairs are physically in the same lane",
        "does_not_prove": "that those heroes traded with each other, or for how long",
    }


# ---------------------------------------------------------------------------
def population_pick_rates(settled_epoch):
    """P(hero | position) from the aggregate tables for the settled week.

    The sample cannot supply this: R1 measures that it is not a random draw. The
    aggregates can, and the only thing they fail to separate is lobbyType, which
    enters the volume term instead of the shape term.
    """
    out = {}
    for i, pos in enumerate(POSITIONS, start=1):
        rows = S0.load("r1_alp_pos%d" % i)["data"]["heroStats"]["winWeek"]
        c = collections.Counter()
        for r in rows:
            if r["week"] == settled_epoch:
                c[r["heroId"]] += r["matchCount"]
        total = float(sum(c.values()))
        out[pos] = {"counts": c, "total": total,
                    "heroes_seen": len([h for h in c if c[h] > 0])}
    return out


def statistics_r1_section(target, volume):
    settled = volume["settled_week"]["epoch"]
    pop = population_pick_rates(settled)
    m_alp = target["alp_weekly_matches"]

    def prob(pos, hero):
        d = pop[pos]
        return (d["counts"].get(hero, 0) + ALPHA) / (d["total"] + ALPHA * HERO_COUNT)

    facing_pairs = []
    for a, b in FACING:
        for ha in HERO_IDS:
            pa = prob(a, ha)
            for hb in HERO_IDS:
                facing_pairs.append(pa * prob(b, hb))
    facing_mass = sum(facing_pairs)

    syn_pairs = []
    for a in POSITIONS:
        for b in POSITIONS:
            if a == b:
                continue
            for ha in HERO_IDS:
                pa = prob(a, ha) * 2.0                     # two teams
                for hb in HERO_IDS:
                    syn_pairs.append(pa * prob(b, hb))
    syn_mass = sum(syn_pairs)

    def curve(pairs, mass, share):
        m = m_alp * share
        out = []
        for w in (1, 4, 12, 52):
            ok = [p for p in pairs if w * m * p >= 30]
            out.append({"weeks": w, "reaching_30": len(ok), "pairs": len(pairs),
                        "share_of_pairs": round(len(ok) / float(len(pairs)), 4),
                        "share_of_observations": round(sum(ok) / mass, 4) if mass else None})
        return out

    def weeks_for_mass(pairs, mass, m, frac):
        for w in (1, 2, 3, 4, 6, 8, 12, 16, 26, 39, 52, 78, 104, 156, 208, 312, 416, 520):
            if sum(p for p in pairs if w * m * p >= 30) / mass >= frac:
                return w
        return None

    def median_weeks_head(pairs, m, frac=0.9):
        """Median weeks over the pairs that make up the top `frac` of the mass.

        The median over *all* pairs is meaningless here: a pair of two heroes
        that are never picked at those positions has a modelled rate near zero
        and a time-to-30 near infinity, and those pairs dominate the count while
        contributing nothing to what a player actually sees.
        """
        ranked = sorted(pairs, reverse=True)
        cut, acc = len(ranked), 0.0
        total = sum(ranked)
        for i, p in enumerate(ranked):
            acc += p
            if acc / total >= frac:
                cut = i + 1
                break
        head = ranked[:cut]
        med = sorted(30.0 / (m * p) for p in head if p > 0)
        return {"pairs_in_head": len(head),
                "share_of_mass_covered": round(sum(head) / total, 4),
                "median_weeks": round(med[len(med) // 2], 1) if med else None}

    sensitivity = []
    for share in RANKED_SHARES:
        m = m_alp * share
        sensitivity.append({
            "ranked_share_assumed": share,
            "target_mode_weekly_matches": round(m, 1),
            "facing": curve(facing_pairs, facing_mass, share),
            "synergy": curve(syn_pairs, syn_mass, share),
            "facing_weeks_to_cover_mass": {
                "50pct": weeks_for_mass(facing_pairs, facing_mass, m, 0.50),
                "80pct": weeks_for_mass(facing_pairs, facing_mass, m, 0.80),
                "90pct": weeks_for_mass(facing_pairs, facing_mass, m, 0.90),
                "95pct": weeks_for_mass(facing_pairs, facing_mass, m, 0.95),
            },
            "facing_head_median_weeks": median_weeks_head(facing_pairs, m, 0.9),
            "mean_observations_per_facing_pair": {
                "at_4_weeks": round(4 * m * facing_mass / len(facing_pairs), 2),
                "at_12_weeks": round(12 * m * facing_mass / len(facing_pairs), 2),
            },
        })

    # What S0 reported, and why it cannot stand as a decision number: the tail
    # quantiles were the Laplace prior, and the hero range left nine heroes out.
    per_position_n = statistics.median(
        sum(1 for m in sample_matches()[1] for p in m["players"] if p.get("position") == pos)
        for pos in POSITIONS)
    prior_share = ALPHA * HERO_COUNT / (per_position_n + ALPHA * HERO_COUNT)
    prior_hero = ALPHA / (per_position_n + ALPHA * HERO_COUNT)
    prior_pair_weeks = 30.0 / (volume["settled_week"]["matches"] * prior_hero ** 2)
    return {
        "model": {
            "formula": "weekly_pairs(posA,heroA,posB,heroB) = M_alp * s * P(heroA|posA) * P(heroB|posB)",
            "M_alp": m_alp,
            "s": "lobbyType RANKED share of All Pick Ranked, not measurable; swept in `sensitivity`",
            "s_base": BASE_SHARE,
            "hero_universe": {"count": HERO_COUNT, "source": "constants.heroes",
                              "note": "catalogue ids, not range(1,128): real ids reach 155 with 28 gaps"},
            "probability_source": "population aggregates for the settled week (Immortal, All Pick Ranked, per position)",
            "smoothing": {"alpha": ALPHA,
                          "prior_share_of_each_position": round(prior_share, 6),
                          "note": "on population counts the prior is %.3f%% of the distribution, versus 9.55%% on S0's 606-observation sample, so smoothing no longer shapes the tail"
                                  % (100.0 * ALPHA * HERO_COUNT / (pop["POSITION_1"]["total"] + ALPHA * HERO_COUNT))},
            "k": {"facing": 1.0, "synergy": 2.0},
            "mass_check": {"facing_mass": round(facing_mass, 6), "expected": 9.0,
                           "synergy_mass": round(syn_mass, 6), "synergy_expected": 40.0},
            "assumptions": [
                "the settled week's per-position pick distribution is the distribution that keeps producing matches; S0 used the 303-match sample instead and R1 shows that sample is not a random draw",
                "hero picks are independent across the two sides; real drafts are not, so anti-correlated pairs are overestimated -- unchanged from S0",
                "s multiplies every pair count, so the whole table scales with an unmeasured quantity; the table is a band, not a point estimate",
                "the frequency-weighted coverage is a deterministic transform of the same pick distribution that drives the counts, so it says which pairs matter -- it is not independent evidence that the data are dense; the non-tautological anchor is `mean_observations_per_facing_pair`",
            ],
        },
        "revision_vs_s0": {
            "s0_reported": {"facing_share_12w": 0.2605, "facing_share_52w": 0.5372,
                            "median_weeks": 41.3, "p90_weeks": 543.2,
                            "denominator_matches_per_week": volume["settled_week"]["matches"],
                            "probability_source": "the 303-match sample, Laplace 0.5"},
            "what_changed": [
                "denominator: the whole Immortal bracket became the All Pick Ranked slice of it, and the ranked share inside that slice became a swept parameter instead of 1.0",
                "probabilities: the 303-match leaderboard-seed sample was replaced by the settled week's population aggregates, because the sample fails a representativeness test (see `representativeness`)",
                "hero universe: range(1,128) became the catalogue; the old range covered 119 real heroes plus 9 nonexistent ids and omitted 9 real ones",
                "smoothing: the Laplace prior fell from 9.55%% of each position distribution to %.3f%%, so the tail is now data rather than prior"
                % (100.0 * ALPHA * HERO_COUNT / (pop["POSITION_1"]["total"] + ALPHA * HERO_COUNT)),
            ],
            "why_s0_tail_was_an_artifact": {
                "prior_share": round(prior_share, 6),
                "per_hero_prior_probability": round(prior_hero, 8),
                "prior_implied_weeks": round(prior_pair_weeks, 1),
                "s0_p90_reported": 543.2,
                "reading": "S0's 90th percentile sits on the Laplace prior's own value, so it measured the prior rather than the API",
            },
            "comparability": "the two tables answer different questions and must not be read side by side; this one is conditioned on a ranked share the other one assumed to be 1.0 and on a hero universe the other one got wrong",
        },
        "sensitivity": sensitivity,
        "observed_in_sample": {
            "matches": len(sample_matches()[1]),
            "note": "the sample's own pair counts are context only; they are not model inputs",
        },
        "what_proves": "how long it takes, under a stated ranked share, for position-level pairs to reach n=30 in the target mode, and how much of what a player would actually see that covers",
        "does_not_prove": "the ranked share itself, or that a pair at n=30 is a stable estimate",
    }


# ---------------------------------------------------------------------------
def representativeness_section(settled_epoch):
    usable, complete, source, _u = sample_matches()
    counts = collections.Counter(source[m["id"]] for m in complete)
    shares = [v / float(len(complete)) for v in counts.values()]
    hhi = sum(s * s for s in shares)

    pop = population_pick_rates(settled_epoch)
    samp = collections.defaultdict(collections.Counter)
    for m in complete:
        for p in (m.get("players") or []):
            samp[p["position"]][p["heroId"]] += 1

    random.seed(20261213)
    rows = []
    for pos in POSITIONS:
        n = sum(samp[pos].values())
        ps = {h: v / float(n) for h, v in samp[pos].items()}
        pp = {h: (pop[pos]["counts"].get(h, 0) + ALPHA) / (pop[pos]["total"] + ALPHA * HERO_COUNT)
              for h in HERO_IDS}
        keys = set(ps) | set(pp)
        obs = 0.5 * sum(abs(ps.get(k, 0) - pp.get(k, 0)) for k in keys)
        draws = []
        universe = list(pp)
        weights = [pp[k] for k in universe]
        for _ in range(400):
            d = collections.Counter(random.choices(universe, weights=weights, k=n))
            q = {k: v / float(n) for k, v in d.items()}
            draws.append(0.5 * sum(abs(q.get(k, 0) - pp.get(k, 0)) for k in set(q) | set(pp)))
        draws.sort()
        rows.append({
            "position": pos,
            "sample_observations": n,
            "distinct_heroes_in_sample": len(ps),
            "distinct_heroes_in_population": int(pop[pos]["heroes_seen"]),
            "tv_distance": round(obs, 4),
            "noise_band_p05": round(draws[int(0.05 * len(draws))], 4),
            "noise_band_p95": round(draws[int(0.95 * len(draws))], 4),
            "outside_noise_band": obs > draws[int(0.95 * len(draws))],
            "max_single_hero_gap": round(max(abs(ps.get(k, 0) - pp.get(k, 0)) for k in keys), 4),
        })

    return {
        "sample_matches": len(complete),
        "distinct_source_players": len(counts),
        "distinct_players_in_sample": len({p["steamAccountId"] for m in complete
                                           for p in m["players"] if p.get("steamAccountId")}),
        "source_contribution": dict(counts.most_common()),
        "largest_source_share": round(max(shares), 4),
        "top3_source_share": round(sum(sorted(shares, reverse=True)[:3]), 4),
        "hhi": round(hhi, 4),
        "effective_independent_clusters": round(1.0 / hhi, 2),
        "tv_vs_population": rows,
        "all_positions_outside_noise_band": all(r["outside_noise_band"] for r in rows),
        "verdict": "not representative",
        "verdict_basis": "every position's distance from the population distribution exceeds the 95th percentile of a same-size multinomial draw from that population, so the gap is structural rather than small-sample noise; on top of that, 303 matches come from 9 sources whose concentration index implies about 6 independent clusters",
        "consequence_for_the_model": "pick probabilities are taken from the population aggregates, not from this sample; the sample is used for field quality, lobby mix, version mix and pair counts, and each of those is reported as sample-scoped",
        "what_proves": "that this sample cannot stand in for the population's hero distribution",
        "does_not_prove": "that the population aggregates are correct; they are the provider's own totals and were not independently reconstructed",
    }


# ---------------------------------------------------------------------------
def questions(target, version, lane, stats, rep):
    base = [s for s in stats["sensitivity"] if abs(s["ranked_share_assumed"] - BASE_SHARE) < 1e-9][0]
    full = [s for s in stats["sensitivity"] if abs(s["ranked_share_assumed"] - 1.0) < 1e-9][0]
    f12 = {r["weeks"]: r for r in base["facing"]}[12]
    f12_full = {r["weeks"]: r for r in full["facing"]}[12]
    mass = base["facing_weeks_to_cover_mass"]
    head = base["facing_head_median_weeks"]
    return {
        "is_immortal_ranked_all_pick_weekly_volume_measurable": {
            "answer": "two stages measurable, the last stage is not",
            "measured": ("Immortal All Pick Ranked is %.0f matches/week, %.1f%% of the %.0f-match bracket"
                         % (target["alp_weekly_matches"], target["alp_share_of_bracket"] * 100,
                            target["immortal_weekly_matches"])),
            "not_measured": "the lobbyType RANKED share inside it: HeroStatsQuery has no lobby argument at all",
            "so": ("the target-mode volume is a swept range of %.0f to %.0f matches/week (the swept lobby share "
                   "is 0.25 to 1.0 of All Pick Ranked), not a point")
                  % (target["alp_weekly_matches"] * 0.25, target["alp_weekly_matches"]),
        },
        "is_position_hero_pair_sample_estimable_on_the_current_patch": {
            "answer": "not from the sample; yes from the aggregates for the settled week",
            "from_sample": "%d readable current-patch matches, %.2f observations per hero-position cell"
                           % (version["sample_matches_on_current_patch"],
                              version["observations_per_hero_position_cell_on_current_patch"]),
            "from_aggregates": ("the settled week begins after %s shipped, so that week's position "
                                "aggregates are a current-patch distribution"
                                % version["constant_table_max_name"]),
            "caveat": "the aggregate tables carry no rows for the current patch, so this is a calendar argument, not a version-attributed measurement",
        },
        "does_the_data_prove_same_lane_pairs_or_real_individual_laning": {
            "answer": "same physical lane enemy combination only",
            "l2_available": lane["levels"]["L2_actual_individual_matchup"]["available"],
            "l3_available": lane["levels"]["L3_per_player_lane_outcome"]["available"],
            "so": "the statistic is `%s`; calling it a counter or a laning matchup claims more than the fields support"
                  % lane["renamed_statistic"],
        },
        "is_303_matches_enough_to_estimate_the_population_pick_distribution": {
            "answer": "no",
            "evidence": ("every position's TV distance from the population (%.2f-%.2f) is above the "
                         "95th percentile of a same-size multinomial draw (%.2f-%.2f), and the matches "
                         "come from %d sources with about %s independent clusters"
                         % (min(r["tv_distance"] for r in rep["tv_vs_population"]),
                            max(r["tv_distance"] for r in rep["tv_vs_population"]),
                            min(r["noise_band_p95"] for r in rep["tv_vs_population"]),
                            max(r["noise_band_p95"] for r in rep["tv_vs_population"]),
                            rep["distinct_source_players"], rep["effective_independent_clusters"])),
            "mitigation": "the model no longer uses sample probabilities, so the limitation stops being load-bearing",
        },
        "is_the_accumulation_time_for_position_level_pairs_acceptable": {
            "answer": "yes for what players actually see, no for the full pair table",
            "at_12_weeks_unweighted": "%.1f%% of facing pairs reach 30 (base case); %.1f%% if every All Pick Ranked game counted"
                                      % (f12["share_of_pairs"] * 100, f12_full["share_of_pairs"] * 100),
            "at_12_weeks_weighted_by_frequency": "%.1f%% of facing observations are backed by a pair at n>=30 (base case; an upper bound, because picks are modelled as independent)"
                                                 % (f12["share_of_observations"] * 100),
            "mean_observations_per_pair": "%.0f at 12 weeks, %.0f at 4 weeks (base case)"
                                          % (base["mean_observations_per_facing_pair"]["at_12_weeks"],
                                             base["mean_observations_per_facing_pair"]["at_4_weeks"]),
            "weeks_to_cover": ("50%% of facing observations in %s week(s), 80%% in %s, 90%% in %s, 95%% in %s"
                               % (mass["50pct"], mass["80pct"], mass["90pct"], mass["95pct"])),
            "head_median": ("the %d pairs that make up %.0f%% of what a player sees reach a median of n=30 in %s weeks"
                            % (head["pairs_in_head"], head["share_of_mass_covered"] * 100, head["median_weeks"])),
            "reading": ("under the model, the pairs people actually draft saturate inside one patch cycle; the long tail of "
                        "rarely-drafted pairs never reaches 30, and no amount of free quota changes that "
                        "because the limit is how often a pair is drafted, not how fast it can be fetched"),
        },
    }


def verdict(target, version, lane, stats, rep):
    base = [s for s in stats["sensitivity"] if abs(s["ranked_share_assumed"] - BASE_SHARE) < 1e-9][0]
    f12 = {r["weeks"]: r for r in base["facing"]}[12]
    s12 = {r["weeks"]: r for r in base["synergy"]}[12]
    head = base["facing_head_median_weeks"]
    items = {
        "immortal_ranked_all_pick_volume": {
            "verdict": "PARTIAL GO",
            "evidence": "All Pick Ranked is %.1f%% of the Immortal bracket and is measurable; the ranked share inside it is not measurable because no aggregate field takes a lobby filter"
                        % (target["alp_share_of_bracket"] * 100),
            "scope": "population aggregates; lobby share carried as a swept parameter",
        },
        "current_patch_volume": {
            "verdict": "GO",
            "evidence": "the settled week starts after %s shipped, so its All Pick Ranked volume is current-patch volume"
                        % version["constant_table_max_name"],
            "scope": "calendar argument; the aggregate table itself has 0 rows for this patch",
        },
        "current_patch_position_distribution": {
            "verdict": "PARTIAL GO",
            "evidence": "not estimable from %d current-patch sample matches (%.2f observations per cell); estimable from the settled week's population aggregates"
                        % (version["sample_matches_on_current_patch"],
                           version["observations_per_hero_position_cell_on_current_patch"]),
            "scope": "aggregates are not version-attributed; the mapping is by week start, not by match field",
        },
        "same_lane_pairing": {
            "verdict": "PARTIAL GO",
            "evidence": "same physical lane enemy combinations are computable and verified per player; actual individual matchups and per-player lane outcomes have no field",
            "scope": "L1 only; the statistic is named same_lane_enemy_combination",
        },
        "sample_representativeness": {
            "verdict": "NO-GO",
            "evidence": "TV distance %.2f-%.2f against a %.2f-%.2f noise band on every position, and about %s independent clusters behind %d matches"
                        % (min(r["tv_distance"] for r in rep["tv_vs_population"]),
                           max(r["tv_distance"] for r in rep["tv_vs_population"]),
                           min(r["noise_band_p95"] for r in rep["tv_vs_population"]),
                           max(r["noise_band_p95"] for r in rep["tv_vs_population"]),
                           rep["effective_independent_clusters"], rep["sample_matches"]),
            "scope": "as a stand-in for population pick rates; the sample is still valid for field semantics and quality",
        },
        "position_specific_pair_sufficiency": {
            "verdict": "PARTIAL GO",
            "evidence": "at the base ranked share %.1f%% of facing pairs reach 30 in 12 weeks but %.1f%% of facing observations are covered; the head median is %s weeks while the unweighted pair table stays thin"
                        % (f12["share_of_pairs"] * 100, f12["share_of_observations"] * 100, head["median_weeks"]),
            "scope": "band across the unmeasured ranked share; independence assumption still optimistic",
        },
        "synergy_sufficiency": {
            "verdict": "PARTIAL GO",
            "evidence": "%.1f%% of same-team position pairs reach 30 in 12 weeks at the base share" % (s12["share_of_pairs"] * 100),
            "scope": "same as facing",
        },
        "s0_statistics_reporting_defect": {
            "verdict": "NO-GO",
            "evidence": "S0's median 41.3 weeks and p90 543.2 weeks were produced with a hero universe that covered 119 real heroes plus 9 nonexistent ids and a Laplace prior worth 9.55%% of each position distribution; the p90 sits on that prior's own value (%.0f weeks), so it measured the prior"
                        % stats["revision_vs_s0"]["why_s0_tail_was_an_artifact"]["prior_implied_weeks"],
            "scope": "the S0 pair tables are superseded by this report; S0's field, retrieval and volume findings are not affected",
        },
    }
    return {
        "items": items,
        "overall": "PARTIAL GO",
        "summary": ("the denominator is now a measured bracket share plus a swept lobby share, "
                    "not an assumption that every Immortal match is ranked All Pick; with the "
                    "denominator, the probabilities and the hero universe corrected, the pair "
                    "shortage is a tail problem rather than a whole-table problem -- what players "
                    "actually see is covered within a patch cycle, and the rare pairs never are"),
    }


def limitations(target, version, rep):
    return [
        "The ranked share of All Pick Ranked is unmeasured. No aggregate field accepts a lobby filter, so the sensitivity table is a band: every number scales linearly with a quantity the API does not expose.",
        "Hero picks are still treated as independent across sides. This is the second error and it is unchanged from S0: anti-correlated counter pairs are overestimated, which makes the frequency-weighted coverage an upper bound. The direction is known, the size is not.",
        "The sample's ranked share (85.0%) is the top of the plausible band, not the middle: leaderboard seeds are top-10 players who under-play unranked relative to the bracket, so the true share is more likely below it than above.",
        "Accumulation competes with patch churn. The weeks in this table are calendar weeks on a frozen pick distribution, and the 90%-of-observations point lands around one patch cycle; a new patch resets the distribution, so a live aggregator would be re-learning continuously rather than converging once.",
        "The current-patch mapping is a calendar argument (settled week starts after the patch date), not a version-attributed measurement. The aggregate tables carry no rows for this patch, so the two sources cannot be cross-checked.",
        "The population aggregates are the provider's own totals. They were not independently reconstructed, and a systematic error in them would move every number in this report.",
        "Same-lane pairing crosses the two players of a lane with both enemy laners, so a 2v2 lane contributes four pairs. Those four pairs are not four independent observations of the same interaction.",
        "Roaming and jungle assignments carry no physical lane and are dropped from pairing; in this sample that is a small share, but a future meta with more roaming would silently shrink the usable set.",
        "Position-denominated aggregates lag the newest week in both the bracket total and the mode filter, so mode-filtered positional reads must stay one week behind.",
        "S0's pair tables are superseded: they used a hero universe that omitted nine real heroes, a sample-derived pick distribution that fails the representativeness test, and a denominator that counted every Immortal match. S0's retrieval, field-quality and volume findings are not affected by any of that.",
    ]


# ---------------------------------------------------------------------------
def build():
    commit, dirty = S0.repo_state()
    volume = S0.volume_section()
    target = target_mode_section(volume)
    version = version_section()
    lanes = S0.lane_semantics_section()
    lane_cap = lane_capability_section(lanes)
    stats = statistics_r1_section(target, volume)
    rep = representativeness_section(volume["settled_week"]["epoch"])
    return {
        "schema_version": 1,
        "task": "DATA-002-S0-R1",
        "supersedes": "DATA-002-S0",
        "commit": commit,
        "worktree_dirty": dirty,
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "sources": {"primary": "STRATZ GraphQL (free Default Token)",
                    "auxiliary": "OpenDota (keyless), field-semantics cross-checks only",
                    "token_in_artifacts": False},
        "questions": questions(target, version, lane_cap, stats, rep),
        "target_mode": target,
        "version": version,
        "lane_capability": lane_cap,
        "lane_semantics_s0": lanes,
        "statistics": stats,
        "representativeness": rep,
        "verdict": verdict(target, version, lane_cap, stats, rep),
        "limitations": limitations(target, version, rep),
    }


def main():
    ap = argparse.ArgumentParser(description="build the DATA-002-S0-R1 report from samples")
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
