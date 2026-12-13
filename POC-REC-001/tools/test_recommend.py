"""POC-REC-001 tests: the score's provenance, the ranking being visible, and the contract.

Run: python tools/test_recommend.py [--json out.json]

The groups defend different claims:
  statistics  the shrunk rate is the same object DATA-003 already publishes, not a second
              definition; the 0.5 baseline is a construction, not an assumption
  universe    which heroes exist, which have no cell, and that none is silently dropped
  ranking     the printed order is the stated key's order, at both keys
  exclusion   removing a hero removes exactly that hero -- no pair term can move the rest
  evidence    a thin sample is reported, never ranked, and never pads the list to five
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


@check("statistics", "the 0.5 baseline is a construction: pick-weighted mean is 0.5")
def _():
    out = {}
    for pos in R.POSITIONS:
        ctx = R.position_context(pos)
        assert close(ctx["pick_weighted_shrunk"], 0.5, 0.01), (pos, ctx["pick_weighted_shrunk"])
        out[pos] = round(ctx["pick_weighted_shrunk"], 4)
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


@check("ranking", "separation reports the run of >=1pp gaps, and it matches the gaps")
def _():
    res = R.recommend("POSITION_2", top=5, rank_by="ci_lo")
    sep = res["separation"]
    gaps = sep["adjacent_gaps_pp"]
    assert sep["key"] == "ci_lo"
    assert all(g >= -1e-9 for g in gaps), gaps[:5]          # descending key
    run = 1
    for g in gaps:
        if g >= sep["threshold_pp"]:
            run += 1
        else:
            break
    assert sep["distinguishable_prefix"] == run, (sep["distinguishable_prefix"], run)
    assert res["picks"][0]["ci_lo"] >= res["picks"][-1]["ci_lo"]
    return {"prefix": sep["distinguishable_prefix"], "first_gaps": gaps[:4]}


@check("ranking", "a flat position is reported as a shortlist, not as an order")
def _():
    # POSITION_1 is the flat one: no two adjacent rows are 1pp apart on the lower bound
    res = R.recommend("POSITION_1", top=5, rank_by="ci_lo")
    sep = res["separation"]
    assert sep["distinguishable_prefix"] == 1, sep
    assert "shortlist" in sep["note"], sep["note"]
    return {"prefix": sep["distinguishable_prefix"], "note": sep["note"][:60]}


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


@check("contract", "impossible arguments exit non-zero instead of guessing")
def _():
    rc = {}
    for args in (["--position", "6"], ["--position", "mid"], ["--top", "0"],
                 ["--position", "2", "--picked", "not_a_hero"],
                 ["--position", "2", "--min-tier", "insufficient"]):
        p = subprocess.run([sys.executable, os.path.join(HERE, "recommend_cli.py")] + args,
                           capture_output=True, text=True)
        assert p.returncode != 0, (args, p.stdout[-200:])
        rc[" ".join(args)] = p.returncode
    return rc


@check("contract", "position may be written as 2 or POSITION_2, and both agree")
def _():
    a = R.recommend("POSITION_2", top=5)
    sys.path.insert(0, HERE)
    import recommend_cli as C
    assert C.normalise_position("2") == C.normalise_position("POSITION_2") == "POSITION_2"
    assert C.normalise_position("5") == "POSITION_5"
    assert a["position"] == "POSITION_2"
    return {"normalised": [C.normalise_position("1"), C.normalise_position("POSITION_3")]}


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
