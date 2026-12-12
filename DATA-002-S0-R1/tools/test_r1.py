"""DATA-002-S0-R1: offline assertions over the R1 samples and the R1 report.

The point of R1 is a denominator, so most cases here recompute the denominator
from the samples instead of trusting the report: the bracket total, the All Pick
Ranked slice, the per-position agreement, the lobby mix before the filter, and
the hero universe. Two cases exist only to keep S0 honest -- one reruns S0's own
statistics function to prove the "41.3 weeks" it published is what its code
actually produced, and one reruns the whole S0 suite to prove R1 disturbed none
of it.

Groups:
  reuse     R1 added eight samples and rewrote nothing
  target    the measurable part of the denominator, and the part that is not
  version   where version support stops
  lane      what the pairing claim is allowed to say
  stats     the rebuilt model: mass, universe, monotonicity, and S0's artifact
  rep       the representativeness test that replaced the sample probabilities
  claims    structural guards: labelled claims, answers, no token in artifacts

Usage:
  python tools/test_r1.py
  python tools/test_r1.py --json testdata/data002-s0-r1-tests.json
"""
import argparse
import collections
import glob
import hashlib
import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SAMPLES = os.path.join(ROOT, "samples")
REPORT = os.path.join(ROOT, "testdata", "data002-s0-r1-report.json")
REPO = os.path.dirname(os.path.dirname(ROOT))
TOKEN_FILE = os.path.expanduser(os.path.join("~", ".workbuddy", "secrets", "stratz_token.txt"))

sys.path.insert(0, HERE)
POSITIONS = ["POSITION_%d" % i for i in range(1, 6)]
SETTLED = None                     # filled from the report
CASES = []


def case(name, ok, group, **detail):
    CASES.append({"name": name, "group": group, "ok": bool(ok), "detail": detail})


def load(name):
    with open(os.path.join(SAMPLES, name + ".json"), encoding="utf-8") as f:
        return json.load(f)


def report():
    with open(REPORT, encoding="utf-8") as f:
        return json.load(f)


def meta():
    return load("_meta")


def hero_ids():
    return sorted(h["id"] for h in load("catalog_heroes")["data"]["constants"]["heroes"])


def sample_sets():
    seen, source = {}, {}
    for path in sorted(glob.glob(os.path.join(SAMPLES, "harvest_*.json"))):
        sid = int(os.path.basename(path)[len("harvest_"):-5])
        for m in load("harvest_%d" % sid)["data"]["player"]["matches"]:
            if m["id"] not in seen:
                seen[m["id"]] = m
                source[m["id"]] = "harvest:%d" % sid
    for path in sorted(glob.glob(os.path.join(SAMPLES, "bfs_*.json"))):
        sid = int(os.path.basename(path)[len("bfs_"):-5])
        for m in load("bfs_%d" % sid)["data"]["player"]["matches"]:
            if m["id"] not in seen:
                seen[m["id"]] = m
                source[m["id"]] = "bfs:%d" % sid
    usable = [m for m in seen.values()
              if m.get("lobbyType") == "RANKED" and m.get("bracket") == 8 and m.get("isStats")]
    complete = [m for m in usable
                if all(p.get("position") in POSITIONS for p in m["players"])
                and all(p.get("lane") not in (None, "UNKNOWN") for p in m["players"])]
    return seen, source, usable, complete


def weekly(name, divisor):
    rows = load(name)["data"]["heroStats"]["winWeek"]
    c = collections.Counter()
    for r in rows:
        c[r["week"]] += r["matchCount"]
    return {w: c[w] / float(divisor) for w in c}


# ---------------------------------------------------------------------------
def t_reuse(rep):
    probes = meta()["probes"]
    r1 = sorted(k for k in probes if k.startswith("r1_"))
    case("r1_added_nine_probes", len(r1) == 9, "reuse", probes=r1)

    s0_times = [probes[k].get("fetched_at") for k in probes
                if not k.startswith("r1_") and probes[k].get("fetched_at")]
    r1_times = [probes[k].get("fetched_at") for k in r1]
    case("no_s0_sample_was_rewritten",
         bool(s0_times) and bool(r1_times) and max(s0_times) <= min(r1_times), "reuse",
         newest_s0=max(s0_times) if s0_times else None, oldest_r1=min(r1_times) if r1_times else None)

    case("the_probe_set_is_still_a_probe_and_not_a_crawl",
         len([k for k in probes if not k.startswith("r1_")]) < 120, "reuse",
         s0_probes=len([k for k in probes if not k.startswith("r1_")]))

    # S0's own suite must still pass untouched: R1 is additive or it is wrong
    tmp = os.path.join(tempfile.gettempdir(), "s0-suite-from-r1.json")
    run = subprocess.run([sys.executable, os.path.join(HERE, "test_s0.py"), "--json", tmp],
                         capture_output=True, text=True, cwd=HERE)
    doc = {}
    if os.path.isfile(tmp):
        doc = json.load(open(tmp, encoding="utf-8"))
        os.unlink(tmp)
    case("the_s0_suite_still_passes", run.returncode == 0
         and doc.get("summary", {}).get("total", 0) >= 61
         and doc.get("summary", {}).get("passed") == doc.get("summary", {}).get("total"),
         "reuse", summary=doc.get("summary"), tail=(run.stdout or "")[-80:])

    if os.path.isfile(TOKEN_FILE):
        token = open(TOKEN_FILE, encoding="utf-8").read().strip()
        hits = [os.path.basename(p) for p in glob.glob(os.path.join(SAMPLES, "*.json"))
                if token in open(p, encoding="utf-8").read()]
        if token in open(REPORT, encoding="utf-8").read():
            hits.append("report")
        case("the_api_token_appears_in_no_artifact", not hits, "reuse", hits=hits,
             token_sha256_prefix=hashlib.sha256(token.encode()).hexdigest()[:12])
    else:
        case("the_token_is_unavailable_so_the_leak_check_is_skipped", True, "reuse", skipped=True)


def t_target(rep, complete):
    schema = load("r1_schema_herostats")["data"]["__type"]["fields"]
    args = {f["name"]: [a["name"] for a in f["args"]] for f in schema}
    case("the_aggregate_api_takes_no_lobby_filter",
         not any("lobby" in a.lower() for a in args.get("winWeek", [])), "target",
         winWeek_args=args.get("winWeek"))
    case("every_aggregate_field_has_the_same_argument_shape",
         all(sorted(args[f]) == sorted(args["winWeek"])
             for f in ("winDay", "winWeek", "winGameVersion", "winMonth") if f in args),
         "target")

    t = rep["target_mode"]
    case("all_pick_ranked_is_most_of_the_bracket", 0.90 <= t["alp_share_of_bracket"] <= 1.0, "target",
         share=t["alp_share_of_bracket"])
    alp = weekly("r1_alp_all", 10.0)
    immortal = weekly("volume_all_positions", 10.0)
    case("the_reported_alp_volume_recomputes_from_the_sample",
         abs(alp[SETTLED] - t["alp_weekly_matches"]) < 1.0, "target",
         recomputed=round(alp[SETTLED], 1), reported=t["alp_weekly_matches"])
    case("the_reported_bracket_volume_recomputes_from_the_sample",
         abs(immortal[SETTLED] - t["immortal_weekly_matches"]) < 1.0, "target",
         recomputed=round(immortal[SETTLED], 1), reported=t["immortal_weekly_matches"])

    ratios = [t["per_position_cross_check"]["POSITION_%d" % i]["ratio"] for i in range(1, 6)]
    case("every_position_sees_the_same_mode_share",
         min(ratios) > 0.95 and max(ratios) < 0.99 and (max(ratios) - min(ratios)) < 0.005, "target",
         ratios=ratios)

    latest = max(alp)
    case("the_mode_filter_also_lags_the_newest_week",
         alp[latest] / immortal[latest] < 0.9 and t["mode_attribution_also_lags"] is True, "target",
         latest_share=round(alp[latest] / immortal[latest], 4))

    union, source, usable, _ = sample_sets()
    alp_rows = [m for m in union.values() if m.get("gameMode") == "ALL_PICK_RANKED"]
    mix = collections.Counter(m.get("lobbyType") for m in alp_rows)
    case("the_lobby_mix_is_measured_before_the_ranked_filter",
         sum(mix.values()) == t["sample_matches_in_target_mode"] > 700, "target",
         mix=dict(mix), n=len(alp_rows))
    case("the_sample_ranked_share_recomputes", 0.80 <= mix["RANKED"] / float(len(alp_rows)) <= 0.90
         and abs(mix["RANKED"] / float(len(alp_rows)) - t["sample_ranked_share"]) < 0.001, "target",
         recomputed=round(mix["RANKED"] / float(len(alp_rows)), 4))
    case("the_report_does_not_claim_the_ranked_volume_is_measured",
         t["ranked_weekly_is_measurable"] is False, "target")
    case("the_bias_direction_of_the_sample_share_is_stated",
         t["ranked_share_bias"]["direction"] == "overstated", "target",
         reason=t["ranked_share_bias"]["reason"][:60])


def t_version(rep, complete, usable):
    v = rep["version"]
    case("the_constant_table_names_the_current_patch",
         v["constant_table_max_id"] == 192 and v["constant_table_max_name"] == "7.42a", "version",
         patch_id=v["constant_table_max_id"], patch_name=v["constant_table_max_name"])
    case("the_patch_predates_the_settled_week", v["settled_week_starts_after_patch"] is True, "version",
         patch_as_of=v["constant_table_as_of"], week=v["settled_week"]["week_of"])
    case("the_aggregate_has_no_rows_for_the_current_patch",
         v["population_aggregate_rows_for_current_patch"] == 0
         and v["population_route_measured"] is False, "version")

    counts = collections.Counter(m.get("gameVersionId") for m in complete)
    case("the_sample_version_counts_recompute",
         {str(k): n for k, n in sorted(counts.items())} == v["sample_versions_readable"], "version",
         recomputed={str(k): n for k, n in sorted(counts.items())})
    case("the_current_patch_share_of_the_sample_recomputes",
         abs(counts[192] / float(len(complete)) - v["sample_share_on_current_patch"]) < 0.001, "version",
         recomputed=round(counts[192] / float(len(complete)), 4))
    case("the_current_patch_has_too_few_readable_matches_to_estimate_a_distribution",
         v["sample_matches_on_current_patch"] < 128
         and v["observations_per_hero_position_cell_on_current_patch"] < 2.0
         and v["current_patch_distribution_estimable_from_sample"] is False, "version",
         matches=v["sample_matches_on_current_patch"],
         per_cell=v["observations_per_hero_position_cell_on_current_patch"])
    case("the_sample_is_not_silently_mixed_across_versions",
         len(v["sample_versions_readable"]) >= 4 and v["sample_share_on_current_patch"] < 0.5, "version",
         versions=sorted(v["sample_versions_readable"]))
    case("the_calendar_argument_is_labelled_as_one",
         "calendar" in v["does_not_prove"], "version", does_not_prove=v["does_not_prove"][:60])


def t_lane(rep, complete):
    lc = rep["lane_capability"]
    case("only_the_first_lane_level_is_available",
         lc["levels"]["L1_same_physical_lane_enemy_combination"]["available"] is True
         and lc["levels"]["L2_actual_individual_matchup"]["available"] is False
         and lc["levels"]["L3_per_player_lane_outcome"]["available"] is False, "lane")
    case("the_statistic_is_renamed_to_what_the_fields_support",
         lc["renamed_statistic"] == "same_lane_enemy_combination", "lane",
         renamed=lc["renamed_statistic"])
    case("the_names_it_must_not_be_called_are_listed",
         len(lc["must_not_be_called"]) >= 2, "lane", list=lc["must_not_be_called"])
    case("every_unavailable_level_says_why",
         all("why" in lc["levels"][k] for k in ("L2_actual_individual_matchup",
                                                "L3_per_player_lane_outcome")), "lane")

    mix = collections.Counter(p.get("lane") for m in complete for p in m["players"])
    bad = mix.get("ROAMING", 0) + mix.get("JUNGLE", 0)
    share = bad / float(sum(mix.values()))
    case("the_unpairable_lane_share_recomputes_and_is_small",
         abs(share - lc["unpairable_lane_slots"]["share"]) < 0.001 and share < 0.01, "lane",
         recomputed=round(share, 4), count=bad)
    case("the_faction_relative_rule_still_holds_on_the_s0_cross_check",
         rep["lane_semantics_s0"]["all_checks_hold"] is True
         and rep["lane_semantics_s0"]["naive_same_label_join_pairs_the_wrong_heroes"] is True, "lane")
    case("the_crossing_is_disclosed_as_four_pairs_not_two",
         "four pairs" in lc["positions_are_crossed_not_paired"], "lane",
         text=lc["positions_are_crossed_not_paired"])


def t_stats(rep):
    st = rep["statistics"]
    ids = hero_ids()
    case("the_hero_universe_is_the_catalogue_not_a_range",
         len(ids) == 128 and max(ids) > 128, "stats", count=len(ids), max_id=max(ids))
    case("the_hero_universe_includes_the_nine_ids_a_range_would_miss",
         len([i for i in ids if i > 128]) == 9, "stats", above_128=sorted(i for i in ids if i > 128))
    case("the_pair_count_matches_nine_facing_positions_times_the_real_roster",
         st["sensitivity"][0]["facing"][0]["pairs"] == 9 * len(ids) * len(ids), "stats",
         pairs=st["sensitivity"][0]["facing"][0]["pairs"])

    mc = st["model"]["mass_check"]
    case("the_facing_probabilities_sum_to_nine", abs(mc["facing_mass"] - 9.0) < 1e-6, "stats",
         mass=mc["facing_mass"])
    case("the_synergy_probabilities_sum_to_forty", abs(mc["synergy_mass"] - 40.0) < 1e-6, "stats",
         mass=mc["synergy_mass"])

    # monotone in time
    for row in st["sensitivity"]:
        sh = [r["share_of_pairs"] for r in row["facing"]]
        case("facing_share_rises_with_time_at_share_%.2f" % row["ranked_share_assumed"],
             sh == sorted(sh), "stats", shares=sh)
        ms = [r["share_of_observations"] for r in row["facing"]]
        case("observation_coverage_rises_with_time_at_share_%.2f" % row["ranked_share_assumed"],
             ms == sorted(ms), "stats", coverage=ms)

    base = [s for s in st["sensitivity"] if abs(s["ranked_share_assumed"] - 0.85) < 1e-9]
    case("the_base_case_is_present_and_matches_the_model", bool(base)
         and st["model"]["s_base"] == 0.85, "stats")
    b = base[0]
    later = [s for s in st["sensitivity"] if s["ranked_share_assumed"] < 0.85]
    case("a_lower_ranked_share_never_increases_coverage",
         all(s["facing"][2]["share_of_observations"] <= b["facing"][2]["share_of_observations"] + 1e-9
             for s in later), "stats",
         base=b["facing"][2]["share_of_observations"],
         lower=[s["facing"][2]["share_of_observations"] for s in later])

    m = b["target_mode_weekly_matches"]
    expect = 12 * m * 9.0 / (9 * len(ids) ** 2)
    case("the_mean_observations_per_pair_recompute",
         abs(expect - b["mean_observations_per_facing_pair"]["at_12_weeks"]) < 0.05, "stats",
         recomputed=round(expect, 2), reported=b["mean_observations_per_facing_pair"]["at_12_weeks"])

    w = b["facing_weeks_to_cover_mass"]
    case("the_coverage_targets_are_ordered",
         [w["50pct"], w["80pct"], w["90pct"], w["95pct"]] == sorted([w["50pct"], w["80pct"],
                                                                   w["90pct"], w["95pct"]]), "stats",
         weeks=w)

    # S0's published numbers must be what S0's own code produces, or the revision
    # note is comparing against a number nobody computed.
    import s0_report as S0
    s0_stats = S0.statistics_section(rep["target_mode"]["immortal_weekly_matches"])
    quoted = st["revision_vs_s0"]["s0_reported"]
    case("the_quoted_s0_median_is_what_the_s0_code_produces",
         abs(s0_stats["weeks_for_a_facing_pair_to_reach_30"]["median"] - quoted["median_weeks"]) < 0.05,
         "stats", produced=s0_stats["weeks_for_a_facing_pair_to_reach_30"]["median"],
         quoted=quoted["median_weeks"])
    case("the_quoted_s0_p90_is_what_the_s0_code_produces",
         abs(s0_stats["weeks_for_a_facing_pair_to_reach_30"]["p90"] - quoted["p90_weeks"]) < 0.05,
         "stats", produced=s0_stats["weeks_for_a_facing_pair_to_reach_30"]["p90"],
         quoted=quoted["p90_weeks"])
    case("the_quoted_s0_share_is_what_the_s0_code_produces",
         abs({r["weeks"]: r for r in s0_stats["facing_pairs"]}[12]["share"]
             - quoted["facing_share_12w"]) < 0.0005, "stats")

    art = st["revision_vs_s0"]["why_s0_tail_was_an_artifact"]
    case("the_prior_implied_weeks_land_on_the_s0_p90",
         abs(art["prior_implied_weeks"] - art["s0_p90_reported"]) < 3.0, "stats",
         prior_weeks=art["prior_implied_weeks"], s0_p90=art["s0_p90_reported"])
    case("the_prior_share_is_about_tenth_of_the_s0_distribution",
         0.08 <= art["prior_share"] <= 0.11, "stats", prior_share=art["prior_share"])
    case("the_revision_lists_four_changes",
         len(st["revision_vs_s0"]["what_changed"]) == 4, "stats",
         changes=st["revision_vs_s0"]["what_changed"])
    case("the_revision_says_the_two_tables_are_not_comparable",
         "must not be read side by side" in st["revision_vs_s0"]["comparability"], "stats")
    case("the_model_says_the_coverage_is_a_transform_of_the_pick_distribution",
         any("deterministic transform" in a for a in st["model"]["assumptions"]), "stats")


def t_rep(rep, complete, source):
    r = rep["representativeness"]
    case("the_sample_is_the_303_readable_matches", r["sample_matches"] == len(complete) == 303, "rep",
         reported=r["sample_matches"], recomputed=len(complete))

    counts = collections.Counter(source[m["id"]] for m in complete)
    shares = [v / float(len(complete)) for v in counts.values()]
    hhi = sum(s * s for s in shares)
    case("the_cluster_concentration_recomputes",
         abs(hhi - r["hhi"]) < 0.001 and abs(1.0 / hhi - r["effective_independent_clusters"]) < 0.05,
         "rep", hhi=round(hhi, 4), clusters=round(1.0 / hhi, 2))
    case("the_effective_cluster_count_is_far_below_the_match_count",
         r["effective_independent_clusters"] < 10, "rep",
         clusters=r["effective_independent_clusters"], matches=r["sample_matches"])
    case("the_largest_source_share_recomputes",
         abs(max(shares) - r["largest_source_share"]) < 0.001, "rep",
         recomputed=round(max(shares), 4))

    case("every_position_is_outside_the_sampling_noise_band",
         r["all_positions_outside_noise_band"] is True
         and all(row["outside_noise_band"] for row in r["tv_vs_population"]), "rep")
    case("the_tv_distances_are_recomputable_and_large",
         all(row["tv_distance"] >= 0.2 for row in r["tv_vs_population"]), "rep",
         tv=[row["tv_distance"] for row in r["tv_vs_population"]],
         noise=[row["noise_band_p95"] for row in r["tv_vs_population"]])
    case("the_sample_covers_far_fewer_heroes_than_the_population",
         all(row["distinct_heroes_in_sample"] < row["distinct_heroes_in_population"]
             for row in r["tv_vs_population"]), "rep",
         coverage=[[row["distinct_heroes_in_sample"], row["distinct_heroes_in_population"]]
                   for row in r["tv_vs_population"]])
    case("the_verdict_is_not_representative", r["verdict"] == "not representative", "rep")
    case("the_consequence_names_the_model_change",
         "population aggregates" in r["consequence_for_the_model"], "rep")


def t_claims(rep):
    q = rep["questions"]
    expected = ["is_immortal_ranked_all_pick_weekly_volume_measurable",
                "is_position_hero_pair_sample_estimable_on_the_current_patch",
                "does_the_data_prove_same_lane_pairs_or_real_individual_laning",
                "is_303_matches_enough_to_estimate_the_population_pick_distribution",
                "is_the_accumulation_time_for_position_level_pairs_acceptable"]
    case("all_five_required_questions_are_answered",
         all(k in q and q[k].get("answer") for k in expected), "claims",
         missing=[k for k in expected if k not in q])
    case("every_question_answer_carries_evidence",
         all(len(v) >= 3 for v in q.values()), "claims",
         sizes={k: len(v) for k, v in q.items()})

    items = rep["verdict"]["items"]
    case("every_verdict_item_has_evidence_and_scope",
         all("evidence" in v and "scope" in v for v in items.values()), "claims",
         missing=[k for k, v in items.items() if "evidence" not in v or "scope" not in v])
    case("the_overall_verdict_is_one_of_the_three_allowed",
         rep["verdict"]["overall"] in ("GO", "PARTIAL GO", "NO-GO"), "claims",
         overall=rep["verdict"]["overall"])

    labelled = [k for k in ("target_mode", "version", "lane_capability", "statistics",
                            "representativeness")
                if "what_proves" not in rep[k] or "does_not_prove" not in rep[k]]
    case("every_numeric_section_states_what_it_does_and_does_not_prove", not labelled, "claims",
         unlabelled=labelled)
    case("the_report_says_it_supersedes_s0", rep["supersedes"] == "DATA-002-S0", "claims")
    case("the_report_says_the_token_is_not_in_the_artifacts",
         rep["sources"]["token_in_artifacts"] is False, "claims")

    lim = rep["limitations"]
    case("the_ranked_share_gap_is_disclosed",
         any("ranked share" in l.lower() and "unmeasured" in l.lower() for l in lim), "claims")
    case("the_independence_assumption_is_disclosed",
         any("independent across sides" in l for l in lim), "claims")
    case("the_patch_churn_is_disclosed", any("patch churn" in l for l in lim), "claims")
    case("the_s0_supersede_is_disclosed",
         any("superseded" in l for l in lim), "claims")
    case("the_limitations_list_is_not_short", len(lim) >= 9, "claims", count=len(lim))

    case("the_report_is_bound_to_the_current_commit", bool(rep["commit"]), "claims",
         commit=rep["commit"])
    case("the_worktree_was_clean_when_the_report_was_generated",
         rep["worktree_dirty"] is False, "claims", dirty=rep["worktree_dirty"])


GROUPS = [("reuse", None), ("target", None), ("version", None), ("lane", None),
          ("stats", None), ("rep", None), ("claims", t_claims)]


def main():
    ap = argparse.ArgumentParser(description="DATA-002-S0-R1 offline tests")
    ap.add_argument("--json", default="", help="write the result document here")
    ap.add_argument("--only", default="")
    a = ap.parse_args()
    if not os.path.isfile(REPORT):
        print("missing %s -- run tools/r1_report.py first" % REPORT)
        return 2

    global SETTLED
    rep = report()
    SETTLED = rep["target_mode"]["week_used"]["epoch"]
    union, source, usable, complete = sample_sets()
    wanted = [g for g in a.only.split(",") if g]

    def run(name, fn):
        if wanted and name not in wanted:
            return
        fn()

    run("reuse", lambda: t_reuse(rep))
    run("target", lambda: t_target(rep, complete))
    run("version", lambda: t_version(rep, complete, usable))
    run("lane", lambda: t_lane(rep, complete))
    run("stats", lambda: t_stats(rep))
    run("rep", lambda: t_rep(rep, complete, source))
    run("claims", lambda: t_claims(rep))

    failed = [c for c in CASES if not c["ok"]]
    for c in CASES:
        print("%-4s %-8s %s" % ("ok" if c["ok"] else "FAIL", c["group"], c["name"]))
        if not c["ok"]:
            print("        detail: %s" % json.dumps(c["detail"], ensure_ascii=False)[:400])
    print("\n%d/%d passed" % (len(CASES) - len(failed), len(CASES)))

    if a.json:
        try:
            head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=REPO).decode().strip()
            dirty = bool(subprocess.check_output(["git", "status", "--porcelain"], cwd=REPO).decode().strip())
        except Exception:
            head, dirty = None, None
        import time
        doc = {"task": "DATA-002-S0-R1", "commit": head, "worktree_dirty": dirty,
               "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
               "report_commit": rep["commit"],
               "summary": {"passed": len(CASES) - len(failed), "total": len(CASES)},
               "groups": dict(collections.Counter(c["group"] for c in CASES)),
               "results": CASES}
        with open(a.json, "w", encoding="utf-8") as f:
            json.dump(doc, f, ensure_ascii=False, indent=1)
        print("wrote %s" % a.json)

    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
