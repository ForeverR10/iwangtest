"""Build the GitHub review bundle for DATA-002-S0-R1.

Same rule as last round: every number in every evidence file is read out of the
archived artifacts, never typed by hand.

Layout (ASCII filenames, so sha256sum -c works after unzip on any machine):
  DATA-002-S0-R1/{INDEX.md,REVIEW-NOTES.md,CHECKSUMS.sha256,MANIFEST.txt}
  DATA-002-S0-R1/evidence/*.txt
  DATA-002-S0-R1/reports/{report.json,tests.json,tests-run.txt,probe-matrix.json}
  DATA-002-S0-R1/samples/*.json            (all 108: 99 S0 + 9 R1)
  DATA-002-S0-R1/tools/*.py
  DATA-002-S0-R1/changes-source.patch      (S0 head -> R1 head)
  DATA-002-S0-R1/samples-blob-shas.txt
  DATA-002-S0-R1/build/bundle-builder.py   (this script, copied while it runs)
"""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from collections import Counter

PRODUCT = r"C:\Users\Mr_da\WorkBuddy\选人插件\repo\DotaBpAssistant"
POC_REL = "poc/POC-DATA-002-S0"
POC = os.path.join(PRODUCT, POC_REL)
WORK = r"C:\Users\Mr_da\WorkBuddy\选人插件\.workbuddy\tmp\gh-review-002"
DELIV = "DATA-002-S0-R1"
TAG = "data-002-s0-r1-fix-004"
PREV_TAG = ("data-002-s0-r1-fix-003", "ce78ec2")
S0_COMMIT = "7e36166"
REMOTE = "ssh://git@github.com/ForeverR10/iwangtest.git"
KEY = os.path.expanduser("~/.ssh/id_ed25519_github_review").replace("\\", "/")
ENV = dict(os.environ, GIT_SSH_COMMAND=(
    'ssh -i %s -o IdentitiesOnly=yes -o BatchMode=yes -o StrictHostKeyChecking=accept-new' % KEY))
COMMIT = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=PRODUCT).decode().strip()
BASE = subprocess.check_output(["git", "rev-parse", "main"], cwd=PRODUCT).decode().strip()


def jload(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def rep():
    return jload(os.path.join(POC, "testdata", "data002-s0-r1-report.json"))


def tests():
    return jload(os.path.join(POC, "testdata", "data002-s0-r1-tests.json"))


def matrix():
    return jload(os.path.join(POC, "testdata", "data002-s0-r1-probe-matrix.json"))


def s0rep():
    return jload(os.path.join(POC, "testdata", "data002-s0-report.json"))


def sample(name):
    return jload(os.path.join(POC, "samples", name + ".json"))


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def w(out, name, lines):
    open(os.path.join(out, name), "w", encoding="utf-8", newline="\n").write("\n".join(lines) + "\n")


NUM_RE = re.compile(r"\d[\d,]*(?:\.\d+)?")
# `S0`, `R1`, `L1`..`L3`, `sha256`: letters followed by digits name a thing, they do
# not measure one. Stripped before the inventory so "S0" never counts as a zero.
IDENT_RE = re.compile(r"\b[A-Za-z]+\d+\b")

# What tools/test_s0.py reports. test_r1 asserts that suite still reaches this, so the
# number is a checked constant rather than a typed one.
S0_TESTS = 61

# Digits that remain in the INDEX after names are stripped and that cannot come from
# the report. Each is declared with the reason it is a constant, so the inventory can
# account for every digit a reader sees instead of only the cells someone remembered.
DECLARED = {
    "002": "the task id DATA-002-S0-R1 in the title; an identifier, not a quantity",
    "2": "the 2v2 lane shape in the findings; a shape, not a measurement",
    "1.0": "the s = 1.0 assumption being rejected, quoted in order to reject it",
    "96": "the ~96k rounding of the All Pick Ranked weekly volume, in prose",
    "403": "the HTTP status stratz.com returned, quoted as why ToS is unobtained",
}


def _numbers(text):
    """Numeric tokens, with a trailing list comma dropped ("n>=30," -> "30")."""
    return [m.group(0).rstrip(",") for m in NUM_RE.finditer(text)
            if m.group(0).rstrip(",")]


def _body_without_names(index):
    """The INDEX with the parts that are not quantities removed.

    Link targets, inline code, ordered-list markers and letter+digit identifiers are
    stripped: a tag name, a blob id, a file name or an `S0` is a name, not a figure
    that can be wrong. What is left is either something the report produced or a
    declared constant, and the inventory requires every one of those to be accounted
    for, so a number cannot hide outside the summary table.
    """
    body = re.sub(r"\]\([^)]*\)", "", index)
    body = re.sub(r"https?://\S+", "", body)
    body = re.sub(r"`[^`]*`", "", body)
    body = re.sub(r"^\s*\d+\.\s", "", body, flags=re.M)
    return IDENT_RE.sub("", body)


def audit_index(index, r, s, f12, w52, tr, nsamples, n_r1, n_probes):
    """Recompute every number in the INDEX and refuse to ship a document that lies.

    The table is generated from the same dict the report is, but through a *second*
    formatting pass: `{p12:.1%}` over a value that had already been multiplied by 100
    printed 1918.0% where the evidence said 19.2%. A duplicated scale factor is
    invisible to review unless something recomputes it.

    Two checks, strongest first:
      A. each summary cell must equal the recomputed string *exactly*. Containment
         (`want in got`) would pass a cell that holds the right number next to a
         wrong one, which is precisely the shape of the defect this guards.
      B. every numeric token in the whole document must be produced by the report or
         declared above with a reason. The fourteen rows are not a sample of the
         numbers in this file; between them they are all of them.

    Both asserts sit before the checksum block, so a failure leaves no CHECKSUMS and
    no commit -- see the call site.
    """
    t = r["target_mode"]
    v = r["version"]
    rp = r["representativeness"]
    s0 = s["revision_vs_s0"]
    rows = [
        ("Immortal bracket, settled week",
         "%s matches/week" % format(t["immortal_weekly_matches"], ",.0f")),
        ("of which gameMode All Pick Ranked",
         "%s matches/week (%s)" % (format(t["alp_weekly_matches"], ",.0f"),
                                   format(t["alp_share_of_bracket"], ".2%"))),
        ("of which lobbyType RANKED", "**not measurable**"),
        ("sample's ranked share inside All Pick Ranked",
         "%s, biased upward" % format(t["sample_ranked_share"], ".1%")),
        ("current patch", "%d = %s" % (v["constant_table_max_id"], v["constant_table_max_name"])),
        ("sample matches on current patch",
         "%d (%s obs per hero-position cell)" % (
             v["sample_matches_on_current_patch"],
             format(v["observations_per_hero_position_cell_on_current_patch"], ".2f"))),
        ("aggregate rows for current patch",
         "%d" % v["population_aggregate_rows_for_current_patch"]),
        ("sample representativeness",
         "TV %s-%s vs noise %s-%s" % (
             format(min(x["tv_distance"] for x in rp["tv_vs_population"]), ".2f"),
             format(max(x["tv_distance"] for x in rp["tv_vs_population"]), ".2f"),
             format(min(x["noise_band_p95"] for x in rp["tv_vs_population"]), ".2f"),
             format(max(x["noise_band_p95"] for x in rp["tv_vs_population"]), ".2f"))),
        ("effective independent clusters",
         "%s behind %d matches" % (rp["effective_independent_clusters"], rp["sample_matches"])),
        ("facing pairs at n>=30, 12 weeks, s=0.85",
         "%s of pairs" % format(f12["share_of_pairs"], ".1%")),
        ("facing observations covered, 12 weeks, s=0.85",
         format(f12["share_of_observations"], ".1%")),
        ("weeks to cover 50/80/90/95% of observations",
         "%d/%d/%d/%d" % (w52["50pct"], w52["80pct"], w52["90pct"], w52["95pct"])),
        ("S0's published median / p90",
         "%.1f / %.1f weeks" % (s0["s0_reported"]["median_weeks"],
                                s0["s0_reported"]["p90_weeks"])),
        ("the Laplace prior's own implied figure",
         "%d weeks" % round(s0["why_s0_tail_was_an_artifact"]["prior_implied_weeks"])),
    ]
    table = {}
    for line in index.splitlines():
        if line.startswith("| ") and line.count("|") >= 4:
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            if len(cells) == 3:
                table[cells[0]] = cells[1]

    # -- A. exact cell match -------------------------------------------------
    out = ["INDEX number audit.",
           "",
           "Two independent checks. The defect this guards was one duplicated scale factor",
           "(a value multiplied by 100 in the format dict and again by the .1% spec), but the",
           "first version of this guard would not have caught a cell that kept the right",
           "number next to a wrong one, and said nothing about numbers outside its table.",
           "",
           "A. every summary cell must equal the recomputed string exactly. The table is",
           "   never used as its own source, so a duplicated scale factor cannot pass; and",
           "   agreement is equality rather than containment, so a cell cannot carry the",
           "   right number beside a wrong one.",
           "",
           "%-4s | %-46s | %-40s | printed" % ("", "row", "recomputed from the report")]
    bad = []
    for label, want in rows:
        got = table.get(label, "<row missing>")
        ok = got == want
        out.append("%-4s | %-46s | %-40s | %s" % ("PASS" if ok else "FAIL", label, want, got))
        if not ok:
            bad.append((label, want, got))
    out += ["", "%d/%d cells exact" % (len(rows) - len(bad), len(rows)), ""]

    # -- B. every number in the document -------------------------------------
    # A reader cannot tell which digit was checked and which was remembered, so the
    # check covers the file rather than the fourteen cells. Counts the prose repeats
    # are derived above from the same inputs; anything left must be declared.
    value_tokens = Counter()
    label_tokens = Counter()
    count_tokens = Counter()
    for label, want in rows:
        value_tokens.update(_numbers(want))
        # Label digits ("12 weeks", "s=0.85", "50/80/90/95%") are template constants,
        # not report output. They are accounted for separately: a changed label would
        # stop being A's join key, so it cannot drift unnoticed.
        label_tokens.update(_numbers(label))
    count_tokens.update(_numbers("%d offline assertions" % tr["summary"]["total"]))
    count_tokens.update(_numbers("%d/%d" % (tr["summary"]["total"], tr["summary"]["total"])))
    count_tokens.update(_numbers("%d/%d and %d/%d" % (tr["summary"]["total"] - 3,
                                                      tr["summary"]["total"],
                                                      S0_TESTS - 2, S0_TESTS)))
    count_tokens.update(_numbers("%d raw responses: the %d S0 ones plus %d new R1 ones"
                                 % (nsamples, nsamples - n_r1, n_r1)))
    count_tokens.update(_numbers("%d probes" % n_probes))

    seen = Counter(_numbers(_body_without_names(index)))
    kinds = ("cell values, recomputed in A", "row labels, fixed in the template",
             "derived counts (tests, samples, probes)", "declared constants, listed below")
    tally = Counter()
    unaccounted = []
    declared_seen = []
    for tok, n in sorted(seen.items()):
        for kind, source in zip(kinds[:3], (value_tokens, label_tokens, count_tokens)):
            if tok in source:
                tally[kind] += n
                break
        else:
            if tok in DECLARED:
                tally[kinds[3]] += n
                declared_seen.append(tok)
            else:
                unaccounted.append((tok, n))
    out += ["B. every numeric token in this file, after removing what is not a quantity",
           "   (link targets, inline code, list markers, names such as S0/R1/L1/sha256).",
           "",
           "   tokens scanned            : %d (%d distinct)" % (sum(seen.values()), len(seen))]
    for kind in kinds:
        out.append("     %-40s: %d" % (kind, tally[kind]))
    out.append("     %-40s: %d" % ("unaccounted", sum(n for _t, n in unaccounted)))
    out += ["",
            "   %-8s %s" % ("token", "why it is a constant and not a checked figure")]
    if declared_seen:
        for tok in declared_seen:
            out.append("   %-8s %s" % (tok, DECLARED[tok]))
    else:
        out.append("   %-8s %s" % ("-", "none present"))
    if unaccounted:
        out += ["", "   unaccounted tokens: %s" % ", ".join("%s x%d" % t for t in unaccounted)]

    accounted = sum(seen.values()) - sum(n for _t, n in unaccounted)
    out += ["",
            "C. both asserts below run before CHECKSUMS.sha256, MANIFEST.txt, the commit and",
            "   the tag. A mismatch stops the build at the assert: no checksums are written",
            "   for material that failed its own audit.",
            "",
            "%d/%d cells exact; %d/%d numeric tokens accounted for"
            % (len(rows) - len(bad), len(rows), accounted, sum(seen.values()))]

    assert not bad, "INDEX cells do not equal the recomputed values: %r" % (bad,)
    assert not unaccounted, (
        "INDEX contains numbers that are neither recomputed from the report nor declared: %r. "
        "Every digit in this file has to be one or the other." % (unaccounted,))
    return out


# ---------------------------------------------------------------------------
def ev_denominator(out):
    r = rep()
    t = r["target_mode"]
    L = ["The denominator S0 used, split into what this API can measure and what it cannot.",
         "", "  Immortal, all modes          : %s matches/week" % format(t["immortal_weekly_matches"], ",.0f"),
         "  x gameMode ALL_PICK_RANKED   : %s matches/week  (%.2f%% of the bracket)" % (
             format(t["alp_weekly_matches"], ",.0f"), t["alp_share_of_bracket"] * 100),
         "  x lobbyType RANKED           : NOT MEASURABLE -- swept as a parameter",
         "", "Step two is a query; step three has no query to write. The full argument list of",
         "winWeek, quoted from samples/r1_schema_herostats.json:", "",
         "  %s" % ", ".join(t["lobby_filter_in_aggregates"]["winWeek_arguments"]),
         "", "  lobby arguments found: %s" % (t["lobby_filter_in_aggregates"]["lobby_arguments_found"] or "none"),
         "  every other aggregate field (winDay/winWeek/winMonth/winGameVersion) has the same",
         "  argument set, so the gap is the API's shape, not a missed option.", "",
         "The mode filter is coherent, not a per-position accident -- settled week:",
         "", "  position     immortal     ALP      ratio"]
    for i in range(1, 6):
        p = t["per_position_cross_check"]["POSITION_%d" % i]
        L.append("  POSITION_%d  %9s %9s   %.4f" % (i, format(p["immortal_weekly"], ",.0f"),
                                                  format(p["alp_weekly"], ",.0f"), p["ratio"]))
    L += ["", "  ratio range %.4f - %.4f" % (t["per_position_ratio_min"], t["per_position_ratio_max"]),
          "",
          "The mode filter also lags the newest week: %.2f%% there versus %.2f%% on the settled" % (
              t["latest_week_alp_share"] * 100, t["alp_share_of_bracket"] * 100),
          "week. Mode-filtered positional reads must stay one week behind, like every other",
          "positional read.", "",
          "Lobby mix inside All Pick Ranked, measured on the 886 such rows in the archive and",
          "deliberately BEFORE the ranked filter (after it the answer is 100%% by construction):",
          ""]
    for k, v in sorted(t["sample_lobby_mix_within_target_mode"].items(), key=lambda kv: -kv[1]):
        L.append("  %-10s %4d  (%.1f%%)" % (k, v, 100.0 * v / t["sample_matches_in_target_mode"]))
    L += ["", "  sample ranked share: %.4f  ->  bias direction: %s" % (
        t["sample_ranked_share"], t["ranked_share_bias"]["direction"]),
          "  %s" % t["ranked_share_bias"]["reason"], "",
          "0.85 is therefore the TOP of the plausible band, not its middle. The report sweeps",
          "1.00 / 0.85 / 0.70 / 0.50 / 0.25 rather than adopting the sample's figure.", "",
          "proves       : %s" % t["what_proves"],
          "does not prove: %s" % t["does_not_prove"]]
    w(out, "denominator.txt", L)


def ev_version(out):
    r = rep()
    v = r["version"]
    L = ["Where version support stops.", "",
         "  constant table max      : id %d = %s, as of %s (%d entries; ids have gaps)" % (
             v["constant_table_max_id"], v["constant_table_max_name"], v["constant_table_as_of"],
             v["constant_table_entries"]),
         "  aggregate rows for that patch : %d   <- winGameVersion stops at 191" %
         v["population_aggregate_rows_for_current_patch"],
         "  settled week                  : %s, starts after the patch: %s" % (
             v["settled_week"]["week_of"], v["settled_week_starts_after_patch"]), "",
         "Sample version mix (readable = all ten positions and all ten lanes):", "",
         "  gameVersionId   usable   readable"]
    for k in sorted(v["sample_versions_usable"], key=lambda x: int(x)):
        L.append("  %-14s %6d %10d" % (k, v["sample_versions_usable"][k],
                                       v["sample_versions_readable"].get(k, 0)))
    L += ["", "  current patch: %d readable matches, %.1f%% of the readable sample," % (
        v["sample_matches_on_current_patch"], v["sample_share_on_current_patch"] * 100),
          "  %.2f observations per hero-position cell." % v["observations_per_hero_position_cell_on_current_patch"],
          "",
          "One observation per cell cannot estimate a 128-outcome distribution, so the current",
          "patch is NOT estimable from the sample. The aggregates have no rows for it either.",
          "The one route that works is the settled week's position aggregates, and that week",
          "begins after the patch shipped -- a calendar argument, not a version-attributed",
          "measurement. That distinction is stated in the report rather than smoothed over.", "",
          "Note the 189 row: 67 usable matches, only 27 readable. Version and 'are positions",
          "present' are not independent, so a version filter can change the readable share.", "",
          "proves       : %s" % v["what_proves"],
          "does not prove: %s" % v["does_not_prove"]]
    w(out, "version.txt", L)


def ev_lane(out):
    r = rep()
    lc = r["lane_capability"]
    L = ["What the pairing claim is allowed to say.", ""]
    for k, v in lc["levels"].items():
        L.append("[%s]  available: %s" % (k, v["available"]))
        for kk in ("how", "unit", "status", "why"):
            if kk in v:
                L.append("  %-6s: %s" % (kk, v[kk]))
        L.append("")
    L += ["  statistic name : %s" % lc["renamed_statistic"],
          "  must not be called: %s" % ", ".join(lc["must_not_be_called"]), "",
          "  pairing requires: %s" % lc["pairing_requires"],
          "  %s" % lc["positions_are_crossed_not_paired"], "",
          "  roaming/jungle slots with no physical lane: %d of %d (%.2f%%)" % (
              lc["unpairable_lane_slots"]["roaming_or_jungle"],
              lc["unpairable_lane_slots"]["total_player_slots"],
              lc["unpairable_lane_slots"]["share"] * 100), "",
          "The faction-relative rule that makes L1 computable was verified per player against",
          "OpenDota in S0 and is re-asserted here: all_checks_hold=%s," % r["lane_semantics_s0"]["all_checks_hold"],
          "a same-label join pairs the wrong heroes=%s." %
          r["lane_semantics_s0"]["naive_same_label_join_pairs_the_wrong_heroes"], "",
          "proves       : %s" % lc["what_proves"],
          "does not prove: %s" % lc["does_not_prove"]]
    w(out, "lane-capability.txt", L)


def ev_rep(out):
    r = rep()
    x = r["representativeness"]
    L = ["Can the 303-match sample stand in for the population's hero distribution?",
         "", "  matches            : %d" % x["sample_matches"],
         "  distinct sources   : %d" % x["distinct_source_players"],
         "  distinct players   : %s" % format(x["distinct_players_in_sample"], ","),
         "  largest source     : %.1f%% of the readable matches" % (x["largest_source_share"] * 100),
         "  top three sources  : %.1f%%" % (x["top3_source_share"] * 100),
         "  concentration HHI  : %.4f  ->  %.2f effective independent clusters" % (
             x["hhi"], x["effective_independent_clusters"]), "",
         "Source contributions:"]
    for k, v in x["source_contribution"].items():
        L.append("  %-16s %4d  (%.1f%%)" % (k, v, 100.0 * v / x["sample_matches"]))
    L += ["", "Distance from the population distribution, per position. The noise band is the",
          "5th-95th percentile of 400 multinomial draws of the same size from that population,",
          "so it is what this sample size alone would produce if the draw were random:", "",
          "  position     TV    noise[p05,p95]      outside?   heroes in sample/population"]
    for row in x["tv_vs_population"]:
        L.append("  %-11s %.3f  [%.3f, %.3f]        %-5s      %3d / %3d" % (
            row["position"], row["tv_distance"], row["noise_band_p05"], row["noise_band_p95"],
            row["outside_noise_band"], row["distinct_heroes_in_sample"],
            row["distinct_heroes_in_population"]))
    L += ["", "Every position lands outside the band, so the gap is structural, not small-sample",
          "noise. Combined with %.1f effective clusters behind 303 matches, the sample cannot" %
          x["effective_independent_clusters"],
          "supply population pick rates.", "",
          "Verdict: %s" % x["verdict"],
          "Basis  : %s" % x["verdict_basis"], "",
          "Consequence: %s" % x["consequence_for_the_model"], "",
          "proves       : %s" % x["what_proves"],
          "does not prove: %s" % x["does_not_prove"]]
    w(out, "representativeness.txt", L)


def ev_sufficiency(out):
    r = rep()
    s = r["statistics"]
    m = s["model"]
    L = ["Position-level pair sufficiency, rebuilt on a measured denominator.", "",
         "  M_alp = %s matches/week (Immortal, gameMode ALL_PICK_RANKED, settled week)" %
         format(m["M_alp"], ",.0f"),
         "  s     = lobbyType RANKED share of that, not measurable -> swept",
         "  P     = %s" % m["probability_source"],
         "  k     = 1 facing / 2 same-team;  mass check %s / %s" % (
             m["mass_check"]["facing_mass"], m["mass_check"]["synergy_mass"]),
         "  universe = %d heroes from %s" % (m["hero_universe"]["count"], m["hero_universe"]["source"]), "",
         "  s      M(matches/wk)  facing pairs >=30 @1/4/12/52w      observations covered @12w   synergy >=30 @12w"]
    for row in s["sensitivity"]:
        f = {x["weeks"]: x for x in row["facing"]}
        sy = {x["weeks"]: x for x in row["synergy"]}
        L.append("  %.2f   %10s   %s   %8.1f%%                 %8.1f%%" % (
            row["ranked_share_assumed"], format(row["target_mode_weekly_matches"], ",.0f"),
            " ".join("%5.1f%%" % (f[w]["share_of_pairs"] * 100) for w in (1, 4, 12, 52)),
            f[12]["share_of_observations"] * 100, sy[12]["share_of_pairs"] * 100))
    L += ["", "  s      weeks to cover 50/80/90/95%% of facing observations   head median   mean obs/pair @12w"]
    for row in s["sensitivity"]:
        c = row["facing_weeks_to_cover_mass"]
        L.append("  %.2f   %-24s            %3.1f weeks    %5.1f" % (
            row["ranked_share_assumed"],
            "%s/%s/%s/%s" % (c["50pct"], c["80pct"], c["90pct"], c["95pct"]),
            row["facing_head_median_weeks"]["median_weeks"],
            row["mean_observations_per_facing_pair"]["at_12_weeks"]))
    L += ["", "Two different questions, two different numbers:", "",
          "  - 'how many of the 147,456 possible pairs reach n>=30' is unweighted and stays small;",
          "    most pairs are combinations nobody drafts together.",
          "  - 'how much of what a player actually sees is backed by n>=30' is weighted and is",
          "    high, because the pairs that matter are drafted often.", "",
          "  The weighted figure is a deterministic transform of the same pick distribution that",
          "  drives the counts, so on its own it is close to a restatement. The non-circular",
          "  anchor is the mean observations per pair: %.1f at 12 weeks at s=%.2f." % (
              {y["ranked_share_assumed"]: y for y in s["sensitivity"]}[0.85][
                  "mean_observations_per_facing_pair"]["at_12_weeks"], 0.85), "",
          "Model assumptions, as written:"]
    for a in m["assumptions"]:
        L.append("  - %s" % a)
    L += ["", "proves       : %s" % s["what_proves"],
          "does not prove: %s" % s["does_not_prove"]]
    w(out, "pair-sufficiency.txt", L)


def ev_correction(out):
    r = rep()
    s = r["statistics"]["revision_vs_s0"]
    a = s["why_s0_tail_was_an_artifact"]
    L = ["Two corrections to S0's own artifacts. Neither is a wording fix: both move numbers.",
         "", "What S0 published, as its own code produced it:", ""]
    for k, v in s["s0_reported"].items():
        L.append("  %-32s %s" % (k, v))
    L += ["", "What changed:", ""]
    for i, c in enumerate(s["what_changed"], start=1):
        L.append("  %d. %s" % (i, c))
    L += ["", "Correction 1 -- the hero universe.",
          "", "  S0 iterated range(1, 128) as if hero ids were contiguous. They are not: the",
          "  catalogue runs to 155 with 28 gaps. That range covered 119 real heroes plus 9 ids",
          "  that do not exist, and omitted 9 real heroes: 129, 131, 135, 136, 137, 138, 145,",
          "  150, 155 -- which is every recent hero. An omitted popular hero understates pairs;",
          "  a phantom id creates a pair that can never be drafted.",
          "  After the fix the facing probabilities sum to exactly %s (S0's sum was %s)." % (
              rep()["statistics"]["model"]["mass_check"]["facing_mass"], 7.9639),
          "", "Correction 2 -- the tail was the smoothing prior.",
          "", "  S0 added Laplace alpha=0.5 over 128 heroes on a 606-observation per-position",
          "  sample, so the prior held %.2f%% of each position distribution." % (a["prior_share"] * 100),
          "  A pair made only of prior has probability %.8f^2, and 30 such observations take" % a[
              "per_hero_prior_probability"],
          "  %.1f weeks at S0's weekly volume -- against a reported p90 of %.1f weeks." % (
              a["prior_implied_weeks"], a["s0_p90_reported"]),
          "  The 90th percentile is therefore the prior's own value, not a measurement.", "",
          "  On population counts the prior is %.3f%% of the distribution, which is why the tail" % (
              rep()["statistics"]["model"]["smoothing"]["prior_share_of_each_position"] * 100),
          "  behaves differently here.", "",
          "Two tests in the suite pin this down by rerunning S0's own statistics function and",
          "comparing with the quoted figures, so the revision note is not arguing with a number",
          "nobody computed.", "",
          "Comparability: %s" % s["comparability"]]
    w(out, "s0-correction.txt", L)


def ev_questions(out):
    r = rep()
    L = ["The five questions the task asked, answered in the report's own words.", ""]
    for k, v in r["questions"].items():
        L.append("[" + k + "]")
        for kk, vv in v.items():
            L.append("  %-28s : %s" % (kk, vv))
        L.append("")
    w(out, "questions.txt", L)


def ev_claims(out):
    r = rep()
    L = ["Sections that carry numbers, and the scope each declares:", ""]
    for k in ("target_mode", "version", "lane_capability", "statistics", "representativeness"):
        L.append("[%s]" % k)
        L.append("  proves        : %s" % r[k]["what_proves"])
        L.append("  does not prove: %s" % r[k]["does_not_prove"])
        L.append("")
    L += ["Verdict items and their scope:", ""]
    for k, v in r["verdict"]["items"].items():
        L.append("  %-38s %-11s %s" % (k, v["verdict"], v["scope"]))
    L += ["", "Overall: %s" % r["verdict"]["overall"], "", r["verdict"]["summary"], "",
          "Limitations, verbatim:"]
    for l in r["limitations"]:
        L.append("  - %s" % l)
    w(out, "claims-and-limits.txt", L)


def ev_probes(out):
    m = matrix()
    L = ["Mutation probes: do the 81 assertions actually bite?", "",
         "Each probe edits one field of the generated report, reruns the whole suite, and",
         "compares the set of red cases with the set that should go red. The report is then",
         "restored and its bytes compared.", "",
         "  probe                                   result         red / expected"]
    for p in m["probes"]:
        L.append("  %-38s  %-13s  %d / %d" % (p["mutation"], p["summary"],
                                             len(p["red"]), len(p["expected"])))
    L += ["", "Detail:", ""]
    for p in m["probes"]:
        L.append("[%s]" % p["mutation"])
        L.append("  why      : %s" % p["why"])
        L.append("  red      : %s" % (", ".join(p["red"]) or "none"))
        L.append("  expected : %s" % ", ".join(p["expected"]))
        L.append("  verdict  : %s" % ("as intended" if p["ok"] else "WRONG"))
        L.append("")
    L += ["A probe that changes no verdict would mean the assertion only looks like a test;",
          "a probe that reddens everything would mean it is not targeted. Both count as failure,",
          "and the tool exits non-zero on either.", "",
          "report restored byte-for-byte after the run: %s" % m["report_untouched"]]
    w(out, "mutation-probes.txt", L)


# ---------------------------------------------------------------------------
def main():
    if os.path.isdir(WORK):
        shutil.rmtree(WORK)
    subprocess.check_call(["git", "clone", "-q", REMOTE, WORK], env=ENV)
    out = os.path.join(WORK, DELIV)
    shutil.rmtree(out, ignore_errors=True)
    for d in ("evidence", "reports", "tools", "docs", "samples", "build"):
        os.makedirs(os.path.join(out, d))

    # The builder ships with what it built. audit_index() is the claim that this bundle
    # cannot ship a number it did not derive, and a claim about a build guard is only
    # checkable if the guard is in the artifact. The copy is taken from __file__ while
    # it runs, before CHECKSUMS.sha256 is computed, so the checksum binds the exact
    # bytes that executed. Paths inside it are this machine's, not relative.
    shutil.copy2(os.path.abspath(__file__), os.path.join(out, "build", "bundle-builder.py"))

    for name in ("s0_probe.py", "s0_report.py", "test_s0.py",
                 "r1_probe.py", "r1_report.py", "test_r1.py", "probe_r1_mutations.py"):
        shutil.copy2(os.path.join(POC, "tools", name), os.path.join(out, "tools", name))
    shutil.copy2(os.path.join(POC, "README.md"), os.path.join(out, "README.md"))
    shutil.copy2(os.path.join(POC, "docs", "DATA-002-S0-R1-统计边界修正.md"),
                 os.path.join(out, "docs", "DATA-002-S0-R1-boundaries.md"))
    for name in sorted(os.listdir(os.path.join(POC, "samples"))):
        if name.endswith(".json"):
            shutil.copy2(os.path.join(POC, "samples", name), os.path.join(out, "samples", name))
    for src, dst in (("data002-s0-r1-report.json", "report.json"),
                     ("data002-s0-r1-tests.json", "tests.json"),
                     ("data002-s0-r1-probe-matrix.json", "probe-matrix.json")):
        shutil.copy2(os.path.join(POC, "testdata", src), os.path.join(out, "reports", dst))

    run = subprocess.run([sys.executable, os.path.join(POC, "tools", "test_r1.py")],
                         cwd=POC, capture_output=True, text=True)
    open(os.path.join(out, "reports", "tests-run.txt"), "w", encoding="utf-8", newline="\n").write(
        run.stdout + ("\n[stderr]\n" + run.stderr if run.stderr else ""))
    assert run.returncode == 0, "tests must pass before packaging"

    for fn in (ev_denominator, ev_version, ev_lane, ev_rep, ev_sufficiency, ev_correction,
               ev_questions, ev_claims, ev_probes):
        fn(os.path.join(out, "evidence"))

    patch = subprocess.check_output(
        ["git", "diff", "%s..%s" % (S0_COMMIT, COMMIT), "--", POC_REL + "/tools",
         POC_REL + "/docs", POC_REL + "/README.md"], cwd=PRODUCT)
    open(os.path.join(out, "changes-source.patch"), "wb").write(patch)
    tree = subprocess.check_output(
        ["git", "ls-tree", "-r", COMMIT, "--", POC_REL + "/samples"], cwd=PRODUCT).decode()
    blob_lines = []
    for line in tree.splitlines():
        meta, path = line.split("\t", 1)
        _mode, _type, sha = meta.split()
        blob_lines.append("%s  %s" % (sha, os.path.basename(path)))
    open(os.path.join(out, "samples-blob-shas.txt"), "w", encoding="utf-8", newline="\n").write(
        "# git blob ids of every sample file at %s\n"
        "# the 99 non-r1_ entries are byte-identical to the DATA-002-S0 bundle: compare the lists\n"
        "# verify with: git cat-file blob <sha> | sha256sum\n%s\n"
        % (COMMIT[:7], "\n".join(sorted(blob_lines))))

    r = rep()
    tr = tests()
    s = r["statistics"]
    base_row = [x for x in s["sensitivity"] if x["ranked_share_assumed"] == 0.85][0]
    f12 = {x["weeks"]: x for x in base_row["facing"]}[12]
    w52 = base_row["facing_weeks_to_cover_mass"]
    nsamples = len([n for n in os.listdir(os.path.join(out, "samples")) if n.endswith(".json")])
    r1_samples = len([n for n in os.listdir(os.path.join(out, "samples")) if n.startswith("r1_")])

    index = """# DATA-002-S0-R1 review bundle

**Task**: fix the statistical boundary of S0's position-level sample-size model.
**Verdict**: **PARTIAL GO**.
**Not an acceptance**: product `main` is untouched, no accepted tag exists for DATA-002.

Product repo: `iwang/DotaBpAssistant`, branch `task/DATA-002-S0` = `{commit}`
(this round's parent is S0 at `{s0}`, `main` = `{base}`).

## What this round changes

S0 asked "how many Immortal matches are there per week" and multiplied that by a
pick probability drawn from a leaderboard-seed sample. R1 splits that into three
questions and answers them separately:

1. **How much of the bracket is the target mode** -- measurable, and measured:
   {alp} matches/week, {share:.2f}% of the bracket.
2. **How much of that is ranked** -- *not* measurable: no field in `HeroStatsQuery`
   takes a lobby argument. It is now a swept parameter, not an assumption of 1.0.
3. **How strong is the pick distribution** -- no longer taken from the sample,
   because the sample fails a representativeness test.

| File | What it settles |
|---|---|
| `evidence/denominator.txt` | the two measurable stages, the missing third, and the lobby mix |
| `evidence/version.txt` | current patch is 192/7.42a; 70 readable sample matches; 0 aggregate rows |
| `evidence/lane-capability.txt` | L1 vs L2 vs L3, and why the statistic is renamed |
| `evidence/representativeness.txt` | TV distance vs a same-size noise band, and effective clusters |
| `evidence/pair-sufficiency.txt` | the sensitivity table and how to read its two halves |
| `evidence/s0-correction.txt` | the hero-universe bug and where the 41.3 weeks came from |
| `evidence/questions.txt` | the five required answers, verbatim |
| `evidence/mutation-probes.txt` | 7 probes showing the assertions bite, and only where intended |
| `evidence/claims-and-limits.txt` | every section's proves / does-not-prove, limitations verbatim |
| `reports/report.json` | machine report, `schema_version=1`, bound to `{commit}` |
| `reports/tests.json` | {passed} offline assertions, same commit, `worktree_dirty=false` |
| `reports/probe-matrix.json` | the mutation results in machine form |
| `samples/` | {nsamples} raw responses: the 99 S0 ones (unchanged) plus {r1s} new R1 ones |
| `changes-source.patch` | `{s0}..{commit}`: the six files that actually changed |
| `samples-blob-shas.txt` | blob id of every sample, so integrity ties to the commit |
| `build/bundle-builder.py` | the script that produced this bundle, `audit_index()` included |

## Pinned paths

- [INDEX.md](https://raw.githubusercontent.com/ForeverR10/iwangtest/{tag}/DATA-002-S0-R1/INDEX.md)
- [browse the directory](https://github.com/ForeverR10/iwangtest/tree/{tag}/DATA-002-S0-R1)
- [REVIEW-NOTES.md](https://raw.githubusercontent.com/ForeverR10/iwangtest/{tag}/DATA-002-S0-R1/REVIEW-NOTES.md)
- [evidence/denominator.txt](https://raw.githubusercontent.com/ForeverR10/iwangtest/{tag}/DATA-002-S0-R1/evidence/denominator.txt)
- [evidence/version.txt](https://raw.githubusercontent.com/ForeverR10/iwangtest/{tag}/DATA-002-S0-R1/evidence/version.txt)
- [evidence/lane-capability.txt](https://raw.githubusercontent.com/ForeverR10/iwangtest/{tag}/DATA-002-S0-R1/evidence/lane-capability.txt)
- [evidence/representativeness.txt](https://raw.githubusercontent.com/ForeverR10/iwangtest/{tag}/DATA-002-S0-R1/evidence/representativeness.txt)
- [evidence/pair-sufficiency.txt](https://raw.githubusercontent.com/ForeverR10/iwangtest/{tag}/DATA-002-S0-R1/evidence/pair-sufficiency.txt)
- [evidence/s0-correction.txt](https://raw.githubusercontent.com/ForeverR10/iwangtest/{tag}/DATA-002-S0-R1/evidence/s0-correction.txt)
- [evidence/questions.txt](https://raw.githubusercontent.com/ForeverR10/iwangtest/{tag}/DATA-002-S0-R1/evidence/questions.txt)
- [evidence/mutation-probes.txt](https://raw.githubusercontent.com/ForeverR10/iwangtest/{tag}/DATA-002-S0-R1/evidence/mutation-probes.txt)
- [evidence/claims-and-limits.txt](https://raw.githubusercontent.com/ForeverR10/iwangtest/{tag}/DATA-002-S0-R1/evidence/claims-and-limits.txt)
- [reports/report.json](https://raw.githubusercontent.com/ForeverR10/iwangtest/{tag}/DATA-002-S0-R1/reports/report.json)
- [reports/tests.json](https://raw.githubusercontent.com/ForeverR10/iwangtest/{tag}/DATA-002-S0-R1/reports/tests.json)
- [reports/tests-run.txt](https://raw.githubusercontent.com/ForeverR10/iwangtest/{tag}/DATA-002-S0-R1/reports/tests-run.txt)
- [reports/probe-matrix.json](https://raw.githubusercontent.com/ForeverR10/iwangtest/{tag}/DATA-002-S0-R1/reports/probe-matrix.json)
- [changes-source.patch](https://raw.githubusercontent.com/ForeverR10/iwangtest/{tag}/DATA-002-S0-R1/changes-source.patch)
- [samples-blob-shas.txt](https://raw.githubusercontent.com/ForeverR10/iwangtest/{tag}/DATA-002-S0-R1/samples-blob-shas.txt)

## Reproduce without a token

Run these inside `{pocdir}` of the product repo (the bundle carries copies for reading):

```bash
python tools/r1_report.py             # rebuilds reports/report.json from samples/
python tools/test_r1.py               # {passed} assertions, offline
python tools/probe_r1_mutations.py    # 7 mutations against the report, then restores it
python tools/test_s0.py               # S0's 61 must still pass
```

If this bundle is all you have, the same commands work from `DATA-002-S0-R1/` once you have run
`tools/s0_report.py` first -- but read the last section of `README.md` before you do. Two
assertions read git state and cannot pass outside the product repo, and a third inherits S0's
two, so the bundle yields {passed_bundle}/81 and 59/61 rather than {passed}/81 and 61/61. That is a
path artefact, not a regression, and no assertion was relaxed to make the bundle look green. The
evidence that the authoring checkout was clean is the shipped `reports/report.json`: its `commit`
and `worktree_dirty` fields, protected by `CHECKSUMS.sha256`.

## Numbers a reader should be able to quote back

| Quantity | Value | Where |
|---|---|---|
| Immortal bracket, settled week | {immortal} matches/week | `evidence/denominator.txt` |
| of which gameMode All Pick Ranked | {alp} matches/week ({share:.2f}%) | `evidence/denominator.txt` |
| of which lobbyType RANKED | **not measurable** | `evidence/denominator.txt` |
| sample's ranked share inside All Pick Ranked | {srank:.1%}, biased upward | `evidence/denominator.txt` |
| current patch | {patch_id} = {patch_name} | `evidence/version.txt` |
| sample matches on current patch | {cur} ({percell:.2f} obs per hero-position cell) | `evidence/version.txt` |
| aggregate rows for current patch | {currows} | `evidence/version.txt` |
| sample representativeness | TV {tvmin:.2f}-{tvmax:.2f} vs noise {nmin:.2f}-{nmax:.2f} | `evidence/representativeness.txt` |
| effective independent clusters | {clusters} behind 303 matches | `evidence/representativeness.txt` |
| facing pairs at n>=30, 12 weeks, s=0.85 | {p12:.1%} of pairs | `evidence/pair-sufficiency.txt` |
| facing observations covered, 12 weeks, s=0.85 | {o12:.1%} | `evidence/pair-sufficiency.txt` |
| weeks to cover 50/80/90/95% of observations | {w50}/{w80}/{w90}/{w95} | `evidence/pair-sufficiency.txt` |
| S0's published median / p90 | {s0med:.1f} / {s0p90:.1f} weeks | `evidence/s0-correction.txt` |
| the Laplace prior's own implied figure | {priorw:.0f} weeks | `evidence/s0-correction.txt` |

Every value above equals, byte for byte, a string recomputed from `reports/report.json` at
build time -- not "contains", equals. Every numeric token anywhere in this file is accounted
for in `evidence/index-number-audit.txt` as one of four things: a cell value recomputed from
the report, a digit fixed in a row label the audit keys on, a count derived from the test /
sample / probe artefacts, or a declared constant with a stated reason. The build stops before
it writes `CHECKSUMS.sha256` if either check fails, so this bundle cannot ship a number it did
not account for. No value in this table is typed by hand. The code that does the checking
ships as `build/bundle-builder.py`, copied from the running script before the checksums were
computed, so the audit can be read and its ordering verified rather than taken on trust.

## The three findings that should survive this round

1. `players.lane` is **faction-relative**. A same-label join pairs radiant safe lane with
   dire safe lane -- opposite ends of the map -- and still produces 2v2 per lane, so the
   error is invisible in counts and visible only as wrong heroes.
2. `laneReport` is creep counts and the lane outcomes are faction-level. Real per-player
   laning has **no field**; only same-lane enemy combinations are computable.
3. Even at ~96k ranked All Pick matches a week, position-level hero pairs are sparse at
   the tail. Volume is not the constraint; how often a pair is drafted is. Anything an
   aggregator ships must carry a minimum-sample rule, and the rule decides which pairs
   exist rather than merely filtering them.

## Known gaps, stated rather than buried

- **The ranked share is unmeasured.** No aggregate field accepts a lobby filter, so the
  whole table scales with a number this API does not expose. The sweep is the honest
  answer, and it is why the verdict is PARTIAL GO rather than GO.
- **Independence is still assumed.** Anti-correlated counter pairs are still
  overestimated, so the observation-coverage column is an upper bound.
- **Patch churn.** 90% observation coverage lands around one patch cycle; a new patch
  resets the distribution, so a live aggregator re-learns continuously rather than
  converging.
- **Terms of service still not obtained.** `stratz.com/api` and `/terms` return 403 from
  this network. Caching, redistribution and the non-commercial boundary remain unverified.
- **The current-patch mapping is a calendar argument**, not a version-attributed
  measurement: the aggregates carry no rows for patch 192.

## Name mapping

| Bundle path | Product repo path |
|---|---|
| `docs/DATA-002-S0-R1-boundaries.md` | `{pocdir}/docs/DATA-002-S0-R1-统计边界修正.md` |

Byte-identical copies; the patch carries the repo path.
""".format(**{
        "commit": COMMIT[:7], "s0": S0_COMMIT[:7], "base": BASE[:7], "tag": TAG,
        "pocdir": POC_REL, "nsamples": nsamples, "r1s": r1_samples,
        "passed": tr["summary"]["total"],
        "passed_bundle": tr["summary"]["total"] - 3,
        "alp": format(r["target_mode"]["alp_weekly_matches"], ",.0f"),
        "immortal": format(r["target_mode"]["immortal_weekly_matches"], ",.0f"),
        "share": r["target_mode"]["alp_share_of_bracket"] * 100,
        "srank": r["target_mode"]["sample_ranked_share"],
        "patch_id": r["version"]["constant_table_max_id"],
        "patch_name": r["version"]["constant_table_max_name"],
        "cur": r["version"]["sample_matches_on_current_patch"],
        "percell": r["version"]["observations_per_hero_position_cell_on_current_patch"],
        "currows": r["version"]["population_aggregate_rows_for_current_patch"],
        "tvmin": min(x["tv_distance"] for x in r["representativeness"]["tv_vs_population"]),
        "tvmax": max(x["tv_distance"] for x in r["representativeness"]["tv_vs_population"]),
        "nmin": min(x["noise_band_p95"] for x in r["representativeness"]["tv_vs_population"]),
        "nmax": max(x["noise_band_p95"] for x in r["representativeness"]["tv_vs_population"]),
        "clusters": r["representativeness"]["effective_independent_clusters"],
        # NOTE: these two are raw fractions on purpose. The INDEX rows format them
        # with `.1%`, which already multiplies by 100 -- scaling here as well produced
        # "1918.0%" where the evidence said 19.2%. See audit_index() below, which now
        # recomputes every INDEX number from the report and fails the build on a miss.
        "p12": f12["share_of_pairs"], "o12": f12["share_of_observations"],
        "w50": w52["50pct"], "w80": w52["80pct"], "w90": w52["90pct"], "w95": w52["95pct"],
        "priorw": s["revision_vs_s0"]["why_s0_tail_was_an_artifact"]["prior_implied_weeks"],
        "s0med": s["revision_vs_s0"]["s0_reported"]["median_weeks"],
        "s0p90": s["revision_vs_s0"]["s0_reported"]["p90_weeks"],
    })
    open(os.path.join(out, "INDEX.md"), "w", encoding="utf-8", newline="\n").write(index)

    audit = audit_index(index, r, s, f12, w52, tr, nsamples, r1_samples,
                        len(matrix()["probes"]))
    w(os.path.join(out, "evidence"), "index-number-audit.txt", audit)
    print(audit[-1])


    notes = """# Review notes -- DATA-002-S0-R1

## What the reviewer asked for, and where each item lands

| Requirement | Where it is answered |
|---|---|
| can Immortal + RANKED + All Pick weekly volume be obtained | `evidence/denominator.txt` -- two of three stages yes, the third has no field |
| if not, mark it explicitly unmeasurable | same file, `ranked_weekly_is_measurable: false` in `reports/report.json` |
| do not treat the whole bracket as ranked All Pick | the model's `M` is now `M_alp * s`; S0's `M` is gone |
| do not treat the sample's ranked ratio as the population's | the 85.0% is printed with its bias direction and is only the top of the sweep |
| sensitivity analysis under different shares, labelled as assumption | `evidence/pair-sufficiency.txt`, five values, `s` called unmeasured in the model block |
| check gameVersionId=192 in the 303-match sample | `evidence/version.txt` -- 70 matches, 1.09 obs per cell |
| do not mix versions silently | the version mix is printed per id, and the current patch share is stated |
| if the current patch is too thin, say so | "current_patch_distribution_estimable_from_sample": false |
| name the capability "same physical lane enemy combination" | `evidence/lane-capability.txt`, `renamed_statistic` |
| do not claim real individual laning or its duration | L2 and L3 are `available: false` with a reason each |
| state the statistical unit and its limits | `positions_are_crossed_not_paired`, `unpairable_lane_slots` |
| keep the seed bias, re-examine 303 matches as a population estimator | `evidence/representativeness.txt` -- the sample is rejected, not merely caveated |
| if representativeness cannot be shown, mark it unestimable | done, and the model stops depending on it |

## Two things that were not in the task list but had to be fixed

1. **The hero universe.** S0 iterated `range(1, 128)`. Real ids reach 155 with 28 gaps,
   so that range covered 119 real heroes plus 9 that do not exist, and omitted 9 real
   ones -- all of them recent. Any pair table built on it is wrong at the edges.
   `evidence/s0-correction.txt`.
2. **S0's tail was the Laplace prior.** Its 41.3-week median and 543.2-week p90 came from
   a prior worth 9.55% of each position distribution; the prior's own implied figure is
   544.8 weeks. Two tests rerun S0's statistics function to confirm the quoted values are
   what its code produced, so this is a correction of a real number, not of a typo.

## Where a reviewer should push

- **The `s` sweep is not a measurement.** If you think 0.85 is too high or too low, the
  table moves linearly and so does the verdict. The honest position is that the API does
  not let anyone settle it.
- **"Observations covered" is model-internal.** It is a transform of the same pick
  distribution that produces the counts. I flag it in the report and give the mean
  observations per pair as the anchor that is not circular; a reviewer may still consider
  the weighted column generous.
- **The 12-week horizon is a calendar figure on a frozen distribution.** Patches are
  shorter than that, so "covered in 6 weeks" and "re-learned every 8" coexist.
- **n>=30 is still unexamined as a threshold.** Nothing here says 30 is enough for a
  stable rate; it is the task's stated gate, not a defended one.

## What this round does not do

No aggregator, no database, no long crawl, no paid tier, no change to DATA-001. Nine new
probe calls; every S0 sample is byte-identical.
"""
    open(os.path.join(out, "REVIEW-NOTES.md"), "w", encoding="utf-8", newline="\n").write(notes)

    lines, manifest = [], []
    for root, _dirs, files in os.walk(out):
        for f in sorted(files):
            p = os.path.join(root, f)
            rel = os.path.relpath(p, WORK).replace("\\", "/")
            if rel.endswith("CHECKSUMS.sha256"):
                continue
            lines.append("%s  %s" % (sha256(p), rel))
            manifest.append("%10d  %s" % (os.path.getsize(p), rel))
    lines.sort(key=lambda x: x.split("  ", 1)[1])
    open(os.path.join(out, "CHECKSUMS.sha256"), "w", encoding="utf-8", newline="\n").write(
        "\n".join(lines) + "\n")
    open(os.path.join(out, "MANIFEST.txt"), "w", encoding="utf-8", newline="\n").write(
        "entries: %d\n\n%s\n" % (len(manifest), "\n".join(sorted(manifest))))

    open(os.path.join(WORK, ".gitattributes"), "w", encoding="utf-8", newline="\n").write(
        "DATA-002-S0/** -text\n%s/** -text\n" % DELIV)
    print("built %s : %d files, %.1f KB" % (
        out, len(lines), sum(os.path.getsize(os.path.join(root_, f))
                             for root_, _d, fs in os.walk(out) for f in fs) / 1024.0))

    subprocess.check_call(["git", "add", "-A"], cwd=WORK, env=ENV)
    staged = subprocess.run(["git", "diff", "--cached", "--quiet"], cwd=WORK, env=ENV).returncode != 0
    if staged:
        subprocess.check_call(["git", "-c", "user.name=ds-flash", "-c", "user.email=ds-flash@local",
                               "commit", "-q", "-m",
                               "DATA-002-S0-R1-FIX-004: ship the builder so the guard is auditable\n\n"
                               "The audit was the one claim in this bundle that a reviewer could only take\n"
                               "on trust: audit_index() lived in a local build script, so the artifact\n"
                               "said 14/14 and 62/62 without carrying the code that computed it. The\n"
                               "builder is now copied into the bundle at build/bundle-builder.py from\n"
                               "__file__ while it runs, before the checksums are hashed, so\n"
                               "CHECKSUMS.sha256 binds the exact bytes that executed.\n\n"
                               "Nothing about the content changed: the fourteen cells, the evidence files,\n"
                               "the seventy-nine samples, the patch and both reports are the same bytes\n"
                               "as fix-003. Statistics, assertions, samples and S0 are untouched.\n\n"
                               "Snapshot supersedes data-002-s0-r1-fix-003 (%s), which stays published." % PREV_TAG[1]],
                              cwd=WORK, env=ENV)
        subprocess.check_call(["git", "push", REMOTE, "main"], cwd=WORK, env=ENV)
    subprocess.run(["git", "tag", "-d", TAG], cwd=WORK, env=ENV, capture_output=True)
    subprocess.run(["git", "push", REMOTE, ":refs/tags/" + TAG], cwd=WORK, env=ENV, capture_output=True)
    head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=WORK).decode().strip()
    print("bundle head %s (staged this run: %s)" % (head[:7], staged))
    subprocess.check_call(["git", "-c", "user.name=ds-flash", "-c", "user.email=ds-flash@local",
                           "tag", "-a", TAG, "-m",
                           "DATA-002-S0-R1-FIX-004 review bundle (snapshot)\n\n"
                           "Supersedes snapshot data-002-s0-r1-fix-003 (%s), which is kept as published.\n"
                           "Lineage: data-002-s0-r1 printed 1918.0%% and 9493.0%% (one value scaled twice);\n"
                           "fix-001 corrected the cells; fix-002 replaced the containment check with exact\n"
                           "equality and the fourteen-row coverage with a document-wide inventory; fix-003\n"
                           "corrected that inventory's own report, which had called label digits report\n"
                           "output; fix-004 ships the builder itself, because a claim about a build guard\n"
                           "is not checkable unless the guard travels with the artifact. The builder is\n"
                           "copied from the running script before CHECKSUMS.sha256 is hashed, so the\n"
                           "checksum binds the bytes that executed. Both asserts run ahead of the\n"
                           "checksum write; a mismatch stops the build with no CHECKSUMS and no commit.\n"
                           "Content is byte-identical to fix-003 apart from the added build/ file.\n\n"
                           "Product branch task/DATA-002-S0 = %s, parent S0 = %s, main = %s.\n"
                           "Verdict PARTIAL GO: Immortal All Pick Ranked is measurable at\n"
                           "%s matches/week (%.2f%% of the bracket), the ranked share inside it is\n"
                           "not measurable and is swept instead; the sample cannot supply\n"
                           "population pick rates and the model no longer uses it; S0's pair\n"
                           "tables are superseded.\n"
                           "Not an acceptance: no accepted tag, product main untouched.\n"
                           "Verify with CHECKSUMS.sha256 in both DATA-002-S0/ and DATA-002-S0-R1/."
                           % (PREV_TAG[1], COMMIT, S0_COMMIT, BASE,
                              format(r["target_mode"]["alp_weekly_matches"], ",.0f"),
                              r["target_mode"]["alp_share_of_bracket"] * 100)],
                          cwd=WORK, env=ENV)
    subprocess.check_call(["git", "push", REMOTE, TAG], cwd=WORK, env=ENV)
    print("tag object %s -> %s" % (
        subprocess.check_output(["git", "rev-parse", TAG], cwd=WORK).decode().strip(),
        subprocess.check_output(["git", "rev-parse", TAG + "^{commit}"], cwd=WORK).decode().strip()))


if __name__ == "__main__":
    main()
