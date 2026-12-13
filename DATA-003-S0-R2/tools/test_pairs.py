"""DATA-003-S0 tests: the statistics, the two pair keys, and the CLI contract.

Run: python tools/test_pairs.py [--json out.json]

The cases are grouped by what they defend:
  statistics  beta-binomial arithmetic and the credibility floors
  observed    the pair keys (direction, role assignment) and the sample totals
  projection  mass conservation and agreement with DATA-002's published shares
  contract    the CLI writes reproducible files and the parameters change results
"""
from __future__ import annotations

import argparse
import filecmp
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import pairs_model as M                                   # noqa: E402

CASES = []


def check(group, name):
    def wrap(fn):
        try:
            detail = fn()
            CASES.append({"group": group, "name": name, "ok": True, "detail": detail})
        except Exception as exc:                          # noqa: BLE001 - the report wants the message
            CASES.append({"group": group, "name": name, "ok": False,
                          "detail": "%s: %s" % (type(exc).__name__, exc)})
        return fn
    return wrap


def make_match(radiant, dire, radiant_win=True, patch=192, match_id=1):
    players = []
    for i, hero in enumerate(radiant):
        players.append({"heroId": hero, "position": "POSITION_%d" % (i + 1),
                        "isRadiant": True, "win": radiant_win, "lane": "SAFE_LANE",
                        "playerSlot": i})
    for i, hero in enumerate(dire):
        players.append({"heroId": hero, "position": "POSITION_%d" % (i + 1),
                        "isRadiant": False, "win": not radiant_win, "lane": "OFF_LANE",
                        "playerSlot": 128 + i})
    return {"id": match_id, "gameVersionId": patch, "players": players}


# ---------------------------------------------------------------------------
# statistics
@check("statistics", "beta cdf and ppf agree with known values")
def _():
    assert abs(M.beta_cdf(0.3, 1.0, 1.0) - 0.3) < 1e-12
    assert abs(M.beta_ppf(0.5, 2.0, 2.0) - 0.5) < 1e-9
    assert abs(M.beta_cdf(M.beta_ppf(0.975, 15.0, 15.0), 15.0, 15.0) - 0.975) < 1e-6
    # symmetric prior: the two tails mirror
    lo, hi = M.beta_ppf(0.025, 2.0, 2.0), M.beta_ppf(0.975, 2.0, 2.0)
    assert abs(lo + hi - 1.0) < 1e-6, (lo, hi)
    return {"ppf_2_2": [round(lo, 6), round(hi, 6)]}


@check("statistics", "posterior shrinks toward the prior and tightens with n")
def _():
    zero = M.posterior(0, 0, 15.0, 15.0)
    assert abs(zero["shrunk"] - 0.5) < 1e-12 and zero["raw"] is None
    small = M.posterior(8, 8, 15.0, 15.0)
    big = M.posterior(400, 400, 15.0, 15.0)
    assert small["shrunk"] < 0.75 and big["shrunk"] > 0.95
    assert (big["ci_hi"] - big["ci_lo"]) < (small["ci_hi"] - small["ci_lo"])
    # a 2-of-2 pair must not read as a stronger signal than a 300-of-400 pair
    assert small["shrunk"] < big["shrunk"]
    return {"2of2": round(small["shrunk"], 4), "300of400": round(big["shrunk"], 4)}


@check("statistics", "the floor refuses small samples and strong needs more than n")
def _():
    assert M.tier(4, 0.2, 0.9, 30)[0] == "insufficient"
    assert M.tier(29, 0.2, 0.9, 30)[0] == "insufficient"
    assert M.tier(30, 0.2, 0.8, 30)[0] == "weak"
    assert M.tier(299, 0.45, 0.55, 30)[0] == "moderate"      # 10x floor not reached
    assert M.tier(400, 0.48, 0.52, 30)[0] == "strong"
    assert M.tier(400, 0.30, 0.70, 30)[0] != "strong"       # wide interval is not strong
    name, reason = M.tier(6, 0.1, 0.9, 30)
    assert "below the 30-observation floor" in reason
    return {"strong_at": 400}


@check("statistics", "an 8-0 pair is not a recommendation")
def _():
    post = M.posterior(8, 8, 15.0, 15.0)
    assert post["raw"] == 1.0
    assert post["shrunk"] < 0.75
    assert post["ci_lo"] < 0.6
    assert M.tier(8, post["ci_lo"], post["ci_hi"], 30)[0] == "insufficient"
    return {"raw": post["raw"], "shrunk": round(post["shrunk"], 4),
            "ci": [round(post["ci_lo"], 3), round(post["ci_hi"], 3)]}


@check("statistics", "a hero win rate is smoothed on its own scale, not the pick scale")
def _():
    # ALPHA=0.5 is calibrated against ~958,795 picks; reusing it on a 5-game cell leaves
    # 0.955 standing, and that number would enter the synergy baseline as "strength".
    pop = {"POSITION_1": {"counts": {1: 5}, "total": 5, "wins": {1: 5}}}
    rate = M.hero_win_rates(pop)[("POSITION_1", 1)]
    assert abs(rate - (5 + M.WIN_PRIOR * 0.5) / (5 + M.WIN_PRIOR)) < 1e-12
    assert rate < 0.55, "a 5-0 cell must not read as a 95%% hero: %.4f" % rate
    assert (5 + M.ALPHA * 0.5) / (5 + M.ALPHA) > 0.95      # what reusing ALPHA would give
    return {"5of5_shrunk": round(rate, 4),
            "5of5_under_pick_smoothing": round((5 + M.ALPHA * 0.5) / (5 + M.ALPHA), 4)}


@check("statistics", "the real marginals are smoothed before they become a baseline")
def _():
    d = M.marginal_detail(M.population_week(M.settled_epoch()))
    assert d["cells"] == len(M.POSITIONS) * M.HERO_COUNT == 640
    assert d["cells_with_games"] + len(d["cells_without_games"]) == d["cells"]
    assert d["thin_cells_below_100_games"] > 0
    # raw marginals reach absurd values from thin cells; the baseline must not
    assert d["raw_range"][1] > 0.90, d["raw_range"]
    assert d["shrunk_range"][1] < 0.75, d["shrunk_range"]
    assert d["shrunk_range"][0] > d["raw_range"][0], (d["raw_range"], d["shrunk_range"])
    return {"raw": [round(v, 4) for v in d["raw_range"]],
            "shrunk": [round(v, 4) for v in d["shrunk_range"]],
            "thin": d["thin_cells_below_100_games"]}


@check("statistics", "a missing marginal is labelled, not quietly replaced")
def _():
    a, b, mean, basis = M.synergy_prior(None, 0.5)
    assert basis == "fallback_0.5" and abs(mean - 0.5) < 1e-12
    assert abs(a + b - M.PRIOR_STRENGTH) < 1e-9
    _a, _b, balanced, basis2 = M.synergy_prior(0.55, 0.45)
    assert basis2 == "logit_additive_from_hero_win_rates"
    assert abs(balanced - 0.5) < 1e-9, balanced     # two average heroes: no interaction
    hot_a, _b2, hot, _b3 = M.synergy_prior(0.60, 0.60)
    assert hot > balanced, (hot, balanced)          # two strong heroes expect a high baseline
    return {"fallback": basis, "balanced": round(balanced, 4), "two_60": round(hot, 4)}


@check("statistics", "the current-patch tier uses the current-patch posterior")
def _():
    agg = {"facing": {("POSITION_1", "POSITION_3", 1, 2):
                      {"n": 400, "k": 380, "n_cur": 40, "k_cur": 20}},
           "synergy": {}}
    row = M.observed_rows(agg, {}, 30)[0]
    assert row["tier"] == "strong", row["tier"]            # 380/400 all patches
    assert abs(row["shrunk_current_patch"] - 0.5) < 1e-9   # 20/40 in this patch
    # grading n_cur against the all-patch interval would have called this strong too
    assert row["tier_current_patch"] != "strong", row["tier_current_patch"]
    assert row["k_current_patch"] == 20
    return {"all_patches": row["tier"], "current_patch": row["tier_current_patch"]}


# ---------------------------------------------------------------------------
# observed keys
@check("observed", "one complete match yields 9 facing and 20 synergy observations")
def _():
    m = make_match([1, 2, 3, 4, 5], [6, 7, 8, 9, 10])
    face, syn = M.observations_of_match(m)
    assert len(face) == 9 and len(syn) == 20
    assert len({k for k, _ in face}) == 9
    assert len({k for k, _ in syn}) == 20
    assert all(outcome == 1 for _k, outcome in face)      # radiant won
    assert sum(outcome for _k, outcome in syn) == 10      # one team won, ten pairs
    # facing keys are exactly the nine declared cells, radiant hero first
    assert {(k[0], k[1]) for k, _ in face} == {(a, b) for a, b in M.FACING}
    return {"facing": len(face), "synergy": len(syn)}


@check("observed", "facing is directional and swaps with the sides")
def _():
    a = make_match([1, 2, 3, 4, 5], [6, 7, 8, 9, 10], radiant_win=True, match_id=1)
    b = make_match([6, 7, 8, 9, 10], [1, 2, 3, 4, 5], radiant_win=False, match_id=2)
    fa, _ = M.observations_of_match(a)
    fb, _ = M.observations_of_match(b)
    ka = {(k[0], k[1], k[2], k[3]): o for k, o in fa}
    kb = {(k[0], k[1], k[2], k[3]): o for k, o in fb}
    assert ("POSITION_1", "POSITION_3", 1, 8) in ka
    # the same physical lane seen from the other side is a different key
    assert ("POSITION_3", "POSITION_1", 8, 1) in kb
    assert ka[("POSITION_1", "POSITION_3", 1, 8)] == 1
    assert kb[("POSITION_3", "POSITION_1", 8, 1)] == 0
    return {"keys": len(ka), "mirror_keys": len(set(ka) & set(kb))}


@check("observed", "synergy keeps the role assignment and does not double count")
def _():
    a = make_match([1, 2, 3, 4, 5], [6, 7, 8, 9, 10], match_id=1)
    b = make_match([2, 1, 3, 4, 5], [6, 7, 8, 9, 10], match_id=2)   # same heroes, swapped roles
    _fa, sa = M.observations_of_match(a)
    _fb, sb = M.observations_of_match(b)
    keys_a = {k for k, _o in sa if {k[2], k[3]} == {1, 2}}
    keys_b = {k for k, _o in sb if {k[2], k[3]} == {1, 2}}
    assert ("POSITION_1", "POSITION_2", 1, 2) in keys_a
    assert ("POSITION_1", "POSITION_2", 2, 1) in keys_b
    assert keys_a.isdisjoint(keys_b), "two role assignments must not share a key"
    # and the pair is one observation per team, not two
    assert len(sa) == 20
    return {"keys_a": sorted(keys_a), "keys_b": sorted(keys_b)}


@check("observed", "an unreadable roster is refused, not silently dropped")
def _():
    bad = make_match([1, 2, 3, 4, 5], [6, 7, 8, 9, 10])
    bad["players"][0]["position"] = None
    try:
        M.observations_of_match(bad)
    except ValueError as exc:
        assert "position" in str(exc)
    else:
        raise AssertionError("a player without a position must raise")

    dup = make_match([1, 1, 3, 4, 5], [6, 7, 8, 9, 10])
    try:
        M.observations_of_match(dup)
    except ValueError as exc:
        assert "twice on one team" in str(exc)
    else:
        raise AssertionError("a duplicated hero must raise")

    good = make_match([1, 2, 3, 4, 5], [6, 7, 8, 9, 10], match_id=2)
    agg = M.collect_observations([bad, dup, good], 192)
    assert agg["matches"] == 1 and len(agg["anomalies"]) == 2
    assert agg["observations"] == {"facing": 9, "synergy": 20}
    return {"anomalies": len(agg["anomalies"]), "matches": agg["matches"]}


@check("observed", "current-patch counts stay separate from all-patch counts")
def _():
    m1 = make_match([1, 2, 3, 4, 5], [6, 7, 8, 9, 10], patch=192, match_id=1)
    m2 = make_match([1, 2, 3, 4, 5], [6, 7, 8, 9, 10], patch=191, match_id=2)
    agg = M.collect_observations([m1, m2], 192)
    cell = agg["synergy"][("POSITION_1", "POSITION_2", 1, 2)]
    assert cell["n"] == 2 and cell["n_cur"] == 1
    return cell


@check("observed", "the real sample is 303 matches and no pair clears the floor")
def _():
    usable, complete = M.load_matches()
    agg = M.collect_observations(complete, M.current_patch_id())
    assert len(complete) == 303
    assert agg["observations"] == {"facing": 2727, "synergy": 6060}
    assert not agg["anomalies"]
    rows = M.observed_rows(agg, M.hero_win_rates(M.population_week(M.settled_epoch())), 30)
    assert max(r["n"] for r in rows) <= 6
    assert M.tier_counts(rows) == {"strong": 0, "moderate": 0, "weak": 0,
                                   "insufficient": len(rows)}
    # every observed observation is counted once, and pairs are distinct cells
    assert agg["observations"]["facing"] == 303 * 9
    assert agg["observations"]["synergy"] == 303 * 20
    return {"pairs": len(rows), "max_n": max(r["n"] for r in rows)}


@check("observed", "the sample funnel names each stage and what was counted is AP")
def _():
    s = M.sample()
    f = M.sample_funnel(s)
    assert f["union_matches"] == 1442, f["union_matches"]
    assert f["eligible_matches"] == 365 and f["complete_matches_used"] == 303
    assert f["incomplete_matches"] == 62
    assert f["eligible_matches"] - f["complete_matches_used"] == f["incomplete_matches"]
    assert f["target_mode"] == "ALL_PICK_RANKED"
    # every counted match is the mode the marginals and the projection are about.
    # DATA-002's filter never names the mode, so this is what makes the pair counts
    # AP rather than "whatever passed the lobby filter".
    assert f["complete_game_modes"] == {"ALL_PICK_RANKED": 303}, f["complete_game_modes"]
    assert set(m.get("gameMode") for m in s["complete"]) == {"ALL_PICK_RANKED"}
    # the unfiltered union really is mixed: the mode filter is not a no-op by nature
    assert len(f["union_game_modes"]) > 1, f["union_game_modes"]
    return {"union": f["union_matches"], "eligible": f["eligible_matches"],
            "complete": f["complete_matches_used"], "incomplete": f["incomplete_matches"],
            "modes_in_union": len(f["union_game_modes"])}


@check("observed", "the mode filter drops a ranked match of another mode")
def _():
    ap = {"id": 1, "gameMode": "ALL_PICK_RANKED"}
    cm = {"id": 2, "gameMode": "CAPTAINS_MODE"}
    rd = {"id": 3, "gameMode": None}                  # a record with no mode is not AP
    kept = M.target_mode_only([ap, cm, rd])
    assert kept == [ap], kept
    # and the funnel counts the drop instead of hiding it
    f = M.sample_funnel({"union": {1: ap, 2: cm, 3: rd}, "usable": [ap, cm, rd],
                         "eligible": [ap], "complete": [ap]})
    assert f["dropped_by_game_mode"] == 2, f["dropped_by_game_mode"]
    return {"kept": len(kept), "dropped": f["dropped_by_game_mode"]}


@check("statistics", "the sensitivity table grades above-floor cells like observed_rows")
def _():
    key = ("POSITION_1", "POSITION_3", 1, 2)
    agg = {"facing": {key: {"n": 400, "k": 380, "n_cur": 40, "k_cur": 20}},
           "synergy": {}}
    pop = M.population_week(M.settled_epoch())
    seen = {}
    for s in (50.0, 400.0):
        rows = M.observed_rows(agg, M.hero_win_rates(pop, s), 30)
        want = sum(1 for r in rows if r["tier"] in ("moderate", "strong"))
        got = M.win_prior_sensitivity(pop, agg, 30, (s,))[0]["usable_pairs_at_min_n"]
        assert got == {"facing": want, "synergy": 0}, (s, got, want)
        seen[s] = want
    assert seen[50.0] >= 1, seen          # the shortcut must not report 0 above the floor
    return seen


@check("statistics", "the win-prior strength moves the baseline, not a single verdict")
def _():
    pop = M.population_week(M.settled_epoch())
    agg = M.collect_observations(M.load_matches()[1], M.current_patch_id())
    rows = M.win_prior_sensitivity(pop, agg, 30)
    assert [r["win_prior"] for r in rows] == [50.0, 100.0, 200.0, 400.0]
    # a stronger prior pulls thin cells harder: the range narrows monotonically
    widths = [r["marginal_shrunk_range"][1] - r["marginal_shrunk_range"][0] for r in rows]
    assert widths == sorted(widths, reverse=True), widths
    # and a 5-0 cell lands nearer 0.5 as the prior grows
    fives = [r["five_of_five_hero_rate"] for r in rows]
    assert fives == sorted(fives, reverse=True), fives
    assert abs(fives[0] - 0.5455) < 1e-3 and abs(fives[-1] - 0.5062) < 1e-3
    # the point of the table: no strength turns a 6-observation pair into evidence
    for r in rows:
        assert r["usable_pairs_at_min_n"] == {"facing": 0, "synergy": 0}, r
        assert r["calibrated"] is False
    return {"widths": [round(w, 4) for w in widths], "five_of_five": [round(f, 4) for f in fives]}


# ---------------------------------------------------------------------------
# projection
@check("projection", "pick probabilities are the ones DATA-002 uses")
def _():
    pop = M.population_week(M.settled_epoch())
    r1 = M.R1.population_pick_rates(M.settled_epoch())
    for pos in M.POSITIONS:
        assert pop[pos]["counts"] == r1[pos]["counts"], pos
        assert abs(pop[pos]["total"] - r1[pos]["total"]) < 1e-9
        assert abs(sum(M.pick_prob(pop, pos, h) for h in M.HERO_IDS) - 1.0) < 1e-9
    return {"positions": len(M.POSITIONS)}


@check("projection", "per-match mass is 9 meetings and 20 same-team pairs")
def _():
    pop = M.population_week(M.settled_epoch())
    proj = M.Projection(pop, m_alp=1.0)
    face_mass = sum(proj.combos[("facing", a, b)][1][0] for a, b in M.FACING)
    syn_mass = sum(proj.combos[("synergy", a, b)][1][0] for a, b in M.SYNERGY_POS)
    assert abs(face_mass - 9.0) < 1e-9, face_mass
    assert 19.0 < syn_mass < 20.0, syn_mass
    return {"facing_mass": round(face_mass, 6), "synergy_mass": round(syn_mass, 4)}


@check("projection", "the published DATA-002 shares come back out")
def _():
    pop = M.population_week(M.settled_epoch())
    proj = M.Projection(pop)
    t = proj.totals(0.85, 12, 30)
    # these four numbers are printed in the DATA-002-S0-R1 INDEX (fix-009 snapshot)
    assert abs(t["facing"]["share_of_pairs"] - 0.1918) < 5e-4, t["facing"]
    assert abs(t["facing"]["share_of_observations"] - 0.9493) < 5e-4, t["facing"]
    assert abs(t["synergy"]["share_of_pairs"] - 0.2616) < 5e-4, t["synergy"]
    assert abs(t["synergy"]["share_of_observations"] - 0.9710) < 5e-4, t["synergy"]
    return {"facing": [round(t["facing"]["share_of_pairs"], 4),
                       round(t["facing"]["share_of_observations"], 4)],
            "synergy": [round(t["synergy"]["share_of_pairs"], 4),
                        round(t["synergy"]["share_of_observations"], 4)]}


@check("projection", "coverage moves the way the parameters say it should")
def _():
    pop = M.population_week(M.settled_epoch())
    proj = M.Projection(pop)
    keys = ("facing", "POSITION_1", "POSITION_3")
    base = proj.combo(*keys, 0.85, 12, 30)["reaching"]
    assert proj.combo(*keys, 0.85, 12, 60)["reaching"] <= base      # harder floor
    assert proj.combo(*keys, 0.85, 4, 30)["reaching"] <= base       # less time
    assert proj.combo(*keys, 0.50, 12, 30)["reaching"] <= base      # smaller share
    assert proj.combo(*keys, 1.00, 12, 30)["reaching"] >= base
    for s in M.S_VALUES:
        for weeks in M.WEEK_VALUES:
            r = proj.combo(*keys, s, weeks, 30)
            assert 0.0 <= r["share_of_observations"] <= 1.0
            assert 0 <= r["reaching"] <= r["pairs"]
    return {"base": base}


# ---------------------------------------------------------------------------
# contract
def _run_cli(outdir, *extra):
    return subprocess.check_output(
        [sys.executable, os.path.join(HERE, "pairs_cli.py"), "--out", outdir, "--quiet"] + list(extra),
        cwd=HERE).decode()


@check("contract", "the CLI writes byte-identical files on a second run")
def _():
    tmp = tempfile.mkdtemp(prefix="d3-")
    try:
        a, b = os.path.join(tmp, "a"), os.path.join(tmp, "b")
        _run_cli(a)
        _run_cli(b)
        for name in ("summary.json", "coverage.csv", "pairs-observed.csv"):
            assert filecmp.cmp(os.path.join(a, name), os.path.join(b, name), shallow=False), name
        summary = json.load(open(os.path.join(a, "summary.json"), encoding="utf-8"))
        rows = sum(1 for _ in open(os.path.join(a, "coverage.csv"), encoding="utf-8")) - 1
        observed = sum(1 for _ in open(os.path.join(a, "pairs-observed.csv"), encoding="utf-8")) - 1
        grid = len(M.S_VALUES) * len(M.WEEK_VALUES) * len(M.N_VALUES)
        assert rows == grid * 19, (rows, grid * 19)   # the default cell is inside the grid
        seen = (summary["observed"]["facing"]["pairs_seen"]
                + summary["observed"]["synergy"]["pairs_seen"])
        assert 0 < observed <= seen, (observed, seen)
        assert summary["answers"]["counter_pairs_usable_from_observations"] == 0
        assert "verdict" in summary["answers"]
        assert all(k in summary for k in ("observed", "projected", "answers", "limits"))
        # the sample counts say what was counted, and the old ambiguous name is gone
        obs = summary["observed"]
        assert (obs["eligible_matches"], obs["complete_matches_used"],
                obs["incomplete_matches"]) == (365, 303, 62)
        assert "usable_matches" not in obs
        assert summary["sample"]["complete_game_modes"] == {"ALL_PICK_RANKED": 303}
        assert summary["parameters"]["win_prior_calibrated"] is False
        assert len(summary["win_prior_sensitivity"]) == 4
        return {"coverage_rows": rows, "observed_rows": observed}
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


@check("contract", "the parameters change the answer, and the basis label travels")
def _():
    tmp = tempfile.mkdtemp(prefix="d3-")
    try:
        low = os.path.join(tmp, "low")
        high = os.path.join(tmp, "high")
        _run_cli(low, "--s", "0.25", "--weeks", "1", "--min-n", "100")
        _run_cli(high, "--s", "1.0", "--weeks", "12", "--min-n", "10")
        a = json.load(open(os.path.join(low, "summary.json"), encoding="utf-8"))
        b = json.load(open(os.path.join(high, "summary.json"), encoding="utf-8"))
        assert a["parameters"]["s"] == 0.25 and b["parameters"]["s"] == 1.0
        assert (a["answers"]["projected_pairs_reaching_min_n"]["facing"]["pairs"]
                < b["answers"]["projected_pairs_reaching_min_n"]["facing"]["pairs"])
        for doc in (a, b):
            assert doc["answers"]["counter_pairs_usable_from_observations_basis"] == M.OBSERVED
            assert doc["projected"]["note"].startswith("projected from")
            assert doc["observed"]["note"].startswith("outcomes are team wins")
        return {"low": a["answers"]["projected_pairs_reaching_min_n"]["facing"]["pairs"],
                "high": b["answers"]["projected_pairs_reaching_min_n"]["facing"]["pairs"]}
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--json")
    a = ap.parse_args()
    failed = [c for c in CASES if not c["ok"]]
    for c in CASES:
        print("%-4s %-11s %s" % ("ok" if c["ok"] else "FAIL", c["group"], c["name"]))
        if not c["ok"]:
            print("        detail: %s" % str(c["detail"])[:400])
    print("\n%d/%d passed" % (len(CASES) - len(failed), len(CASES)))
    if a.json:
        with open(a.json, "w", encoding="utf-8") as f:
            json.dump({"task": "DATA-003-S0",
                       "summary": {"passed": len(CASES) - len(failed), "total": len(CASES)},
                       "results": CASES}, f, ensure_ascii=False, indent=1)
        print("wrote %s" % a.json)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
