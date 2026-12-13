#!/usr/bin/env python3
"""Command line front end for the marginal-win-rate recommendation prototype.

One position in, a short ranked list out, with the evidence printed next to every row.
The output is deliberately awkward about uncertainty: it would rather return three rows
and say why than five rows and let the last two look like the first three.
"""
import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import recommend as R


def normalise_position(tok):
    t = str(tok).strip().upper()
    if t.isdigit():
        i = int(t)
        if 1 <= i <= len(R.POSITIONS):
            return "POSITION_%d" % i
    if t.startswith("POSITION_") and t[9:].isdigit():
        i = int(t[9:])
        if 1 <= i <= len(R.POSITIONS):
            return "POSITION_%d" % i
    raise SystemExit("position must be 1-%d or POSITION_1-...POSITION_%d, got %r"
                     % (len(R.POSITIONS), len(R.POSITIONS), tok))


def parse_heroes(values, flag):
    """Every --picked/--banned/--exclude value, ids or internal names, deduplicated."""
    out, bad = [], []
    for v in values or []:
        for piece in str(v).replace(";", ",").split(","):
            if not piece.strip():
                continue
            try:
                out.append(R.resolve_token(piece))
            except ValueError as exc:
                bad.append("%s %s: %s" % (flag, piece.strip(), exc))
    if bad:
        raise SystemExit("\n".join(bad))
    return sorted(set(out))


def render(res):
    c = res["context"]
    lines = []
    lines.append("[position] %s  settled week %d  %s picks  %d heroes (%d with a cell)"
                 % (res["position"], res["settled_week_epoch"],
                    format(c["position_total_picks"], ","),
                    c["heroes_in_universe"], c["heroes_with_a_cell"]))
    t = c["cells_by_tier"]
    lines.append("[evidence] floor n=%d | strong %d, moderate %d, weak %d, insufficient %d, "
                 "no cell %d | median n=%s | median shrunk %s"
                 % (res["min_n"], t.get("strong", 0), t.get("moderate", 0),
                    t.get("weak", 0), t.get("insufficient", 0), t.get("no_cell", 0),
                    format(int(c["median_cell_n"]), ","), R.pct(c["median_shrunk"])))
    key_note = ("ci_lo (the lo column)"
                if res["rank_by"] == "ci_lo" else "shrunk (the first percentage column)")
    lines.append("[scoring]  hero-by-position win rate, shrunk with WIN_PRIOR=%g "
                 "(uncalibrated), ranked by %s | no counter or synergy term"
                 % (res["win_prior"], key_note))
    lines.append("")
    if res["picks"]:
        # `lo` is printed as its own column because it is the default ranking key, and a
        # list that looks unsorted on the column a reader checks first reads as a bug.
        lines.append("  %-4s %-20s %8s %7s %8s %-10s %9s"
                     % ("#", "hero", "shrunk", "lo", "n", "evidence", "vs 0.5"))
        for p in res["picks"]:
            lines.append("  %-4d %-20s %7.1f%% %6.1f%% %8s %-10s %+8.1fpp"
                         % (p["rank"], p["name"], 100 * p["shrunk"], 100 * p["ci_lo"],
                            format(p["n"], ","), p["tier"],
                            100 * (p["shrunk"] - 0.5)))
        lines.append("  (lo = lower end of the 95%% credible interval %s; full intervals "
                     "are in the JSON)" % ("- the ranking key" if res["rank_by"] == "ci_lo"
                                           else "- not the ranking key here"))
    else:
        lines.append("  (no candidate clears the '%s' bar at this position)"
                     % res["min_tier"])
    for s in res["shortfall"]:
        lines.append("")
        lines.append("  note: %s" % s)
    if res["cut"] and res["cut"]["tied"]:
        lines.append("")
        lines.append("  note: #%d %s and #%d %s differ by %.1fpp on the ranking key; the "
                     "cut between them is arbitrary"
                     % (len(res["picks"]), res["cut"]["last_returned"],
                        len(res["picks"]) + 1, res["cut"]["first_left_out"],
                        abs(res["cut"]["margin_pp"])))
    sep = res["separation"]
    lines.append("")
    lines.append("[reading]  %s" % sep["note"])

    if res["excluded"]:
        lines.append("")
        lines.append("[excluded by caller] %d" % len(res["excluded"]))
        for e in res["excluded"]:
            lines.append("  %-20s %s" % (e["name"], e["detail"]))

    if res["not_recommended"]:
        lines.append("")
        lines.append("[next in line, not returned]")
        for e in res["not_recommended"]:
            lines.append("  %-20s %-10s %s  n=%s"
                         % (e["name"], e["tier"], R.pct(e["shrunk"]),
                            format(e["n"], ",")))

    if res["withheld"]:
        lines.append("")
        lines.append("[withheld: not enough evidence to rank] showing %d of %d"
                     % (len(res["withheld"]), res["counts"]["withheld_total"]))
        for e in res["withheld"]:
            raw = R.pct(e["raw"]) if e["raw"] is not None else "n/a"
            lines.append("  %-20s raw %-7s n=%-7s %-12s %s"
                         % (e["name"], raw, format(e["n"], ","), e["why"], e["detail"]))
    return "\n".join(lines)


def write_outputs(outdir, res):
    os.makedirs(outdir, exist_ok=True)
    stem = os.path.join(outdir, "recommend-%s" % res["position"].lower())
    with open(stem + ".json", "w", encoding="utf-8", newline="\n") as f:
        json.dump(res, f, ensure_ascii=False, indent=1, sort_keys=True)
        f.write("\n")
    with open(stem + ".txt", "w", encoding="utf-8", newline="\n") as f:
        f.write(render(res) + "\n")
    return stem + ".json", stem + ".txt"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--position", required=True,
                    help="1-5 or POSITION_1-5 (the data's own index; the usual "
                         "1=carry..5=hard-support reading is a convention, not verified)")
    ap.add_argument("--picked", action="append", default=[],
                    help="heroes already picked, ids or names, comma separated")
    ap.add_argument("--banned", action="append", default=[],
                    help="heroes already banned, ids or names, comma separated")
    ap.add_argument("--exclude", action="append", default=[],
                    help="anything else to keep out of the pool")
    ap.add_argument("--top", type=int, default=5)
    ap.add_argument("--min-n", type=int, default=R.M.DEFAULT_MIN_N,
                    help="games below which no estimate is offered (default 30)")
    ap.add_argument("--min-tier", default="moderate",
                    choices=("weak", "moderate", "strong"),
                    help="weakest evidence level allowed into the returned list")
    ap.add_argument("--rank-by", default="ci_lo", choices=("shrunk", "ci_lo"),
                    help="shrunk = best estimate; ci_lo = conservative lower bound")
    ap.add_argument("--strength", type=float, default=None,
                    help="win-rate prior strength (default %g, uncalibrated)" % R.M.WIN_PRIOR)
    ap.add_argument("--out", default=None, help="write recommend-<pos>.json/.txt here")
    ap.add_argument("--json", action="store_true", help="print the result object only")
    a = ap.parse_args(argv)

    pos = normalise_position(a.position)
    exclude = parse_heroes(a.picked + a.banned + a.exclude, "--picked/--banned/--exclude")
    # The range checks live on the computation entry, not here: `--strength nan` parses as a
    # float and only fails once it reaches the posterior. This catches whatever that entry
    # refuses and prints it as a one-line message instead of a traceback.
    try:
        res = R.recommend(pos, exclude=exclude, top=a.top, min_n=a.min_n,
                          min_tier=a.min_tier, rank_by=a.rank_by, strength=a.strength)
    except (TypeError, ValueError) as exc:
        raise SystemExit("invalid argument: %s" % exc)

    if a.out:
        j, t = write_outputs(a.out, res)
        if not a.json:
            sys.stderr.write("[wrote] %s\n[wrote] %s\n" % (j, t))

    if a.json:
        print(json.dumps(res, ensure_ascii=False, indent=1, sort_keys=True))
    else:
        print(render(res))
    return 0


if __name__ == "__main__":
    sys.exit(main())
