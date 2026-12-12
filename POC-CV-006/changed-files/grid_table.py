"""The only accessor for `data/grid_order.json` on the recognition path.

Why this module exists: the grid table is *build specific*.  Hero X sits in
slot Y only for the client build the table was derived from; Valve adding a
hero shifts every later slot and a stale table keeps answering -- only with the
wrong hero.  A silent wrong answer is worse than "I don't know", so the table
may only be read through a validation gate.

Who goes through it: the recogniser, which uses slot -> hero as an identity
prior.  Gating in one module is what makes "no recognition code can bypass
validation" true, as opposed to "the tool happens to validate".

Who does not, and must not be read as an identity source: `build_grid_table.py`
(writes the table), `test_r2.py` (loads it to build mutated fixtures) and
`make_report_assets.py` (reads it to draw figure 03).  Those are build/test/
report tooling; they open the JSON directly and never answer "which hero is in
this slot" for a frame.

Semantics:

    action == "use_table"     -> `hero_for()` returns the build's slot -> hero
    action == "fallback_scan" -> `hero_for()` always returns None and the
                                 caller must identify every tile by template
                                 matching, i.e. `fallback_scan` is a real code
                                 path, not a label on a result dict.

The verdict is computed once per process (`acquire`) because it parses the VPK
directory (~0.7 s).  Tests build `GridTable` instances directly to exercise
other verdicts.

A trusted table is then checked for *internal coherence* by
`tools/grid_integrity.py`: the provenance checks above cannot see a hero stored
twice, in the wrong attribute group, or outside the drawn lattice.  A table
fails either gate -> `action == "fallback_scan"`.
"""
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MAPPING = os.path.join(ROOT, "data", "grid_order.json")
SEL_PNG = os.path.join(ROOT, "data", "_vtex", "sel_png")
DEFAULT_POLICY = "strict"


class GridTable:
    """A validated view of the grid table."""

    def __init__(self, mapping=None, dota_root=None, sel_png_dir=None,
                 policy=DEFAULT_POLICY, vpk=None):
        from asset_check import validate
        from extract_local_assets import DEFAULT_DOTA

        self.mapping = mapping or MAPPING
        self.policy = policy
        self.result = validate(self.mapping, dota_root or DEFAULT_DOTA,
                               sel_png_dir if sel_png_dir is not None else SEL_PNG,
                               policy, vpk=vpk)
        self.status = self.result["status"]
        self.action = self.result["action"]
        self.trusted = self.action == "use_table"
        self.failed = [c["name"] for c in self.result["checks"] if not c["ok"]]
        self.integrity = None
        # Provenance is only half the question.  A table stamped from the
        # installed build can still hold a hero twice, in the wrong attribute
        # group, or in a column the layout does not draw -- none of which the
        # version/card/template checks can see (see tools/grid_integrity.py).
        # It is checked here, on the accessor, because "no recognition code can
        # bypass validation" is the property this module exists to provide.
        if self.trusted:
            try:
                from grid_integrity import validate_runtime
                self.integrity = validate_runtime(self.mapping)
            except Exception as exc:                  # never take the caller down
                self.integrity = {"ok": False, "status": "integrity_guard_error",
                                  "problems": ["integrity.guard"],
                                  "checks": [{"name": "integrity.guard",
                                              "ok": False, "expected": "importable",
                                              "actual": repr(exc)[:120],
                                              "note": ""}],
                                  "action": "fallback_scan"}
            if not self.integrity["ok"]:
                self.status = self.integrity["status"]
                self.action = "fallback_scan"
                self.trusted = False
                self.failed = self.integrity["problems"]
        self._slots = {}
        if self.trusted:
            with open(self.mapping, encoding="utf-8") as f:
                self._slots = json.load(f).get("slots") or {}
        self.entries = len(self._slots)

    # -- consumers ---------------------------------------------------------
    def hero_for(self, slot_id):
        """Slot -> hero_id for the validated build, or None when not trusted."""
        if not self.trusted:
            return None
        entry = self._slots.get(slot_id)
        return entry.get("hero_id") if entry else None

    def has(self, slot_id):
        return slot_id in self._slots

    # -- diagnostics -------------------------------------------------------
    def summary(self):
        return {"status": self.status, "action": self.action,
                "trusted": self.trusted, "policy": self.policy,
                "policy_effective": self.result.get("policy_effective", "strict"),
                "entries": self.entries, "failed_checks": self.failed,
                "integrity": (self.integrity or {}).get("status", "not_run"),
                "mapping": os.path.relpath(self.mapping, ROOT)}

    def explain(self):
        """One-line operator message; never empty, even when the table is fine."""
        if self.trusted:
            return (f"grid table {self.status}: trusted, {self.entries} slot entries "
                    f"for the installed client (policy={self.policy})")
        detail = ", ".join(self.failed) or "no failing check recorded"
        return (f"grid table {self.status}: NOT trusted -> falling back to per-tile "
                f"scan for every slot ({detail}; policy={self.policy})")


class _Unavailable(GridTable):
    """Stub used when even loading the guard failed (import error, etc.)."""

    def __init__(self, reason):
        self.mapping = MAPPING
        self.policy = "n/a"
        self.result = {"checks": []}
        self.status = "guard_error"
        self.action = "fallback_scan"
        self.trusted = False
        self.failed = ["guard_import"]
        self.integrity = None
        self._slots = {}
        self.entries = 0
        self.reason = reason

    def explain(self):
        return (f"grid table guard unavailable ({self.reason}) -> per-tile scan "
                f"for every slot")


def unavailable(reason):
    """Stub table for when the guard itself cannot be loaded."""
    return _Unavailable(reason)


_CACHE = {}


def acquire(mapping=None, policy=DEFAULT_POLICY, sel_png_dir=None, dota_root=None,
            vpk=None):
    """Validated table for this process.  Cached: the VPK parse is ~0.7 s."""
    key = (os.path.abspath(mapping or MAPPING), policy,
           os.path.abspath(sel_png_dir) if sel_png_dir else None)
    if key not in _CACHE:
        try:
            _CACHE[key] = GridTable(mapping, dota_root, sel_png_dir, policy, vpk)
        except Exception as exc:                       # never take the caller down
            _CACHE[key] = _Unavailable(repr(exc))
    return _CACHE[key]


def reset_cache():
    _CACHE.clear()
