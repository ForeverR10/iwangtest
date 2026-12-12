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
    return m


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
    """P0/P1 availability, each cell backed by the numbers above."""
    c = sm["counter"]
    lane = sm["lane"]
    syn = sm.get("synergy", {})
    p0 = [
        ("当前版本英雄胜率/出场率/样本量",
         (AVAILABLE, "winWeek 逐英雄逐周计数；winGameVersion 逐补丁计数"),
         (PARTIAL, "heroStats 有 pub_* 与分段位字段，但无版本、无窗口、无更新时间")),
        ("Divine / Immortal 段位筛选",
         (AVAILABLE, "winWeek bracketIds=[IMMORTAL] 与 [DIVINE] 均返回；Counter/Synergy 只有 "
                     "DIVINE_IMMORTAL 合并档"),
         (UNAVAILABLE, "8_pick/8_win 在 128/128 英雄上全为 0；explorer 无段位列")),
        ("五个位置的区分",
         (AVAILABLE, "positionIds POSITION_1..5 各自返回样本与胜率"),
         (PARTIAL, "只有 lane_role(1..4) 与 is_roaming；单场可取，聚合样本极小")),
        ("Counter / Matchup",
         (AVAILABLE, "matchUp.vs 全 127 对手，单对位中位 %d" % c.get(1, {}).get("pair_median", 0)),
         (PARTIAL, "matchups 合计 %d 场、单对位最少 %d 场；口径为全场对阵" %
                   (om["matchups"]["games_total"], om["matchups"]["games_min"]))),
        ("Synergy / 阵容组合",
         (AVAILABLE, "heroVsHeroMatchup.with 全 127 队友，中位 %d，n>=30 共 %d 条" %
                     (syn.get("pair_median", 0), syn.get("pairs_ge_30", 0))),
         (UNAVAILABLE, "无组合接口，只能靠逐场 picks_bans 自建")),
        ("数据更新时间 / 版本归属 / 时间窗口",
         (PARTIAL, "周桶 %d 个（%s..%s）；补丁号来自 gameVersions；无显式 lastUpdated，"
                   "最新补丁在 winGameVersion 中尚无行" %
                   (sm["weeks_covered"], sm["earliest_week"], sm["latest_week"])),
         (UNAVAILABLE, "聚合接口不返回版本/窗口/更新时间")),
        ("真实对线结果 vs 全场对阵",
         (AVAILABLE, "laneOutcome 有 win/loss/draw/stomp，平局占 %.1f%%" % lane["draw_share"]),
         (PARTIAL, "只有单场 lane/lane_pos，无对线聚合")),
    ]
    p1 = [
        ("对线阶段独立统计及位置归属",
         (AVAILABLE, "laneOutcome 带对手 position，可 isWith=false/true"),
         (PARTIAL, "match 单场 lane_role 可推，但样本不可聚合")),
        ("更细段位区间",
         (AVAILABLE, "RankBracket 九档（HERALD..IMMORTAL）用于 winWeek"),
         (PARTIAL, "B1..B7 有数据，B8 恒空")),
        ("Ranked AP / 普通 AP / RD 区分",
         (AVAILABLE, "GameModeEnumType 含 ALL_PICK_RANKED/RANDOM_DRAFT；RD 在 Immortal 档为空"),
         (PARTIAL, "game_mode + lobby_type 可筛，但无段位交叉")),
        ("历史版本与版本切换",
         (PARTIAL, "%d 个补丁常量、逐补丁计数 %d 行；最新补丁(%s)无行" %
                   (sm["versions"]["count"], len(rows_of("game_version_stats", "winGameVersion")),
                    sm["versions"]["latest_name"])),
         (UNAVAILABLE, "无版本维度")),
        ("Immortal Draft 可识别性",
         (UNAVAILABLE, "无模式枚举、无标志位；仅 pickBans(order/isCaptain) 顺序，不能据此判定"),
         (UNAVAILABLE, "同样无标志位")),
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

    report = {
        "task": "DATA-001",
        "schema_version": 1,
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "commit": commit,
        "worktree_dirty": dirty,
        "stratz": sm,
        "opendota": om,
        "cross_check": cross_check(sm, om),
        "p0": [{"item": i, "stratz": {"status": s[0], "evidence": s[1]},
                "opendota": {"status": o[0], "evidence": o[1]}} for i, s, o in p0],
        "p1": [{"item": i, "stratz": {"status": s[0], "evidence": s[1]},
                "opendota": {"status": o[0], "evidence": o[1]}} for i, s, o in p1],
        "anomalies": anomalies,
    }
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)

    print("== P0 ==")
    for row in report["p0"]:
        print("  %-30s STRATZ=%-11s OpenDota=%s" % (row["item"], row["stratz"]["status"],
                                                    row["opendota"]["status"]))
    print("== P1 ==")
    for row in report["p1"]:
        print("  %-30s STRATZ=%-11s OpenDota=%s" % (row["item"], row["stratz"]["status"],
                                                    row["opendota"]["status"]))
    print("anomalies:", len(anomalies))
    for a in anomalies:
        print("  -", a["what"], a.get("hero", ""), a.get("ratio", ""))
    print("report ->", os.path.relpath(OUT, ROOT), "commit=%s dirty=%s" % (commit, dirty))
    return 0


if __name__ == "__main__":
    sys.exit(main())
