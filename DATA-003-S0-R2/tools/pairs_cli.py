"""DATA-003-S0 command line: what the data can support, at stated parameters.

Usage:
  python tools/pairs_cli.py                          # defaults into out/
  python tools/pairs_cli.py --s 0.5 --weeks 4 --min-n 20
  python tools/pairs_cli.py --sweep                  # every s x weeks x min_n cell

Writes three files into --out:
  summary.json        the answers, with observed and projected kept apart
  coverage.csv        one row per position combination and parameter cell
  pairs-observed.csv  every observed pair with n >= 2, raw and shrunk rates side by side

No timestamps and no ordering by dict iteration: re-running on the same samples with
the same parameters produces byte-identical files, which is what makes "re-run it
yourself" a meaningful request.
"""
from __future__ import annotations

import argparse
import collections
import csv
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import pairs_model as M                                   # noqa: E402

OUT_DEFAULT = os.path.join(os.path.dirname(HERE), "out")
CREDIBLE = ("moderate", "strong")                          # what "usable" means here


def _round(obj, nd=6):
    if isinstance(obj, float):
        return round(obj, nd)
    if isinstance(obj, dict):
        return {k: _round(v, nd) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_round(v, nd) for v in obj]
    return obj


def observed_section(rows, agg, funnel, min_n):
    by_kind = {}
    for kind in ("facing", "synergy"):
        sel = [r for r in rows if r["kind"] == kind]
        by_kind[kind] = {
            "pairs_seen": len(sel),
            "observations": agg["observations"][kind],
            "max_n": max((r["n"] for r in sel), default=0),
            "tiers": M.tier_counts(sel),
            "tiers_current_patch": M.tier_counts(sel, "tier_current_patch"),
            "pairs_at_or_above_min_n": sum(1 for r in sel if r["n"] >= min_n),
        }
    both = {
        "eligible_matches": funnel["eligible_matches"],
        "complete_matches_used": funnel["complete_matches_used"],
        "incomplete_matches": funnel["incomplete_matches"],
        "anomalies": agg["anomalies"],
        "min_n": min_n,
        "tiers": M.tier_counts(rows),
        "tiers_current_patch": M.tier_counts(rows, "tier_current_patch"),
        "pairs_at_or_above_min_n": sum(1 for r in rows if r["n"] >= min_n),
        "largest_pairs": [
            {k: r[k] for k in ("kind", "position_a", "position_b", "hero_a", "hero_b",
                               "n", "k", "raw", "prior_mean", "shrunk", "ci_lo", "ci_hi",
                               "tier", "tier_reason")}
            for r in rows[:5]
        ],
        "raw_rates_that_would_mislead": [
            {k: r[k] for k in ("kind", "position_a", "position_b", "hero_a", "hero_b",
                               "n", "k", "raw", "shrunk", "ci_lo", "ci_hi")}
            for r in rows if r["n"] >= 3 and r["raw"] is not None and r["raw"] >= 0.99
        ][:5],
    }
    both.update(by_kind)
    both["note"] = ("outcomes are team wins, not lane results: the per-match records carry no "
                    "per-lane outcome, and DATA-002 measured that no field supplies one")
    return both


def projected_section(projection, s, weeks, min_n):
    table = projection.table(s, weeks, min_n)
    totals = projection.totals(s, weeks, min_n)
    by_kind = {}
    for kind in ("facing", "synergy"):
        sel = [r for r in table if r["kind"] == kind]
        by_kind[kind] = {
            "totals": totals[kind],
            "position_combinations": [
                {"position_a": r["position_a"], "position_b": r["position_b"],
                 "pairs": r["pairs"], "reaching": r["reaching"],
                 "share_of_pairs": r["share_of_pairs"],
                 "share_of_observations": r["share_of_observations"],
                 "mean_observations_per_pair": r["mean_observations_per_pair"],
                 "head_median_weeks": r["head_median_weeks"]}
                for r in sel
            ],
        }
    by_kind["weeks_curve"] = [
        {"weeks": w,
         "facing": projection.totals(s, w, min_n)["facing"],
         "synergy": projection.totals(s, w, min_n)["synergy"]}
        for w in M.WEEK_VALUES
    ]
    by_kind["floor_curve"] = [
        {"min_n": n,
         "facing": projection.totals(s, weeks, n)["facing"],
         "synergy": projection.totals(s, weeks, n)["synergy"]}
        for n in M.N_VALUES
    ]
    # The s curve is not optional: every projected count scales with s, and the README's
    # sensitivity table has to be reproducible from summary.json rather than from a run
    # someone did once with a flag.
    by_kind["s_curve"] = [
        {"s": sv,
         "facing": projection.totals(sv, weeks, min_n)["facing"],
         "synergy": projection.totals(sv, weeks, min_n)["synergy"]}
        for sv in M.S_VALUES
    ]
    by_kind["parameters"] = {"s": s, "weeks": weeks, "min_n": min_n}
    by_kind["note"] = ("projected from the settled week's population marginals under independent "
                       "picks; these are model estimates of future counts, not observations")
    return by_kind


def answers_section(rows, agg, projection, s, weeks, min_n):
    tiers = M.tier_counts(rows)
    by_kind = {kind: M.tier_counts([r for r in rows if r["kind"] == kind])
               for kind in ("facing", "synergy")}
    totals = projection.totals(s, weeks, min_n)
    combos_reached = {
        kind: [{"position_a": r["position_a"], "position_b": r["position_b"],
                "share_of_observations": r["share_of_observations"]}
               for r in projection.table(s, weeks, min_n)
               if r["kind"] == kind and r["share_of_observations"] >= 0.5]
        for kind in ("facing", "synergy")
    }
    return {
        "counter_pairs_usable_from_observations": sum(by_kind["facing"][t] for t in CREDIBLE),
        "counter_pairs_usable_from_observations_basis": M.OBSERVED,
        "synergy_pairs_usable_from_observations": sum(by_kind["synergy"][t] for t in CREDIBLE),
        "synergy_pairs_usable_from_observations_basis": M.OBSERVED,
        "observed_pairs_total": len(rows),
        "observed_observations": agg["observations"],
        "observed_tiers": tiers,
        "observed_low_confidence_share": (tiers["weak"] + tiers["insufficient"]) / float(len(rows))
        if rows else None,
        "observed_pairs_current_patch_at_min_n": sum(
            1 for r in rows if r["n_current_patch"] >= min_n),
        "position_combinations_with_observed_evidence_at_min_n": sorted(
            {(r["position_a"], r["position_b"]) for r in rows if r["n"] >= min_n}),
        "projected_pairs_reaching_min_n": {
            kind: {"pairs": totals[kind]["reaching"],
                   "share_of_pairs": totals[kind]["share_of_pairs"],
                   "share_of_observations": totals[kind]["share_of_observations"]}
            for kind in ("facing", "synergy")},
        "projected_position_combinations_covering_half_the_observations": combos_reached,
        "verdict": (
            "no position-level pair has enough observed support to be called a counter or a "
            "synergy today: %d observed pairs, largest n=%d, floor n=%d. The projection says "
            "where the data would come from -- %.1f%% of facing pairs and %.1f%% of synergy "
            "pairs reach the floor within %d weeks at s=%.2f -- but that is a plan, not an "
            "estimate. A V1 recommendation must therefore rest on hero-position marginals plus "
            "shrunk pair estimates carried at low confidence, and must be allowed to answer "
            "'not enough evidence'."
            % (len(rows), max((r["n"] for r in rows), default=0), min_n,
               100.0 * totals["facing"]["share_of_pairs"],
               100.0 * totals["synergy"]["share_of_pairs"], weeks, s)),
    }


def write_coverage(path, rows):
    cols = ["basis", "kind", "position_a", "position_b", "s", "weeks", "min_n", "pairs",
            "reaching", "share_of_pairs", "share_of_observations",
            "expected_observations_per_week", "mean_observations_per_pair",
            "head_median_weeks"]
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        for r in sorted(rows, key=lambda x: (x["kind"], x["position_a"], x["position_b"],
                                             -x["s"], x["weeks"], x["min_n"])):
            w.writerow(_round({c: r[c] for c in cols}))


def write_pairs(path, rows, min_n=2):
    cols = ["basis", "kind", "position_a", "position_b", "hero_a", "hero_b", "n",
            "n_current_patch", "k", "k_current_patch", "raw", "prior_mean", "prior_basis",
            "shrunk", "ci_lo", "ci_hi", "tier", "shrunk_current_patch",
            "ci_lo_current_patch", "ci_hi_current_patch", "tier_current_patch"]
    sel = [r for r in rows if r["n"] >= min_n]
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        for r in sel:
            w.writerow(_round({c: r[c] for c in cols}))
    return len(sel)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--s", type=float, default=0.85,
                    help="assumed RANKED share of All Pick Ranked (DATA-002 could not measure it)")
    ap.add_argument("--weeks", type=int, default=12, help="collection window in weeks")
    ap.add_argument("--min-n", type=int, default=M.DEFAULT_MIN_N,
                    help="minimum observations before any pair-level claim is offered")
    ap.add_argument("--prior-strength", type=float, default=M.PRIOR_STRENGTH,
                    help="pseudo-observations in the Beta prior")
    ap.add_argument("--out", default=OUT_DEFAULT)
    ap.add_argument("--sweep", action="store_true", help="also emit every s x weeks x min_n cell")
    ap.add_argument("--quiet", action="store_true")
    a = ap.parse_args(argv)

    sample = M.sample()
    funnel = M.sample_funnel(sample)
    patch = M.current_patch_id()
    agg = M.collect_observations(sample["complete"], patch)
    settled = M.settled_epoch()
    pop = M.population_week(settled)
    rates = M.hero_win_rates(pop)
    rows = M.observed_rows(agg, rates, a.min_n, a.prior_strength)
    projection = M.Projection(pop)

    summary = {
        "task": "DATA-003-S0",
        "basis_legend": {
            M.OBSERVED: "counted in the %d complete matches of the DATA-002 sample"
                        % funnel["complete_matches_used"],
            M.PROJECTED: "expected counts from the settled week's position marginals, "
                         "independent picks, at a stated ranked share",
        },
        "sample": funnel,
        "parameters": {
            "s": a.s, "weeks": a.weeks, "min_n": a.min_n,
            "prior_strength": a.prior_strength,
            "win_prior": M.WIN_PRIOR, "win_prior_calibrated": False,
            "m_alp": M.M_ALP, "hero_universe": M.HERO_COUNT,
            "facing_cells": len(M.FACING), "synergy_position_pairs": len(M.SYNERGY_POS),
            "current_patch": patch, "settled_week_epoch": settled,
        },
        "observed": observed_section(rows, agg, funnel, a.min_n),
        "marginal_win_rates": M.marginal_detail(pop),
        "win_prior_sensitivity": M.win_prior_sensitivity(pop, agg, a.min_n),
        "projected": projected_section(projection, a.s, a.weeks, a.min_n),
        "answers": answers_section(rows, agg, projection, a.s, a.weeks, a.min_n),
        "limits": [
            "team win is the outcome, not a lane result: no per-lane result exists in this data",
            "the pair counts come from %d complete matches out of %d eligible records; "
            "eligible_matches is what the filters admitted, not what was counted, and the "
            "%d unmatched records were dropped for missing position or lane, not for quality"
            % (funnel["complete_matches_used"], funnel["eligible_matches"],
               funnel["incomplete_matches"]),
            "the sample is drawn from 9 leaderboard seeds, and DATA-002 measured it is not "
            "a random draw of the population, so its pair counts describe the sample only",
            "every count here is %s; the eligibility filter (RANKED, Immortal, isStats) does "
            "not name a game mode, so the mode is applied explicitly and the funnel records "
            "how many records it dropped (%d in this sample)"
            % (M.TARGET_MODE, funnel["dropped_by_game_mode"]),
            "the synergy baseline is the settled week's population marginals, while the observed "
            "pairs span several patches: same positions, not the same window, and no free table "
            "supplies pair-era marginals, so this is a stated mismatch rather than a match",
            "a hero-position cell with no games falls back to a 0.5 baseline and is labelled "
            "fallback_0.5 in the prior_basis column; how many pairs took that route is countable "
            "in marginal_win_rates.cells_without_games",
            "win_prior=%g is a declared strength, not a calibrated one: no free table says how "
            "far a thin cell should be pulled toward 0.5, win_prior_sensitivity reports 50/100/"
            "200/400, and no pair verdict moves with it while the largest n is 6"
            % M.WIN_PRIOR,
            "the projection assumes picks are independent across sides; real drafts are not, so "
            "anti-correlated pairs are overestimated",
            "s is an assumption, not a measurement; every projected count scales with it",
            "current-patch support is a calendar argument: the aggregates carry no "
            "current-patch rows, so the settled week stands in for the patch",
            "the 12-week horizon is longer than a patch cycle, so a live collector re-learns "
            "rather than converging",
        ],
    }
    if a.sweep:
        summary["projected_sweep"] = projection.sweep()

    os.makedirs(a.out, exist_ok=True)
    with open(os.path.join(a.out, "summary.json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump(_round(summary), f, ensure_ascii=False, indent=2, sort_keys=False)
        f.write("\n")

    # Keyed, so the requested cell is included even when it is outside the standard
    # grid and is not written twice when it is inside it.
    cells = {}
    grid = [(s, w, n) for s in M.S_VALUES for w in M.WEEK_VALUES for n in M.N_VALUES]
    grid.append((a.s, a.weeks, a.min_n))
    for s, w, n in grid:
        for r in projection.table(s, w, n):
            cells[(r["kind"], r["position_a"], r["position_b"], s, w, n)] = r
    flat = list(cells.values())
    write_coverage(os.path.join(a.out, "coverage.csv"), flat)
    written = write_pairs(os.path.join(a.out, "pairs-observed.csv"), rows)

    if not a.quiet:
        ans = summary["answers"]
        print("[sample]    union %d -> eligible %d -> target mode %d -> complete %d "
              "(incomplete %d, dropped by mode %d)"
              % (funnel["union_matches"], funnel["eligible_matches"],
                 funnel["target_mode_matches"], funnel["complete_matches_used"],
                 funnel["incomplete_matches"], funnel["dropped_by_game_mode"]))
        print("[sample]    counted modes: %s; union modes: %d"
              % (funnel["complete_game_modes"], len(funnel["union_game_modes"])))
        print("[observed]  %d pairs, %d observations, largest n=%d (floor %d)"
              % (ans["observed_pairs_total"], sum(ans["observed_observations"].values()),
                 max((r["n"] for r in rows), default=0), a.min_n))
        print("[observed]  usable as evidence: counter %d pairs, synergy %d pairs"
              % (ans["counter_pairs_usable_from_observations"],
                 ans["synergy_pairs_usable_from_observations"]))
        print("[projected] s=%.2f, %d weeks -> facing %.1f%% of pairs (%.1f%% of observations), "
              "synergy %.1f%% (%.1f%%)"
              % (a.s, a.weeks,
                 100 * ans["projected_pairs_reaching_min_n"]["facing"]["share_of_pairs"],
                 100 * ans["projected_pairs_reaching_min_n"]["facing"]["share_of_observations"],
                 100 * ans["projected_pairs_reaching_min_n"]["synergy"]["share_of_pairs"],
                 100 * ans["projected_pairs_reaching_min_n"]["synergy"]["share_of_observations"]))
        print("[projected] model estimate of future counts, not a measurement of the sample")
        print("wrote %s, coverage rows %d, observed pairs written %d"
              % (a.out, len(flat), written))
    return 0


if __name__ == "__main__":
    sys.exit(main())
