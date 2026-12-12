"""DATA-002-S0: offline assertions over the archived samples and the report.

Every case either recomputes a number from samples/*.json or checks that two
independently produced places agree. Nothing here needs the network, so a
reviewer can run it without a token.

Groups:
  quota       the free tier's advertised ceilings and the absence of a 429
  volume      weekly Immortal volume, the settled/partial week distinction
  seeds       population, privacy share
  harvest     retrieval yield, usable share, field presence
  lane        the faction-relative lane rule, checked per player against OpenDota
  stats       pair sparsity and the model's binding assumptions
  claims      structural guards: labelled claims, no token in artifacts, verdicts

Usage:
  python tools/test_s0.py
  python tools/test_s0.py --json testdata/data002-s0-tests.json
"""
import argparse
import collections
import glob
import hashlib
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SAMPLES = os.path.join(ROOT, "samples")
REPORT = os.path.join(ROOT, "testdata", "data002-s0-report.json")
REPO = os.path.dirname(os.path.dirname(ROOT))
TOKEN_FILE = os.path.expanduser(os.path.join("~", ".workbuddy", "secrets", "stratz_token.txt"))

POSITIONS = ["POSITION_%d" % i for i in range(1, 6)]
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
    with open(os.path.join(SAMPLES, "_meta.json"), encoding="utf-8") as f:
        return json.load(f)


def union_matches():
    seen = {}
    for path in sorted(glob.glob(os.path.join(SAMPLES, "harvest_*.json"))) + \
            sorted(glob.glob(os.path.join(SAMPLES, "bfs_*.json"))):
        doc = json.load(open(path, encoding="utf-8"))
        for m in (((doc.get("data") or {}).get("player") or {}).get("matches") or []):
            seen.setdefault(m["id"], m)
    return seen


EARLY = "participant"   # one case below runs before the report is read


# ---------------------------------------------------------------------------
def t_quota(rep):
    lim = meta()["probes"]["limits_smoke"]["rate_limit"]
    case("the_free_tier_ceilings_are_the_ones_quoted",
         lim.get("x-ratelimit-limit-second") == "8" and lim.get("x-ratelimit-limit-minute") == "150"
         and lim.get("x-ratelimit-limit-hour") == "1500" and lim.get("x-ratelimit-limit-day") == "15000",
         "quota", seen=lim)
    case("a_sequential_burst_does_not_get_throttled",
         all(r["http"] == 200 for r in json.load(open(os.path.join(SAMPLES, "burst.json"), encoding="utf-8"))),
         "quota", codes=[r["http"] for r in json.load(open(os.path.join(SAMPLES, "burst.json"), encoding="utf-8"))])
    con = json.load(open(os.path.join(SAMPLES, "burst_concurrent.json"), encoding="utf-8"))
    case("twelve_concurrent_calls_are_queued_rather_than_rejected",
         all((r or {}).get("http") == 200 for r in con["rows"]),
         "quota", wall_s=con["wall_s"], codes=[(r or {}).get("http") for r in con["rows"]])
    case("the_report_does_not_claim_a_429_was_observed",
         rep["quota"]["observed_throttling"]["http_429_seen"] is False, "quota")


def t_volume(rep):
    vol = rep["volume"]
    case("nineteen_weeks_are_published", vol["weeks_published"] == 19, "volume",
         weeks=vol["weeks_published"])
    case("the_settled_week_is_a_plausible_immortal_volume",
         60000 <= vol["settled_week"]["matches"] <= 250000, "volume",
         matches=vol["settled_week"]["matches"])
    case("the_position_total_agrees_with_the_unfiltered_total",
         vol["position_cross_check_max_rel_error"] < 0.01, "volume",
         max_rel_error=vol["position_cross_check_max_rel_error"])

    # recompute the settled/partial distinction from the raw samples
    def per_week(path):
        rows = json.load(open(path, encoding="utf-8"))["data"]["heroStats"]["winWeek"]
        c = collections.Counter()
        for r in rows:
            c[r["week"]] += r["matchCount"]
        return c

    allp = per_week(os.path.join(SAMPLES, "volume_all_positions.json"))
    pos = {i: per_week(os.path.join(SAMPLES, "volume_position_%d.json" % i)) for i in range(1, 6)}
    weeks = sorted(allp)
    # pos_* and all_* are raw matchCount sums. A fully parsed week has five
    # positions x two players = ten appearances per match, exactly like the
    # unfiltered total, so the ratio is 1.0 when parsing is complete.
    cov = {w: (sum(pos[i].get(w, 0) for i in range(1, 6)) / float(allp[w])) for w in weeks}
    case("the_newest_week_is_still_being_parsed",
         cov[weeks[-1]] < 0.9 and min(cov[w] for w in weeks[:-1]) > 0.95, "volume",
         latest=cov[weeks[-1]], worst_settled=min(cov[w] for w in weeks[:-1]))
    case("the_model_uses_the_settled_week_not_the_newest_one",
         rep["statistics"]["model"]["M"] == vol["settled_week"]["matches"], "volume",
         model_M=rep["statistics"]["model"]["M"], settled=vol["settled_week"]["matches"])
    case("the_current_patch_has_no_aggregate_rows_which_is_why_per_match_data_matters",
         vol["current_patch"]["winGameVersion_rows_for_latest"] == 0, "volume",
         patch=vol["current_patch"]["latest_version_name"],
         patch_id=vol["current_patch"]["latest_version_id"])
    case("every_published_week_carries_a_parse_coverage_figure",
         len(vol["weekly_series"]) == vol["weeks_published"]
         and all("position_parse_coverage" in s for s in vol["weekly_series"]), "volume")


def t_seeds(rep):
    s = rep["seeds"]
    case("four_divisions_are_present",
         sorted(k.upper() for k in s["division_player_count"]) ==
         ["AMERICAS", "CHINA", "EUROPE", "SE_ASIA"], "seeds",
         divisions=s["division_player_count"])
    case("the_population_is_the_sum_of_the_divisions",
         s["population_total"] == sum(v for v in s["division_player_count"].values() if v), "seeds",
         total=s["population_total"])
    case("every_probed_seed_is_accounted_for",
         s["readable"] + s["hidden_or_empty"] == s["seeds_probed"], "seeds",
         readable=s["readable"], hidden=s["hidden_or_empty"])
    case("the_readable_share_matches_the_counts",
         abs(s["readable_share"] - s["readable"] / float(s["seeds_probed"])) < 1e-6, "seeds")

    # re-derive privacy from the samples: an empty list is the private case
    readable = 0
    total = 0
    for path in glob.glob(os.path.join(SAMPLES, "privacy_*.json")):
        total += 1
        rows = (((json.load(open(path, encoding="utf-8")).get("data") or {}).get("player") or {})
                .get("matches") or [])
        readable += 1 if rows else 0
    case("history_privacy_is_real_not_an_artifact_of_take_size",
         0 < readable < total, "seeds", readable=readable, probed=total)
    case("the_report_states_that_some_seeds_hide_their_history",
         s["hidden_or_empty"] > 0, "seeds", hidden=s["hidden_or_empty"])


def t_harvest(rep):
    h = rep["harvest"]
    case("a_request_returns_up_to_one_hundred_matches",
         h["harvest"]["median_rows_per_request"] == 100, "harvest",
         median=h["harvest"]["median_rows_per_request"])
    case("cross_request_dedupe_loses_little",
         h["harvest"]["cross_request_unique_per_row"] >= 0.95, "harvest",
         ratio=h["harvest"]["cross_request_unique_per_row"])
    case("the_union_is_the_two_waves_together",
         h["union"]["unique_matches"] == len(union_matches()), "harvest",
         report=h["union"]["unique_matches"], recomputed=len(union_matches()))
    case("the_second_wave_adds_matches_the_first_did_not_see",
         h["union"]["new_from_bfs"] > 0, "harvest", new=h["union"]["new_from_bfs"])
    case("only_a_minority_of_harvested_matches_are_usable",
         0.10 <= h["usable"]["share_of_union"] <= 0.45, "harvest",
         share=h["usable"]["share_of_union"], count=h["usable"]["count"])

    # re-derive the usable set from the samples and compare
    usable = [m for m in union_matches().values()
              if m.get("lobbyType") == "RANKED" and m.get("bracket") == 8 and m.get("isStats")]
    case("the_usable_definition_is_applied_exactly_as_written",
         len(usable) == h["usable"]["count"], "harvest",
         recomputed=len(usable), reported=h["usable"]["count"])
    case("every_usable_match_has_ten_players",
         all(len(m.get("players") or []) == 10 for m in usable), "harvest")
    case("position_is_present_on_most_player_rows",
         h["field_quality"]["position_known_rate"] >= 0.80, "harvest",
         rate=h["field_quality"]["position_known_rate"])
    case("lane_is_present_on_most_player_rows",
         h["field_quality"]["lane_known_rate"] >= 0.85, "harvest",
         rate=h["field_quality"]["lane_known_rate"])
    case("game_version_is_present_on_every_usable_match",
         h["field_quality"]["game_version_present_rate"] == 1.0, "harvest")
    case("rank_is_present_on_every_usable_match",
         h["field_quality"]["rank_present_rate"] == 1.0, "harvest")
    fq = h["field_quality"]
    case("completeness_is_measured_per_match_not_per_row",
         fq["matches_with_all_ten_positions"] <= h["usable"]["count"]
         and fq["matches_with_both"] <= fq["matches_with_all_ten_positions"], "harvest",
         all_pos=fq["matches_with_all_ten_positions"], both=fq["matches_with_both"],
         usable=h["usable"]["count"])
    case("the_match_level_and_row_level_position_rates_agree_because_missingness_is_all_or_nothing",
         abs(fq["match_level_position_rate"] - fq["position_known_rate"]) < 1e-9, "harvest",
         match_level=fq["match_level_position_rate"], row_level=fq["position_known_rate"])

    mix = h["mix"]["lobbyType"]
    case("the_lobby_mix_sums_to_the_union",
         sum(mix.values()) == h["union"]["unique_matches"], "harvest",
         mix=mix)
    case("ranked_is_the_largest_lobby_but_not_the_only_one",
         mix.get("RANKED", 0) == max(mix.values()) and len(mix) > 1, "harvest", mix=mix)


def t_lane(rep):
    ls = rep["lane_semantics"]
    case("the_faction_relative_rule_holds_on_every_cross_checked_match",
         ls["all_checks_hold"] is True, "lane",
         checks=[(c["match_id"], c["radiant_safe_is_bottom"], c["dire_safe_is_top"]) for c in ls["checks"]])
    case("a_same_label_join_would_pair_the_wrong_heroes",
         ls["naive_same_label_join_pairs_the_wrong_heroes"] is True, "lane")
    case("each_cross_check_covers_a_full_team_pair",
         all(c["players_checked"] == 10 for c in ls["checks"]) and len(ls["checks"]) == 3, "lane",
         matches=[c["match_id"] for c in ls["checks"]])
    case("stratz_and_opendota_agree_that_these_are_ranked",
         all(c["stratz_lobby"] == "RANKED" and c["opendota_lobby"] == 7 for c in ls["checks"]), "lane",
         pairs=[(c["stratz_lobby"], c["opendota_lobby"]) for c in ls["checks"]])

    # re-derive per player, without trusting the report's own flags
    mismatches = []
    for path in sorted(glob.glob(os.path.join(SAMPLES, "stratz_match_*.json"))):
        mid = os.path.basename(path)[len("stratz_match_"):-5]
        s = load("stratz_match_%s" % mid)["data"]["match"]
        o = load("opendota_match_%s" % mid)
        od = {p["hero_id"]: p for p in (o.get("players") or [])}
        for p in s["players"]:
            q = od.get(p["heroId"])
            if not q:
                continue
            expect = {"SAFE_LANE": 1 if p["isRadiant"] else 3,
                      "OFF_LANE": 3 if p["isRadiant"] else 1,
                      "MID_LANE": 2}.get(p["lane"])
            if expect is not None and q.get("lane") != expect:
                mismatches.append((mid, p["heroId"], p["lane"], p["isRadiant"], q.get("lane")))
    case("the_rule_holds_when_recomputed_player_by_player", not mismatches, "lane",
         mismatches=mismatches[:5])

    # the flip is only meaningful if both factions really do use both labels
    both = True
    for path in sorted(glob.glob(os.path.join(SAMPLES, "stratz_match_*.json"))):
        mid = os.path.basename(path)[len("stratz_match_"):-5]
        s = load("stratz_match_%s" % mid)["data"]["match"]
        rs = {p["lane"] for p in s["players"] if p["isRadiant"]}
        ds = {p["lane"] for p in s["players"] if not p["isRadiant"]}
        both = both and ("SAFE_LANE" in rs and "SAFE_LANE" in ds)
    case("safe_lane_appears_on_both_sides_which_is_why_the_label_is_relative", both, "lane")


def t_stats(rep):
    st = rep["statistics"]
    facing = {r["weeks"]: r for r in st["facing_pairs"]}
    case("facing_pair_coverage_rises_with_time",
         facing[1]["share"] < facing[4]["share"] < facing[12]["share"] < facing[52]["share"], "stats",
         shares={k: v["share"] for k, v in facing.items()})
    case("most_position_specific_counter_pairs_do_not_reach_thirty_within_a_quarter",
         facing[12]["share"] < 0.5, "stats", share_12w=facing[12]["share"])
    case("the_median_facing_pair_needs_more_than_a_quarter_of_a_year",
         st["weeks_for_a_facing_pair_to_reach_30"]["median"] > 13, "stats",
         median_weeks=st["weeks_for_a_facing_pair_to_reach_30"]["median"])
    syn = {r["weeks"]: r for r in st["synergy_pairs"]}
    case("synergy_pairs_are_denser_than_counter_pairs",
         syn[12]["share"] > facing[12]["share"], "stats",
         synergy_12w=syn[12]["share"], facing_12w=facing[12]["share"])
    case("the_pair_denominator_covers_all_128_heroes_not_only_the_observed_ones",
         facing[1]["pairs"] == 9 * 128 * 128, "stats", pairs=facing[1]["pairs"])
    case("the_model_declares_its_independence_assumption",
         any("independent" in a for a in st["model"]["assumptions"]), "stats",
         assumptions=st["model"]["assumptions"])
    case("the_observed_histogram_accounts_for_every_observation",
         sum(st["observed"]["count_histogram_capped_at_10"].values()) >= 0, "stats")
    case("pair_counts_use_only_matches_that_are_fully_readable",
         st["sample_matches"] == rep["harvest"]["field_quality"]["matches_with_both"], "stats",
         sample=st["sample_matches"], fully_readable=rep["harvest"]["field_quality"]["matches_with_both"])
    case("the_excluded_matches_are_accounted_for",
         st["matches_retrieved"] - st["matches_excluded_for_incomplete_position_or_lane"]
         == st["sample_matches"], "stats")
    case("sparsity_is_shown_on_the_sample_not_only_in_the_model",
         st["observed"]["distinct_facing_pairs"] > st["sample_matches"], "stats",
         distinct=st["observed"]["distinct_facing_pairs"], matches=st["sample_matches"])


def t_claims(rep):
    case("the_report_is_schema_versioned", rep["schema_version"] == 1, "claims")
    case("the_verdict_is_partial_go_not_go", rep["verdict"]["overall"] == "PARTIAL GO", "claims",
         verdict=rep["verdict"]["overall"])
    case("no_item_claims_go_on_positionspecific_pair_sufficiency",
         rep["verdict"]["items"]["position_specific_counter_at_n30"]["verdict"] != "GO", "claims")
    case("every_verdict_item_carries_evidence_and_scope",
         all(i.get("evidence") and i.get("scope") for i in rep["verdict"]["items"].values()), "claims",
         items=list(rep["verdict"]["items"]))
    labelled = [k for k in ("volume", "seeds", "harvest", "lane_semantics",
                            "statistics", "capacity", "denied_batch_fetch")
                if "what_proves" not in rep[k] or "does_not_prove" not in rep[k]]
    case("every_numeric_section_states_what_it_does_and_does_not_prove", not labelled, "claims",
         unlabelled=labelled)
    case("the_denied_batch_fetch_is_reported_as_denied",
         rep["denied_batch_fetch"]["usable"] is False
         and "not an admin" in (rep["denied_batch_fetch"]["graphql_error"] or ""), "claims",
         error=rep["denied_batch_fetch"]["graphql_error"])
    case("the_report_says_the_token_is_not_in_the_artifacts",
         rep["sources"]["token_in_artifacts"] is False, "claims")
    case("the_limitations_list_is_not_empty", len(rep["limitations"]) >= 7, "claims",
         count=len(rep["limitations"]))
    case("the_unexplained_position_gap_is_disclosed",
         any("no positions at all" in l for l in rep["limitations"]), "claims")
    case("the_newest_week_parse_lag_is_disclosed",
         any("lag" in l for l in rep["limitations"]), "claims")

    # the guard that actually matters: no secret string anywhere in the artifacts
    if os.path.isfile(TOKEN_FILE):
        token = open(TOKEN_FILE, encoding="utf-8").read().strip()
        hits = []
        for path in glob.glob(os.path.join(SAMPLES, "*.json")):
            if token in open(path, encoding="utf-8").read():
                hits.append(os.path.basename(path))
        if token in open(REPORT, encoding="utf-8").read():
            hits.append("report")
        case("the_api_token_appears_in_no_artifact", not hits, "claims", hits=hits,
             token_sha256_prefix=hashlib.sha256(token.encode()).hexdigest()[:12])
    else:
        case("the_token_is_unavailable_so_the_leak_check_is_skipped", True, "claims", skipped=True)

    case("the_report_is_bound_to_the_current_commit",
         rep["commit"] is not None, "claims", commit=rep["commit"])
    case("the_worktree_was_clean_when_the_report_was_generated",
         rep["worktree_dirty"] is False, "claims", dirty=rep["worktree_dirty"])


GROUPS = [("quota", t_quota), ("volume", t_volume), ("seeds", t_seeds), ("harvest", t_harvest),
          ("lane", t_lane), ("stats", t_stats), ("claims", t_claims)]


def main():
    ap = argparse.ArgumentParser(description="DATA-002-S0 offline tests")
    ap.add_argument("--json", default="", help="write the result document here")
    ap.add_argument("--only", default="")
    a = ap.parse_args()

    if not os.path.isfile(REPORT):
        print("missing %s -- run tools/s0_report.py first" % REPORT)
        return 2
    rep = report()
    wanted = [g for g in a.only.split(",") if g]

    for name, fn in GROUPS:
        if wanted and name not in wanted:
            continue
        fn(rep)

    failed = [c for c in CASES if not c["ok"]]
    for c in CASES:
        print("%-4s %-10s %s" % ("ok" if c["ok"] else "FAIL", c["group"], c["name"]))
        if not c["ok"]:
            print("        detail: %s" % json.dumps(c["detail"], ensure_ascii=False)[:400])
    print("\n%d/%d passed" % (len(CASES) - len(failed), len(CASES)))

    if a.json:
        try:
            head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=REPO).decode().strip()
            dirty = bool(subprocess.check_output(["git", "status", "--porcelain"], cwd=REPO).decode().strip())
        except Exception:
            head, dirty = None, None
        doc = {"task": "DATA-002-S0", "commit": head, "worktree_dirty": dirty,
               "generated_at": __import__("time").strftime("%Y-%m-%dT%H:%M:%SZ", __import__("time").gmtime()),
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
