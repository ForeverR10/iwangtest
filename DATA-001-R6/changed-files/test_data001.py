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
# Week 2971 started 2026-12-10; it was the current bucket when R2 ran.
WEEK_CURRENT = 2971 * WEEK


def load(name):
    with open(os.path.join(SAMPLES, name + ".json"), encoding="utf-8") as f:
        return json.load(f)


def hs(name, key):
    return ((load(name).get("data") or {}).get("heroStats") or {}).get(key) or []


def case(name, ok, group, **detail):
    return {"name": name, "ok": bool(ok), "group": group, **detail}


def walk_strings(node, path="$"):
    """Yield (json-path, string) for every string inside a parsed document.

    Used to scan the WHOLE report for wording, instead of the hand-picked subset
    that an earlier revision of `no_completion_ratio_is_published` looked at.
    """
    if isinstance(node, str):
        yield path, node
    elif isinstance(node, dict):
        for k, v in node.items():
            yield from walk_strings(v, "%s.%s" % (path, k))
    elif isinstance(node, list):
        for i, v in enumerate(node):
            yield from walk_strings(v, "%s[%d]" % (path, i))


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
    cells = [(row["item"], side, row[side]) for row in rep["p0"] + rep["p1"]
             for side in ("stratz", "opendota")]
    out.append(case("every_cell_declares_a_machine_readable_scope",
                    all(set(c.get("scope") or {}) == {"brackets", "position_specific", "window"}
                        for _, _, c in cells), "report",
                    missing=[(i, s) for i, s, c in cells if not c.get("scope")]))
    # The invariant R1 exists for: nothing scored against the merged bucket may
    # read as `available`, whatever the surrounding prose says.
    merged_available = [(i, s) for i, s, c in cells
                        if "DIVINE_IMMORTAL" in (c.get("scope") or {}).get("brackets", [])
                        and c["status"] == "available"]
    out.append(case("no_merged_bracket_cell_is_ever_available", not merged_available,
                    "report", offenders=merged_available))
    expect = {r["item"]: (r["stratz"]["status"], r["opendota"]["status"]) for r in rep["p0"]}
    out.append(case("the_p0_verdicts_match_the_evidence",
                    expect["Divine / Immortal 段位筛选"] == ("available", "unavailable")
                    and expect["五个位置的区分"][0] == "available"
                    and expect["Counter / Matchup"] == ("partial", "partial")
                    and expect["Synergy / 阵容组合"] == ("partial", "unavailable")
                    and expect["真实对线结果 vs 全场对阵"][0] == "partial"
                    and expect["当前版本英雄胜率/出场率/样本量"][0] == "partial",
                    "report", verdicts=expect))
    p1 = {r["item"]: r["stratz"]["status"] for r in rep["p1"]}
    out.append(case("the_p1_lane_and_draft_verdicts_hold",
                    p1["对线阶段独立统计及位置归属"] == "partial"
                    and p1["Immortal Draft 可识别性"] == "unavailable",
                    "report", verdicts=p1))
    cur = next(c for c in rep["p0"] if c["item"].startswith("当前版本"))
    out.append(case("the_current_version_cell_admits_it_is_a_week_window",
                    cur["stratz"]["scope"]["window"] == "WEEK_BUCKET"
                    and "不是按" in cur["stratz"]["evidence"]
                    and "5/128" in cur["stratz"]["evidence"], "report",
                    window=cur["stratz"]["scope"]["window"]))
    cs = {c["item"]: c for c in rep["p0"]}
    cnt, syn = cs["Counter / Matchup"]["stratz"], cs["Synergy / 阵容组合"]["stratz"]
    out.append(case("the_counter_and_synergy_cells_are_not_position_specific",
                    cnt["scope"]["brackets"] == ["DIVINE_IMMORTAL"]
                    and syn["scope"]["brackets"] == ["DIVINE_IMMORTAL"]
                    and cnt["scope"]["position_specific"] is False
                    and syn["scope"]["position_specific"] is False, "report",
                    counter=cnt["scope"], synergy=syn["scope"]))
    lane_cell = cs["真实对线结果 vs 全场对阵"]["stratz"]
    out.append(case("the_lane_cell_names_the_merged_bracket",
                    lane_cell["status"] == "partial"
                    and lane_cell["scope"]["brackets"] == ["DIVINE_IMMORTAL"], "report",
                    scope=lane_cell["scope"]))
    ps = rep.get("probe_scope") or {}
    out.append(case("the_probe_scope_is_five_heroes_of_128",
                    ps.get("hero_count") == 5 and ps.get("hero_universe") == 128
                    and len(ps.get("heroes") or []) == 5, "report", probe_scope=ps))
    out.append(case("the_anomalies_are_recorded_not_hidden",
                    any(a["what"].startswith("unfiltered aggregate") for a in rep["anomalies"])
                    and any(a["what"].startswith("current patch") for a in rep["anomalies"]),
                    "report", anomalies=[a["what"] for a in rep["anomalies"]]))
    # R2: the report must prove "default == current week" via the ordinal, and
    # must not publish the cross-week quotient as a completion ratio anywhere.
    swc = ((rep.get("stratz") or {}).get("scope_controls") or {}).get("same_week_control") or {}
    same = swc.get("default_equals_explicit_current_week") or {}
    # R5: "identical" is the same over-claim as the ones removed from t11_scope --
    # these three booleans are Python == results, not document identity.
    out.append(case("the_report_proves_the_default_window_by_the_week_ordinal",
                    (swc.get("current_week") or {}).get("ordinal") == 2971
                    and len(same) == 3 and all(same.values()), "report",
                    current_week=swc.get("current_week"), equal_by_python_eq=same))
    reading = (swc.get("cross_week_magnitude") or {}).get("reading") or ""

    # R3: the equality claim is scoped. The report must say WHAT the comparison
    # proves and what it does not, because the samples are re-serialised JSON and
    # the check is parsed-object equality -- not a byte comparison of HTTP bodies.
    cm = swc.get("comparison_method") or {}
    what = str(cm.get("what", ""))
    out.append(case("the_equality_claim_is_scoped_in_the_report",
                    "json.load" in what and "json.loads" not in what
                    and "byte" in str(cm.get("does_not_prove", "")).lower(),
                    "report", comparison_method=cm))

    # R4: and it must not imply strict JSON type identity, because it is Python
    # == under the hood (True == 1, 1 == 1.0). Guards the wording against a later
    # edit of the report generator flattening it back into "same values".
    proves = str(cm.get("proves", ""))
    dnp = str(cm.get("does_not_prove", ""))
    out.append(case("the_comparison_method_names_the_python_equality_limit",
                    "python" in proves.lower() and "==" in proves
                    and "type" in dnp.lower() and "true" in dnp.lower()
                    and "1.0" in dnp,
                    "report", proves=proves, does_not_prove=dnp))

    # R3: scan the ENTIRE report object, not a hand-picked subset -- an old
    # completion ratio must not survive in p1, anomalies, or any other field.
    banned = ("fifth", "1/5", "五分之一", "逐字节", "byte for byte", "byte-identical")
    hits = [(path, s[:80]) for path, s in walk_strings(rep)
            if any(b in s.lower() for b in banned)]
    out.append(case("no_completion_ratio_or_byte_claim_anywhere_in_the_report",
                    "never" in reading and "completion ratio" in reading and not hits,
                    "report", reading=reading, hits=hits))

    out.append(case("the_report_is_bound_to_a_commit", bool(rep.get("commit")), "report",
                    commit=rep.get("commit"), dirty=rep.get("worktree_dirty")))
    return out


def t11_scope():
    """R1 controls: the scope claims are re-derived, not quoted from the report.

    Each case below would fail if the corresponding label in the report were
    softened -- e.g. calling Counter "Immortal" would need a bracket filter that
    provably narrows below the merged bucket, and there is none.
    """
    out = []
    WEEK_INPUT = 1796256000

    def total(name, key="laneOutcome"):
        return sum(x["matchCount"] for x in hs(name, key))

    lane_three = {"DIVINE_IMMORTAL": total("lane_safelane"),
                  "HERALD_GUARDIAN": total("lane_bracket_low"),
                  "NO_FILTER": total("lane_no_bracket")}
    out.append(case("the_lane_bracket_argument_actually_moves_the_total",
                    lane_three["HERALD_GUARDIAN"] < lane_three["DIVINE_IMMORTAL"]
                    < lane_three["NO_FILTER"], "scope", totals=lane_three))

    def mu(name):
        arr = hs(name, "matchUp")
        return arr[0] if arr else None
    c_three = {"DIVINE_IMMORTAL": (mu("counter_week_explicit") or {}).get("matchCountVs"),
               "HERALD_GUARDIAN": (mu("counter_herald_week") or {}).get("matchCountVs"),
               "NO_FILTER": (mu("counter_nobracket_week") or {}).get("matchCountVs")}
    out.append(case("the_counter_bracket_argument_actually_moves_the_total",
                    all(c_three.values())
                    and c_three["HERALD_GUARDIAN"] < c_three["DIVINE_IMMORTAL"]
                    < c_three["NO_FILTER"], "scope", totals=c_three))

    # The echo field is inert on all three requests, so it can never be used as
    # evidence of bracket scope -- recorded here so nobody "fixes" it back.
    echoes = {name: sorted({x["bracketBasicIds"] for x in hs(name, "laneOutcome")})
              for name in ("lane_safelane", "lane_bracket_low", "lane_no_bracket")}
    out.append(case("the_echoed_bracket_field_is_inert",
                    all(v == ["UNCALIBRATED"] for v in echoes.values()), "scope",
                    echoes=echoes))

    def adv_of(name):
        v = hs(name, "heroVsHeroMatchup")
        if isinstance(v, dict):                 # answers {advantage:[...]}
            v = v.get("advantage") or []
        return v[0] if v else {}

    # R2: the residual-week claim must rest on a SAME-window comparison. R1
    # divided week 2971 by week 2970 and called the quotient a completion ratio;
    # two windows cannot measure one window's fullness, so that assertion is
    # retired. The replacement pairs default vs explicit current week.
    #
    # R5: what the comparison below actually performs is Python object equality
    # under == semantics. That is weaker than strict JSON type identity -- Python
    # treats True and 1 as equal, and 1 and 1.0 as equal -- and it is not a byte
    # comparison of the HTTP bodies either, because stratz_probe.py re-serialises
    # with json.dumps(indent=1), so the archived files are never wire bytes.
    # The case name and the `method` field therefore say "equal Python objects",
    # not "the same JSON document"; they also have to agree with the report's
    # comparison_method block, which the cross-check case below enforces.
    METHOD = ("Python object equality under == semantics; "
              "not strict JSON type identity or HTTP byte equality")
    equal_by_eq = {tag: load("r2_%s_default" % tag) == load("r2_%s_week_current" % tag)
                   for tag in ("lane", "counter", "synergy")}
    out.append(case("the_default_query_returns_equal_python_objects",
                    all(equal_by_eq.values()), "scope",
                    method=METHOD, equal_by_python_eq=equal_by_eq))

    # R5: the test evidence and the report must describe one and the same
    # comparison. R4 fixed comparison_method in the report but left this file
    # still printing the R3 wording, so a regenerated data001-tests.json
    # contradicted the report it is supposed to support.
    #
    # R6: each claim is checked on the field that has to carry it. R5 searched
    # the concatenation of all three report fields for the type-identity words
    # and asked does_not_prove for the substring "byte", so deleting the
    # "raw HTTP bytes are not compared" clause (or moving a claim into another
    # field) still passed. A claim now only counts where it belongs.
    cm = ((((load_report().get("stratz") or {}).get("scope_controls") or {})
           .get("same_week_control")) or {}).get("comparison_method") or {}
    what = str(cm.get("what", ""))
    proves = str(cm.get("proves", ""))
    dnp = str(cm.get("does_not_prove", ""))
    stale = ("structure + values", "same JSON document", "parsed JSON equality")
    claims = {
        # 1. what: names the mechanism, and names the loader the code really uses.
        "what_names_python_object_equality": "Python object equality" in what,
        "what_names_json_load_not_json_loads": "json.load" in what and "json.loads" not in what,
        # 2. proves: states the Python == semantics, not merely "equal".
        "proves_names_python_eq_semantics": "python" in proves.lower() and "==" in proves
                                            and "semantics" in proves.lower(),
        # 3. does_not_prove: both limits, each spelled out as a limit.
        "does_not_prove_states_type_identity_limit": "strict JSON type identity" in dnp,
        "does_not_prove_states_http_bytes_limit": "http bytes" in dnp.lower()
                                                  and "not compared" in dnp.lower(),
        # 4. the test output's own method string excludes the same two things.
        "method_names_python_object_equality": "Python object equality" in METHOD,
        "method_excludes_type_identity": "not strict JSON type identity" in METHOD,
        "method_excludes_http_byte_equality": "HTTP byte equality" in METHOD,
        # 5. neither side may fall back on the retired R3 wording.
        "no_retired_wording": not any(s in METHOD or s in what + proves + dnp
                                      for s in stale),
    }
    out.append(case("the_test_output_and_the_report_describe_the_same_comparison",
                    all(claims.values()), "scope", method=METHOD, claims=claims,
                    failed=[k for k, v in claims.items() if not v]))

    cur_echo = sorted({x["week"] for x in hs("r2_lane_default", "laneOutcome")})
    out.append(case("the_current_week_is_pinned_by_its_ordinal",
                    cur_echo == [WEEK_CURRENT // WEEK]
                    and WEEK_CURRENT % WEEK == 0, "scope",
                    echoed=cur_echo, unix=WEEK_CURRENT,
                    expected_ordinal=WEEK_CURRENT // WEEK))

    # The ratio is still recorded, but only as a cross-week magnitude.
    prev_full = total("lane_week_explicit")
    cur_total = total("r2_lane_default")
    out.append(case("the_cross_week_ratio_is_labelled_as_cross_week",
                    0.1 < cur_total / prev_full < 0.4, "scope",
                    current=cur_total, previous_full_week=prev_full,
                    ratio=round(cur_total / prev_full, 4),
                    note="recorded for scale only; asserts the windows DIFFER"))

    echoed = sorted({x["week"] for x in hs("lane_week_explicit", "laneOutcome")})
    out.append(case("the_week_argument_is_unix_seconds_while_the_echo_is_an_ordinal",
                    echoed == [WEEK_INPUT // WEEK, ] or echoed == [WEEK_INPUT // WEEK],
                    "scope", echoed=echoed, expected=WEEK_INPUT // WEEK))

    ordinal = [hs("counter_week_ordinal_2970", "matchUp"),
               hs("counter_week_ordinal_2971", "matchUp")]
    out.append(case("an_ordinal_week_argument_returns_nothing", ordinal == [[], []], "scope"))

    surface = ((load("type_herostatsquery")["data"]["__type"]) or {}).get("fields") or []
    args = {f["name"]: {a["name"] for a in f["args"]} for f in surface}
    out.append(case("the_argument_surface_denies_position_to_counter_and_synergy",
                    "positionIds" not in args.get("matchUp", set())
                    and "positionIds" not in args.get("heroVsHeroMatchup", set())
                    and "positionIds" in args.get("winWeek", set())
                    and "bracketIds" not in args.get("matchUp", set())
                    and "bracketBasicIds" in args.get("matchUp", set()), "scope",
                    matchUp=sorted(args.get("matchUp", []))))

    c_full = mu("counter_week_explicit") or {}
    winweek = sum(r["matchCount"] for name in ("weekly_immortal_allpos", "weekly_divine_allpos")
                  for r in hs(name, "winWeek") if r["week"] == WEEK_INPUT and r["heroId"] == 1)
    pairs_ok = c_full.get("matchCountVs") == sum(x["matchCount"] for x in c_full.get("vs") or [])
    ratio = (c_full.get("matchCountVs") or 0) / winweek if winweek else 0
    out.append(case("pair_counts_do_not_convert_into_match_counts",
                    pairs_ok and ratio > 2, "scope",
                    matchCountVs=c_full.get("matchCountVs"), winweek=winweek,
                    ratio=round(ratio, 3)))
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
          ("scope", t11_scope), ("secrets", t10_no_secrets)]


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
