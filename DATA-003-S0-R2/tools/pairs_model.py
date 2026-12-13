"""DATA-003-S0: position-level counter and synergy usability, observed vs projected.

The free API exposes hero-by-position-by-week marginals. It does not expose pair
co-occurrence, so there are exactly two things this module can say about a pair,
and it never mixes them:

  observed  -- what the complete matches in the DATA-002 sample contain. Real
               counts, real outcomes, real uncertainty, very small n.
  projected -- what the settled week's marginals imply about how many observations
               a pair would collect per week at a stated ranked share. Model
               output, labelled as such, never presented as a measurement.

Counter and synergy use different keys and different priors on purpose:

  * counter is (position_a, position_b, hero_a, hero_b) with hero_a always the
    radiant player. A lane meeting is directional: radiant position 1 against dire
    position 3 is a different cell from radiant position 3 against dire position 1,
    and the two do not carry the same sign.
  * synergy is one observation per team per unordered position pair: the position
    pair is the canonical order and the heroes ride along, so {A, B} at {pos1, pos2}
    is counted once per team. Sorting the heroes instead would have made the two
    role assignments one key, and keeping both mirror orderings would have counted
    the same pair twice.

Neither is a 1v1 lane outcome. Both use the team's win as the outcome, because the
per-match records carry no per-lane result. Calling a team win a lane win is the
substitution DATA-002 measured itself unable to make.

Offline: reads only the DATA-002 sample files, so re-running on the same samples
reproduces every number here.
"""
from __future__ import annotations

import bisect
import collections
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)                            # .../poc/POC-DATA-003
REPO = os.path.dirname(os.path.dirname(ROOT))           # .../DotaBpAssistant


def _s0_tools():
    """Locate the DATA-002 modules this file reuses instead of reimplementing.

    Three layouts have to work: the product repo, the review bundle (which carries
    `s0/tools` beside `tools/` so a reviewer can run it without the private repo), and
    an explicit override. Reusing DATA-002's loader is the point -- a second parser of
    the same samples is how two reports start disagreeing.
    """
    candidates = [os.environ.get("DATA002_TOOLS"),
                  os.path.join(REPO, "poc", "POC-DATA-002-S0", "tools"),
                  os.path.join(os.path.dirname(ROOT), "s0", "tools"),
                  os.path.join(ROOT, "s0", "tools")]
    for path in candidates:
        if path and os.path.isfile(os.path.join(path, "s0_report.py")):
            return path
    raise SystemExit("s0_report.py not found; set DATA002_TOOLS to the "
                     "poc/POC-DATA-002-S0/tools directory")


S0_TOOLS = _s0_tools()
if S0_TOOLS not in sys.path:
    sys.path.insert(0, S0_TOOLS)

import s0_report as S0                                  # noqa: E402  (reuse: load, POSITIONS, FACING)
import r1_report as R1                                  # noqa: E402  (reuse: sample_matches, probabilities)

POSITIONS = S0.POSITIONS
# Nine ordered (radiant position, dire position) cells that physically meet.
FACING = S0.FACING
# Ten unordered position pairs inside one team.
SYNERGY_POS = [(a, b) for i, a in enumerate(POSITIONS) for b in POSITIONS[i + 1:]]
HERO_IDS = R1.HERO_IDS
HERO_COUNT = len(HERO_IDS)
M_ALP = 95_940.0                    # DATA-002's measured All Pick Ranked weekly volume
ALPHA = R1.ALPHA                    # the *pick share* smoothing DATA-002 already uses
# A hero's win rate needs its own smoothing, and reusing ALPHA for it would be a unit
# error: ALPHA=0.5 is calibrated against ~958,795 picks (0.03% of the mass), so on a
# position cell with n=5 it shrinks by 10% and leaves 0.955 standing. 231 of the 640
# hero-position cells hold fewer than 100 games, and those are exactly the cells whose
# win rate a synergy baseline must not treat as a measured individual strength.
#
# PROVISIONAL: 200 is a chosen strength, not an estimated one. No free table says how
# much a thin hero-position cell should be pulled toward 0.5, so this is a modelling
# assumption carried at a declared value. `win_prior_sensitivity()` reports what 50,
# 100, 200 and 400 would each produce, and every output that quotes a baseline number
# carries `win_prior_calibrated=false` beside it. Do not read 200 as fitted.
WIN_PRIOR = 200.0                   # pseudo-observations behind one win rate (assumed)
WIN_PRIOR_SWEEP = (50.0, 100.0, 200.0, 400.0)
# The game mode every marginal and every projection here is about. DATA-002's sample
# filter is lobbyType/bracket/isStats only, so a match of another mode can pass it;
# the pair counts have to name the mode explicitly or they are a mode mix by accident.
TARGET_MODE = R1.TARGET_MODE
PRIOR_STRENGTH = 30.0               # pseudo-observations in the Beta prior
S_VALUES = (1.00, 0.85, 0.70, 0.50, 0.25)
N_VALUES = (10, 20, 30, 50, 100)
WEEK_VALUES = (1, 2, 4, 8, 12)
DEFAULT_MIN_N = 30

# Label that travels with every number, because "observed" and "projected" are the
# distinction this task exists to keep.
OBSERVED = "observed_in_complete_matches"
PROJECTED = "projected_from_population_marginals"


# ---------------------------------------------------------------------------
# Beta distribution, dependency free. The repo has no numpy/scipy and a POC that
# needs them is a POC that cannot be re-run from a bare checkout.
def _betacf(a, b, x):
    """Continued fraction for the incomplete beta function (Lentz's method)."""
    tiny = 1e-30
    qab, qap, qam = a + b, a + 1.0, a - 1.0
    c, d = 1.0, 1.0 - qab * x / qap
    if abs(d) < tiny:
        d = tiny
    d = 1.0 / d
    h = d
    for m in range(1, 300):
        m2 = 2 * m
        aa = m * (b - m) * x / ((qam + m2) * (a + m2))
        d = 1.0 + aa * d
        if abs(d) < tiny:
            d = tiny
        c = 1.0 + aa / c
        if abs(c) < tiny:
            c = tiny
        d = 1.0 / d
        h *= d * c
        aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
        d = 1.0 + aa * d
        if abs(d) < tiny:
            d = tiny
        c = 1.0 + aa / c
        if abs(c) < tiny:
            c = tiny
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < 1e-12:
            break
    return h


def beta_cdf(x, a, b):
    """P(X <= x) for X ~ Beta(a, b)."""
    if x <= 0.0:
        return 0.0
    if x >= 1.0:
        return 1.0
    log_front = (math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b)
                 + a * math.log(x) + b * math.log1p(-x))
    front = math.exp(log_front)
    if x < (a + 1.0) / (a + b + 2.0):
        return front * _betacf(a, b, x) / a
    return 1.0 - front * _betacf(b, a, 1.0 - x) / b


def beta_ppf(q, a, b, tol=1e-10):
    """Quantile by bisection: monotone, and 60 iterations is far beyond what 1e-10 needs."""
    if q <= 0.0:
        return 0.0
    if q >= 1.0:
        return 1.0
    lo, hi = 0.0, 1.0
    for _ in range(200):
        mid = (lo + hi) / 2.0
        if beta_cdf(mid, a, b) < q:
            lo = mid
        else:
            hi = mid
        if hi - lo < tol:
            break
    return (lo + hi) / 2.0


def logit(p):
    p = min(max(p, 1e-9), 1 - 1e-9)
    return math.log(p / (1.0 - p))


def inv_logit(z):
    return 1.0 / (1.0 + math.exp(-z))


def posterior(k, n, prior_alpha, prior_beta, level=0.95):
    """Beta-binomial posterior for k successes in n trials under the given prior."""
    a = prior_alpha + k
    b = prior_beta + max(n - k, 0)
    tail = (1.0 - level) / 2.0
    return {
        "n": n,
        "k": k,
        "raw": (k / float(n)) if n else None,
        "shrunk": a / (a + b),
        "ci_lo": beta_ppf(tail, a, b),
        "ci_hi": beta_ppf(1.0 - tail, a, b),
        "prior_alpha": prior_alpha,
        "prior_beta": prior_beta,
        "prior_mean": prior_alpha / (prior_alpha + prior_beta),
    }


# ---------------------------------------------------------------------------
# Observed data
def target_mode_only(matches):
    """Keep the matches whose gameMode is the one every number here is about.

    DATA-002's eligibility filter is lobbyType==RANKED, bracket==8, isStats; it never
    names the game mode. In the shipped sample all 365 eligible records happen to be
    ALL_PICK_RANKED, but "happens to be" is not a guarantee: RANKED Captains Mode and
    Ranked Random Draft are ranked too, and the harvest already holds 379 CM and 52 RD
    records of other brackets. Filtering on the field makes the pair counts AP by
    construction instead of by luck, and costs nothing when the sample is already pure.
    """
    return [m for m in matches if m.get("gameMode") == TARGET_MODE]


def sample():
    """The DATA-002 sample with the funnel spelled out, one key per stage.

    union     every match any seed returned, before any filter
    usable    lobbyType==RANKED, bracket==8, isStats          -> 365
    eligible  usable, gameMode==ALL_PICK_RANKED               -> 365 in this sample
    complete  eligible whose roster has positions and lanes   -> 303

    365 and 303 answer different questions ("what the filter admitted" vs "what the
    pair statistics actually consumed"), so they get different names and both are
    printed. An earlier cut called 365 `usable_matches` next to `matches: 303`, which
    reads as if 365 matches entered the counts.
    """
    usable, complete, _source, union = R1.sample_matches()
    eligible = target_mode_only(usable)
    complete_ids = {m["id"] for m in complete}
    return {
        "union": union,
        "usable": usable,
        "eligible": eligible,
        "complete": [m for m in eligible if m["id"] in complete_ids],
    }


def _mode_counts(matches):
    c = collections.Counter(m.get("gameMode") for m in matches)
    return {k: c[k] for k in sorted(c, key=lambda x: (-c[x], str(x)))}


def sample_funnel(s):
    """The stage counts and the mode mix at each stage, for the record."""
    return {
        "target_mode": TARGET_MODE,
        "union_matches": len(s["union"]),
        "eligible_matches": len(s["usable"]),
        "target_mode_matches": len(s["eligible"]),
        "complete_matches_used": len(s["complete"]),
        "incomplete_matches": len(s["eligible"]) - len(s["complete"]),
        "dropped_by_game_mode": len(s["usable"]) - len(s["eligible"]),
        "eligible_game_modes": _mode_counts(s["usable"]),
        "complete_game_modes": _mode_counts(s["complete"]),
        "union_game_modes": _mode_counts(s["union"].values()),
        "filter": ("lobbyType==RANKED and bracket==8 and isStats==True, then "
                   "gameMode==%s; completeness needs every player's position and a "
                   "lane other than UNKNOWN" % TARGET_MODE),
        "note": ("only complete_matches_used enters the pair counts; eligible_matches is "
                 "what the filters admitted, not what was counted"),
    }


def load_matches():
    """The DATA-002 sample split the way DATA-002 left it: complete rosters only."""
    s = sample()
    return s["eligible"], s["complete"]


def current_patch_id():
    consts = sorted(S0.load("versions_constants")["data"]["constants"]["gameVersions"],
                    key=lambda v: v["id"])
    return consts[-1]["id"]


def observations_of_match(match):
    """(facing observations, synergy observations) for one match.

    Raises ValueError rather than guessing when a roster is not five per side or a
    hero appears twice on one team: a silent skip would quietly change the
    denominator, and this task's whole point is that denominators are stated.
    """
    players = match.get("players") or []
    radiant, dire = {}, {}
    for p in players:
        pos = p.get("position")
        if pos not in POSITIONS:
            raise ValueError("player has no readable position: %r" % (pos,))
        (radiant if p.get("isRadiant") else dire)[pos] = p
    if len(radiant) != 5 or len(dire) != 5:
        raise ValueError("roster is not five per side (%d/%d)" % (len(radiant), len(dire)))
    radiant_win = bool(radiant[POSITIONS[0]].get("win"))

    facing = []
    for a, b in FACING:
        hero_a = int(radiant[a]["heroId"])
        hero_b = int(dire[b]["heroId"])
        facing.append(((a, b, hero_a, hero_b), 1 if radiant_win else 0))

    synergy = []
    for team, won in ((radiant, radiant_win), (dire, not radiant_win)):
        for a, b in SYNERGY_POS:
            # Positions are the canonical order and the heroes ride along, so the pair
            # {A, B} is one observation per team and not two: the two orderings of the
            # heroes are the two different role assignments, not a duplicate. Sorting
            # the *heroes* and dragging their positions with them would have been the
            # same count with a less readable key; dropping the second ordering (which
            # an earlier cut did) loses half the observations.
            hero_a, hero_b = int(team[a]["heroId"]), int(team[b]["heroId"])
            if hero_a == hero_b:
                raise ValueError("hero %d appears twice on one team" % hero_a)
            synergy.append(((a, b, hero_a, hero_b), 1 if won else 0))
    return facing, synergy


def collect_observations(matches, patch_id=None):
    """Aggregate every observation, keeping current-patch counts separately.

    n and n_current_patch are kept apart because a pair with 40 observations across
    four patches has no current-patch estimate at all, and averaging that away is
    the version-mixing this task forbids.
    """
    facing = collections.defaultdict(lambda: {"n": 0, "k": 0, "n_cur": 0, "k_cur": 0})
    synergy = collections.defaultdict(lambda: {"n": 0, "k": 0, "n_cur": 0, "k_cur": 0})
    anomalies, used = [], 0
    for m in matches:
        try:
            face_obs, syn_obs = observations_of_match(m)
        except ValueError as exc:
            anomalies.append({"match": m.get("id"), "reason": str(exc)})
            continue
        used += 1
        is_cur = patch_id is not None and m.get("gameVersionId") == patch_id
        for key, outcome in face_obs:
            cell = facing[key]
            cell["n"] += 1
            cell["k"] += outcome
            cell["n_cur"] += 1 if is_cur else 0
            cell["k_cur"] += outcome if is_cur else 0
        for key, outcome in syn_obs:
            cell = synergy[key]
            cell["n"] += 1
            cell["k"] += outcome
            cell["n_cur"] += 1 if is_cur else 0
            cell["k_cur"] += outcome if is_cur else 0
    return {
        "facing": dict(facing),
        "synergy": dict(synergy),
        "matches": used,
        "anomalies": anomalies,
        "observations": {
            "facing": sum(c["n"] for c in facing.values()),
            "synergy": sum(c["n"] for c in synergy.values()),
        },
    }


# ---------------------------------------------------------------------------
# Priors: deliberately different for the two questions
def counter_prior(strength=PRIOR_STRENGTH):
    """50/50: radiant and dire are exchangeable, so a lane pair's baseline is a coin."""
    return strength / 2.0, strength / 2.0


def synergy_prior(win_a, win_b, strength=PRIOR_STRENGTH, baseline=0.5):
    """No-interaction baseline for two heroes on the same side.

    Additive on the log-odds scale: if A alone wins w_a and B alone wins w_b, then a
    team fielding both is expected to win logit(w_a) + logit(w_b) - logit(baseline).
    Positive synergy then means the pair beats what its parts already explain, which
    is the only claim worth making -- otherwise "synergy" just re-finds that good
    heroes win.
    """
    if win_a is None or win_b is None:
        mean = baseline
        basis = "fallback_0.5"
    else:
        mean = inv_logit(logit(win_a) + logit(win_b) - logit(baseline))
        basis = "logit_additive_from_hero_win_rates"
    return mean * strength, (1.0 - mean) * strength, mean, basis


# ---------------------------------------------------------------------------
# Credibility
def tier(n, lo, hi, min_n=DEFAULT_MIN_N):
    """Name the evidence level, and say why, so "insufficient" is an answer.

    Thresholds are declared, not tuned: below min_n no estimate is offered at all;
    weak is anything that clears min_n but not three times it, or whose 95% interval
    is wider than 0.20; strong needs ten times min_n and a half-width of 0.05.
    """
    half = (hi - lo) / 2.0
    if n < min_n:
        return "insufficient", "n=%d is below the %d-observation floor" % (n, min_n)
    if n < 3 * min_n:
        return "weak", "n=%d is below 3x the floor (%d)" % (n, 3 * min_n)
    if half > 0.20:
        return "weak", "95%% interval half-width %.3f is wider than 0.20" % half
    if n < 10 * min_n:
        return "moderate", "n=%d is below 10x the floor (%d)" % (n, 10 * min_n)
    if half > 0.05:
        return "moderate", "95%% interval half-width %.3f is wider than 0.05" % half
    return "strong", "n=%d and half-width %.3f" % (n, half)


def observed_rows(agg, win_rates, min_n=DEFAULT_MIN_N, strength=PRIOR_STRENGTH):
    """One row per observed pair, with raw and shrunk rates side by side."""
    rows = []
    for kind in ("facing", "synergy"):
        for (pos_a, pos_b, hero_a, hero_b), cell in agg[kind].items():
            n, k = cell["n"], cell["k"]
            if kind == "facing":
                a0, b0 = counter_prior(strength)
                prior_mean, basis = a0 / (a0 + b0), "exchangeable_sides"
            else:
                a0, b0, prior_mean, basis = synergy_prior(
                    win_rates.get((pos_a, hero_a)), win_rates.get((pos_b, hero_b)), strength)
            post = posterior(k, n, a0, b0)
            name, reason = tier(n, post["ci_lo"], post["ci_hi"], min_n)
            # The current-patch level gets its own posterior. Grading n_cur against the
            # all-patch interval (an earlier cut did) lets a 300-game interval certify a
            # 30-game current-patch count, which is exactly the version mixing this task
            # refuses; with n_cur < min_n both routes read "insufficient", but the reason
            # has to be the right one.
            post_cur = posterior(cell["k_cur"], cell["n_cur"], a0, b0)
            name_cur, reason_cur = tier(cell["n_cur"], post_cur["ci_lo"], post_cur["ci_hi"],
                                        min_n)
            rows.append({
                "basis": OBSERVED,
                "kind": kind,
                "position_a": pos_a,
                "position_b": pos_b,
                "hero_a": hero_a,
                "hero_b": hero_b,
                "n": n,
                "k": k,
                "n_current_patch": cell["n_cur"],
                "k_current_patch": cell["k_cur"],
                "raw": post["raw"],
                "prior_mean": prior_mean,
                "prior_basis": basis,
                "shrunk": post["shrunk"],
                "ci_lo": post["ci_lo"],
                "ci_hi": post["ci_hi"],
                "tier": name,
                "tier_reason": reason,
                "shrunk_current_patch": post_cur["shrunk"],
                "ci_lo_current_patch": post_cur["ci_lo"],
                "ci_hi_current_patch": post_cur["ci_hi"],
                "tier_current_patch": name_cur,
                "tier_current_patch_reason": reason_cur,
            })
    rows.sort(key=lambda r: (-r["n"], r["kind"], r["position_a"], r["position_b"],
                             r["hero_a"], r["hero_b"]))
    return rows


def tier_counts(rows, field="tier"):
    out = collections.Counter(r[field] for r in rows)
    return {k: out.get(k, 0) for k in ("strong", "moderate", "weak", "insufficient")}


# ---------------------------------------------------------------------------
# Population table and projections
def population_week(settled_epoch):
    """Per-position picks and wins for the settled week.

    Pick counts come from the same function DATA-002-R1 uses (`population_pick_rates`)
    so there is one definition of the pick distribution, not two; win counts are read
    here because R1 never needed them and a synergy prior does.
    """
    picks = R1.population_pick_rates(settled_epoch)
    out = {}
    for i, pos in enumerate(POSITIONS, start=1):
        rows = S0.load("r1_alp_pos%d" % i)["data"]["heroStats"]["winWeek"]
        wins = collections.Counter()
        for r in rows:
            if r["week"] == settled_epoch:
                wins[r["heroId"]] += r["winCount"]
        out[pos] = {"counts": picks[pos]["counts"], "total": picks[pos]["total"],
                    "wins": wins, "heroes_seen": picks[pos]["heroes_seen"]}
    return out


def hero_win_rates(pop, strength=None):
    """{(position, hero): win rate} with WIN_PRIOR pseudo-observations at 0.5.

    Shrunk, not raw: the baseline a synergy prior divides out has to be the best
    estimate of the hero's own strength, and a 4-of-5 cell is not an estimate. Nothing
    is smoothed toward the *pair's* prior -- that would double count -- only toward an
    exchangeable 0.5, so a thin cell lands near "no individual signal".
    """
    s = WIN_PRIOR if strength is None else float(strength)
    out = {}
    for pos in pop:
        for hero in HERO_IDS:
            n = pop[pos]["counts"].get(hero, 0)
            w = pop[pos]["wins"].get(hero, 0)
            out[(pos, hero)] = ((w + s * 0.5) / (n + s)) if n else None
    return out


def marginal_detail(pop, strength=None):
    """The evidence behind each win rate, so a reviewer can see what was smoothed.

    Reported next to the prior means it feeds: a baseline built from a 5-game cell and
    one built from a 5,000-game cell are not the same object, and this is where the
    difference is countable instead of assertable.
    """
    s = WIN_PRIOR if strength is None else float(strength)
    cells = []
    for pos in pop:
        for hero in HERO_IDS:
            n = pop[pos]["counts"].get(hero, 0)
            w = pop[pos]["wins"].get(hero, 0)
            if n:
                cells.append({"position": pos, "hero": hero, "n": n, "w": w,
                              "raw": w / float(n),
                              "shrunk": (w + s * 0.5) / (n + s)})
    missing = [{"position": p, "hero": h} for p in pop for h in HERO_IDS
               if not pop[p]["counts"].get(h, 0)]
    raws = [c["raw"] for c in cells]
    shr = [c["shrunk"] for c in cells]
    return {
        "cells": len(pop) * HERO_COUNT,
        "cells_with_games": len(cells),
        "cells_without_games": missing,
        "smoothing": {"pseudo_observations": s, "prior_mean": 0.5,
                      "calibrated": False,
                      "note": "win-rate smoothing is separate from the pick-share "
                              "smoothing DATA-002 uses (ALPHA=%s); the strength is a "
                              "declared assumption, see win_prior_sensitivity" % ALPHA},
        "thin_cells_below_100_games": sum(1 for c in cells if c["n"] < 100),
        "raw_range": [min(raws), max(raws)] if raws else None,
        "shrunk_range": [min(shr), max(shr)] if shr else None,
        "widest_shrink": sorted(cells, key=lambda c: -abs(c["raw"] - c["shrunk"]))[:5],
    }


def win_prior_sensitivity(pop, agg, min_n=DEFAULT_MIN_N, strengths=WIN_PRIOR_SWEEP):
    """What four smoothing strengths would do, so 200 is not mistaken for measured.

    The strength only ever touches the synergy baseline (counter rows ignore it: their
    prior is 0.5 whatever it is). The point of the table is the last column: it cannot
    change a single pair verdict while the largest n is 6, because tier() refuses
    anything under min_n before the prior is consulted. If a future sample ever makes
    the choice matter, this table is where it would show.

    Only above-floor cells are graded. tier() returns "insufficient" on n < min_n
    before it ever looks at the interval, so a below-floor cell's verdict cannot depend
    on the prior -- running the full posterior for 7,341 of them four times would cost
    16 s to confirm a fact the first line of tier() already states. The equivalence is
    pinned by a test that builds a 400-observation pair and checks this function agrees
    with observed_rows() at two different strengths.
    """
    out = []
    for s in strengths:
        rates = hero_win_rates(pop, s)
        above = {"facing": {}, "synergy": {}}
        syn, max_n = [], {}
        for kind in ("facing", "synergy"):
            max_n[kind] = max((c["n"] for c in agg[kind].values()), default=0)
            for key, cell in agg[kind].items():
                if kind == "synergy":
                    a0, b0, mean, _basis = synergy_prior(
                        rates.get((key[0], key[2])), rates.get((key[1], key[3])))
                    syn.append(mean)
                if cell["n"] >= min_n:
                    above[kind][key] = cell
        usable = {"facing": 0, "synergy": 0}
        if above["facing"] or above["synergy"]:
            graded = observed_rows(above, rates, min_n, PRIOR_STRENGTH)
            for kind in ("facing", "synergy"):
                counts = tier_counts([r for r in graded if r["kind"] == kind])
                usable[kind] = counts["moderate"] + counts["strong"]
        detail = marginal_detail(pop, s)
        out.append({
            "win_prior": s,
            "calibrated": False,
            "marginal_shrunk_range": detail["shrunk_range"],
            "marginal_raw_range": detail["raw_range"],
            "five_of_five_hero_rate": (5.0 + s * 0.5) / (5.0 + s),
            "synergy_prior_mean_range": [min(syn), max(syn)] if syn else None,
            "usable_pairs_at_min_n": usable,
            "max_n": max_n,
        })
    return out


def pick_prob(pop, pos, hero):
    d = pop[pos]
    return (d["counts"].get(hero, 0) + ALPHA) / (d["total"] + ALPHA * HERO_COUNT)


def combo_rates(pop, kind, pos_a, pos_b):
    """Per-pair weekly rate at s=1 and M=1: the shape, before any parameter is applied.

    facing: P(hero_a at pos_a) * P(hero_b at pos_b), one lane meeting per match.
    synergy: 2 * P(hero_a at pos_a) * P(hero_b at pos_b) for hero_a != hero_b, one
    observation per team per unordered position pair, so the two teams are the
    factor of two and the two orderings of the heroes are two different keys.
    """
    pa = {h: pick_prob(pop, pos_a, h) for h in HERO_IDS}
    pb = {h: pick_prob(pop, pos_b, h) for h in HERO_IDS}
    if kind == "facing":
        return [pa[ha] * pb[hb] for ha in HERO_IDS for hb in HERO_IDS]
    return [2.0 * pa[ha] * pb[hb]
            for ha in HERO_IDS for hb in HERO_IDS if ha != hb]


class Projection:
    """Sorted per-combo rates, so a sweep is a bisect instead of a re-sum.

    The whole projection is linear in the ranked share and the number of weeks, so
    every (s, weeks, min_n) cell is a threshold on the same sorted array. Recomputing
    the 147k-element product per cell would be both slow and a second implementation
    of the same formula, which is how two numbers start disagreeing.
    """

    def __init__(self, pop, m_alp=M_ALP):
        self.m_alp = m_alp
        self.combos = {}
        for kind, pairs in (("facing", FACING), ("synergy", SYNERGY_POS)):
            for pos_a, pos_b in pairs:
                rates = sorted(combo_rates(pop, kind, pos_a, pos_b))
                suffix = [0.0] * (len(rates) + 1)
                for i in range(len(rates) - 1, -1, -1):
                    suffix[i] = suffix[i + 1] + rates[i]
                self.combos[(kind, pos_a, pos_b)] = (rates, suffix)

    def combo(self, kind, pos_a, pos_b, s, weeks, min_n):
        rates, suffix = self.combos[(kind, pos_a, pos_b)]
        m = self.m_alp * s
        threshold = min_n / float(weeks * m)
        i = bisect.bisect_left(rates, threshold)
        reaching = len(rates) - i
        mass = suffix[0]
        head = self._head_median_weeks(rates, m, min_n, frac=0.90)
        return {
            "basis": PROJECTED,
            "kind": kind,
            "position_a": pos_a,
            "position_b": pos_b,
            "s": s,
            "weeks": weeks,
            "min_n": min_n,
            "pairs": len(rates),
            "reaching": reaching,
            "share_of_pairs": reaching / float(len(rates)),
            "expected_observations_per_week": m * mass,
            "share_of_observations": (suffix[i] / mass) if mass else 0.0,
            "mean_observations_per_pair": weeks * m * mass / len(rates),
            "head_median_weeks": head,
        }

    @staticmethod
    def _head_median_weeks(rates, m, min_n, frac=0.90):
        """Median weeks over the pairs that carry the top `frac` of the mass.

        The median over all pairs is meaningless: two heroes nobody picks at those
        positions have a rate near zero and a time-to-threshold near infinity, and
        they dominate the count while contributing nothing to what a player sees.
        """
        total = sum(rates)
        if not total:
            return None
        cut, acc = len(rates), 0.0
        for i in range(len(rates) - 1, -1, -1):
            acc += rates[i]
            if acc / total >= frac:
                cut = len(rates) - i
                break
        head = rates[len(rates) - cut:]
        weeks = sorted(min_n / (m * r) for r in head if r > 0)
        return weeks[len(weeks) // 2] if weeks else None

    def table(self, s, weeks, min_n):
        rows = []
        for kind, pairs in (("facing", FACING), ("synergy", SYNERGY_POS)):
            for pos_a, pos_b in pairs:
                rows.append(self.combo(kind, pos_a, pos_b, s, weeks, min_n))
        return rows

    def totals(self, s, weeks, min_n):
        rows = self.table(s, weeks, min_n)
        out = {}
        for kind in ("facing", "synergy"):
            sel = [r for r in rows if r["kind"] == kind]
            pairs = sum(r["pairs"] for r in sel)
            reaching = sum(r["reaching"] for r in sel)
            mass = sum(r["expected_observations_per_week"] for r in sel)
            covered = sum(r["share_of_observations"] * r["expected_observations_per_week"]
                          for r in sel)
            out[kind] = {
                "position_combinations": len(sel),
                "pairs": pairs,
                "reaching": reaching,
                "share_of_pairs": reaching / float(pairs),
                "share_of_observations": covered / mass if mass else 0.0,
                "expected_observations_per_week": mass,
            }
        return out

    def sweep(self, s_values=S_VALUES, week_values=WEEK_VALUES, n_values=N_VALUES):
        rows = []
        for s in s_values:
            for weeks in week_values:
                for min_n in n_values:
                    t = self.totals(s, weeks, min_n)
                    rows.append({
                        "basis": PROJECTED, "s": s, "weeks": weeks, "min_n": min_n,
                        "facing": t["facing"], "synergy": t["synergy"],
                    })
        return rows


# ---------------------------------------------------------------------------
def settled_epoch():
    return S0.volume_section()["settled_week"]["epoch"]


def summarise_observed(rows, observations, matches, anomalies, min_n=DEFAULT_MIN_N):
    """The observed half of the practical table: what the sample can and cannot say."""
    by_n = collections.Counter(r["n"] for r in rows)
    ranks = {
        "pairs": len(rows),
        "observations": observations,
        "matches": matches,
        "max_n": max(by_n) if by_n else 0,
        "tiers": tier_counts(rows),
        "tiers_current_patch": tier_counts(rows, "tier_current_patch"),
        "pairs_at_or_above_min_n": sum(1 for r in rows if r["n"] >= min_n),
        "observation_counts": dict(sorted(by_n.items())),
        "anomalies": anomalies,
    }
    best = rows[0] if rows else None
    ranks["largest_pair"] = ({k: best[k] for k in
                              ("kind", "position_a", "position_b", "hero_a", "hero_b",
                               "n", "k", "raw", "shrunk", "ci_lo", "ci_hi", "tier")}
                             if best else None)
    ranks["why_not"] = (
        "the sample is a %d-match leaderboard-seed draw, not a random draw of the "
        "population (DATA-002 measured this), and its largest pair has n=%d; no pair "
        "reaches the %d-observation floor, so no pair-level counter or synergy claim "
        "is supportable from observations alone" % (matches, ranks["max_n"], min_n))
    return ranks
