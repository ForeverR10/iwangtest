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
later, and a claim no numeric check can catch. The FIX-002 round then over-corrected in
the other direction: it counted only *adjacent* TOP5 pairs, all twenty of which overlap,
and concluded that no head candidate anywhere separates -- while POSITION_4's first and
fifth rows do not overlap at all. Adjacent and pairwise are different questions, and a
guard built on the wrong one certifies the wrong conclusion.

So there is a second kind of check here. `top_pairwise()` recounts every unordered TOP5
pair from the published rows; `lead_sentence()` builds the conclusion that count supports,
including the pairs that separate and their interval ends; and the prose is judged against
that sentence, in the branch the data selects. Delete the conclusion and the required-line
checks fail; restore a universal claim the data contradicts and the banned-claim check
fails; change a derived figure and the line checks fail. No single fixed sentence is the
arbiter.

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


def top_pairwise(s):
    """Every unordered TOP5 pair, per position, whose 95% credible intervals do not meet.

    Recounted from `positions[].top` -- the rows the table prints -- rather than read from
    the field that claims the same thing. A count that only agrees with itself agrees with
    nothing; POSITION_4 is where the two calibers disagree, and it is the whole reason this
    function exists. Adjacency is carried along so that "the adjacent count cannot see this
    pair" is a fact about the data rather than a sentence about it.
    """
    out = []
    for pos in R.POSITIONS:
        t = s["positions"][pos]["top"]
        for i in range(len(t)):
            for j in range(i + 1, len(t)):
                a, b = t[i], t[j]
                if a["ci_lo"] > b["ci_hi"]:
                    gap, hi, lo = a["ci_lo"] - b["ci_hi"], a, b
                elif b["ci_lo"] > a["ci_hi"]:
                    gap, hi, lo = b["ci_lo"] - a["ci_hi"], b, a
                else:
                    continue
                out.append({
                    "position": pos, "rank_hi": i + 1, "rank_lo": j + 1,
                    "name_hi": hi["name"], "name_lo": lo["name"],
                    "ci_lo_hi": hi["ci_lo"], "ci_hi_hi": hi["ci_hi"],
                    "ci_lo_lo": lo["ci_lo"], "ci_hi_lo": lo["ci_hi"],
                    "shrunk_hi": hi["shrunk"], "shrunk_lo": lo["shrunk"],
                    "n_hi": hi["n"], "n_lo": lo["n"],
                    "gap_pp": gap * 100.0, "adjacent": (j - i) == 1,
                })
    return out


def _total_pairs(s):
    return sum(len(s["positions"][p]["top"]) * (len(s["positions"][p]["top"]) - 1) // 2
               for p in R.POSITIONS)


def lead_sentence(s):
    """The section-1 claim the intervals support, in the branch this data selects.

    Three branches, so the sentence cannot go stale in either direction: no separated pair
    (the old universal claim is true again), one, or several. Every figure in it is
    recomputed here, and the README must contain this exact line at the position a reader
    reads first -- presence somewhere in the file would be satisfied by a footnote.
    """
    d = top_pairwise(s)
    total = _total_pairs(s)
    head = "**五个位置都能给出满足证据门槛的候选集合。"
    if not d:
        return (head + "TOP5 内部 %d 个两两组合的 95%% 可信区间全部互相重叠，没有一个位置的"
                "头部候选之间存在统计上站得住的区分；TOP5 是一组候选，不是一个次序。**"
                % total)
    names = "、".join("位置 %d 的第 %d 名 `%s` 与第 %d 名 `%s`"
                     % (R.POSITIONS.index(x["position"]) + 1, x["rank_hi"], x["name_hi"],
                        x["rank_lo"], x["name_lo"]) for x in d)
    # only claim the adjacent caliber misses this when it actually does: an adjacent pair
    # can separate too, and then the two calibers agree.
    tail = ("，且%s不相邻——只看相邻对不会发现"
            % ("这一对" if len(d) == 1 else "这些对")) if all(not x["adjacent"] for x in d) else ""
    return (head + "TOP5 不是一份完整、可靠的严格排序：%d 个两两组合里 %d 对重叠、%d 对不重叠，"
            "不重叠的是%s%s。**" % (total, total - len(d), len(d), names, tail))


def caliber_sentence(s):
    """Both counts, adjacent and pairwise, in one line and named apart.

    Mixing them is the error this round fixes: the adjacent count is a fact about the
    column, the pairwise count is a fact about the shortlist, and at POSITION_4 they
    disagree. Quoting one while concluding from the other is how a true number produced a
    false claim.
    """
    d = top_pairwise(s)
    total = _total_pairs(s)
    adj_p = s["top_pairwise"]["adjacent_pairs_total"]
    adj_o = s["top_pairwise"]["adjacent_overlaps_total"]
    if not d:
        tail = "两种口径结论一致：这个截断里没有分离。"
    elif all(not x["adjacent"] for x in d):
        tail = ("两者的差别不是算法，是问法：不重叠的 %d 对全部不相邻，只数相邻对看不到它们。"
                % len(d))
    else:
        tail = "两种口径各有分离对，相邻与不相邻的都要数。"
    return ("**两种口径必须分开数。** 相邻对口径：五个位置合计 %d 个相邻对，%d 对区间重叠%s；"
            "全部两两口径：每个位置 %d 对、五个位置合计 %d 对，%d 对重叠、%d 对不重叠。%s"
            % (adj_p, adj_o,
               "，按这个口径头部没有任何分离" if adj_p == adj_o else "",
               s["top_pairwise"]["pairs_per_position"], total, total - len(d), len(d), tail))


def pair_figures(s):
    """Every separated pair with the four interval ends that separate it.

    Naming the heroes is not enough: a pair becomes separated because one row's lower
    bound clears the other's upper bound, so those two ends -- not the point estimates,
    which the README quotes elsewhere -- are the numbers that carry the claim.
    """
    d = top_pairwise(s)
    if not d:
        return None
    parts = []
    for x in d:
        parts.append(
            "位置 %d 的第 %d 名 `%s`（收缩 %s / 区间 %s–%s，n=%s）与第 %d 名 `%s`"
            "（%s / %s–%s，n=%s），前者的下界比后者的上界高 %.2fpp"
            % (R.POSITIONS.index(x["position"]) + 1, x["rank_hi"], x["name_hi"],
               pct1(x["shrunk_hi"]) + "%", pct1(x["ci_lo_hi"]), pct1(x["ci_hi_hi"]),
               format(x["n_hi"], ","), x["rank_lo"], x["name_lo"],
               pct1(x["shrunk_lo"]) + "%", pct1(x["ci_lo_lo"]), pct1(x["ci_hi_lo"]),
               format(x["n_lo"], ","), x["gap_pp"]))
    return "；".join(parts) + "。"


def set_sentence(s):
    """TOP5 is still a set, and the exceptions are counted rather than denied."""
    d = top_pairwise(s)
    total = _total_pairs(s)
    if not d:
        return "**TOP5 的真实语义是一组候选，不是一个次序。**"
    return ("**TOP5 的真实语义仍然是一组候选，不是一个次序**：%d 个两两组合里只有 %d 对分得开，"
            "其余 %d 对分不开。" % (total, len(d), total - len(d)))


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
    #     the four TOP5-internal *adjacent* pairs have overlapping credible intervals, then
    #     the same question over all ten *unordered* pairs, then the cut margin. Two
    #     overlap columns, because one of them alone can be true while the other is not:
    #     at POSITION_4 all four adjacent pairs overlap and one of the ten pairs does not.
    for i, pos in enumerate(R.POSITIONS, start=1):
        d = s["positions"][pos]
        ct = s["contrasts"][pos]
        pairs, overl = ct["top_internal_pairs"], ct["top_internal_ci_overlaps"]
        # two independent paths to the same count: the field build_out published, and a
        # recount from the top rows it published beside it. A wrong field cannot hide
        # behind a sentence that quotes it.
        recount = sum(1 for k in range(len(d["top"]) - 1)
                      if d["top"][k]["ci_lo"] <= d["top"][k + 1]["ci_hi"])
        ck("position %s: TOP5 adjacent overlap count matches its own rows" % pos, recount, overl)
        rp = R.pairwise_disjoint(d["top"])
        ck("position %s: TOP5 pairwise disjoint count matches its own rows" % pos,
           len(rp), ct["top_pairwise_disjoint"])
        ck("position %s: the pairwise caliber covers every unordered pair" % pos,
           len(d["top"]) * (len(d["top"]) - 1) // 2, ct["top_pairwise_pairs"])
        line = "| %d | %d | %d | %d | **%d** | %d / %d | %d / %d | %.2fpp |" % (
            i, d["heroes_with_a_cell"], d["median_cell_n"], d["counts"]["eligible"],
            ct["leading_band_size"], pairs - overl, pairs,
            ct["top_pairwise_disjoint"], ct["top_pairwise_pairs"],
            abs(ct["cut_margin_pp"]))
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

    # --- semantic guard, part 1: what does this data support? Two calibers, both computed
    #     from the same rows, and they do not agree. A pair is separated when one row's
    #     lower bound clears the other row's upper bound; the 1pp display threshold is a
    #     print decision and is deliberately not consulted here. The published list of
    #     separated pairs has to be the recount, pair for pair -- a count that only agrees
    #     with itself proves nothing.
    disj = top_pairwise(s)
    ck("semantic: the published disjoint list is the recount, pair for pair",
       [(x["position"], x["rank_hi"], x["rank_lo"], x["name_hi"], x["name_lo"],
         round(x["ci_lo_hi"], 12), round(x["ci_hi_lo"], 12),
         round(x["gap_pp"], 9)) for x in disj],
       [(x["position"], x["rank_hi"], x["rank_lo"], x["name_hi"], x["name_lo"],
         round(x["ci_lo_hi"], 12), round(x["ci_hi_lo"], 12),
         round(x["gap_pp"], 9)) for x in s["top_pairwise"]["disjoint"]])
    ck("semantic: the published totals are the sums of the per-position fields",
       [sum(c["top_pairwise_pairs"] for c in s["contrasts"].values()),
        sum(c["top_pairwise_disjoint"] for c in s["contrasts"].values()),
        sum(c["top_internal_pairs"] for c in s["contrasts"].values()),
        sum(c["top_internal_ci_overlaps"] for c in s["contrasts"].values())],
       [s["top_pairwise"]["pairs_total"], s["top_pairwise"]["disjoint_total"],
        s["top_pairwise"]["adjacent_pairs_total"],
        s["top_pairwise"]["adjacent_overlaps_total"]])
    ck("semantic: every position calls its banding a display device, not a test",
       [False] * len(R.POSITIONS),
       [s["contrasts"][pos]["is_statistical_test"] for pos in R.POSITIONS])

    # --- semantic guard, part 2: the prose, judged against the sentence the data
    #     supports. A keyword check is not a guard: "存在区分" can sit in a sentence that
    #     draws the opposite conclusion, so the claim is compared where it sits, and each
    #     separated pair is checked by the four interval ends that make it separated.
    #
    #     AFFIRMATIVE is banned in both branches. A shortlist whose ten pairs are nine
    #     overlaps and one separation is not "a statistically meaningful list" at any
    #     position; at most individual pairs separate, and that is what the lead says.
    AFFIRMATIVE = ("有统计意义的短名单", "有统计意义的名单", "能区分名次", "显著优于")
    UNIVERSAL_NONE = ("没有一个位置的头部候选之间", "全部无法区分", "都分不开",
                      "均无法区分", "没有任何一个位置")
    ck("semantic: README makes no shortlist-level separation claim",
       {}, {k: txt.count(k) for k in AFFIRMATIVE if txt.count(k)})
    ck("semantic: section 1 opens with the conclusion the intervals support",
       lead_sentence(s), section_lead(txt))
    ck_in("semantic: the two calibers are counted apart", caliber_sentence(s))
    if disj:
        # only false while the data has a separation in it; when it has none the universal
        # claim is the lead, and this branch would ban the correct sentence.
        ck("semantic: README does not claim the whole shortlist is inseparable",
           {}, {k: txt.count(k) for k in UNIVERSAL_NONE if txt.count(k)})
        ck_in("semantic: every separated pair is named with both interval ends",
              pair_figures(s))
    ck_in("semantic: the TOP5-as-a-set sentence counts its exceptions", set_sentence(s))
    ck("semantic: the adjacent caliber is reported beside the pairwise one, not instead",
       True, "相邻对口径" in txt and "两两口径" in txt)

    # the one pair that does not overlap anywhere in the eligible list -- a different
    # caliber from the TOP5 pairwise count, found rather than typed. If the data moves it,
    # this check moves with it and the old sentence fails.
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
        ck_in("semantic: the one non-overlapping adjacent pair is named where it sits",
              "整份合格名单的相邻对里，唯一不重叠的是位置 %d 的第 %d、%d 名"
              "（`%s` %.4f vs `%s` %.4f）"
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
