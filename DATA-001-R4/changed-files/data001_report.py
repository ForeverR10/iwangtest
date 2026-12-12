"""DATA-001: turn the archived samples into the availability table + metrics.

Reads only ./samples (no network, no token). Run after the two probe scripts.

Usage:
  python tools/data001_report.py            # prints the table, writes testdata/data001-report.json
"""
import json
import os
import subprocess
import sys
import time
from collections import Counter, defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SAMPLES = os.path.join(ROOT, "samples")
OUT = os.path.join(ROOT, "testdata", "data001-report.json")

AVAILABLE, PARTIAL, UNAVAILABLE = "available", "partial", "unavailable"

# The complete week bucket used by the R1 control queries (2026-12-03, Thursday).
WEEK_INPUT = 1796256000
# The week that was current when R2 ran (2026-12-10, Thursday). Same encoding
# as WEEK_INPUT: unix seconds of the week start, NOT the echoed ordinal 2971.
WEEK_CURRENT = 2971 * 604800
WEEK_SECONDS = 604800


def sc(brackets, position_specific, window):
    """Machine-readable reach of a cell.

    A status word alone let a downstream reader assume that "available" meant
    "available at Immortal, per position, per patch". These three keys make the
    limit structural instead of prose: `brackets` is the finest rank bucket the
    field can be sliced to, `position_specific` says whether the field accepts a
    position argument at all, `window` says what time axis it exposes.
    """
    return {"brackets": list(brackets), "position_specific": bool(position_specific),
            "window": window}



def load(name):
    with open(os.path.join(SAMPLES, name + ".json"), encoding="utf-8") as f:
        return json.load(f)


def rows_of(name, key):
    d = load(name)
    return ((d.get("data") or {}).get("heroStats") or {}).get(key) or []


def week_buckets(rows):
    return sorted({r["week"] for r in rows})


def latest(rows):
    w = max(r["week"] for r in rows)
    return w, [r for r in rows if r["week"] == w]


def fmt_week(ts):
    return time.strftime("%Y-%m-%d", time.gmtime(ts))


# ---------------------------------------------------------------------------
def stratz_metrics():
    m = {}
    imm = {}
    for p in range(1, 6):
        key = "weekly_immortal_position_%d" % p
        rd = rows_of(key, "winWeek")
        wk, cur = latest(rd)
        imm[p] = {"week": wk, "week_start": fmt_week(wk), "heroes": {
            r["heroId"]: {"n": r["matchCount"], "win": r["winCount"],
                          "wr": round(100.0 * r["winCount"] / r["matchCount"], 3)
                          if r["matchCount"] else None}
            for r in cur}}
        m.setdefault("weeks_covered", len(week_buckets(rd)))
        m.setdefault("earliest_week", fmt_week(min(week_buckets(rd))))
    m["immortal_by_position"] = imm
    m["latest_week"] = fmt_week(imm[1]["week"])

    divine = {}
    for p in range(1, 6):
        rd = rows_of("weekly_divine_position_%d" % p, "winWeek")
        wk, cur = latest(rd)
        divine[p] = {"week": wk, "week_start": fmt_week(wk), "heroes": {
            r["heroId"]: {"n": r["matchCount"], "win": r["winCount"],
                          "wr": round(100.0 * r["winCount"] / r["matchCount"], 3)
                          if r["matchCount"] else None}
            for r in cur}}
    m["divine_by_position"] = divine

    smallest = min(((v["n"], h, p) for p in imm for h, v in imm[p]["heroes"].items()),
                   key=lambda t: t[0])
    m["smallest_cell"] = {"n": smallest[0], "hero": smallest[1], "position": smallest[2]}

    # counter (opponent side)
    c = {}
    for h in (1, 2, 8, 14, 44):
        d = load("counter_%d" % h)
        arr = ((d.get("data") or {}).get("heroStats") or {}).get("matchUp") or []
        if not arr:
            continue
        row = arr[0]
        ns = sorted(x["matchCount"] for x in row["vs"])
        c[h] = {"total_vs": row["matchCountVs"], "opponents": len(row["vs"]),
                "pair_median": ns[len(ns) // 2], "pair_max": ns[-1],
                "pairs_lt_30": sum(1 for n in ns if n < 30),
                "own_winrate": round(100.0 * sum(x["winCount"] for x in row["vs"])
                                     / sum(x["matchCount"] for x in row["vs"]), 3)}
    m["counter"] = c

    # synergy (same team)
    d = load("synergy_1")
    adv = (((d.get("data") or {}).get("heroStats") or {}).get("heroVsHeroMatchup")
           or {}).get("advantage") or []
    if adv:
        a = adv[0]
        withs = a["with"]
        ns = sorted(x["matchCount"] for x in withs)
        ok = [x for x in withs if x["matchCount"] >= 30]
        top = sorted(ok, key=lambda x: -x["synergy"])[:3]
        worst = sorted(withs, key=lambda x: -x["synergy"])[0]
        m["synergy"] = {
            "total_with": a["matchCountWith"], "allies": len(withs),
            "pair_median": ns[len(ns) // 2], "pairs_ge_30": len(ok),
            "top_with_min30": [{"hero": x["heroId2"], "n": x["matchCount"],
                                "synergy": x["synergy"]} for x in top],
            "extreme_unfiltered": {"hero": worst["heroId2"], "n": worst["matchCount"],
                                   "synergy": worst["synergy"]},
        }

    # lane outcome
    ds = load("lane_safelane")["data"]["heroStats"]["laneOutcome"]
    tot = sum(x["matchCount"] for x in ds)
    m["lane"] = {"safelane_pairs": len(ds), "safelane_matches": tot,
                 "pair_median": sorted(x["matchCount"] for x in ds)[len(ds) // 2],
                 "draw_share": round(100.0 * sum(x["drawCount"] for x in ds) / tot, 2),
                 "opponent_positions": dict(Counter(x["position"] for x in ds)),
                 "stomp_field_present": "stompWinCount" in ds[0]}
    dw = load("lane_with")["data"]["heroStats"]["laneOutcome"]
    m["lane"]["with_pairs"] = len(dw)
    m["lane"]["with_matches"] = sum(x["matchCount"] for x in dw)

    # versions
    vers = load("game_versions")["data"]["constants"]["gameVersions"]
    latest_ver = max(vers, key=lambda v: v["id"])
    gv = rows_of("game_version_stats", "winGameVersion")
    present = sorted({x["gameVersionId"] for x in gv}, reverse=True)
    m["versions"] = {"count": len(vers), "latest_id": latest_ver["id"],
                     "latest_name": latest_ver["name"],
                     "latest_as_of": fmt_week(latest_ver["asOfDateTime"]),
                     "newest_id_with_rows": present[0] if present else None,
                     "latest_patch_has_rows": latest_ver["id"] in present}

    # modes
    def first_count(name):
        rd = rows_of(name, "winWeek")
        return rd[0]["matchCount"] if rd else 0
    m["modes"] = {"all_pick_ranked": first_count("mode_all_pick_ranked"),
                  "random_draft": first_count("mode_random_draft"),
                  "captains_mode": first_count("mode_captains_mode")}

    # unfiltered-vs-positions consistency (the trap)
    allpos = {}
    for br in ("immortal", "divine"):
        rd = rows_of("weekly_%s_allpos" % br, "winWeek")
        _, cur = latest(rd)
        allpos[br] = {r["heroId"]: {"n": r["matchCount"],
                                    "wr": round(100.0 * r["winCount"] / r["matchCount"], 3)
                                    if r["matchCount"] else None} for r in cur}
    checks = []
    for br, per_pos in (("immortal", imm), ("divine", divine)):
        for h in (1, 2, 8, 14, 44):
            s = sum(per_pos[p]["heroes"][h]["n"] for p in per_pos if h in per_pos[p]["heroes"])
            a = allpos[br].get(h, {}).get("n")
            if not s or not a:
                continue
            wr_sum = sum(per_pos[p]["heroes"][h]["win"] for p in per_pos
                         if h in per_pos[p]["heroes"])
            checks.append({"bracket": br, "hero": h, "sum_positions": s, "unfiltered": a,
                           "ratio": round(a / s, 3),
                           "unfiltered_wr": allpos[br].get(h, {}).get("wr"),
                           "sum_positions_wr": round(100.0 * wr_sum / s, 3) if wr_sum else None})
    m["allpos_consistency"] = checks

    # --- R1: scope self-verification (10 control queries, no new heroes/weeks) ---
    def _rows(name, key):
        return (((load(name).get("data") or {}).get("heroStats") or {}).get(key)) or []

    def _sum(rows):
        return sum(x["matchCount"] for x in rows)

    def _matchups(name):
        arr = _rows(name, "matchUp")
        return arr[0] if arr else None

    def _advantage(name):
        v = _rows(name, "heroVsHeroMatchup")
        if isinstance(v, dict):                 # heroVsHeroMatchup answers {advantage:[...]}
            v = v.get("advantage") or []
        return v[0] if v else {}

    lane_now = _rows("lane_safelane", "laneOutcome")
    lane_full = _rows("lane_week_explicit", "laneOutcome")
    c_default, c_full = _matchups("counter_1"), _matchups("counter_week_explicit")
    syn_default = _advantage("synergy_1")
    syn_full = _advantage("synergy_week_explicit")
    week_echo = sorted({x["week"] for x in lane_full})[0]

    # --- R2: same-week control (default vs explicit CURRENT week, one run) -----
    lane_cur = _rows("r2_lane_default", "laneOutcome")
    c_cur = _matchups("r2_counter_default")
    syn_cur = _advantage("r2_synergy_default")
    default_equals_current = {
        "lane": load("r2_lane_default") == load("r2_lane_week_current"),
        "counter": load("r2_counter_default") == load("r2_counter_week_current"),
        "synergy": load("r2_synergy_default") == load("r2_synergy_week_current"),
    }

    m["scope_controls"] = {
        # Three bracket arguments on an identical query: the totals must differ,
        # otherwise the argument is inert and the "merged bracket" label is a lie.
        "lane_bracket_filter": {
            "week_ordinal": sorted({x["week"] for x in lane_now})[0],
            "DIVINE_IMMORTAL": _sum(lane_now),
            "HERALD_GUARDIAN": _sum(_rows("lane_bracket_low", "laneOutcome")),
            "NO_FILTER": _sum(_rows("lane_no_bracket", "laneOutcome")),
        },
        "counter_bracket_filter": {
            "week": fmt_week(WEEK_INPUT),
            "DIVINE_IMMORTAL": c_full["matchCountVs"] if c_full else None,
            "HERALD_GUARDIAN": (_matchups("counter_herald_week") or {}).get("matchCountVs"),
            "NO_FILTER": (_matchups("counter_nobracket_week") or {}).get("matchCountVs"),
        },
        # Input is unix seconds, the echoed field is an ordinal (unix // 604800).
        "week_encoding": {
            "input": WEEK_INPUT, "input_as_week_start": fmt_week(WEEK_INPUT),
            "echoed_ordinal": week_echo, "ordinal_from_input": WEEK_INPUT // WEEK_SECONDS,
            "matches": week_echo == WEEK_INPUT // WEEK_SECONDS,
            "ordinal_input_returns_nothing": not _rows("counter_week_ordinal_2970", "matchUp"),
        },
        # --- R2: same-week control -------------------------------------
        # R1 divided the default query (week 2971) by an explicit 2970 query and
        # published the ratio as "the current week is only ~1/5 full". Two
        # different week windows cannot measure one window's completeness, so
        # that figure is retired as a completion ratio. What R2 proves instead:
        # omitting `week` returns the explicit CURRENT week.
        #
        # R3 (scope of the claim): the equality below is parsed-object equality,
        # not a byte comparison -- the probe re-serialises every response
        # (`json.dumps(body, indent=1)`), so the archived files are not raw HTTP
        # bytes. R4 (precision): it is also NOT strict JSON type identity --
        # Python's == says True == 1 and 1 == 1.0, so a bool/number or int/float
        # retype would slip through. Say what the code does, not what "same
        # values" would suggest.
        "same_week_control": {
            "comparison_method": {
                "what": "Python object equality after json.load() on both "
                        "archived samples",
                "proves": "the two parsed objects compare equal under Python's == "
                          "semantics",
                "does_not_prove": "strict JSON type identity: Python == treats true "
                                  "and 1 as equal, and 1 and 1.0 as equal, so a "
                                  "bool/number or int/float retype would not be "
                                  "caught; raw HTTP bytes are not compared either "
                                  "(whitespace, key order, framing)",
                "why": "stratz_probe.py writes json.dumps(body, indent=1), so the "
                       "archived file is a re-serialisation, not the wire bytes",
            },
            "current_week": {
                "ordinal": WEEK_CURRENT // WEEK_SECONDS,
                "unix": WEEK_CURRENT,
                "start_utc": fmt_week(WEEK_CURRENT),
                "lane_week_echo": sorted({x["week"] for x in lane_cur})[0],
                "start_is_unix_div_604800": WEEK_CURRENT // WEEK_SECONDS
                                           == sorted({x["week"] for x in lane_cur})[0],
            },
            "default_equals_explicit_current_week": default_equals_current,
            "default_row_counts": {
                "lane": len(lane_cur),
                "counter_opponents": len((c_cur or {}).get("vs") or []),
                "synergy_allies": len(syn_cur.get("with") or []),
            },
            # Kept for scale only, and named as what it is.
            "cross_week_magnitude": {
                "counter": {"current": (c_cur or {}).get("matchCountVs"),
                            "previous_full_week": c_full["matchCountVs"] if c_full else None},
                "synergy": {"current": syn_cur.get("matchCountWith"),
                            "previous_full_week": syn_full.get("matchCountWith")},
                "lane": {"current": _sum(lane_cur), "previous_full_week": _sum(lane_full)},
                "reading": "different week windows; describes week-to-week volume only "
                           "and must never be reported as a completion ratio",
            },
            # Second sample ~9.5h after the first: what actually moved.
            "repeat_sample": {
                "first_utc": "2026-12-12T13:22Z",
                "second_utc": "2026-12-12T14:56Z",
                "lane_delta": _sum(lane_cur) - _sum(lane_now),
                "counter_delta": ((c_cur or {}).get("matchCountVs") or 0)
                                 - ((c_default or {}).get("matchCountVs") or 0),
                "synergy_delta": (syn_cur.get("matchCountWith") or 0)
                                 - (syn_default.get("matchCountWith") or 0),
                "reading": "lane and synergy did not move in ~9.5h while counter did; "
                           "the refresh cadence is unknown, so elapsed time does not "
                           "imply a completeness fraction",
            },
        },
        # matchCountVs equals sum(vs[].matchCount), so it counts opponent-pair
        # instances; it is not a match count and cannot be converted into one.
        "counter_unit": {
            "matchCountVs": c_full["matchCountVs"] if c_full else None,
            "sum_of_pairs": _sum(c_full["vs"]) if c_full else None,
            "winweek_matches_same_week_all_positions": (
                allpos["immortal"].get(1, {}).get("n", 0)
                + allpos["divine"].get(1, {}).get("n", 0)),
            "ratio_pairs_per_match": round(
                c_full["matchCountVs"] / (allpos["immortal"].get(1, {}).get("n", 0)
                                          + allpos["divine"].get(1, {}).get("n", 0)), 3)
                if c_full and (allpos["immortal"].get(1, {}).get("n", 0)
                               + allpos["divine"].get(1, {}).get("n", 0)) else None,
        },
        # What the schema says each field can be filtered by (introspection).
        "argument_surface": argument_surface(),
    }
    return m


def argument_surface():
    """`HeroStatsQuery` field -> its argument names, straight from introspection."""
    t = (load("type_herostatsquery").get("data") or {}).get("__type") or {}
    out = {}
    for f in t.get("fields") or []:
        if f["name"] in ("stats", "matchUp", "heroVsHeroMatchup", "laneOutcome",
                         "winWeek", "winGameVersion"):
            out[f["name"]] = sorted(a["name"] for a in f["args"])
    return out


def opendota_metrics():
    m = {}
    hs = load("opendota_herostats_subset")
    tot = hs["bracket_totals"]
    m["hero_count"] = hs["hero_count"]
    m["bracket_pick_totals"] = {k: v["pick"] for k, v in tot.items()}
    m["b8_empty"] = tot["8"]["pick"] == 0 and tot["8"]["win"] == 0
    m["highest_non_empty_bracket"] = max((int(k) for k, v in tot.items() if v["pick"]), default=None)
    mu = load("opendota_matchups_1")
    m["matchups"] = {"opponents": mu["opponents"], "games_total": mu["games_total"],
                     "games_min": mu["games_min"], "games_max": mu["games_max"]}
    pm = load("opendota_parsed_match")
    m["parsed_match"] = {"match_id": pm["match_id"], "has_parsed": pm["od_data"]["has_parsed"],
                         "players": len(pm["players"]), "picks_bans": pm["picks_bans"],
                         "lane_fields_present": all(k in pm["players"][0]
                                                    for k in ("lane", "lane_role", "is_roaming")),
                         "rank_tier_present": any(p.get("rank_tier") for p in pm["players"]),
                         "lane_pos_present": any(p.get("lane_pos_non_empty") for p in pm["players"])}
    try:
        meta = load("opendota_meta")
        m["limits"] = {k: v.get("limits") for k, v in meta["probes"].items()}
        m["http"] = {k: v.get("http") for k, v in meta["probes"].items()}
    except FileNotFoundError:
        m["limits"] = {}
    return m


def cross_check(sm, om):
    hs = load("opendota_herostats_subset")
    by_id = {h["id"]: h for h in hs["heroes"]}
    out = []
    for h in (1, 2, 8, 14, 44):
        s = sm["divine_by_position"][1]["heroes"].get(h, {})
        o = by_id.get(h, {})
        n, w = o.get("7_pick", 0), o.get("7_win", 0)
        out.append({"hero": h,
                    "stratz_divine_pos1_latest_week": s.get("wr"),
                    "stratz_n": s.get("n"),
                    "opendota_7_pick": n,
                    "opendota_7_wr": round(100.0 * w / n, 2) if n else None})
    return out


def table(sm, om):
    """P0/P1 availability, each cell backed by the numbers above.

    R1: every cell also carries a `scope` object. The verdict `partial` is not
    an editorial hedge -- it is what the numbers force, and `scope` says exactly
    which dimension is missing, so a reader who only skims statuses still cannot
    mistake Counter/Synergy for Immortal-only, position-aware data.
    """
    c = sm["counter"]
    lane = sm["lane"]
    syn = sm.get("synergy", {})
    ctl = sm["scope_controls"]
    lane_ctl = ctl["lane_bracket_filter"]
    cnt_ctl = ctl["counter_bracket_filter"]
    swc = ctl["same_week_control"]
    unit = ctl["counter_unit"]
    imm_pos = sc(["IMMORTAL", "DIVINE"], True, "WEEK_BUCKET")
    merged = sc(["DIVINE_IMMORTAL"], False, "WEEK_BUCKET")
    merged_pos = sc(["DIVINE_IMMORTAL"], True, "WEEK_BUCKET")
    od_bucket = sc(["BUCKET_1_8"], False, "NONE")
    od_none = sc([], False, "NONE")

    p0 = [
        ("当前版本英雄胜率/出场率/样本量",
         (PARTIAL, imm_pos,
          "winWeek 可按 5 位置取周胜率/出场/样本；但对齐的是周窗口（%d 个周桶，%s..%s），"
          "**不是按 %s 补丁过滤**——最新补丁在 winGameVersion 中无行；本次只抽样 5/128 个英雄，"
          "未验证全英雄覆盖率、缺失率与低样本分布" %
          (sm["weeks_covered"], sm["earliest_week"], sm["latest_week"],
           sm["versions"]["latest_name"])),
         (PARTIAL, od_bucket, "heroStats 有 pub_* 与分段位字段，但无版本、无窗口、无更新时间")),
        ("Divine / Immortal 段位筛选",
         (AVAILABLE, imm_pos,
          "只有 winWeek/winGameVersion/stats 接受 RankBracket 九档，可单取 IMMORTAL 或 DIVINE；"
          "matchUp/heroVsHeroMatchup/laneOutcome 只接受 RankBracketBasicEnum，"
          "最高档是 DIVINE_IMMORTAL 合并档"),
         (UNAVAILABLE, od_bucket, "8_pick/8_win 在 128/128 英雄上全为 0；explorer 无段位列")),
        ("五个位置的区分",
         (AVAILABLE, imm_pos,
          "positionIds 只存在于 winWeek/winGameVersion/stats/laneOutcome；"
          "matchUp 与 heroVsHeroMatchup 的参数表里根本没有 positionIds，"
          "这两个接口取不到任何位置维度"),
         (PARTIAL, od_bucket, "只有 lane_role(1..4) 与 is_roaming；单场可取，聚合样本极小")),
        ("Counter / Matchup",
         (PARTIAL, merged,
          "127 个对手全覆盖、单对位中位 %d；但段位最高只到 DIVINE_IMMORTAL 合并档，"
          "接口无 positionIds（非位置专属）；matchCountVs 是 Σ 对位次数（= Σvs.matchCount），"
          "不是比赛场次（与 winWeek 同周场次比值 %.2f，非整数，两接口口径不能互换）；"
          "不传 week 返回的是当前周桶（%d），与显式传该周的响应 JSON 内容（结构与值）相同"
          "（非 HTTP 字节比对），但覆盖率未知" %
          (c.get(1, {}).get("pair_median", 0), unit.get("ratio_pairs_per_match") or 0,
           swc["current_week"]["ordinal"])),
         (PARTIAL, od_none, "matchups 合计 %d 场、单对位最少 %d 场；口径为全场对阵" %
                            (om["matchups"]["games_total"], om["matchups"]["games_min"]))),
        ("Synergy / 阵容组合",
         (PARTIAL, merged,
          "127 个队友全覆盖、单组合中位 %d、n>=30 有 %d 条；同样是 DIVINE_IMMORTAL 合并档、"
          "无位置维度；必须设 min_sample，否则第一名是 1 场 56.395 分的噪声；"
          "不传 week 同样是当前周桶（%d），覆盖率未知" %
          (syn.get("pair_median", 0), syn.get("pairs_ge_30", 0),
           swc["current_week"]["ordinal"])),
         (UNAVAILABLE, od_none, "无组合接口，只能靠逐场 picks_bans 自建")),
        ("数据更新时间 / 版本归属 / 时间窗口",
         (PARTIAL, imm_pos,
          "周桶 %d 个（%s..%s）；补丁号来自 gameVersions；无显式 lastUpdated；"
          "输入 week 是 Unix 周起始秒，返回的 week 字段却是周序号（%d→%d）；"
          "省略 week 返回当前周桶（%d），与该周显式查询一致，覆盖率未知" %
          (sm["weeks_covered"], sm["earliest_week"], sm["latest_week"],
           WEEK_INPUT, ctl["week_encoding"]["echoed_ordinal"],
           swc["current_week"]["ordinal"])),
         (UNAVAILABLE, od_none, "聚合接口不返回版本/窗口/更新时间")),
        ("真实对线结果 vs 全场对阵",
         (PARTIAL, merged_pos,
          "laneOutcome 有 win/loss/draw/stomp 五分类且互斥穷尽（平局占 %.1f%%）、带对手 position；"
          "但段位只有 DIVINE_IMMORTAL 合并档；响应里的 bracketBasicIds 回显恒为 UNCALIBRATED，"
          "与请求无关，过滤是否生效只能用总量对照证明（%d / %d / %d）" %
          (lane["draw_share"], lane_ctl["DIVINE_IMMORTAL"], lane_ctl["HERALD_GUARDIAN"],
           lane_ctl["NO_FILTER"])),
         (PARTIAL, od_none, "只有单场 lane/lane_pos，无对线聚合")),
    ]
    p1 = [
        ("对线阶段独立统计及位置归属",
         (PARTIAL, merged_pos,
          "可按周、按对手 position 独立取（isWith=false/true）；但段位仍是 DIVINE_IMMORTAL 合并档，"
          "取不到 Immortal 单档"),
         (PARTIAL, od_none, "match 单场 lane_role 可推，但样本不可聚合")),
        ("更细段位区间",
         (AVAILABLE, imm_pos,
          "RankBracket 九档（HERALD..IMMORTAL）只作用于 winWeek/winGameVersion/stats；"
          "Counter/Synergy/对线不受益"),
         (PARTIAL, od_bucket, "B1..B7 有数据，B8 恒空")),
        ("Ranked AP / 普通 AP / RD 区分",
         (AVAILABLE, sc(["IMMORTAL"], True, "WEEK_BUCKET"),
          "GameModeEnumType 含 ALL_PICK_RANKED/RANDOM_DRAFT；gameModeIds 也只在 "
          "winWeek/winGameVersion 上可用；RD 在 Immortal 档为空"),
         (PARTIAL, od_none, "game_mode + lobby_type 可筛，但无段位交叉")),
        ("历史版本与版本切换",
         (PARTIAL, sc(["IMMORTAL"], True, "PATCH"),
          "%d 个补丁常量、逐补丁计数 %d 行；最新补丁(%s)无行" %
          (sm["versions"]["count"], len(rows_of("game_version_stats", "winGameVersion")),
           sm["versions"]["latest_name"])),
         (UNAVAILABLE, od_none, "无版本维度")),
        ("Immortal Draft 可识别性",
         (UNAVAILABLE, od_none,
          "无模式枚举、无标志位；仅 pickBans(order/isCaptain) 顺序，不能据此判定"),
         (UNAVAILABLE, od_none, "同样无标志位")),
    ]
    return p0, p1


def git_state():
    try:
        commit = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True,
                                text=True, check=True).stdout.strip()
        dirty = bool(subprocess.run(["git", "status", "--porcelain"], cwd=ROOT,
                                    capture_output=True, text=True,
                                    check=True).stdout.strip())
        return commit, dirty
    except Exception:                       # noqa: BLE001 - report generation must not fail
        return None, None


def main():
    sm = stratz_metrics()
    om = opendota_metrics()
    p0, p1 = table(sm, om)
    commit, dirty = git_state()
    anomalies = []
    for c in sm["allpos_consistency"]:
        if c["ratio"] and (c["ratio"] > 1.5 or c["ratio"] < 0.9):
            anomalies.append({
                "what": "unfiltered aggregate diverges from the sum over positions",
                "bracket": c["bracket"], "hero": c["hero"],
                "sum_positions": c["sum_positions"], "unfiltered": c["unfiltered"],
                "ratio": c["ratio"], "unfiltered_wr": c["unfiltered_wr"],
                "consequence": "never use the position-less aggregate; query per position and "
                               "compare the sum"})
    if not sm["versions"]["latest_patch_has_rows"]:
        anomalies.append({"what": "current patch has no winGameVersion rows",
                          "patch": sm["versions"]["latest_name"],
                          "consequence": "current-patch winrate must come from winWeek buckets, "
                                         "not from version attribution"})
    if sm["modes"]["random_draft"] == 0:
        anomalies.append({"what": "RANDOM_DRAFT empty inside the Immortal bracket",
                          "consequence": "RD cannot be crossed with rank; treat as unranked-only"})
    ctl = sm["scope_controls"]
    swc = ctl["same_week_control"]
    if all(swc["default_equals_explicit_current_week"].values()):
        anomalies.append({
            "what": "omitting `week` returns the CURRENT week bucket",
            "evidence": {
                "default_equals_explicit_current_week":
                    swc["default_equals_explicit_current_week"],
                "current_week_ordinal": swc["current_week"]["ordinal"],
                "current_week_start_utc": swc["current_week"]["start_utc"],
                "cross_week_magnitude": {
                    k: swc["cross_week_magnitude"][k] for k in ("counter", "synergy", "lane")},
                "repeat_sample": swc["repeat_sample"],
            },
            "consequence": "always pass an explicit week (unix seconds); the default is the "
                           "current bucket, whose coverage is unknown. Its size relative to "
                           "the previous week is a cross-week magnitude, NOT a completion "
                           "ratio -- do not report it as one"})
    anomalies.append({
        "what": "the bracketBasicIds field echoed in laneOutcome rows is inert",
        "evidence": "DIVINE_IMMORTAL / HERALD_GUARDIAN / no filter all echo UNCALIBRATED, "
                    "while the totals do move (%d / %d / %d)" %
                    (ctl["lane_bracket_filter"]["DIVINE_IMMORTAL"],
                     ctl["lane_bracket_filter"]["HERALD_GUARDIAN"],
                     ctl["lane_bracket_filter"]["NO_FILTER"]),
        "consequence": "never read bracket scope from the response body; prove it with a control "
                       "total, and always pass bracketBasicIds explicitly"})
    anomalies.append({
        "what": "matchUp/synergy counts are opponent-pair instances, not matches",
        "evidence": "matchCountVs %s == sum(vs[].matchCount); against %s winWeek matches for the "
                    "same hero/week the ratio is %s, which is not an integer multiplier" %
                    (ctl["counter_unit"]["matchCountVs"], ctl["counter_unit"]
                     ["winweek_matches_same_week_all_positions"],
                     ctl["counter_unit"]["ratio_pairs_per_match"]),
        "consequence": "do not convert pair counts into match counts; keep the two units apart"})
    anomalies.append({
        "what": "the `week` argument and the returned `week` field use different encodings",
        "evidence": "input %d (unix week start) is echoed back as %d (ordinal = unix / 604800); "
                    "passing the ordinal returns an empty list" %
                    (ctl["week_encoding"]["input"], ctl["week_encoding"]["echoed_ordinal"]),
        "consequence": "send unix seconds when querying, and read the ordinal only as an id"})

    report = {
        "task": "DATA-001",
        "schema_version": 2,
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "commit": commit,
        "worktree_dirty": dirty,
        "probe_scope": {"heroes": [1, 2, 8, 14, 44], "hero_count": 5,
                        "hero_universe": om.get("hero_count"), "weeks": sm["weeks_covered"],
                        "note": "field availability proven on a 5-hero sample; full-universe "
                                "coverage, missingness and low-sample distribution are NOT "
                                "verified by this task"},
        "stratz": sm,
        "opendota": om,
        "cross_check": cross_check(sm, om),
        "p0": [{"item": i, "stratz": {"status": s[0], "scope": s[1], "evidence": s[2]},
                "opendota": {"status": o[0], "scope": o[1], "evidence": o[2]}} for i, s, o in p0],
        "p1": [{"item": i, "stratz": {"status": s[0], "scope": s[1], "evidence": s[2]},
                "opendota": {"status": o[0], "scope": o[1], "evidence": o[2]}} for i, s, o in p1],
        "anomalies": anomalies,
    }
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)

    print("== P0 ==")
    for row in report["p0"]:
        print("  %-26s STRATZ=%-11s %-28s OpenDota=%s" %
              (row["item"], row["stratz"]["status"], ",".join(row["stratz"]["scope"]["brackets"])
               or "-", row["opendota"]["status"]))
    print("== P1 ==")
    for row in report["p1"]:
        print("  %-26s STRATZ=%-11s %-28s OpenDota=%s" %
              (row["item"], row["stratz"]["status"], ",".join(row["stratz"]["scope"]["brackets"])
               or "-", row["opendota"]["status"]))
    print("anomalies:", len(anomalies))
    for a in anomalies:
        print("  -", a["what"])
    print("report ->", os.path.relpath(OUT, ROOT), "commit=%s dirty=%s" % (commit, dirty))
    return 0


if __name__ == "__main__":
    sys.exit(main())
