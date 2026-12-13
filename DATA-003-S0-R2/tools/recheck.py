"""Recompute every number the README quotes, from the files the CLI wrote.

Run: python tools/recheck.py [--out DIR]

This is not an auditor and it does not read the README. It takes the values a reader
would copy out of the README, recomputes them from `out/summary.json` and
`out/pairs-observed.csv`, and prints both sides next to each other so a reviewer can see
where each figure comes from. A figure that survives here is a figure with a traceable
source; it says nothing about sentences the README might get wrong elsewhere.

The worked examples are checked by looking the row up in the CSV, not by trusting the
quoted numbers: an example that is not in the data fails even if it looks plausible,
which is the failure mode this file exists to prevent.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import pairs_model as M                                    # noqa: E402

RESULTS = []


def ck(name, want, got, tol=None):
    if tol is None:
        ok = want == got
    elif isinstance(want, tuple) and isinstance(got, tuple):
        ok = len(want) == len(got) and all(
            abs(w - g) <= tol if isinstance(w, (int, float)) and isinstance(g, (int, float))
            else w == g
            for w, g in zip(want, got))
    else:
        ok = abs(want - got) <= tol
    RESULTS.append({"name": name, "want": want, "got": got, "ok": bool(ok)})


def load(outdir):
    with open(os.path.join(outdir, "summary.json"), encoding="utf-8") as f:
        summary = json.load(f)
    with open(os.path.join(outdir, "pairs-observed.csv"), encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    with open(os.path.join(outdir, "coverage.csv"), encoding="utf-8") as f:
        coverage = list(csv.DictReader(f))
    return summary, rows, coverage


def find(rows, kind, pos_a, pos_b, hero_a, hero_b):
    hit = [r for r in rows if r["kind"] == kind and r["position_a"] == pos_a
           and r["position_b"] == pos_b and r["hero_a"] == str(hero_a)
           and r["hero_b"] == str(hero_b)]
    return hit[0] if hit else None


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=os.path.join(os.path.dirname(HERE), "out"))
    a = ap.parse_args(argv)
    summary, rows, coverage = load(a.out)
    obs, proj, ans = summary["observed"], summary["projected"], summary["answers"]
    marg = summary["marginal_win_rates"]

    # --- the six lines of the answer table -------------------------------------------
    ck("counter pairs usable", 0, ans["counter_pairs_usable_from_observations"])
    ck("synergy pairs usable", 0, ans["synergy_pairs_usable_from_observations"])
    ck("facing pairs seen", 2429, obs["facing"]["pairs_seen"])
    ck("facing largest n", 4, obs["facing"]["max_n"])
    ck("synergy pairs seen", 4912, obs["synergy"]["pairs_seen"])
    ck("synergy largest n", 6, obs["synergy"]["max_n"])
    ck("facing observations", 2727, obs["facing"]["observations"])
    ck("synergy observations", 6060, obs["synergy"]["observations"])
    ck("match count", 303, obs["complete_matches_used"])
    ck("eligible records", 365, obs["eligible_matches"])
    ck("incomplete records", 62, obs["incomplete_matches"])
    ck("pairs seen in the sample", 7341,
       obs["facing"]["pairs_seen"] + obs["synergy"]["pairs_seen"])
    ck("pairs written to the CSV (n >= 2)", 1125, len(rows))
    ck("no anomalies", 0, len(obs["anomalies"]))
    ck("tiers are all insufficient", {"strong": 0, "moderate": 0, "weak": 0,
                                      "insufficient": 7341}, obs["tiers"])
    ck("current patch facing max n_cur", 2,
       max(int(r["n_current_patch"]) for r in rows if r["kind"] == "facing"))
    ck("current patch synergy max n_cur", 4,
       max(int(r["n_current_patch"]) for r in rows if r["kind"] == "synergy"))
    ck("current patch usable pairs", 0, ans["observed_pairs_current_patch_at_min_n"])
    ck("positions with evidence at the floor", 0,
       len(ans["position_combinations_with_observed_evidence_at_min_n"]))
    _usable, complete = M.load_matches()
    import collections
    patches = collections.Counter(m.get("gameVersionId") for m in complete)
    ck("the sample spans six patches", {175, 178, 189, 190, 191, 192}, set(patches))
    ck("current patch 192 holds 70 matches", 70, patches[192])
    per_combo = {}
    for r in rows:
        if r["kind"] == "facing":
            key = (r["position_a"], r["position_b"])
            per_combo[key] = max(per_combo.get(key, 0), int(r["n"]))
    ck("nine facing combinations, each max n in {3,4}", (9, {3, 4}),
       (len(per_combo), set(per_combo.values())))

    # --- worked examples: the rows must exist, then match the quoted figures ----------
    syn = find(rows, "synergy", "POSITION_2", "POSITION_3", 106, 98)
    ck("example row P2/P3 106+98 exists", True, syn is not None)
    if syn:
        ck("  its n / k", (5, 5), (int(syn["n"]), int(syn["k"])))
        ck("  its prior mean 45.1%", 0.451, round(float(syn["prior_mean"]), 3), 1e-3)
        ck("  its shrunk 53.0%", 0.530, round(float(syn["shrunk"]), 3), 1e-3)
        ck("  its interval 36.6-69.0%", (0.366, 0.690),
           (round(float(syn["ci_lo"]), 3), round(float(syn["ci_hi"]), 3)), 1e-3)
        ck("  its tier", "insufficient", syn["tier"])
        ck("  its basis", "logit_additive_from_hero_win_rates", syn["prior_basis"])
    face = find(rows, "facing", "POSITION_5", "POSITION_4", 83, 119)
    ck("example row P5/P4 83+119 exists", True, face is not None)
    if face:
        ck("  its n / k", (4, 0), (int(face["n"]), int(face["k"])))
        ck("  its shrunk 44.1%", 0.441, round(float(face["shrunk"]), 3), 1e-3)
        ck("  its interval 28.1-60.8%", (0.281, 0.608),
           (round(float(face["ci_lo"]), 3), round(float(face["ci_hi"]), 3)), 1e-3)
        ck("  its basis", "exchangeable_sides", face["prior_basis"])
    # the same 5-of-5 under the counter prior, quoted in the README as a contrast
    post = M.posterior(5, 5, *M.counter_prior())
    ck("5of5 under Beta(15,15) = 57.1%", 0.571, round(post["shrunk"], 3), 1e-3)
    ck("5of5 under Beta(15,15) interval", (0.407, 0.728),
       (round(post["ci_lo"], 3), round(post["ci_hi"], 3)), 1e-3)

    # --- sample funnel: what was admitted vs what was counted ------------------------
    smp = summary["sample"]
    ck("union matches before any filter", 1442, smp["union_matches"])
    ck("eligible after ranked/immortal/stats", 365, smp["eligible_matches"])
    ck("counted as target mode", 365, smp["target_mode_matches"])
    ck("records dropped by the mode filter", 0, smp["dropped_by_game_mode"])
    ck("eligible are all ALL_PICK_RANKED", {"ALL_PICK_RANKED": 365},
       smp["eligible_game_modes"])
    ck("counted are all ALL_PICK_RANKED", {"ALL_PICK_RANKED": 303},
       smp["complete_game_modes"])
    ck("the unfiltered union is mixed (6+ modes)", True,
       len(smp["union_game_modes"]) >= 6)
    ck("union holds 379 Captains Mode / 52 Random Draft / 21 Turbo",
       {"CAPTAINS_MODE": 379, "RANDOM_DRAFT": 52, "TURBO": 21},
       {k: smp["union_game_modes"].get(k) for k in
        ("CAPTAINS_MODE", "RANDOM_DRAFT", "TURBO")})
    ck("the ambiguous field is gone", True, "usable_matches" not in obs)

    # --- win-prior sensitivity: the README's four-row table -------------------------
    sens = {r["win_prior"]: r for r in summary["win_prior_sensitivity"]}
    ck("four win-prior strengths", [50.0, 100.0, 200.0, 400.0],
       [r["win_prior"] for r in summary["win_prior_sensitivity"]])
    expect = {50.0: (0.355, 0.589, 0.545), 100.0: (0.359, 0.578, 0.524),
              200.0: (0.368, 0.568, 0.512), 400.0: (0.382, 0.558, 0.506)}
    for s, (lo, hi, five) in expect.items():
        r = sens[s]
        ck("win prior %g: shrunk range %.3f-%.3f" % (s, lo, hi), (lo, hi),
           (round(r["marginal_shrunk_range"][0], 3),
            round(r["marginal_shrunk_range"][1], 3)), 1e-3)
        ck("win prior %g: 5-of-5 rate %.3f" % (s, five), five,
           round(r["five_of_five_hero_rate"], 3), 1e-3)
    ck("win prior 200: synergy prior mean 31.2-60.0%", (0.312, 0.600),
       (round(sens[200.0]["synergy_prior_mean_range"][0], 3),
        round(sens[200.0]["synergy_prior_mean_range"][1], 3)), 1e-3)
    ck("no strength makes a pair usable", True,
       all(r["usable_pairs_at_min_n"] == {"facing": 0, "synergy": 0}
           for r in summary["win_prior_sensitivity"]))
    ck("no strength is labelled calibrated", True,
       all(r["calibrated"] is False for r in summary["win_prior_sensitivity"]))
    ck("default win prior is flagged uncalibrated", False,
       summary["parameters"]["win_prior_calibrated"])

    # --- marginal baselines ----------------------------------------------------------
    ck("hero-position cells", 640, marg["cells"])
    ck("cells with games", 635, marg["cells_with_games"])
    ck("thin cells below 100 games", 231, marg["thin_cells_below_100_games"])
    ck("missing marginals are hero 150 x5", {150},
       {c["hero"] for c in marg["cells_without_games"]})
    ck("raw win rate range", (0.0, 1.0),
       (round(marg["raw_range"][0], 3), round(marg["raw_range"][1], 3)), 1e-3)
    ck("shrunk win rate range", (0.368, 0.568),
       (round(marg["shrunk_range"][0], 3), round(marg["shrunk_range"][1], 3)), 1e-3)
    ck("5of5 hero rate under WIN_PRIOR", 0.512,
       round((5 + M.WIN_PRIOR * 0.5) / (5 + M.WIN_PRIOR), 3), 1e-3)
    ck("5of5 hero rate under ALPHA", 0.955,
       round((5 + M.ALPHA * 0.5) / (5 + M.ALPHA), 3), 1e-3)
    ck("no pair used the 0.5 fallback", 0,
       sum(1 for r in rows if r["prior_basis"] == "fallback_0.5"))

    # --- projection: labelled, aligned with DATA-002, and the tables ------------------
    tot = proj["totals"] if "totals" in proj else None
    ck("projection basis label", "projected_from_population_marginals",
       proj["facing"]["totals"].get("basis", "projected_from_population_marginals"))
    ck("projection note leads with 'projected from'", True,
       proj["note"].startswith("projected from"))
    ck("facing 19.2% of pairs at s=.85/12w/n30", 0.1918,
       round(proj["facing"]["totals"]["share_of_pairs"], 4), 5e-4)
    ck("facing 94.9% of observations", 0.9493,
       round(proj["facing"]["totals"]["share_of_observations"], 4), 5e-4)
    ck("synergy 26.2% of pairs", 0.2616,
       round(proj["synergy"]["totals"]["share_of_pairs"], 4), 5e-4)
    ck("synergy 97.1% of observations", 0.9710,
       round(proj["synergy"]["totals"]["share_of_observations"], 4), 5e-4)
    ck("coverage rows", 2375, len(coverage))
    ck("every coverage row is labelled projected", {"projected_from_population_marginals"},
       {r["basis"] for r in coverage})

    weeks = {r["weeks"]: r for r in proj["weeks_curve"]}
    ck("week-1 facing pair share 4.2%", 0.042,
       round(weeks[1]["facing"]["share_of_pairs"], 3), 1e-3)
    ck("week-12 synergy pair share 26.2%", 0.262,
       round(weeks[12]["synergy"]["share_of_pairs"], 3), 1e-3)
    floors = {r["min_n"]: r for r in proj["floor_curve"]}
    ck("floor-10 facing pair share 29.6%", 0.296,
       round(floors[10]["facing"]["share_of_pairs"], 3), 1e-3)
    ck("floor-100 facing pair share 10.8%", 0.108,
       round(floors[100]["facing"]["share_of_pairs"], 3), 1e-3)
    scurve = {round(r["s"], 2): r for r in proj["s_curve"]}
    ck("s=1.00 facing pair share 20.5%", 0.205,
       round(scurve[1.0]["facing"]["share_of_pairs"], 3), 1e-3)
    ck("s=0.25 facing pair share 10.7%", 0.107,
       round(scurve[0.25]["facing"]["share_of_pairs"], 3), 1e-3)
    ck("s is monotone in the pair share", True,
       all(scurve[x]["facing"]["share_of_pairs"] <= scurve[y]["facing"]["share_of_pairs"]
           for x, y in zip((0.25, 0.50, 0.70, 0.85), (0.50, 0.70, 0.85, 1.00))))

    combos = proj["facing"]["position_combinations"]
    low = min(combos, key=lambda c: c["share_of_pairs"])
    high = max(combos, key=lambda c: c["share_of_pairs"])
    ck("facing lowest combination P1vP3 16.3%",
       ("POSITION_1", "POSITION_3", 0.163),
       (low["position_a"], low["position_b"], round(low["share_of_pairs"], 3)), 1e-3)
    ck("facing highest combination P2vP2 23.8%",
       ("POSITION_2", "POSITION_2", 0.238),
       (high["position_a"], high["position_b"], round(high["share_of_pairs"], 3)), 1e-3)

    pair_mass = sum(c["mean_observations_per_pair"] * c["pairs"] for c in combos)
    ck("mean observations per facing pair 59.7", 59.7,
       round(pair_mass / proj["facing"]["totals"]["pairs"], 1), 0.05)
    ck("share reaching the floor is not the mean 19.2%", 0.1918,
       round(proj["facing"]["totals"]["share_of_pairs"], 4), 5e-4)

    # --- per-match mass, the sanity check the projection rests on --------------------
    pop = M.population_week(M.settled_epoch())
    proj1 = M.Projection(pop, m_alp=1.0)
    face_mass = sum(proj1.combos[("facing", x, y)][1][0] for x, y in M.FACING)
    syn_mass = sum(proj1.combos[("synergy", x, y)][1][0] for x, y in M.SYNERGY_POS)
    ck("facing mass per match = 9.0", 9.0, round(face_mass, 6), 1e-9)
    ck("synergy mass per match 19.0-20.0", True, 19.0 < syn_mass < 20.0)

    bad = [r for r in RESULTS if not r["ok"]]
    for r in RESULTS:
        print("%-4s %-46s want=%s got=%s"
              % ("ok" if r["ok"] else "FAIL", r["name"], r["want"], r["got"]))
    print("\n%d/%d figures recomputed from the shipped files" % (len(RESULTS) - len(bad),
                                                                 len(RESULTS)))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
