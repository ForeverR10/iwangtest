"""Check that every figure README.md quotes is the figure out/summary.json holds.

The DATA-003 review found two failures of exactly this kind: a table whose third column
was parsed but never compared, and a worked example that did not exist in the data. Both
were invisible because the numbers were typed by hand and nothing read them back.

So this script does not contain expected values. It derives each line from summary.json
in the same shape the README writes it, then asserts that line is present verbatim. A
stale or invented figure fails here instead of in review.

Run: python tools/recheck.py [--json out.json]
"""
from __future__ import annotations

import argparse
import ast
import io
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import recommend as R                                      # noqa: E402

README = os.path.join(ROOT, "README.md")
SUMMARY = os.path.join(ROOT, "out", "summary.json")

RESULTS = []


def ck(name, want, got):
    ok = want == got
    RESULTS.append({"name": name, "want": want, "got": got, "ok": bool(ok)})


def ck_in(name, needle):
    """The strongest form available: the derived line must appear in the document."""
    txt = io.open(README, encoding="utf-8").read()
    RESULTS.append({"name": name, "want": needle, "got": "present" if needle in txt else "ABSENT",
                    "ok": needle in txt})


def pct1(x):
    return "%.1f" % (100.0 * x)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--json")
    a = ap.parse_args()

    s = json.load(io.open(SUMMARY, encoding="utf-8"))
    txt = io.open(README, encoding="utf-8").read()

    # --- table 1: coverage, median sample, eligible count, leading band, cut margin
    for i, pos in enumerate(R.POSITIONS, start=1):
        d = s["positions"][pos]
        ct = s["contrasts"][pos]
        line = "| %d | %d | %d | %d | **%d** | %.2fpp |" % (
            i, d["heroes_with_a_cell"], d["median_cell_n"], d["counts"]["eligible"],
            ct["leading_band_size"], abs(ct["cut_margin_pp"]))
        ck_in("table 1 row, position %d" % i, line)

    # --- the band split has to be internally consistent: sizes rebuilt from the gaps must
    #     equal the bands, and the bands must cover the eligible list exactly
    for pos in R.POSITIONS:
        ct = s["contrasts"][pos]
        thr, gaps, bands = ct["display_threshold_pp"], ct["adjacent_gaps_pp"], ct["bands"]
        want, cur = [], 1
        for g in gaps:
            if g >= thr:
                want.append(cur)
                cur = 1
            else:
                cur += 1
        want.append(cur)
        ck("position %s: bands rebuild from adjacent_gaps_pp" % pos, want, bands)
        ck("position %s: bands cover the eligible list" % pos,
           s["positions"][pos]["counts"]["eligible"], sum(bands))

    # --- the prose in section 1 quotes these three derived facts by name; a band count
    #     typed into a sentence is exactly the kind of figure that goes stale unnoticed
    tot_pairs = sum(s["contrasts"][p]["adjacent_pairs"] for p in R.POSITIONS)
    tot_ov = sum(s["contrasts"][p]["adjacent_ci_overlaps"] for p in R.POSITIONS)
    ck_in("the adjacent-pair overlap sentence is quoted",
          "%d 个相邻对，其中 %d 对" % (tot_pairs, tot_ov))
    ck_in("position 1 leading band is quoted", "位置 1 的前 %d 名"
          % s["contrasts"]["POSITION_1"]["leading_band_size"])
    ck_in("position 5 leading band is quoted", "位置 5 的前 %d 名"
          % s["contrasts"]["POSITION_5"]["leading_band_size"])
    e2 = s["positions"]["POSITION_2"]["counts"]["eligible"]
    ck("position 2 is a single band", [e2], s["contrasts"]["POSITION_2"]["bands"])
    ck_in("position 2 one-band sentence is quoted",
          "位置 2 的 **%d 个合格候选全在一档之内**" % e2)

    # --- table 2: the five names per position, with shrunk / lo / n
    for i, pos in enumerate(R.POSITIONS, start=1):
        d = s["positions"][pos]
        cells = ["%s %s / %s / %s" % (x["name"], pct1(x["shrunk"]), pct1(x["ci_lo"]),
                                      format(x["n"], ",")) for x in d["top"]]
        line = "| %d | %s |" % (i, " · ".join(cells))
        ck_in("table 2 row, position %d" % i, line)

    # --- table 3: evidence tiers per position
    for i, pos in enumerate(R.POSITIONS, start=1):
        t = s["positions"][pos]["cells_by_tier"]
        line = "| %d | %d | %d | %d | %d | %d |" % (
            i, t.get("strong", 0), t.get("moderate", 0), t.get("weak", 0),
            t.get("insufficient", 0), t.get("no_cell", 0))
        ck_in("table 3 row, position %d" % i, line)

    # --- the ordering claims in section 2 (they look like mistakes if unstated)
    p1 = [x["name"] for x in s["positions"]["POSITION_1"]["top"]]
    p5 = [x["name"] for x in s["positions"]["POSITION_5"]["top"]]
    ck("position 1: broodmother ranked after skeleton_king",
       True, p1.index("broodmother") > p1.index("skeleton_king"))
    ck("position 5: omniknight ranked after chen",
       True, p5.index("omniknight") > p5.index("chen"))

    # --- section 4: the dark_seer example, ALL of it, from the point-estimate ranking
    deep = R.recommend("POSITION_2", top=6, rank_by="shrunk", min_tier="moderate")
    names = [p["name"] for p in deep["picks"]]
    ds = [p for p in deep["picks"] if p["name"] == "dark_seer"]
    ck("dark_seer is in the point-estimate top 4", True, bool(ds) and ds[0]["rank"] == 4)
    if ds:
        d = ds[0]
        ck("dark_seer raw 63.7%", "63.7", pct1(d["raw"]))
        ck("dark_seer n=91", 91, d["n"])
        ck("dark_seer shrunk 54.3%", "54.3", pct1(d["shrunk"]))
        ck("dark_seer interval 48.6-60.0", ["48.6", "60.0"],
           [pct1(d["ci_lo"]), pct1(d["ci_hi"])])
        ck("dark_seer interval straddles 0.5", True, d["ci_lo"] < 0.5 < d["ci_hi"])
        ck_in("dark_seer raw is quoted as 63.7%", "原始胜率 **63.7%**")
        ck_in("dark_seer interval is quoted", "48.6–60.0")
    ck("primal_beast is not in the point-estimate top 4", False, "primal_beast" in names[:4])
    ck_in("primal_beast 53.5% with n=5,319 is quoted", "（53.5%）挤出名单")
    pb = [p for p in deep["picks"] if p["name"] == "primal_beast"]
    if pb:
        ck("primal_beast n=5,319", "5,319", format(pb[0]["n"], ","))

    # --- the same hero, two keys, two different lists (the whole argument of section 4)
    by_lo = [p["name"] for p in R.recommend("POSITION_2", top=5, rank_by="ci_lo")["picks"]]
    ck("default key drops dark_seer from the top 5", False, "dark_seer" in by_lo)

    # --- baseline: the raw mean is the construction, the shrunk mean is a statistic.
    #     Two different claims, so two different checks -- the single 0.5+-0.01 check this
    #     replaced was testing the shrunk mean against an identity it need not satisfy.
    raws = [s["positions"][p]["pick_weighted_raw"] for p in R.POSITIONS]
    shrs = [s["positions"][p]["pick_weighted_shrunk"] for p in R.POSITIONS]
    for i, pos in enumerate(R.POSITIONS, start=1):
        w = s["positions"][pos]["pick_weighted_raw"]
        ck("position %d raw pick-weighted mean is 0.5 to 2e-3" % i, True, abs(w - 0.5) <= 2e-3)
        ck("position %d shrunk mean drifts from raw by <=0.005" % i, True,
           abs(s["positions"][pos]["pick_weighted_shrunk"] - w) <= 0.005)
    ck_in("the raw baseline range is quoted", "%.6f–%.6f" % (min(raws), max(raws)))
    ck_in("the shrunk mean range is quoted", "%.6f–%.6f" % (min(shrs), max(shrs)))

    # --- the universe
    ck("128 heroes", 128, len(R.M.HERO_IDS))
    ck("max hero id 155", 155, max(R.M.HERO_IDS))
    ck("gaps in the id range", 27, 155 - 128)
    ck_in("the universe sentence is present", "128 个英雄（id 最大 155，中间 27 个断号）")
    bex = [r for r in R.cell_rows("POSITION_4") if r["hero"] == 150]
    ck("hero 150 is bex", "bex", bex[0]["name"] if bex else None)
    ck("hero 150 has no cell", "no_cell", bex[0]["tier"] if bex else None)
    ck_in("bex is named in the README", "`bex`")

    # --- position 1 coverage claim
    p1c = s["positions"]["POSITION_1"]["counts"]
    ck("position 1 eligible 65 of 127", [65, 127],
       [p1c["eligible"], s["positions"]["POSITION_1"]["heroes_with_a_cell"]])
    ck_in("the 65/127 sentence is present", "位置 1 只有 65/127 能进名单")

    # --- the WIN_PRIOR sensitivity figures quoted in section 4
    five = []
    for strength in (50.0, 100.0, 200.0, 400.0):
        five.append("%.1f" % (100.0 * (5.0 + strength * 0.5) / (5.0 + strength)))
    ck("5-of-5 under four strengths", ["54.5", "52.4", "51.2", "50.6"], five)
    ck_in("the four strengths are quoted in order", "54.5/52.4/51.2/50.6%")

    # --- the draft example
    draft = s["example_draft"]
    ck("the draft excludes three heroes", ["invoker", "pudge", "visage"],
       sorted(draft["excluded"]))
    ck("the draft keeps marci first", "marci", draft["top"][0]["name"])
    ck_in("the draft example is named", "example-draft.json")

    # --- every row of table 2 must name five heroes, or the format drifted
    for i, pos in enumerate(R.POSITIONS, start=1):
        ck("position %d lists 5 names" % i, 5, len(s["positions"][pos]["top"]))

    # --- terminology: a Beta posterior percentile is a credible interval. Calling it a
    #     confidence interval would claim a repeated-sampling guarantee this never had.
    ck("README never says '95% CI'", False, "95% CI" in txt)
    ck("README never says 'confidence interval'", False, "confidence interval" in txt.lower())
    ck("README never says 置信区间", False, "置信区间" in txt)
    ck_in("README says 95% 可信区间", "95% 可信区间")
    ck_in("the lo column is explained", "排序键 = 区间下界 `lo`（保守）")

    # --- the test-case count is counted from the source, not from a run: the number in
    #     the README is a claim about the file, so it is checked against the file.
    src = io.open(os.path.join(HERE, "test_recommend.py"), encoding="utf-8").read()
    n_cases = sum(1 for node in ast.walk(ast.parse(src))
                  if isinstance(node, ast.Call) and getattr(node.func, "id", "") == "check")
    m2 = re.search(r"python tools/test_recommend\.py\s+#\s+(\d+)/(\d+)", txt)
    ck("README states the test-case count the source defines",
       [n_cases, n_cases], [int(x) for x in m2.groups()] if m2 else None)

    # --- and this script's own count, checked last so that it is the final row and the
    #     total it compares against is the total the run prints. "48/48" survived a whole
    #     review round because nothing read it back; this row is the read-back.
    total = len(RESULTS) + 1
    m = re.search(r"python tools/recheck\.py\s+#\s+(\d+)/(\d+)", txt)
    ck("README states this run's recheck count",
       "%d/%d" % (total, total), "%s/%s" % m.groups() if m else None)

    bad = [r for r in RESULTS if not r["ok"]]
    for r in RESULTS:
        if not r["ok"]:
            print("FAIL  %s\n        want %r\n        got  %r" % (r["name"], r["want"], r["got"]))
    print("%d/%d figures recomputed from out/" % (len(RESULTS) - len(bad), len(RESULTS)))
    if a.json:
        with open(a.json, "w", encoding="utf-8") as f:
            json.dump({"task": "POC-REC-001", "checks": RESULTS}, f, ensure_ascii=False, indent=1)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
