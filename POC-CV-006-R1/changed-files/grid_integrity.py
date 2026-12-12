"""Structural, uniqueness and cross-source integrity of the All-Pick grid table.

`asset_check.py` answers one question: *was this table derived from the client
that is installed right now?*  It compares the recorded build, the hero-card
fingerprint and the template bank.  A table can answer "yes" to all three and
still be wrong:

* the same hero may appear in two cells (a merge artefact, a hand edit);
* a hero may sit in the wrong attribute group, or in a column the layout does
  not have (`all` draws four columns, the other groups six -- an entry at
  `all:r:4` is outside the lattice and would never be drawn, so it is a
  mis-mapping, not a spare slot);
* a hero may be named that the client no longer ships, or that has no picker
  art -- recognition would then score a tile against a template that cannot
  correspond to it.

None of those change the build stamp, so the version gate cannot see them.
This module is the second half of the guard: it reads the table and the
client-derived roster and refuses a table that is not internally coherent.

Two layers, deliberately separated by what they need:

    structure()          reads only the table + data/heroes.json + the client
                         asset index.  No screenshots.  This is what the runtime
                         guard (`tools/grid_table.py`) calls, so it must hold on
                         a machine that has no test archive.
    order_consistency()  needs the archived frames the table was voted from
                         (`testdata/diag-out`).  It re-derives the vote and
                         checks the table is that consensus, and that no frame
                         is shifted by one cell relative to it.  Build/test
                         evidence, never a runtime dependency.

Scope note: the client index is used here as a *roster and art census*, not as a
provenance claim.  Whether the index itself is current is `tools/asset_index.py`
's question; asking it twice would make one guard depend on the other's verdict
for the wrong reason.
"""
import json
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GRID = os.path.join(ROOT, "data", "grid_order.json")
HEROES_JSON = os.path.join(ROOT, "data", "heroes.json")
INDEX = os.path.join(ROOT, "data", "client_assets_index.json")
DIAG_OUT = os.path.join(ROOT, "testdata", "diag-out")

SLOT_RE = re.compile(r"(str|agi|int|all):(\d+):(\d+)")
HERO_PREFIX = "npc_dota_hero_"

# Rows per group.  `layout.slots()` enumerates `range(6)`; the reference layout
# carries the column count per group but not the row count, so it is stated here
# once and cross-checked against `layout.REF["cols"]` below.
ROWS = 6

# Thresholds for the order layer.  Both are set from measurement on the archive,
# not chosen to make a run pass: the four scenes agree with the table on
# 98.67%..100% of the slots they share, and no scene matches the table under a
# +/-1 cell shift on a single slot (0/94, 0/90, 0/75, 0/86).  A table that is
# really shifted produces the opposite pattern, so the gap between the two
# regimes is wide and the cut is placed in the middle of it.
MIN_SCENE_AGREEMENT = 0.95
MAX_SHIFT_MATCH = 0.10


def _check(name, ok, expected=None, actual=None, note=""):
    return {"name": name, "ok": bool(ok), "expected": expected,
            "actual": actual, "note": note}


def _lattice():
    """attr -> (rows, cols), from the reference layout rather than a copy."""
    from layout import REF
    return {a: (ROWS, n) for a, n in zip(REF["attrs"], REF["cols"])}


def short(hero_id):
    return (hero_id or "").replace(HERO_PREFIX, "")


def parse_slot(slot_id):
    """`<attr>:<row>:<col>` -> (attr, row, col), or None when it is not one."""
    m = SLOT_RE.fullmatch(slot_id or "")
    return (m.group(1), int(m.group(2)), int(m.group(3))) if m else None


# --------------------------------------------------------------- structure ---
def structure(path=GRID, heroes_json=HEROES_JSON, index_path=INDEX):
    """Is the table internally coherent and consistent with the client roster?

    Returns {ok, status, problems[], checks[]}.  `ok` is False when any check
    fails; the caller must then treat the table as unusable (the runtime guard
    turns that into `fallback_scan`, not into a warning).
    """
    checks = []
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except FileNotFoundError:
        return {"ok": False, "status": "table_missing",
                "problems": ["integrity.table_readable"],
                "checks": [_check("integrity.table_readable", False, path, None,
                                  "grid table not found")]}

    slots = data.get("slots")
    if not isinstance(slots, dict) or not slots:
        return {"ok": False, "status": "table_empty",
                "problems": ["integrity.table_shape"],
                "checks": [_check("integrity.table_shape", False,
                                  "a non-empty slots object", type(slots).__name__,
                                  "nothing to recognise against")]}

    lat = _lattice()

    # 1. Slot ids parse and lie inside the lattice the picker actually draws.
    bad_ids, out_of_lattice = [], []
    for sid in slots:
        pos = parse_slot(sid)
        if pos is None:
            bad_ids.append(sid)
            continue
        attr, row, col = pos
        rows, cols = lat.get(attr, (0, 0))
        if row >= rows or col >= cols:
            out_of_lattice.append(f"{sid} (lattice {rows}x{cols})")
    checks.append(_check(
        "integrity.slot_ids", not bad_ids, "every key is <attr>:<row>:<col>",
        f"{len(bad_ids)} malformed", "e.g. " + ", ".join(bad_ids[:3])))
    checks.append(_check(
        "integrity.slot_lattice", not out_of_lattice,
        "every slot inside the drawn lattice " + ", ".join(
            f"{a}:{r}x{c}" for a, (r, c) in sorted(lat.items())),
        f"{len(out_of_lattice)} outside", "e.g. " + ", ".join(out_of_lattice[:3])))

    # 2. One cell, one entry.  Keys are unique by construction, so this is about
    #    two spellings of one coordinate ("agi:0:1" vs "agi:00:1").
    seen, dup_cells = {}, []
    for sid in slots:
        pos = parse_slot(sid)
        if pos and pos in seen:
            dup_cells.append(f"{seen[pos]} == {sid}")
        seen.setdefault(pos, sid)
    checks.append(_check("integrity.cells_unique", not dup_cells,
                         "one entry per (attr,row,col)", f"{len(dup_cells)} pair(s)",
                         ", ".join(dup_cells[:3])))

    # 3. One hero, one cell.  A hero drawn twice means at least one of the two
    #    identities is wrong, and the table cannot tell which.
    per_hero = {}
    for sid, e in slots.items():
        per_hero.setdefault(e.get("hero_id"), []).append(sid)
    dups = {h: v for h, v in per_hero.items() if len(v) > 1}
    checks.append(_check(
        "integrity.heroes_unique", not dups, "each hero in at most one cell",
        f"{len(dups)} hero(es) repeated",
        ", ".join(f"{short(h)}: {','.join(v)}" for h, v in list(dups.items())[:3])))

    # 4. Entry shape.  Recognition reads support/confidences for ranking; a
    #    malformed entry would be trusted as if it were measured.
    shape = []
    for sid, e in slots.items():
        if not isinstance(e, dict):
            shape.append(f"{sid}: not an object")
            continue
        if not (e.get("hero_id") or "").startswith(HERO_PREFIX):
            shape.append(f"{sid}: hero_id={e.get('hero_id')!r}")
        for k in ("best_conf", "mean_conf"):
            v = e.get(k)
            if not isinstance(v, (int, float)) or not 0.0 <= v <= 1.0:
                shape.append(f"{sid}: {k}={v!r}")
        if not isinstance(e.get("support"), int) or e.get("support", 0) < 1:
            shape.append(f"{sid}: support={e.get('support')!r}")
    checks.append(_check("integrity.entry_fields", not shape,
                         "hero_id, support>=1, confidences in [0,1]",
                         f"{len(shape)} malformed", "e.g. " + "; ".join(shape[:3])))

    # 5. Roster membership and attribute agreement, against the local roster.
    roster = {}
    try:
        with open(heroes_json, encoding="utf-8") as f:
            roster = {h["hero_id"]: h for h in json.load(f)["heroes"]}
        roster_err = ""
    except (FileNotFoundError, json.JSONDecodeError, KeyError) as exc:
        roster_err = f"{type(exc).__name__}: {exc}"[:120]
    unknown = [f"{sid}:{e.get('hero_id')}" for sid, e in slots.items()
               if e.get("hero_id") not in roster]
    if roster_err:
        roster_note = "roster unreadable, cannot check membership"
    else:
        roster_note = "" if not unknown else "e.g. " + ", ".join(unknown[:3])
    checks.append(_check(
        "integrity.roster", not roster_err and not unknown,
        f"{len(roster)} roster heroes", roster_err or f"{len(unknown)} unknown",
        roster_note))

    attr_bad = []
    for sid, e in slots.items():
        pos = parse_slot(sid)
        if not pos:
            continue
        attr = pos[0]
        declared = e.get("primary_attr")
        rostered = (roster.get(e.get("hero_id")) or {}).get("primary_attr")
        if rostered is not None and not (attr == declared == rostered):
            attr_bad.append(f"{sid}: slot={attr} entry={declared} roster={rostered}")
        elif declared is not None and attr != declared:
            attr_bad.append(f"{sid}: slot={attr} entry={declared}")
    checks.append(_check(
        "integrity.attr_consistency", not attr_bad,
        "slot group == entry primary_attr == roster primary_attr",
        f"{len(attr_bad)} mismatch(es)", "e.g. " + ", ".join(attr_bad[:3])))

    # 6. Client paper trail: the hero must exist in the client's roster *with
    #    picker art*, because that art is the template the recogniser scores.
    no_art, idx_err = [], ""
    try:
        with open(index_path, encoding="utf-8") as f:
            idx = json.load(f)
        art = {h["hero_id"]: (h.get("art") or {}).get("selection")
               for h in idx.get("heroes", [])}
        no_art = [f"{sid}:{short(e.get('hero_id'))}" for sid, e in slots.items()
                  if not art.get(e.get("hero_id"))]
    except FileNotFoundError:
        idx_err = "client asset index missing"
    except (json.JSONDecodeError, KeyError, TypeError) as exc:
        idx_err = f"{type(exc).__name__}: {exc}"[:120]
    checks.append(_check(
        "integrity.client_art", not idx_err and not no_art,
        "every hero has selection art in the client index",
        idx_err or f"{len(no_art)} without art",
        "" if not idx_err else "cannot cross-check against client assets"))

    problems = [c["name"] for c in checks if not c["ok"]]
    return {"ok": not problems,
            "status": "ok" if not problems else "table_integrity_failed",
            "problems": problems, "checks": checks,
            "slots": len(slots), "heroes": len(per_hero)}


def validate_runtime(path=GRID, heroes_json=HEROES_JSON, index_path=INDEX):
    """`structure()` in the vocabulary the grid guard routes on."""
    res = structure(path, heroes_json, index_path)
    res["action"] = "use_table" if res["ok"] else "fallback_scan"
    return res


# ------------------------------------------------------------------- order ---
def _row_major(slots):
    """Slot ids in the order the picker draws them: group, then row, then col."""
    from layout import REF
    rank = {a: i for i, a in enumerate(REF["attrs"])}

    def key(sid):
        attr, row, col = parse_slot(sid)
        return (rank.get(attr, 99), row, col)
    return sorted(slots, key=key)


def _scenes(path=GRID, scenes_dir=DIAG_OUT, min_conf=None):
    """{scene: {slot_id: hero_id}} for the frames the table was voted from."""
    from build_grid_table import MIN_CONF          # one threshold, not a copy
    cutoff = MIN_CONF if min_conf is None else min_conf
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    out, missing = {}, []
    for name in data.get("scenes") or []:
        p = os.path.join(scenes_dir, f"{name}.json")
        try:
            with open(p, encoding="utf-8") as f:
                run = json.load(f)["slots"]
        except (FileNotFoundError, json.JSONDecodeError, KeyError):
            missing.append(name)
            continue
        out[name] = {r["slot_id"]: r["hero_id"] for r in run
                     if r.get("recognition_status") == "Recognized"
                     and r.get("confidence", 0) >= cutoff}
    return data, out, missing


def order_consistency(path=GRID, scenes_dir=DIAG_OUT, min_conf=None):
    """The table must *be* the consensus of its scenes, and not be shifted.

    Two claims, both measured against the frames rather than asserted:

    *evidence* every table entry was observed by at least one scene, and the
    stored hero is the strict plurality of the scenes that saw that slot -- so
    the stored hero is a vote, not an edit, and a slot nobody ever saw cannot
    pass for a consensus (an absence of evidence is not evidence);

    *alignment* each scene agrees with the table on >= MIN_SCENE_AGREEMENT of the
    slots they share, and matches it under a +/-1 cell shift on < MAX_SHIFT_MATCH
    of them.  The second half is what catches the failure docs/07 recorded:
    after `bex` landed in the int group, every later int slot moved one cell, and
    a stale table reports a confident *and* entirely wrong grid.  A shifted
    table scores high on adjacency and low on direct agreement -- the inverse of
    a correct one, which is why both halves are checked together.
    """
    checks = []
    data, scenes, missing = _scenes(path, scenes_dir, min_conf)
    slots = data.get("slots") or {}
    table = {sid: e.get("hero_id") for sid, e in slots.items()}
    checks.append(_check(
        "order.scenes_readable", not missing and bool(scenes),
        f"{len(data.get('scenes') or [])} scene file(s)", f"{len(scenes)} read",
        "" if not missing else "missing: " + ", ".join(missing[:4])))

    # -- evidence: strict plurality per slot
    votes = {}
    for sid in table:
        tally = {}
        for seen in scenes.values():
            if sid in seen:
                tally[seen[sid]] = tally.get(seen[sid], 0) + 1
        votes[sid] = tally
    unvoted, edited = [], []
    for sid, hero in table.items():
        tally = votes.get(sid) or {}
        if not tally:
            # No scene ever saw this slot.  There is no plurality to be had, so
            # the entry cannot be "the consensus" in any sense -- it is an
            # assertion the evidence never made.  Skipping it here would let a
            # hand-added slot ride through on the other 106 votes.
            unvoted.append(f"{sid}: table={short(hero)} observed by 0 scene(s)")
            continue
        best = max(tally.values())
        winners = [h for h, n in tally.items() if n == best]
        if hero not in winners:
            edited.append(f"{sid}: table={short(hero)} votes={{{', '.join(f'{short(h)}:{n}' for h, n in tally.items())}}}")
        elif len(winners) > 1:
            edited.append(f"{sid}: tie among " + ", ".join(short(h) for h in winners))
    checks.append(_check(
        "order.evidence_present", not unvoted,
        "every table entry was observed by at least one scene",
        f"{len(unvoted)} entr(ies) with no vote",
        "e.g. " + "; ".join(unvoted[:3])))
    checks.append(_check(
        "order.table_is_the_consensus", not edited,
        "every stored hero is the strict plurality of the scenes",
        f"{len(edited)} entr(ies) not backed",
        "e.g. " + "; ".join(edited[:3])))

    # -- alignment: direct agreement high, shift agreement low
    seq = _row_major(table)
    pos = {sid: i for i, sid in enumerate(seq)}
    per_scene, weak, shifted = [], [], []
    for name, seen in sorted(scenes.items()):
        shared = [sid for sid in seen if sid in table]
        if not shared:
            continue
        direct = sum(1 for sid in shared if seen[sid] == table[sid])
        ratio = direct / len(shared)
        shift = {}
        for delta in (-1, 1):
            hit = tot = 0
            for sid in shared:
                j = pos[sid] + delta
                if 0 <= j < len(seq):
                    tot += 1
                    if seen[sid] == table[seq[j]]:
                        hit += 1
            shift[delta] = (hit, tot, (hit / tot) if tot else 0.0)
        per_scene.append({"scene": name, "shared": len(shared), "agree": direct,
                          "ratio": round(ratio, 4),
                          "shift": {f"{d:+d}": f"{h}/{t}" for d, (h, t, _)
                                    in shift.items()}})
        if ratio < MIN_SCENE_AGREEMENT:
            weak.append(f"{name}: {ratio:.3f}")
        for delta, (hit, tot, r) in shift.items():
            if tot and r > MAX_SHIFT_MATCH:
                shifted.append(f"{name}: {hit}/{tot} at {delta:+d}")
    checks.append(_check(
        "order.scene_agreement", not weak,
        f"every scene agrees on >= {MIN_SCENE_AGREEMENT:.0%} of shared slots",
        f"{len(weak)} scene(s) below",
        ", ".join(weak[:3]) or "measured range on the archive is 98.67%..100%"))
    checks.append(_check(
        "order.no_shift_signature", not shifted,
        f"no scene matches the table under a +/-1 cell shift on > "
        f"{MAX_SHIFT_MATCH:.0%} of slots", f"{len(shifted)} scene(s) shifted",
        ", ".join(shifted[:3]) or "a table shifted by one cell scores high here and "
                                  "low on direct agreement; measured 0/94, 0/90, "
                                  "0/75, 0/86 on the archive"))

    problems = [c["name"] for c in checks if not c["ok"]]
    return {"ok": not problems, "status": "ok" if not problems else "order_failed",
            "problems": problems, "checks": checks, "per_scene": per_scene,
            "scenes": sorted(scenes), "slots": len(table)}


# --------------------------------------------------------------------- cli ---
def _report(res, label):
    print(f"{label}: {res['status']}")
    for c in res["checks"]:
        print(f"  [{'PASS' if c['ok'] else 'FAIL'}] {c['name']}")
        if not c["ok"]:
            print(f"         expected {c['expected']}")
            print(f"         actual   {c['actual']}")
            if c["note"]:
                print(f"         {c['note']}")
    return 0 if res["ok"] else 1


def main():
    import argparse
    ap = argparse.ArgumentParser(
        description="structural and order integrity of data/grid_order.json")
    ap.add_argument("--mapping", default=GRID)
    ap.add_argument("--json", default=None, help="write both layer reports here")
    a = ap.parse_args()

    st = structure(a.mapping)
    rd = order_consistency(a.mapping)
    if a.json:
        json.dump({"structure": st, "order": rd}, open(a.json, "w", encoding="utf-8"),
                  indent=2, ensure_ascii=False)
    rc = _report(st, "structure") | _report(rd, "order")
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
