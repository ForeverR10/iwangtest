"""Regenerate out/ and the one table a reader actually wants.

Every number in README.md is produced here, so the README can be checked by re-running
this script rather than by trusting it. It also computes the two contrasts the README
uses as arguments: the point-estimate ranking versus the lower-bound ranking, and how
close the fifth and sixth rows are at each position.
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import recommend as R

OUT = os.path.join(os.path.dirname(HERE), "out")
TOP = 5
MIN_TIER = "moderate"
RANK_BY = "ci_lo"


def row(p):
    return {"rank": p["rank"], "hero": p["hero"], "name": p["name"],
            "shrunk": p["shrunk"], "raw": p["raw"], "n": p["n"],
            "ci_lo": p["ci_lo"], "ci_hi": p["ci_hi"], "tier": p["tier"],
            "vs_baseline_pp": (p["shrunk"] - 0.5) * 100.0}


def main():
    os.makedirs(OUT, exist_ok=True)
    summary = {
        "task": "POC-REC-001",
        "what_it_is": "one position ranked by that hero's own win rate in that position, "
                      "settled week, shrunk toward 0.5 by an uncalibrated prior",
        "what_it_is_not": "a counter or synergy model; see uses_counter_or_synergy=false "
                          "on every result and DATA-003 for the 0-of-7341 measurement",
        "parameters": {
            "win_prior": R.M.WIN_PRIOR,
            "win_prior_calibrated": False,
            "min_n": R.M.DEFAULT_MIN_N,
            "min_tier": MIN_TIER,
            "rank_by": RANK_BY,
            "top": TOP,
            "settled_week_epoch": int(R.M.settled_epoch()),
        },
        "positions": {},
        "contrasts": {},
        "limits": [
            "the outcome is the team's win, not this hero's contribution to it: the "
            "rate mixes hero strength, player skill, pick order and the rest of the draft",
            "the settled week is the latest week whose position labels resolve; it is not "
            "the current patch, and this file makes no claim about the live patch",
            "win_prior=200 is a declared strength, not a fitted one; it is uncalibrated",
            "hero-position indices are the data's own; the usual 1=carry..5=hard-support "
            "reading is a community convention and is not verified here",
            "a position label is where the player was recorded, not a role: the same hero "
            "appears in several positions",
            "no pair evidence is used at all, so this cannot rank heroes by matchup",
            "names are internal ids (npc_dota_hero_*), not display names: a hand-typed "
            "display name would be an error that looks like data",
            "STRATZ terms of service were never obtained; the sample is research-grade "
            "and its redistribution status is unverified",
        ],
    }

    for pos in R.POSITIONS:
        res = R.recommend(pos, top=TOP, min_tier=MIN_TIER, rank_by=RANK_BY)
        ctx = res["context"]
        summary["positions"][pos] = {
            "position_total_picks": ctx["position_total_picks"],
            "heroes_with_a_cell": ctx["heroes_with_a_cell"],
            "median_cell_n": ctx["median_cell_n"],
            "median_shrunk": ctx["median_shrunk"],
            "pick_weighted_raw": ctx["pick_weighted_raw"],
            "pick_weighted_shrunk": ctx["pick_weighted_shrunk"],
            "cells_by_tier": ctx["cells_by_tier"],
            "counts": res["counts"],
            "top": [row(p) for p in res["picks"]],
            "cut": res["cut"],
            "shortfall": res["shortfall"],
        }
        stem = os.path.join(OUT, "recommend-%s" % pos.lower())
        with open(stem + ".json", "w", encoding="utf-8", newline="\n") as f:
            json.dump(res, f, ensure_ascii=False, indent=1, sort_keys=True)
            f.write("\n")

        # the same position under the other ranking key, to show what the choice buys
        alt = R.recommend(pos, top=TOP, min_tier=MIN_TIER, rank_by="shrunk")
        disjoint = R.pairwise_disjoint(res["picks"])

        summary["contrasts"][pos] = {
            "by_ci_lo": [p["name"] for p in res["picks"]],
            "by_shrunk": [p["name"] for p in alt["picks"]],
            "differs": [p["name"] for p in res["picks"]] != [p["name"] for p in alt["picks"]],
            "cut_margin_pp": res["cut"]["margin_pp"] if res["cut"] else None,
            "cut_tied": res["cut"]["tied"] if res["cut"] else None,
            "adjacent_gaps_pp": res["separation"]["adjacent_gaps_pp"],
            "leading_band_size": res["separation"]["leading_band_size"],
            "bands": res["separation"]["bands"],
            "display_threshold_pp": res["separation"]["display_threshold_pp"],
            "is_statistical_test": res["separation"]["is_statistical_test"],
            "adjacent_ci_overlaps": res["separation"]["adjacent_ci_overlaps"],
            "adjacent_pairs": res["separation"]["adjacent_pairs"],
            # The same question asked about the five rows a reader actually sees. The
            # full-list overlap count above answers "is this column separable"; this one
            # answers "is the shortlist separable", which is the claim section 1 makes.
            "top_internal_pairs": max(len(res["picks"]) - 1, 0),
            "top_internal_ci_overlaps": sum(
                1 for i in range(len(res["picks"]) - 1)
                if res["picks"][i]["ci_lo"] <= res["picks"][i + 1]["ci_hi"]),
            # The adjacent count above answers "is the column separable"; it is not a claim
            # about the shortlist, because two rows that are not neighbours can still be
            # separated. The pairwise caliber is the one that can carry a statement about
            # the list as a whole, so both are published and named apart.
            "top_pairwise_pairs": len(res["picks"]) * (len(res["picks"]) - 1) // 2,
            "top_pairwise_disjoint": len(disjoint),
            "top_pairwise_disjoint_pairs": disjoint,
            "separation_note": res["separation"]["note"],
        }

    # the same count in one place, so a reader does not have to add five fields up
    summary["top_pairwise"] = {
        "pairs_per_position": TOP * (TOP - 1) // 2,
        "pairs_total": sum(c["top_pairwise_pairs"] for c in summary["contrasts"].values()),
        "disjoint_total": sum(c["top_pairwise_disjoint"] for c in summary["contrasts"].values()),
        "adjacent_pairs_total": sum(c["top_internal_pairs"] for c in summary["contrasts"].values()),
        "adjacent_overlaps_total": sum(c["top_internal_ci_overlaps"]
                                       for c in summary["contrasts"].values()),
        "disjoint": [dict(p, position=pos) for pos in R.POSITIONS
                     for p in summary["contrasts"][pos]["top_pairwise_disjoint_pairs"]],
        "caliber": "unordered pairs inside each position's TOP5; disjoint means the two 95% "
                   "credible intervals do not intersect. The adjacent count answers a "
                   "different question and cannot see a non-adjacent separation.",
    }

    # one worked draft: two allies already picked, one ban, so the file shows exclusion
    draft = R.recommend("POSITION_2",
                        exclude=[R.resolve_token("visage"), R.resolve_token("pudge"),
                                 R.resolve_token("invoker")],
                        top=TOP, min_tier=MIN_TIER, rank_by=RANK_BY)
    with open(os.path.join(OUT, "example-draft.json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump(draft, f, ensure_ascii=False, indent=1, sort_keys=True)
        f.write("\n")
    summary["example_draft"] = {
        "position": "POSITION_2",
        "excluded": [e["name"] for e in draft["excluded"]],
        "top": [row(p) for p in draft["picks"]],
        "note": "the first row is the one the full list would have returned, so the list "
                "shifted up by one and every remaining score is unchanged; the position-2 "
                "file carries the same heroes with the same numbers",
    }

    with open(os.path.join(OUT, "summary.json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump(summary, f, ensure_ascii=False, indent=1, sort_keys=True)
        f.write("\n")
    print("wrote out/ (%d position files + summary.json + example-draft.json)" % len(R.POSITIONS))
    return 0


if __name__ == "__main__":
    sys.exit(main())
