"""POC-REC-001 tests: the score's provenance, the ranking being visible, and the contract.

Run: python tools/test_recommend.py [--json out.json]

The groups defend different claims:
  statistics  the shrunk rate is the same object DATA-003 already publishes, not a second
              definition; the 0.5 baseline is a construction, not an assumption
  universe    which heroes exist, which have no cell, and that none is silently dropped
  ranking     the printed order is the stated key's order, at both keys
  exclusion   removing a hero removes exactly that hero -- no pair term can move the rest
  evidence    a thin sample is reported, never ranked, and never pads the list to five
  semantics   the README's conclusion matches what the intervals support, and the guard
              that says so fails when the conclusion is wrong -- in both directions
  contract    reproducible files, parseable JSON, and errors on impossible arguments
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import recommend as R                                      # noqa: E402

CASES = []


def check(group, name):
    def wrap(fn):
        try:
            detail = fn()
            CASES.append({"group": group, "name": name, "ok": True, "detail": detail})
        except Exception as exc:                           # noqa: BLE001 - report the message
            CASES.append({"group": group, "name": name, "ok": False,
                          "detail": "%s: %s" % (type(exc).__name__, exc)})
        return fn
    return wrap


def close(a, b, tol=1e-9):
    return abs(float(a) - float(b)) <= tol


# --------------------------------------------------------------------------- statistics
@check("statistics", "the shrunk rate equals DATA-003's hero_win_rates, cell for cell")
def _():
    pop = R.population()
    rates = R.M.hero_win_rates(pop)
    pairs = 0
    for pos in R.POSITIONS:
        for row in R.cell_rows(pos):
            want = rates[(pos, row["hero"])]
            got = row["shrunk"]
            assert (want is None) == (got is None), (pos, row["hero"], want, got)
            if want is not None:
                assert close(want, got), (pos, row["hero"], want, got)
                pairs += 1
    return {"cells_compared": pairs}


@check("statistics", "a 5-of-5 cell shrinks to 51.2% and is refused, not ranked")
def _():
    post = R.M.posterior(5, 5, R.M.WIN_PRIOR * 0.5, R.M.WIN_PRIOR * 0.5)
    assert post["raw"] == 1.0
    assert close(post["shrunk"], 105.0 / 205.0, 1e-12), post["shrunk"]
    tier, reason = R.M.tier(5, post["ci_lo"], post["ci_hi"], 30)
    assert tier == "insufficient", (tier, reason)
    return {"shrunk": round(post["shrunk"], 4), "tier": tier}


@check("statistics", "the raw pick-weighted mean is 0.5 by construction (up to record completeness)")
def _():
    # The construction is exact: every recorded player-slot in a finished match is a win
    # or a loss, so the pick-weighted mean of the raw rate is 0.5. What is left over is
    # record completeness, not the estimator, which is why the tolerance is 2e-3 -- wide
    # enough for the observed 2e-4 residual, and 25x tighter than treating this as "0.5 to
    # within a percentage point".
    out = {}
    for pos in R.POSITIONS:
        ctx = R.position_context(pos)
        raw = ctx["pick_weighted_raw"]
        assert raw is not None, pos
        assert abs(raw - 0.5) <= 2e-3, (pos, raw)
        out[pos] = round(raw, 6)
    return out


@check("statistics", "the shrunk pick-weighted mean is a statistic, not an identity")
def _():
    # Shrinkage is per-row and non-linear: a 91-game row and a 5,319-game row move by
    # different amounts, so the weighted mean of the shrunk rate has no reason to land on
    # 0.5 and must not be asserted at 0.5 (the earlier version of this test did exactly
    # that, with a 0.01 tolerance that hid the difference). What can be said is that the
    # move is small and bounded, and that it is not the construction the raw mean is.
    out = {}
    for pos in R.POSITIONS:
        ctx = R.position_context(pos)
        raw, shr = ctx["pick_weighted_raw"], ctx["pick_weighted_shrunk"]
        assert abs(shr - raw) <= 0.005, (pos, raw, shr)
        out[pos] = {"raw": round(raw, 6), "shrunk": round(shr, 6),
                    "drift_pp": round((shr - raw) * 100.0, 4)}
    return out


# ----------------------------------------------------------------------------- universe
@check("universe", "128 heroes, max id 155, every id present in constants.heroes")
def _():
    names = R.hero_names()
    assert len(R.M.HERO_IDS) == len(names) == 128, (len(R.M.HERO_IDS), len(names))
    assert max(R.M.HERO_IDS) == 155, max(R.M.HERO_IDS)
    missing = [h for h in R.M.HERO_IDS if h not in names]
    assert not missing, missing
    return {"heroes": 128, "max_id": 155, "gaps": 155 - 128}


@check("universe", "hero 150 (bex) has no cell anywhere and is reported, not dropped")
def _():
    seen = []
    for pos in R.POSITIONS:
        rows = [r for r in R.cell_rows(pos) if r["hero"] == 150]
        assert len(rows) == 1, (pos, len(rows))
        assert rows[0]["n"] == 0 and rows[0]["tier"] == "no_cell", rows[0]
        assert rows[0]["shrunk"] is None
        seen.append(pos)
    return {"positions_without_a_cell": seen}


@check("universe", "every position returns the full universe, not just the heroes seen")
def _():
    sizes = {pos: len(R.cell_rows(pos)) for pos in R.POSITIONS}
    assert set(sizes.values()) == {128}, sizes
    return sizes


# ------------------------------------------------------------------------------ ranking
@check("ranking", "the returned order is the stated key's order (both keys)")
def _():
    out = {}
    for key, field in (("ci_lo", "ci_lo"), ("shrunk", "shrunk")):
        res = R.recommend("POSITION_2", top=10, rank_by=key)
        vals = [p[field] for p in res["picks"]]
        assert vals == sorted(vals, reverse=True), (key, vals)
        out[key] = [round(v, 4) for v in vals]
    return out


@check("ranking", "the ranking key is the number the row prints")
def _():
    res = R.recommend("POSITION_3", top=5, rank_by="ci_lo")
    for p in res["picks"]:
        assert close(p["ci_lo"], min(p["ci_lo"], p["ci_hi"]))
        assert p["half_width"] > 0
        assert close(p["half_width"], (p["ci_hi"] - p["ci_lo"]) / 2.0)
    # a row whose point estimate is higher can still rank lower: that is the point of
    # ranking on the lower bound, and it only reads correctly if ci_lo is printed
    inversions = [(p["rank"], p["name"], round(p["shrunk"], 4), round(p["ci_lo"], 4))
                  for i, p in enumerate(res["picks"][1:], start=2)
                  if p["shrunk"] > res["picks"][i - 2]["shrunk"]]
    return {"point_estimate_inversions": inversions}


@check("ranking", "min_tier=strong returns only strong rows, and strong implies n>=300")
def _():
    res = R.recommend("POSITION_2", top=8, min_tier="strong")
    assert res["picks"], "no strong rows at POSITION_2: the fixture changed"
    for p in res["picks"]:
        assert p["tier"] == "strong", p["name"]
        assert p["n"] >= 300, (p["name"], p["n"])
    return {"rows": len(res["picks"]), "min_n_seen": min(p["n"] for p in res["picks"])}


@check("ranking", "the band split is labelled a display device and rebuilds from its own gaps")
def _():
    res = R.recommend("POSITION_2", top=5, rank_by="ci_lo")
    sep = res["separation"]
    gaps, thr = sep["adjacent_gaps_pp"], sep["display_threshold_pp"]
    assert sep["key"] == "ci_lo"
    assert sep["is_statistical_test"] is False, sep["is_statistical_test"]
    assert all(g >= -1e-9 for g in gaps), gaps[:5]          # descending key
    # A band ends where a gap reaches the threshold. Rebuilding the sizes from the gaps
    # printed beside them is the only way to know the two describe the same thing.
    want, cur = [], 1
    for g in gaps:
        if g >= thr:
            want.append(cur)
            cur = 1
        else:
            cur += 1
    want.append(cur)
    assert sep["bands"] == want, (sep["bands"][:8], want[:8])
    assert sep["leading_band_size"] == want[0]
    assert sum(sep["bands"]) == res["counts"]["eligible"], (sum(sep["bands"]), res["counts"]["eligible"])
    assert sep["adjacent_ci_overlaps"] <= sep["adjacent_pairs"], sep
    assert "display" in sep["note"], sep["note"]
    return {"bands": sep["bands"][:6], "leading": sep["leading_band_size"],
            "overlaps": "%d/%d" % (sep["adjacent_ci_overlaps"], sep["adjacent_pairs"])}


@check("ranking", "a position whose rows all sit inside one band says so, instead of implying an order")
def _():
    # POSITION_2: every moderate+ row is inside a single 1pp band, so the TOP5 cut is a
    # presentation choice made inside a tie, and the output has to say that rather than
    # let five rows imply five distinguishable ranks.
    res = R.recommend("POSITION_2", top=5, rank_by="ci_lo")
    sep = res["separation"]
    assert len(sep["bands"]) == 1, sep["bands"]
    assert sep["leading_band_size"] == res["counts"]["eligible"], (
        sep["leading_band_size"], res["counts"]["eligible"])
    assert "one display band" in sep["note"], sep["note"]
    return {"eligible": res["counts"]["eligible"], "note": sep["note"][:70]}


@check("ranking", "the cut between #top and #top+1 is reported, and ties are called ties")
def _():
    res = R.recommend("POSITION_2", top=5, rank_by="ci_lo")
    cut = res["cut"]
    assert cut is not None, "no row was left out, so the cut cannot be checked here"
    last, nxt = res["picks"][-1], res["not_recommended"][0]
    assert close(cut["margin_pp"], (last["ci_lo"] - nxt["ci_lo"]) * 100.0, 1e-9)
    assert cut["tied"] == (abs(cut["margin_pp"]) < 0.5)
    return {"margin_pp": round(cut["margin_pp"], 4), "tied": cut["tied"]}


# ---------------------------------------------------------------------------- exclusion
@check("exclusion", "excluding the top hero removes exactly that hero")
def _():
    base = R.recommend("POSITION_2", top=5)
    victim = base["picks"][0]["hero"]
    after = R.recommend("POSITION_2", top=5, exclude=[victim])
    assert victim not in [p["hero"] for p in after["picks"]]
    assert [e["hero"] for e in after["excluded"]] == [victim]
    assert after["excluded"][0]["why"] == "excluded"
    return {"excluded": after["excluded"][0]["name"]}


@check("exclusion", "excluding a hero moves no other hero's score (there is no pair term)")
def _():
    base = {p["hero"]: p["shrunk"] for p in R.recommend("POSITION_2", top=128)["picks"]}
    victim = sorted(base)[0]
    after = R.recommend("POSITION_2", top=128, exclude=[victim])
    after_map = {p["hero"]: p["shrunk"] for p in after["picks"]}
    assert victim not in after_map
    for hero, val in after_map.items():
        assert close(val, base[hero]), (hero, val, base[hero])
    assert len(after_map) == len(base) - 1, (len(after_map), len(base))
    return {"unchanged": len(after_map)}


@check("exclusion", "exclusion preserves the relative order of the survivors")
def _():
    base = [p["hero"] for p in R.recommend("POSITION_2", top=20)["picks"]]
    after = [p["hero"] for p in R.recommend("POSITION_2", top=20, exclude=[base[0]])["picks"]]
    # top=20 still asks for 20 rows, so the survivor list is refilled from row 21 onwards;
    # the claim is that the first 19 keep their order, not that the list stays short
    assert after[:len(base) - 1] == [h for h in base if h != base[0]], (base[:6], after[:6])
    return {"checked": len(base) - 1, "refilled_tail": after[-1]}


@check("exclusion", "unknown hero references are refused with a readable message")
def _():
    msgs = []
    for bad in ("not_a_hero", "99999", ""):
        try:
            R.resolve_token(bad)
        except ValueError as exc:
            msgs.append(str(exc))
        else:
            raise AssertionError("%r was accepted" % bad)
    return {"messages": msgs}


# ----------------------------------------------------------------------------- evidence
@check("evidence", "an impossible floor returns zero rows and says why, instead of padding")
def _():
    res = R.recommend("POSITION_2", top=5, min_n=10 ** 7)
    assert res["picks"] == [], [p["name"] for p in res["picks"]]
    assert res["shortfall"], "an empty list must carry the reason"
    assert res["counts"]["returned"] == 0
    assert res["counts"]["withheld_total"] == 128, res["counts"]
    return {"shortfall": res["shortfall"][0][:80], "withheld": res["counts"]["withheld_total"]}


@check("evidence", "every withheld row carries a machine and a human reason")
def _():
    res = R.recommend("POSITION_1", top=5)
    assert res["withheld"], "POSITION_1 has thin rows; the fixture changed"
    whys = set()
    for w in res["withheld"]:
        assert w["why"] in ("no_cell", "below_floor", "below_tier"), w["why"]
        assert w["detail"] and len(w["detail"]) > 10, w["detail"]
        whys.add(w["why"])
    bex = [w for w in res["withheld"] if w["hero"] == 150]
    return {"whys": sorted(whys), "bex_listed": bool(bex)}


@check("evidence", "no hero is lost: eligible + not returned + withheld + excluded == 128")
def _():
    checked = {}
    for pos in R.POSITIONS:
        res = R.recommend(pos, top=5)
        c = res["counts"]
        # below_cut is the part of eligible that was not returned, so it is counted once,
        # inside eligible. Adding it again would double-count 60 rows at POSITION_1.
        total = c["eligible"] + c["withheld_total"] + c["excluded"]
        assert total == c["universe_total"] == 128, (pos, c, total)
        assert c["returned"] == len(res["picks"])
        assert c["below_cut"] == c["eligible"] - c["returned"]
        checked[pos] = total
    return checked


@check("evidence", "withheld follows the same key and direction as the ranked list")
def _():
    # A floor above every cell makes the whole universe withheld, so both keys can be
    # inspected over the same 128 rows. Ordering withheld by `shrunk` while the main list
    # is ordered by `ci_lo` used to be the bug: the two lists answered different questions
    # under the same heading.
    out = {}
    orders = {}
    for key, field in (("ci_lo", "ci_lo"), ("shrunk", "shrunk")):
        res = R.recommend("POSITION_1", top=5, min_n=10 ** 7, rank_by=key)
        wh = res["withheld"]
        vals = [w[field] for w in wh if w[field] is not None]
        assert vals == sorted(vals, reverse=True), (key, vals[:8])
        none_at = [i for i, w in enumerate(wh) if w[field] is None]
        assert not none_at or none_at == list(range(none_at[0], len(wh))), (key, none_at)
        orders[key] = [w["hero"] for w in wh]
        out[key] = {"rows": len(wh), "head": [w["name"] for w in wh[:3]],
                    "no_value_rows": len(none_at)}
    assert orders["ci_lo"] != orders["shrunk"], \
        "both keys produced the same withheld order, so this test cannot tell them apart"
    out["orders_differ"] = True
    return out


@check("evidence", "the output states that no pair term was used")
def _():
    res = R.recommend("POSITION_5", top=5)
    assert res["uses_counter_or_synergy"] is False
    assert res["win_prior_calibrated"] is False
    return {"win_prior": res["win_prior"], "calibrated": res["win_prior_calibrated"]}


# ----------------------------------------------------------------------------- contract
@check("contract", "the same arguments produce the same bytes twice")
def _():
    a = json.dumps(R.recommend("POSITION_4", top=5), sort_keys=True)
    b = json.dumps(R.recommend("POSITION_4", top=5), sort_keys=True)
    assert a == b
    return {"bytes": len(a)}


@check("contract", "the CLI writes a JSON file identical to its --json stdout")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        cmd = [sys.executable, os.path.join(HERE, "recommend_cli.py"),
               "--position", "2", "--picked", "8,2", "--banned", "14",
               "--top", "3", "--out", tmp, "--json"]
        p = subprocess.run(cmd, capture_output=True, text=True)
        assert p.returncode == 0, p.stderr[-400:]
        stdout_obj = json.loads(p.stdout)
        path = os.path.join(tmp, "recommend-position_2.json")
        assert os.path.exists(path), os.listdir(tmp)
        file_obj = json.load(open(path, encoding="utf-8"))
        assert stdout_obj == file_obj
        assert len(file_obj["picks"]) <= 3
        assert {e["hero"] for e in file_obj["excluded"]} == {8, 2, 14}
        assert os.path.exists(os.path.join(tmp, "recommend-position_2.txt"))
    return {"picks": [p["name"] for p in file_obj["picks"]]}


@check("contract", "impossible arguments exit non-zero with a named reason, not a traceback")
def _():
    cases = (
        ["--position", "6"],
        ["--position", "mid"],
        ["--position", "2", "--top", "0"],
        ["--position", "2", "--picked", "not_a_hero"],
        ["--position", "2", "--min-tier", "insufficient"],
        ["--position", "2", "--min-n", "0"],
        ["--position", "2", "--min-n", "-30"],
        ["--position", "2", "--strength", "0"],
        ["--position", "2", "--strength", "-1"],
        ["--position", "2", "--strength", "nan"],
        ["--position", "2", "--strength", "inf"],
    )
    seen = {}
    for args in cases:
        p = subprocess.run([sys.executable, os.path.join(HERE, "recommend_cli.py")] + args,
                           capture_output=True, text=True)
        assert p.returncode != 0, (args, p.stdout[-200:])
        lines = [x for x in (p.stderr or "").strip().splitlines() if x.strip()]
        assert lines, ("nothing on stderr", args)
        last = lines[-1]
        assert "Traceback" not in last, (args, last)
        assert any(s in last for s in ("invalid argument", "position must be",
                                       "invalid choice", "no hero named")), (args, last)
        seen[" ".join(args)] = last[:110]
    return seen


@check("contract", "the range checks live on the computation entry, not only on the CLI")
def _():
    # `recommend()` is imported directly by build_out.py and by this file, so a check that
    # only lives in argparse protects nobody. NaN is the case that matters: it passes
    # float(), compares false against every tier boundary, and silently empties the list.
    nan, inf = float("nan"), float("inf")
    cases = (
        ("recommend min_n=0", lambda: R.recommend("POSITION_2", min_n=0), "min_n"),
        ("recommend min_n=-5", lambda: R.recommend("POSITION_2", min_n=-5), "min_n"),
        ("recommend min_n=30.0", lambda: R.recommend("POSITION_2", min_n=30.0), "min_n"),
        ("recommend min_n=True", lambda: R.recommend("POSITION_2", min_n=True), "min_n"),
        ("recommend strength=0", lambda: R.recommend("POSITION_2", strength=0), "strength"),
        ("recommend strength=-1", lambda: R.recommend("POSITION_2", strength=-1), "strength"),
        ("recommend strength=nan", lambda: R.recommend("POSITION_2", strength=nan), "strength"),
        ("recommend strength=inf", lambda: R.recommend("POSITION_2", strength=inf), "strength"),
        ("recommend strength=-inf", lambda: R.recommend("POSITION_2", strength=-inf), "strength"),
        ("recommend strength='abc'", lambda: R.recommend("POSITION_2", strength="abc"), "strength"),
        ("recommend top=0", lambda: R.recommend("POSITION_2", top=0), "top"),
        ("recommend top=2.5", lambda: R.recommend("POSITION_2", top=2.5), "top"),
        ("recommend rank_by='nope'", lambda: R.recommend("POSITION_2", rank_by="nope"), "rank_by"),
        ("cell_rows min_n=0", lambda: R.cell_rows("POSITION_2", min_n=0), "min_n"),
        ("cell_rows strength=nan", lambda: R.cell_rows("POSITION_2", strength=nan), "strength"),
        ("position_context strength=nan",
         lambda: R.position_context("POSITION_2", strength=nan), "strength"),
        ("sweep min_n=0", lambda: R.sweep("POSITION_2", min_n=0), "min_n"),
    )
    seen = []
    for name, fn, word in cases:
        try:
            fn()
        except (TypeError, ValueError) as exc:
            assert word in str(exc), (name, str(exc))
            seen.append(name)
        else:
            raise AssertionError("%s was accepted" % name)
    # and the legal values must still work, or the guard would be a wall
    ok = R.recommend("POSITION_2", top=3, min_n=30, strength=50.0)
    assert len(ok["picks"]) <= 3
    return {"refused": len(seen), "legal_strength_50_ok": True}


@check("contract", "the terminal output says credible interval, never confidence interval")
def _():
    p = subprocess.run([sys.executable, os.path.join(HERE, "recommend_cli.py"),
                        "--position", "2", "--top", "3"],
                       capture_output=True, text=True)
    assert p.returncode == 0, p.stderr[-300:]
    txt = p.stdout
    assert "credible interval" in txt, txt[:400]
    assert "95% CI" not in txt, [l for l in txt.splitlines() if "95% CI" in l]
    assert "confidence interval" not in txt, [l for l in txt.splitlines()
                                              if "confidence" in l]
    # the JSON reason string carries the same wording as the terminal
    assert "95% CrI" in txt or "credible interval" in txt
    return {"credible_mentions": txt.count("credible interval")}


@check("contract", "position may be written as 2 or POSITION_2, and both agree")
def _():
    a = R.recommend("POSITION_2", top=5)
    sys.path.insert(0, HERE)
    import recommend_cli as C
    assert C.normalise_position("2") == C.normalise_position("POSITION_2") == "POSITION_2"
    assert C.normalise_position("5") == "POSITION_5"
    assert a["position"] == "POSITION_2"
    return {"normalised": [C.normalise_position("1"), C.normalise_position("POSITION_3")]}


# --------------------------------------------------------------------------- semantics
# Three rounds of the same failure, each one level deeper. FIX-001 fixed every number in
# section 1 and left its opening sentence claiming that three positions produced a
# statistically meaningful shortlist: 81/81 checks passed because all of them read figures
# and none read the claim. FIX-002 added a semantic guard but built it on *adjacent* pairs,
# so it certified "no head candidate separates" while POSITION_4's first and fifth rows do
# not overlap at all. These tests are about the claim and about the caliber behind it: they
# mutate a copy of the README, run the real recheck against it, and require the *semantic*
# checks to be the ones that fail -- plus synthetic interval sets for the branches this
# data happens to land in only one of.
import recheck as C                                          # noqa: E402

SUMMARY = os.path.join(os.path.dirname(HERE), "out", "summary.json")


def _summary():
    return json.load(open(SUMMARY, encoding="utf-8"))


def _lead():
    return C.lead_sentence(_summary())


def _rows(spec):
    """Minimal published-row shape: name, interval, and the fields the printers read."""
    out = []
    for i, (name, lo, hi) in enumerate(spec):
        out.append({"rank": i + 1, "hero": i + 1, "name": name, "shrunk": (lo + hi) / 2.0,
                    "raw": (lo + hi) / 2.0, "n": 1000 + i, "ci_lo": lo, "ci_hi": hi})
    return out


def _fake(specs):
    """A summary-shaped object with five TOP5 lists, for the lead's branches."""
    return {"positions": {pos: {"top": _rows(specs[i])} for i, pos in enumerate(R.POSITIONS)}}


def _mutate_line(text, marker, fn):
    """Rewrite the one line containing `marker`.

    Targeted on purpose: a name quoted in the conclusion and again in the paragraph that
    carries its numbers has to be mutated in the paragraph alone, or the test cannot tell
    which check caught it.
    """
    lines = text.splitlines(keepends=True)
    hit = [k for k, line in enumerate(lines) if marker in line]
    assert len(hit) == 1, "marker %r matched %d lines" % (marker, len(hit))
    lines[hit[0]] = fn(lines[hit[0]])
    return "".join(lines)


OLD_UNIVERSAL = ("**五个位置都能给出满足证据门槛的候选集合，但没有一个位置的头部候选之间"
                 "存在统计上站得住的区分。TOP5 是一组候选，不是一个次序。**")


def _recheck_on(mutate, change=True):
    """Judge a mutated copy of the README with the real recheck; never write the real one.

    Returns (returncode, failing check names, all checks, stdout). The mutation lives in a
    temporary directory, so a failing assertion here cannot leave the repository damaged.
    """
    src = open(os.path.join(os.path.dirname(HERE), "README.md"), encoding="utf-8").read()
    text = mutate(src)
    if change:
        assert text != src, "the mutation matched nothing, so this test would prove nothing"
    with tempfile.TemporaryDirectory() as tmp:
        rm = os.path.join(tmp, "README.md")
        jo = os.path.join(tmp, "recheck.json")
        with open(rm, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        p = subprocess.run([sys.executable, os.path.join(HERE, "recheck.py"),
                            "--readme", rm, "--json", jo], capture_output=True, text=True)
        checks = json.load(open(jo, encoding="utf-8"))["checks"]
        return p.returncode, [c["name"] for c in checks if not c["ok"]], checks, p.stdout


@check("semantics", "the shipped README passes the semantic guard it is guarded by")
def _():
    rc, bad, checks, out = _recheck_on(lambda t: t, change=False)
    assert rc == 0, (bad, out[-400:])
    assert bad == [], bad
    n_sem = sum(1 for c in checks if c["name"].startswith("semantic:"))
    assert n_sem >= 15, n_sem                       # the guard is not one token check
    return {"checks": len(checks), "semantic_checks": n_sem}


@check("semantics", "position 4 separates a non-adjacent pair, which the adjacent count cannot see")
def _():
    # The exact pair the previous round's caliber reported as "no separation anywhere".
    # Both halves matter: the pair exists, and all four adjacent pairs at that position
    # overlap, so an adjacent-only guard is not merely imprecise here, it is inverted.
    res = R.recommend("POSITION_4", top=5, rank_by="ci_lo")
    d = R.pairwise_disjoint(res["picks"])
    assert [(x["rank_hi"], x["rank_lo"]) for x in d] == [(1, 5)], d
    assert (d[0]["name_hi"], d[0]["name_lo"]) == ("nyx_assassin", "bounty_hunter"), d[0]
    assert d[0]["ci_lo_hi"] > d[0]["ci_hi_lo"], d[0]
    assert d[0]["adjacent"] is False, d[0]
    adj_ov = sum(1 for k in range(len(res["picks"]) - 1)
                 if res["picks"][k]["ci_lo"] <= res["picks"][k + 1]["ci_hi"])
    assert adj_ov == len(res["picks"]) - 1, adj_ov
    return {"pair": "%s>%s" % (d[0]["name_hi"], d[0]["name_lo"]),
            "adjacent_overlaps": "%d/%d" % (adj_ov, len(res["picks"]) - 1),
            "gap_pp": round(d[0]["gap_pp"], 3)}


@check("semantics", "all fifty TOP5 pairs are counted, and exactly one of them separates")
def _():
    pairs = disjoint = 0
    where = []
    for pos in R.POSITIONS:
        picks = R.recommend(pos, top=5, rank_by="ci_lo")["picks"]
        pairs += len(picks) * (len(picks) - 1) // 2
        d = R.pairwise_disjoint(picks)
        disjoint += len(d)
        where += [(pos, x["rank_hi"], x["rank_lo"]) for x in d]
    assert (pairs, disjoint) == (50, 1), (pairs, disjoint)
    assert where == [("POSITION_4", 1, 5)], where
    # and the same rows under the adjacent caliber: twenty pairs, all overlapping
    adj = sum(1 for pos in R.POSITIONS for k in range(4)
              if R.recommend(pos, top=5)["picks"][k]["ci_lo"]
              <= R.recommend(pos, top=5)["picks"][k + 1]["ci_hi"])
    assert adj == 20, adj
    return {"pairs": pairs, "disjoint": disjoint, "adjacent_overlaps": adj}


@check("semantics", "the pairwise counter reports nothing when no pair separates")
def _():
    picks = _rows([("a", 0.50, 0.60), ("b", 0.50, 0.60), ("c", 0.50, 0.60),
                   ("d", 0.50, 0.60), ("e", 0.50, 0.60)])
    assert R.pairwise_disjoint(picks) == []
    # touching ends are an overlap, not a separation: the intervals share a point
    touch = _rows([("a", 0.50, 0.60), ("b", 0.40, 0.50)])
    assert R.pairwise_disjoint(touch) == []
    return {"pairs": 10, "disjoint": 0}


@check("semantics", "the pairwise counter reports one pair, at any distance, and keeps its ends")
def _():
    picks = _rows([("a", 0.60, 0.70), ("b", 0.50, 0.60), ("c", 0.50, 0.60),
                   ("d", 0.50, 0.60), ("e", 0.40, 0.50)])
    d = R.pairwise_disjoint(picks)
    assert len(d) == 1, d
    assert (d[0]["name_hi"], d[0]["name_lo"]) == ("a", "e"), d
    assert d[0]["adjacent"] is False, d[0]
    assert close(d[0]["gap_pp"], 10.0), d[0]["gap_pp"]
    # adjacent but separated: the calibers agree here, and the flag has to say so
    near = _rows([("a", 0.60, 0.70), ("b", 0.40, 0.50)])
    dn = R.pairwise_disjoint(near)
    assert len(dn) == 1 and dn[0]["adjacent"] is True, dn
    return {"gap_pp": round(d[0]["gap_pp"], 3), "adjacent_flag": dn[0]["adjacent"]}


@check("semantics", "the pairwise counter reports every separated pair when there are several")
def _():
    picks = _rows([("a", 0.70, 0.80), ("b", 0.52, 0.62), ("c", 0.50, 0.60),
                   ("d", 0.30, 0.40), ("e", 0.28, 0.38)])
    d = R.pairwise_disjoint(picks)
    got = sorted((x["rank_hi"], x["rank_lo"]) for x in d)
    assert got == [(1, 2), (1, 3), (1, 4), (1, 5), (2, 4), (2, 5), (3, 4), (3, 5)], got
    return {"disjoint": len(d), "pairs": 10}


@check("semantics", "the conclusion sentence follows the data through its three branches")
def _():
    none = _fake([[("a", 0.50, 0.60)] * 5 for _ in range(5)])
    one = _fake([[("a", 0.60, 0.70), ("b", 0.50, 0.60), ("c", 0.50, 0.60),
                  ("d", 0.50, 0.60), ("e", 0.40, 0.50)]] +
                [[("a", 0.50, 0.60)] * 5 for _ in range(4)])
    many = _fake([[("a", 0.70, 0.80), ("b", 0.52, 0.62), ("c", 0.50, 0.60),
                   ("d", 0.30, 0.40), ("e", 0.28, 0.38)]] +
                 [[("a", 0.50, 0.60)] * 5 for _ in range(4)])
    l0, l1, l2 = C.lead_sentence(none), C.lead_sentence(one), C.lead_sentence(many)
    assert len({l0, l1, l2}) == 3, (l0, l1, l2)
    assert "全部互相重叠" in l0 and "没有一个位置" in l0, l0
    assert "1 对不重叠" in l1 and "`a`" in l1 and "`e`" in l1, l1
    assert "不相邻" in l1, l1                       # the a/e pair is 4 rows apart
    assert "8 对不重叠" in l2, l2
    return {"none": l0[-40:], "one": l1[:60], "many_disjoint": 8}


@check("semantics", "restoring the previous round's universal claim is caught, and semantically")
def _():
    rc, bad, _, _ = _recheck_on(lambda t: t.replace(_lead(), OLD_UNIVERSAL))
    assert rc != 0, "recheck passed a README that contradicts its own pairwise count"
    assert "semantic: section 1 opens with the conclusion the intervals support" in bad, bad
    assert "semantic: README does not claim the whole shortlist is inseparable" in bad, bad
    assert bad and all(b.startswith("semantic:") for b in bad), bad
    return {"failing": bad}


@check("semantics", "deleting the conclusion is not a way to pass")
def _():
    rc, bad, _, _ = _recheck_on(lambda t: t.replace(_lead() + "\n\n", ""))
    assert rc != 0, "an absent conclusion passed, so the guard is one-directional"
    assert "semantic: section 1 opens with the conclusion the intervals support" in bad, bad
    return {"failing": bad}


@check("semantics", "moving the conclusion out of section 1 is not a way to pass either")
def _():
    # A substring check would pass this: the words are still in the file. The conclusion is
    # checked where it sits, so a version that only exists in a footnote fails.
    rc, bad, _, _ = _recheck_on(lambda t: t.replace(_lead() + "\n\n", "") + "\n" + _lead() + "\n")
    assert rc != 0, "the conclusion passed while sitting at the end of the document"
    assert "semantic: section 1 opens with the conclusion the intervals support" in bad, bad
    return {"failing": bad}


@check("semantics", "omitting the separated pair's figures is caught by the pair check")
def _():
    rc, bad, _, _ = _recheck_on(
        lambda t: _mutate_line(t, "前者的下界比后者的上界高",
                               lambda line: "位置 4 有一对候选的区间不重叠。\n"))
    assert rc != 0, "a paragraph without the interval ends passed"
    assert "semantic: every separated pair is named with both interval ends" in bad, bad
    return {"failing": bad}


@check("semantics", "a fabricated hero name in the pair paragraph is caught")
def _():
    rc, bad, _, _ = _recheck_on(
        lambda t: _mutate_line(t, "前者的下界比后者的上界高",
                               lambda line: line.replace("`nyx_assassin`", "`nyx`")))
    assert rc != 0, "a hero name that is not in the data passed"
    assert "semantic: every separated pair is named with both interval ends" in bad, bad
    return {"failing": bad}


@check("semantics", "a fabricated interval end in the pair paragraph is caught")
def _():
    rc, bad, _, _ = _recheck_on(
        lambda t: _mutate_line(t, "前者的下界比后者的上界高",
                               lambda line: line.replace("54.1–56.1", "54.9–56.9")))
    assert rc != 0, "an interval end that is not in the data passed"
    assert "semantic: every separated pair is named with both interval ends" in bad, bad
    return {"failing": bad}


@check("semantics", "a stale pairwise count in the caliber sentence is caught")
def _():
    rc, bad, _, _ = _recheck_on(
        lambda t: _mutate_line(t, "**两种口径必须分开数。**",
                               lambda line: line.replace("49 对重叠、1 对不重叠",
                                                         "48 对重叠、2 对不重叠")))
    assert rc != 0, "the pairwise count is typed, not derived"
    assert "semantic: the two calibers are counted apart" in bad, bad
    return {"failing": bad}


@check("semantics", "a table cell that contradicts the recount fails the numeric check, not a semantic one")
def _():
    # Deliberately the other direction: this mutation is a figure, and the figure check is
    # the one that must catch it. If a semantic check caught it too, the attribution would
    # be uninformative about which layer sees what.
    rc, bad, _, _ = _recheck_on(
        lambda t: t.replace("| 4 | 127 | 463 | 88 | **1** | 0 / 4 | 1 / 10 | 0.34pp |",
                            "| 4 | 127 | 463 | 88 | **1** | 0 / 4 | 0 / 10 | 0.34pp |"))
    assert rc != 0, "a table cell contradicting its own rows passed"
    assert "table 1 row, position 4" in bad, bad
    assert not any(b.startswith("semantic:") for b in bad), bad
    return {"failing": bad}


@check("semantics", "the guard bans the claim, not the words")
def _():
    txt = open(os.path.join(os.path.dirname(HERE), "README.md"), encoding="utf-8").read()
    assert "统计上没有分别" in txt, "a legitimate negation was removed to satisfy the guard"
    assert "相邻对口径" in txt and "两两口径" in txt, "the two calibers are not both named"
    for phrase in ("有统计意义的短名单", "能区分名次", "显著优于",
                   "没有一个位置的头部候选之间"):
        assert phrase not in txt, phrase
    return {"negation_kept": "统计上没有分别", "calibers_named": 2}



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
            json.dump({"task": "POC-REC-001",
                       "summary": {"passed": len(CASES) - len(failed), "total": len(CASES)},
                       "results": CASES}, f, ensure_ascii=False, indent=1)
        print("wrote %s" % a.json)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
