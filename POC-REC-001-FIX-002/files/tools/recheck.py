"""Check that every figure README.md quotes is the figure out/summary.json holds.

The DATA-003 review found two failures of exactly this kind: a table whose third column
was parsed but never compared, and a worked example that did not exist in the data. Both
were invisible because the numbers were typed by hand and nothing read them back.

So this script does not contain expected values. It derives each line from summary.json
in the same shape the README writes it, then asserts that line is present verbatim. A
stale or invented figure fails here instead of in review.

Figures are not the whole problem, though. The FIX-001 round corrected every number in
section 1 and left its opening sentence claiming that three positions produced a
statistically meaningful shortlist -- a claim the same page contradicted two paragraphs
later, and a claim no numeric check can catch. So there is a second kind of check here:
the `semantic:` block first computes what the data supports (whether any position
separates its own top rows by credible interval) and only then judges the prose, in the
branch that condition selects. Delete the corrected conclusion and the required-line
checks fail; restore the old claim and the banned-claim check fails; change a derived
figure and the line checks fail. No single fixed sentence is the arbiter.

Run: python tools/recheck.py [--json out.json] [--readme PATH]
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


def section_lead(text, heading="## 一、"):
    """The first non-empty line after a heading -- the position of a document's claim.

    Presence is not enough for a conclusion. A phrase duplicated in a changelog two
    screens later would satisfy a substring check while the section that a reader reads
    first says nothing, or says the opposite. So the conclusion is checked where it sits.
    """
    lines = text.splitlines()
    try:
        start = next(k for k, line in enumerate(lines) if line.startswith(heading))
    except StopIteration:
        return None
    for line in lines[start + 1:]:
        if line.strip():
            return line.strip()
    return None


def main():
    # ck_in() reads this global on every call, so pointing it elsewhere is enough to make
    # the whole script judge a different document without a second code path.
    global README

    ap = argparse.ArgumentParser()
    ap.add_argument("--json")
    ap.add_argument("--readme", default=README,
                    help="document to check; the negative tests point this at a mutated copy")
    a = ap.parse_args()

    README = os.path.abspath(a.readme)

    s = json.load(io.open(SUMMARY, encoding="utf-8"))
    txt = io.open(README, encoding="utf-8").read()

    # --- table 1: coverage, median sample, eligible count, leading band, then how many of
    #     the four TOP5-internal adjacent pairs have overlapping credible intervals, then
    #     the cut margin. The overlap column is the one that makes the opening claim
    #     checkable: "0 / 4" is a fact about the data, not a phrase about it.
    for i, pos in enumerate(R.POSITIONS, start=1):
        d = s["positions"][pos]
        ct = s["contrasts"][pos]
        pairs, overl = ct["top_internal_pairs"], ct["top_internal_ci_overlaps"]
        # two independent paths to the same count: the field build_out published, and a
        # recount from the top rows it published beside it. A wrong field cannot hide
        # behind a sentence that quotes it.
        recount = sum(1 for k in range(len(d["top"]) - 1)
                      if d["top"][k]["ci_lo"] <= d["top"][k + 1]["ci_hi"])
        ck("position %s: TOP5 overlap count matches its own rows" % pos, recount, overl)
        line = "| %d | %d | %d | %d | **%d** | %d / %d | %.2fpp |" % (
            i, d["heroes_with_a_cell"], d["median_cell_n"], d["counts"]["eligible"],
            ct["leading_band_size"], pairs - overl, pairs, abs(ct["cut_margin_pp"]))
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

    # --- semantic guard, part 1: what does this data actually support? The question is
    #     "does any position separate its own top rows", answered from the credible
    #     intervals, not from the 1pp display threshold. A pair is separated only when the
    #     upper row's lower bound clears the lower row's upper bound; a >=1pp gap is a
    #     print decision and is deliberately not used here.
    head = {}
    for pos in R.POSITIONS:
        t = s["positions"][pos]["top"]
        n_pairs = len(t) - 1
        n_ov = sum(1 for k in range(n_pairs) if t[k]["ci_lo"] <= t[k + 1]["ci_hi"])
        head[pos] = (n_pairs, n_ov)
    head_sep = [pos for pos in R.POSITIONS if head[pos][1] < head[pos][0]]
    ck("semantic: no position separates its own top rows by credible interval", [], head_sep)
    ck("semantic: every position calls its banding a display device, not a test",
       [False] * len(R.POSITIONS),
       [s["contrasts"][pos]["is_statistical_test"] for pos in R.POSITIONS])

    # --- semantic guard, part 2: the prose, judged in the branch the condition selects.
    #     These are the phrasings a reader would take as "these rows are statistically
    #     distinguishable". They are pinned at zero only while no head pair is separated;
    #     once the data separates one, the branch flips instead of the rule going stale.
    AFFIRMATIVE = ("有统计意义的短名单", "有统计意义的名单", "统计上可以区分",
                   "统计上可分", "能区分名次", "显著优于")
    if head_sep:
        ck("semantic: the data separates at least one head pair, so the README must say so",
           True, any(k in txt for k in AFFIRMATIVE))
    else:
        ck("semantic: README makes no affirmative head-separation claim",
           {}, {k: txt.count(k) for k in AFFIRMATIVE if txt.count(k)})

        # presence, not just absence, and *where* it is present: deleting the conclusion
        # must not be a way to pass, and neither must moving the words into a footnote.
        ck("semantic: section 1 opens with the corrected conclusion",
           "**五个位置都能给出满足证据门槛的候选集合，但没有一个位置的头部候选之间"
           "存在统计上站得住的区分。TOP5 是一组候选，不是一个次序。**",
           section_lead(txt))
        ck_in("semantic: the TOP5-as-a-set sentence survives",
              "**TOP5 的真实语义是一组候选，不是一个次序。**")
        npair = sum(v[0] for v in head.values())
        nov = sum(v[1] for v in head.values())
        ck_in("semantic: the TOP5-internal overlap count is quoted",
              "五个位置合计 %d 个 TOP5 内部相邻对，%d 对区间重叠" % (npair, nov))

        # the one pair that does not overlap, found rather than typed -- if the data ever
        # moves it, this check moves with it and the old sentence fails.
        odd = []
        for pos in R.POSITIONS:
            rows = [r for r in R.cell_rows(pos)
                    if r["tier_rank"] >= R.TIER_ORDER["moderate"]]
            rows.sort(key=lambda r: R._sort_key(r, "ci_lo"))
            for k in range(len(rows) - 1):
                if rows[k]["ci_lo"] > rows[k + 1]["ci_hi"]:
                    odd.append((pos, k + 1, rows[k], k + 2, rows[k + 1]))
        ck("semantic: exactly one adjacent pair in the whole eligible set does not overlap",
           1, len(odd))
        if len(odd) == 1:
            pos, ra, hi_row, rb, lo_row = odd[0]
            # the two numbers that make the pair non-overlapping: the upper row's lower
            # bound and the lower row's upper bound. Quoting each row's lower bound instead
            # would look like the same sentence and compare the wrong ends.
            ck_in("semantic: the one non-overlapping pair is named where it sits",
                  "唯一一对不重叠的是位置 %d 的第 %d、%d 名（`%s` %.4f vs `%s` %.4f）"
                  % (R.POSITIONS.index(pos) + 1, ra, rb, hi_row["name"], hi_row["ci_lo"],
                     lo_row["name"], lo_row["ci_hi"]))

        # the 3/4 case is the one a reader is most likely to get backwards: a display break
        # exists, and the intervals still overlap. Both halves are derived, so the sentence
        # cannot survive a data change that makes either half false.
        c3, c4 = s["contrasts"]["POSITION_3"], s["contrasts"]["POSITION_4"]
        ck("semantic: positions 3 and 4 both break after the first row",
           [1, 1], [c3["leading_band_size"], c4["leading_band_size"]])
        ck_in("semantic: the 3/4 break is called a display break, with both halves derived",
              "位置 3、4 的首档行数是 %d，第 1 名与第 2 名之间确实有一个 ≥%gpp 的断点"
              "（%.2fpp、%.2fpp）；但这两处的相邻可信区间仍然重叠——位置 3 是 %d/%d 对重叠，"
              "位置 4 是 %d/%d 对。"
              % (c3["leading_band_size"], c3["display_threshold_pp"],
                 c3["adjacent_gaps_pp"][0], c4["adjacent_gaps_pp"][0],
                 c3["adjacent_ci_overlaps"], c3["adjacent_pairs"],
                 c4["adjacent_ci_overlaps"], c4["adjacent_pairs"]))

        # what the data can and cannot answer, as ranges derived from out/ -- the previous
        # "2.3-6.8pp" was the low end of one definition and the high end of another, so no
        # single recomputation could ever agree with it.
        pt = [(s["positions"][p]["top"][0]["shrunk"] - s["positions"][p]["median_shrunk"]) * 100
              for p in R.POSITIONS]
        lb = [(s["positions"][p]["top"][0]["ci_lo"] - s["positions"][p]["median_shrunk"]) * 100
              for p in R.POSITIONS]
        ck("semantic: the lower-bound gap to the position median is positive everywhere",
           True, min(lb) > 0)
        ck_in("semantic: the gap-to-median range is quoted with its conservative version",
              "第 1 名的收缩胜率比该位置中位英雄高 %.1f–%.1fpp；改用区间下界比，仍然高 "
              "%.1f–%.1fpp，五个位置全为正。"
              % (min(pt), max(pt), min(lb), max(lb)))
        t13 = [(s["positions"][p]["top"][0]["shrunk"] - s["positions"][p]["top"][2]["shrunk"]) * 100
               for p in R.POSITIONS]
        ov13 = all(s["positions"][p]["top"][0]["ci_lo"] <= s["positions"][p]["top"][2]["ci_hi"]
                   for p in R.POSITIONS)
        ck("semantic: the first and third rows' intervals overlap at every position", True, ov13)
        ck_in("semantic: the 1st-vs-3rd answer is quoted with its range",
              "点估计差 %.1f–%.1fpp，两个区间却互相覆盖" % (min(t13), max(t13)))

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
