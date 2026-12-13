"""Rank one position's heroes by their own win rate, and say how strong the evidence is.

What this is: for one position, the hero-by-position win rate of the settled week,
shrunk toward 0.5 by WIN_PRIOR pseudo-observations, with a 95% Beta interval and the
evidence tier DATA-003 already defines. Every number here comes from
`(position, hero, picks, wins)` -- nothing else.

What this is not: a counter or synergy model. DATA-003 measured 0 of 7,341 hero pairs
reaching n>=30, so a pair term in a score would be a prior presented as a measurement.
Filtering a picked hero removes it from the pool and shifts nothing else, because there
is no pair term to shift.

Nor is `shrunk` a causal quantity. It is the win rate of teams that happened to have
this hero in this position. Hero strength, player skill, pick order and the rest of the
draft are all inside that single number; picking the hero does not transfer it.
"""
import functools
import os
import statistics
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)


def _data003_tools():
    """Locate POC-DATA-003/tools, which owns the loaders, priors and tier rule.

    Reused rather than reimplemented: two copies of `tier()` would drift, and the
    review of DATA-003 was about exactly that kind of second definition appearing.
    DATA003_TOOLS overrides for a bundle that ships the modules elsewhere.
    """
    env = os.environ.get("DATA003_TOOLS")
    if env:
        return env
    repo = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
    return os.path.join(repo, "poc", "POC-DATA-003", "tools")


_D3 = _data003_tools()
if _D3 not in sys.path:
    sys.path.insert(0, _D3)

import pairs_model as M                       # reuse the DATA-003 loaders, priors, tiers

POSITIONS = M.POSITIONS
TIER_ORDER = {"no_cell": -1, "insufficient": 0, "weak": 1, "moderate": 2, "strong": 3}
TIER_WORD = {"no_cell": "no cell", "insufficient": "insufficient",
             "weak": "weak", "moderate": "moderate", "strong": "strong"}


@functools.lru_cache(maxsize=1)
def hero_names():
    """{id: 'antimage'} from constants.heroes -- the same catalogue R1 draws HERO_IDS from.

    Only the internal name is available. A display name would have to be typed by hand,
    and a hand-typed name is a place for an error to look like data.
    """
    cat = M.S0.load("catalog_heroes")["data"]["constants"]["heroes"]
    return {int(h["id"]): h["name"].replace("npc_dota_hero_", "") for h in cat}


@functools.lru_cache(maxsize=2)
def population(epoch=None):
    """Per-position picks and wins for the settled week, cached: it is ~5 API dumps."""
    return M.population_week(M.settled_epoch() if epoch is None else epoch)


def name_of(hero):
    return hero_names().get(int(hero), str(hero))


def resolve_token(token):
    """Accept a hero id or an internal name; return the id or raise with a useful message."""
    tok = str(token).strip().lower()
    if not tok:
        raise ValueError("empty hero reference")
    if tok.isdigit():
        hid = int(tok)
        if hid not in hero_names():
            raise ValueError(
                "hero id %d is not in constants.heroes (%d heroes, ids up to %d with gaps)"
                % (hid, len(hero_names()), max(hero_names())))
        return hid
    for hid, nm in hero_names().items():
        if nm == tok:
            return hid
    raise ValueError("no hero named %r; pass the id or the internal name (e.g. antimage)" % tok)


def cell_rows(pos, strength=None, min_n=M.DEFAULT_MIN_N, epoch=None):
    """Every hero in one position, with its evidence attached.

    A hero with no games still appears, as `no_cell`: dropping it would make the
    position look like it had fewer candidates than it has, and the count of such
    heroes is itself a data-coverage fact worth printing.
    """
    s = M.WIN_PRIOR if strength is None else float(strength)
    pop = population(epoch)
    d = pop[pos]
    total = float(d["total"])
    rows = []
    for hero in M.HERO_IDS:
        n = int(d["counts"].get(hero, 0))
        w = int(d["wins"].get(hero, 0))
        if n == 0:
            rows.append({
                "hero": hero, "name": name_of(hero), "n": 0, "w": 0,
                "raw": None, "shrunk": None, "ci_lo": None, "ci_hi": None,
                "half_width": None, "tier": "no_cell", "tier_rank": TIER_ORDER["no_cell"],
                "tier_reason": "no All Pick Ranked games in the settled week",
                "pick_share": 0.0,
            })
            continue
        post = M.posterior(w, n, s * 0.5, s * 0.5)
        tier, reason = M.tier(n, post["ci_lo"], post["ci_hi"], min_n)
        rows.append({
            "hero": hero, "name": name_of(hero), "n": n, "w": w,
            "raw": post["raw"], "shrunk": post["shrunk"],
            "ci_lo": post["ci_lo"], "ci_hi": post["ci_hi"],
            "half_width": (post["ci_hi"] - post["ci_lo"]) / 2.0,
            "tier": tier, "tier_rank": TIER_ORDER[tier], "tier_reason": reason,
            "pick_share": M.pick_prob(pop, pos, hero),
        })
    for r in rows:
        r["pick_share_of_position"] = (r["pick_share"] / (total / M.HERO_COUNT)) if total else None
    return rows


def position_context(pos, strength=None, min_n=M.DEFAULT_MIN_N, epoch=None):
    """The denominators a reader needs to judge the ranking itself."""
    rows = cell_rows(pos, strength, min_n, epoch)
    seen = [r for r in rows if r["n"] > 0]
    shr = sorted(r["shrunk"] for r in seen)
    weight = sum(r["n"] for r in seen)
    tiers = {}
    for r in rows:
        tiers[r["tier"]] = tiers.get(r["tier"], 0) + 1
    return {
        "position": pos,
        "position_total_picks": int(population(epoch)[pos]["total"]),
        "heroes_in_universe": len(M.HERO_IDS),
        "heroes_with_a_cell": len(seen),
        "heroes_without_a_cell": len(rows) - len(seen),
        "minimum_cell_n": min((r["n"] for r in seen), default=0),
        "median_cell_n": statistics.median([r["n"] for r in seen]) if seen else 0,
        "max_cell_n": max((r["n"] for r in seen), default=0),
        "median_shrunk": statistics.median(shr) if shr else None,
        "pick_weighted_shrunk": (sum(r["shrunk"] * r["n"] for r in seen) / weight) if weight else None,
        "cells_by_tier": tiers,
        "observed_floor": {
            "min_n": min_n,
            "why": "below this many games no estimate is offered at all, and the row is "
                   "reported as insufficient instead of ranked",
        },
        "baseline": {
            "value": 0.5,
            "basis": "each match has one winner per position, so the pick-weighted mean "
                     "win rate of a position is 0.5 by construction; 0.5 is the "
                     "no-information baseline, not the average hero",
        },
    }


def _sort_key(row, rank_by):
    if rank_by == "ci_lo":
        return (-row["ci_lo"], -row["shrunk"], -row["n"], row["hero"])
    if rank_by == "shrunk":
        return (-row["shrunk"], -row["ci_lo"], -row["n"], row["hero"])
    raise ValueError("rank_by must be 'shrunk' or 'ci_lo', not %r" % (rank_by,))


def _reason(row, ctx):
    med = ctx["median_shrunk"]
    vs_base = (row["shrunk"] - 0.5) * 100.0
    parts = [
        "n=%s, %s shrunk (raw %s)" % (format(row["n"], ","),
                                      pct(row["shrunk"]), pct(row["raw"])),
        "95%% CI %s-%s (half-width %.3f)" % (pct(row["ci_lo"]), pct(row["ci_hi"]),
                                             row["half_width"]),
        "%s evidence: %s" % (TIER_WORD[row["tier"]], row["tier_reason"]),
    ]
    if med is not None:
        parts.append("%s vs 0.5 baseline, %s vs position median %s"
                     % (signed(vs_base), signed((row["shrunk"] - med) * 100.0), pct(med)))
    parts.append("occupies %.2f%% of this position's slots"
                 % (100.0 * row["pick_share"]))
    return "; ".join(parts)


def pct(x):
    return "%.1f%%" % (100.0 * x) if x is not None else "n/a"


def signed(pp):
    return "%+.1fpp" % pp


def recommend(pos, exclude=(), top=5, min_n=M.DEFAULT_MIN_N, min_tier="moderate",
              rank_by="ci_lo", strength=None, epoch=None):
    """The top candidates, what was withheld and why, and the denominators behind them.

    `min_tier` defaults to moderate: a hero that clears the observation floor but whose
    interval is still wide enough to contain both a 45% and a 55% win rate is not a
    recommendation, it is a placeholder. Set it to 'weak' to see those rows labelled
    instead of dropped, or 'strong' to see how few survive.

    `rank_by` defaults to ci_lo, the lower end of the interval, and that is a deliberate
    choice rather than a taste: on POSITION_2 a 91-game row (dark_seer, raw 63.7%) ranks
    fourth by point estimate ahead of a 5,319-game row, because 200 pseudo-observations
    only pulls 63.7% down to 54.3%. Ranking on the lower bound demotes it without needing
    a second rule. `--rank-by shrunk` shows the point-estimate order for comparison.
    """
    if min_tier not in TIER_ORDER or min_tier in ("no_cell", "insufficient"):
        raise ValueError("min_tier must be one of weak/moderate/strong")
    if top < 1:
        raise ValueError("top must be >= 1")

    rows = cell_rows(pos, strength, min_n, epoch)
    ctx = position_context(pos, strength, min_n, epoch)
    excluded = set(int(h) for h in exclude)
    by_hero = {r["hero"]: r for r in rows}

    dropped = []
    for hid in sorted(excluded):
        r = by_hero.get(hid)
        dropped.append({"hero": hid, "name": name_of(hid), "why": "excluded",
                        "detail": "removed by the caller (picked, banned or manual)",
                        "n": r["n"] if r else None,
                        "shrunk": r["shrunk"] if r else None,
                        "tier": r["tier"] if r else None})

    pool = [r for r in rows if r["hero"] not in excluded]
    eligible = [r for r in pool if r["tier_rank"] >= TIER_ORDER[min_tier]]
    eligible.sort(key=lambda r: _sort_key(r, rank_by))

    picks = []
    for i, r in enumerate(eligible[:top], start=1):
        row = dict(r)
        row["rank"] = i
        row["reason"] = _reason(r, ctx)
        picks.append(row)

    # The interesting rows are the ones just outside the cut: a candidate that clears the
    # tier but not the cut, and a candidate whose win rate looks high but whose sample is
    # too thin to say so. Both are shown, because both are what a reader would otherwise
    # assume had been considered and rejected on merit.
    rest = eligible[top:]
    not_recommended = []
    for r in rest[:top]:
        not_recommended.append({"hero": r["hero"], "name": r["name"], "why": "below_cut",
                                "detail": "clears the evidence floor but ranks outside the top %d" % top,
                                "n": r["n"], "shrunk": r["shrunk"],
                                "ci_lo": r["ci_lo"], "ci_hi": r["ci_hi"], "tier": r["tier"]})

    withheld = []
    for r in pool:
        if r["tier_rank"] >= TIER_ORDER[min_tier]:
            continue
        if r["n"] == 0:
            why, detail = "no_cell", "no All Pick Ranked games in the settled week"
        elif r["n"] < min_n:
            why = "below_floor"
            detail = "n=%d is below the %d-game floor" % (r["n"], min_n)
        else:
            why = "below_tier"
            detail = "n=%d clears the floor but the interval is too wide (%s)" % (
                r["n"], r["tier_reason"])
        withheld.append({"hero": r["hero"], "name": r["name"], "why": why,
                         "detail": detail, "n": r["n"], "shrunk": r["shrunk"],
                         "raw": r["raw"], "ci_lo": r["ci_lo"], "ci_hi": r["ci_hi"],
                         "tier": r["tier"]})
    # Sorted by the same key as the ranking, so the list reads as "the ones that would
    # have contested the top 5 if the evidence had been there" rather than as a dump.
    withheld.sort(key=lambda r: (-(r["shrunk"] if r["shrunk"] is not None else -1.0),
                                 -(r["n"] or 0), r["hero"]))

    shortfall = []
    if len(picks) < top:
        shortfall.append(
            "only %d of the requested %d rows reach '%s' at this position; the list is "
            "short on purpose rather than padded with weaker evidence"
            % (len(picks), top, min_tier))

    # Where the cut falls, and whether it means anything. A fifth and sixth row that
    # differ by 0.0pp are the same recommendation printed twice, and saying so is cheaper
    # than letting the reader treat the boundary as a finding.
    cut = None
    if picks and rest:
        key = "ci_lo" if rank_by == "ci_lo" else "shrunk"
        margin = (picks[-1][key] - rest[0][key]) * 100.0
        cut = {
            "last_returned": picks[-1]["name"],
            "first_left_out": rest[0]["name"],
            "margin_pp": margin,
            "tied": abs(margin) < 0.5,
            "note": "the cut is not a finding: these two rows are within %.1fpp on the "
                    "ranking key" % abs(margin) if abs(margin) < 0.5 else None,
        }

    # How many ranks this position can tell apart. The intervals of the top rows overlap,
    # so "which of the first three is best" is not a question this data answers; "is this
    # row better than the middle of the pool" is. Recording the run of >=1pp gaps from the
    # top keeps that distinction in the output instead of in a sentence nobody reads.
    key = "ci_lo" if rank_by == "ci_lo" else "shrunk"
    gaps_all = [(eligible[i][key] - eligible[i + 1][key]) * 100.0
                for i in range(len(eligible) - 1)]
    prefix = 1 if gaps_all else 0
    for g in gaps_all:
        if g >= 1.0:
            prefix += 1
        else:
            break
    separation = {
        "key": key,
        "adjacent_gaps_pp": [round(g, 3) for g in gaps_all],
        "distinguishable_prefix": prefix,
        "threshold_pp": 1.0,
        "note": ("the first %d rows are each at least 1pp apart from the next; beyond "
                 "that the gap is inside the intervals, so those rows are one tier rather "
                 "than an order" % prefix) if prefix >= 2 else
                ("no two adjacent rows are 1pp apart, so the whole list is one tier: read "
                 "it as a shortlist, not as a ranking"),
    }

    return {
        "position": pos,
        "requested_top": top,
        "rank_by": rank_by,
        "min_tier": min_tier,
        "min_n": min_n,
        "win_prior": (M.WIN_PRIOR if strength is None else float(strength)),
        "win_prior_calibrated": False,
        "settled_week_epoch": int(M.settled_epoch() if epoch is None else epoch),
        "context": ctx,
        "picks": picks,
        "not_recommended": not_recommended,
        "withheld": withheld[:2 * top],
        "excluded": dropped,
        "shortfall": shortfall,
        "cut": cut,
        "separation": separation,
        "uses_counter_or_synergy": False,
        "counts": {
            "universe_total": len(rows),
            "eligible": len(eligible),
            "returned": len(picks),
            "excluded": len(dropped),
            "below_cut": max(0, len(eligible) - len(picks)),
            "below_floor": sum(1 for r in withheld if r["why"] == "below_floor"),
            "below_tier": sum(1 for r in withheld if r["why"] == "below_tier"),
            "no_cell": sum(1 for r in withheld if r["why"] == "no_cell"),
            "withheld_total": len(withheld),
            "identity": "universe_total == eligible + withheld_total + excluded; "
                        "below_cut is the part of eligible that was not returned",
        },
    }


def sweep(pos, strength=None, min_n=M.DEFAULT_MIN_N, tiers=("moderate", "strong")):
    """How many candidates survive each evidence bar -- the honest version of "coverage"."""
    rows = cell_rows(pos, strength, min_n)
    out = {"position": pos, "min_n": min_n}
    for t in tiers:
        out[t] = sum(1 for r in rows if r["tier_rank"] >= TIER_ORDER[t])
    return out
