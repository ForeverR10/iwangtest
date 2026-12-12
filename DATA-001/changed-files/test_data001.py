"""DATA-001 offline checks: every claim in the report is re-derived from the
archived samples, with no network and no token.

Usage:
  python tools/test_data001.py [--json testdata/data001-tests.json]

The suite answers one question: does the archived evidence actually support the
availability table, and are the data-quality traps (empty Immortal bucket in
OpenDota, position-less aggregate, unfiltered synergy, stomp categories) real?
"""
import argparse
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SAMPLES = os.path.join(ROOT, "samples")
REPORT = os.path.join(ROOT, "testdata", "data001-report.json")

HEROES = [1, 2, 8, 14, 44]
WEEK = 604800


def load(name):
    with open(os.path.join(SAMPLES, name + ".json"), encoding="utf-8") as f:
        return json.load(f)


def hs(name, key):
    return ((load(name).get("data") or {}).get("heroStats") or {}).get(key) or []


def case(name, ok, group, **detail):
    return {"name": name, "ok": bool(ok), "group": group, **detail}


# ---------------------------------------------------------------------------
def t1_weekly():
    out = []
    rows = hs("weekly_immortal_position_1", "winWeek")
    weeks = sorted({r["week"] for r in rows})
    out.append(case("the_immortal_series_is_weekly_and_multi_week",
                    len(weeks) >= 15 and all(b - a == WEEK for a, b in zip(weeks, weeks[1:])),
                    "weekly", weeks=len(weeks)))
    out.append(case("all_five_positions_return_rows_for_immortal",
                    all(len({r["heroId"] for r in hs("weekly_immortal_position_%d" % p, "winWeek")}) == 5
                        for p in range(1, 6)), "weekly"))
    out.append(case("all_five_positions_return_rows_for_divine",
                    all(len({r["heroId"] for r in hs("weekly_divine_position_%d" % p, "winWeek")}) == 5
                        for p in range(1, 6)), "weekly"))
    latest = max(weeks)
    totals = {p: sum(r["matchCount"] for r in hs("weekly_immortal_position_%d" % p, "winWeek")
                     if r["week"] == latest) for p in range(1, 6)}
    out.append(case("every_position_has_a_positive_sample_in_the_latest_week",
                    all(v > 0 for v in totals.values()), "weekly", totals=totals))
    return out


def t2_allpos():
    """The position-less aggregate must equal the sum over positions; hero 2
    violates it, which is the trap the report warns about."""
    out = []
    rd = hs("weekly_immortal_allpos", "winWeek")
    latest = max(r["week"] for r in rd)
    unf = {r["heroId"]: r["matchCount"] for r in rd if r["week"] == latest}
    sums = {}
    for h in HEROES:
        sums[h] = sum(r["matchCount"] for p in range(1, 6)
                      for r in hs("weekly_immortal_position_%d" % p, "winWeek")
                      if r["week"] == latest and r["heroId"] == h)
    consistent = [h for h in HEROES if sums[h] and 0.9 <= unf[h] / sums[h] <= 1.15]
    bad = [h for h in HEROES if sums[h] and unf[h] / sums[h] > 1.5]
    out.append(case("the_position_less_aggregate_matches_the_sum_for_most_heroes",
                    len(consistent) >= 4, "allpos", consistent=consistent,
                    ratios={h: round(unf[h] / sums[h], 3) if sums[h] else None for h in HEROES}))
    out.append(case("one_hero_shows_the_known_aggregate_anomaly",
                    bad == [2], "allpos", anomalous=bad,
                    ratio=round(unf[2] / sums[2], 3) if sums[2] else None))
    return out


def t3_counter():
    out = []
    row = hs("counter_1", "matchUp")[0]
    ns = [x["matchCount"] for x in row["vs"]]
    out.append(case("counter_rows_account_for_every_opponent",
                    len(row["vs"]) == 127 and sum(ns) == row["matchCountVs"], "counter",
                    opponents=len(row["vs"]), total=row["matchCountVs"]))
    wr = sum(x["winCount"] for x in row["vs"]) / sum(ns)
    out.append(case("per_pair_wins_reproduce_the_heroes_own_winrate",
                    abs(wr - 0.4725) < 0.02, "counter", derived=round(wr, 4)))
    out.append(case("most_pairs_have_a_usable_sample",
                    sum(1 for n in ns if n >= 30) >= 120, "counter",
                    pairs_ge_30=sum(1 for n in ns if n >= 30),
                    median=sorted(ns)[len(ns) // 2]))
    return out


def t4_synergy():
    out = []
    a = ((load("synergy_1")["data"]["heroStats"]["heroVsHeroMatchup"]["advantage"]))[0]
    ns = sorted(x["matchCount"] for x in a["with"])
    out.append(case("synergy_rows_account_for_every_ally",
                    len(a["with"]) == 127 and sum(ns) == a["matchCountWith"], "synergy",
                    allies=len(a["with"]), total=a["matchCountWith"]))
    top_all = sorted(a["with"], key=lambda x: -x["synergy"])[0]
    top_30 = sorted([x for x in a["with"] if x["matchCount"] >= 30], key=lambda x: -x["synergy"])[0]
    out.append(case("the_unfiltered_top_synergy_pair_is_a_single_game",
                    top_all["matchCount"] < 5 and top_all["synergy"] > 40, "synergy",
                    hero=top_all["heroId2"], n=top_all["matchCount"], synergy=top_all["synergy"]))
    out.append(case("a_min_sample_filter_changes_the_ranking",
                    top_30["heroId2"] != top_all["heroId2"] and top_30["synergy"] < top_all["synergy"],
                    "synergy", hero=top_30["heroId2"], n=top_30["matchCount"],
                    synergy=top_30["synergy"]))
    out.append(case("enough_ally_pairs_survive_a_30_game_floor",
                    sum(1 for n in ns if n >= 30) >= 100, "synergy",
                    pairs_ge_30=sum(1 for n in ns if n >= 30)))
    return out


def t5_lane():
    out = []
    for name in ("lane_safelane", "lane_offlane"):
        rows = hs(name, "laneOutcome")
        ok = all(r["winCount"] + r["lossCount"] + r["drawCount"]
                 + r["stompWinCount"] + r["stompLossCount"] == r["matchCount"] for r in rows)
        out.append(case("lane_categories_are_disjoint_and_exhaustive_%s" % name, ok, "lane",
                        rows=len(rows)))
        out.append(case("lane_rows_name_the_opponents_position_%s" % name,
                        len({r["position"] for r in rows}) == 1, "lane",
                        positions=sorted({r["position"] for r in rows})))
    rows = hs("lane_safelane", "laneOutcome")
    draws = sum(r["drawCount"] for r in rows) / sum(r["matchCount"] for r in rows)
    out.append(case("lane_has_a_meaningful_draw_bucket", 0.1 < draws < 0.4, "lane",
                    draw_share=round(draws, 3)))
    withs = hs("lane_with", "laneOutcome")
    out.append(case("the_same_endpoint_covers_ally_pairs",
                    len(withs) > 50 and all("drawCount" in r for r in withs), "lane",
                    ally_pairs=len(withs),
                    median=sorted(x["matchCount"] for x in withs)[len(withs) // 2]))
    return out


def t6_versions():
    out = []
    vers = load("game_versions")["data"]["constants"]["gameVersions"]
    latest = max(vers, key=lambda v: v["id"])
    out.append(case("the_patch_catalogue_is_present", len(vers) > 100 and latest["name"],
                    "version", count=len(vers), latest=latest["name"]))
    ids = {x["gameVersionId"] for x in hs("game_version_stats", "winGameVersion")}
    out.append(case("per_patch_counts_exist_for_older_patches", len(ids) > 100, "version",
                    ids=len(ids)))
    out.append(case("the_latest_patch_has_no_rows_yet", latest["id"] not in ids, "version",
                    latest_id=latest["id"], newest_with_rows=max(ids)))
    return out


def t7_modes():
    out = []
    ap = hs("mode_all_pick_ranked", "winWeek")
    rd = hs("mode_random_draft", "winWeek")
    cm = hs("mode_captains_mode", "winWeek")
    out.append(case("ranked_all_pick_is_separable_in_the_immortal_bracket",
                    bool(ap) and ap[0]["matchCount"] > 1000, "modes",
                    ranked_ap=ap[0]["matchCount"] if ap else 0))
    out.append(case("random_draft_is_empty_inside_a_ranked_bracket", rd == [], "modes"))
    out.append(case("captains_mode_rows_are_small_but_present",
                    bool(cm) and cm[0]["matchCount"] > 0, "modes",
                    cm=cm[0]["matchCount"] if cm else 0))
    modes = load("game_modes")["data"]["constants"]["gameModes"]
    out.append(case("the_mode_catalogue_names_ranked_all_pick",
                    any(m["name"] == "All Pick" for m in modes) and len(modes) >= 20, "modes",
                    modes=len(modes)))
    return out


def t8_opendota():
    out = []
    sub = load("opendota_herostats_subset")
    tot = sub["bracket_totals"]
    out.append(case("opendota_immortal_bucket_is_present_but_empty",
                    tot["8"]["pick"] == 0 and tot["8"]["win"] == 0
                    and all(h["8_pick"] == 0 for h in sub["heroes"]), "opendota",
                    heroes=len(sub["heroes"])))
    out.append(case("the_bracket_below_it_is_large",
                    tot["7"]["pick"] > 1_000_000, "opendota", b7=tot["7"]["pick"]))
    mu = load("opendota_matchups_1")
    out.append(case("opendota_counter_samples_are_thin",
                    mu["games_min"] <= 3 and mu["games_total"] < 20_000, "opendota",
                    opponents=mu["opponents"], total=mu["games_total"], min=mu["games_min"]))
    pm = load("opendota_parsed_match")
    out.append(case("a_parsed_match_carries_lane_and_rank_fields",
                    pm["od_data"]["has_parsed"] and pm["players"]
                    and all(k in pm["players"][0] for k in ("lane", "lane_role", "is_roaming"))
                    and any(p["rank_tier"] == 80 for p in pm["players"]), "opendota",
                    players=len(pm["players"]), picks_bans=pm["picks_bans"]))
    return out


def t9_report():
    out = []
    if not os.path.isfile(REPORT):
        return [case("the_report_exists", False, "report")]
    rep = load_report()
    out.append(case("the_report_has_both_priority_tables",
                    len(rep["p0"]) == 7 and len(rep["p1"]) == 5, "report",
                    p0=len(rep["p0"]), p1=len(rep["p1"])))
    allowed = {"available", "partial", "unavailable"}
    out.append(case("every_cell_uses_the_three_level_vocabulary",
                    all(c["status"] in allowed for row in rep["p0"] + rep["p1"]
                        for c in (row["stratz"], row["opendota"])), "report"))
    expect = {r["item"]: (r["stratz"]["status"], r["opendota"]["status"]) for r in rep["p0"]}
    out.append(case("the_p0_verdicts_match_the_evidence",
                    expect["Divine / Immortal 段位筛选"] == ("available", "unavailable")
                    and expect["Counter / Matchup"] == ("available", "partial")
                    and expect["Synergy / 阵容组合"] == ("available", "unavailable"),
                    "report", verdicts=expect))
    out.append(case("the_anomalies_are_recorded_not_hidden",
                    any(a["what"].startswith("unfiltered aggregate") for a in rep["anomalies"])
                    and any(a["what"].startswith("current patch") for a in rep["anomalies"]),
                    "report", anomalies=[a["what"] for a in rep["anomalies"]]))
    out.append(case("the_report_is_bound_to_a_commit", bool(rep.get("commit")), "report",
                    commit=rep.get("commit"), dirty=rep.get("worktree_dirty")))
    return out


def t10_no_secrets():
    out = []
    token_file = os.path.expanduser(os.path.join("~", ".workbuddy", "secrets", "stratz_token.txt"))
    token = ""
    if os.path.isfile(token_file):
        token = open(token_file, encoding="utf-8").read().strip()
    leaks = []
    for name in os.listdir(SAMPLES):
        if not name.endswith(".json"):
            continue
        text = open(os.path.join(SAMPLES, name), encoding="utf-8").read()
        if "Bearer " in text or (token and token in text) or "eyJhbGciOi" in text:
            leaks.append(name)
    out.append(case("no_sample_carries_a_bearer_token", not leaks, "secrets", leaks=leaks))
    meta = load("_meta")
    out.append(case("every_archived_probe_succeeded",
                    all(p["ok"] for p in meta["probes"].values()), "secrets",
                    probes=len(meta["probes"]),
                    failed=[k for k, p in meta["probes"].items() if not p["ok"]]))
    out.append(case("the_queries_are_archived_for_replay",
                    all(p["query"].strip().startswith("{") for p in meta["probes"].values()),
                    "secrets"))
    return out


def load_report():
    with open(REPORT, encoding="utf-8") as f:
        return json.load(f)


# ---------------------------------------------------------------------------
GROUPS = [("weekly", t1_weekly), ("allpos", t2_allpos), ("counter", t3_counter),
          ("synergy", t4_synergy), ("lane", t5_lane), ("version", t6_versions),
          ("modes", t7_modes), ("opendota", t8_opendota), ("report", t9_report),
          ("secrets", t10_no_secrets)]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", default="")
    a = ap.parse_args()

    results = {}
    total = failed = 0
    for name, fn in GROUPS:
        group = fn()
        results[name] = group
        total += len(group)
        failed += sum(0 if c["ok"] else 1 for c in group)
        print("\n[%s] %d case(s)" % (name, len(group)))
        for c in group:
            print("  %s %s" % ("PASS" if c["ok"] else "FAIL", c["name"]))

    commit = dirty = None
    try:
        commit = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True,
                                text=True, check=True).stdout.strip()
        dirty = bool(subprocess.run(["git", "status", "--porcelain"], cwd=ROOT,
                                    capture_output=True, text=True, check=True).stdout.strip())
    except Exception:                       # noqa: BLE001
        pass

    print("\n%d/%d passed" % (total - failed, total))
    if a.json:
        os.makedirs(os.path.dirname(a.json), exist_ok=True)
        with open(a.json, "w", encoding="utf-8") as f:
            json.dump({"task": "DATA-001", "commit": commit, "worktree_dirty": dirty,
                       "summary": {"passed": total - failed, "total": total},
                       "results": results}, f, ensure_ascii=False, indent=2)
        print("report ->", a.json)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
