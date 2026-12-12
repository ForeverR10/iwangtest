# DATA-001 免费数据源可行性验证

基线：`accepted-poc-cv-006` / `00c95fc`（本任务只读该基线，不修改 CV-001~006）
采集时间：2026-12-12（UTC 12:54–13:4x），客户端 7029 / SourceRevision 11336523
数据窗口：STRATZ 周桶 `2026-07-30 … 2026-12-03`（19 个完整周）

## 1. 结论

**GO，带三条硬边界。** 免费额度下，STRATZ 能提供"当前版本 + 高分段 + 分位置"的英雄统计，
包括真实对线结果、Counter 与 Synergy；OpenDota 只能作为"逐场原始数据 + 交叉核对"的辅助。

三条边界必须写进后续推荐模型：

1. **Counter / Synergy 无法单独切 Immortal。** 这两个接口只接受 `bracketBasicIds`，其最高档是
   `DIVINE_IMMORTAL` 合并档；能单独切 `IMMORTAL` 的只有 `winWeek`（胜率/出场/样本）。
   若负责人要求 Counter/Synergy 必须精确到 Immortal 单档，本结论应降级为 **PARTIAL**——这里不回避。
2. **当前补丁的版本归属滞后。** `winGameVersion` 里最新有数据的是 7.42（id 191），
   7.42a（id 192，2026-11-24 起）尚无任何行；"当前版本胜率"只能用 `winWeek` 周桶。
3. **星级段位样本很薄。** Immortal×位置×英雄的最薄格仅 37 场（本次抽样最小值），
   Counter 单对位最少 4 场 <30 场。任何下游使用都必须有最小样本阈值，否则会拿到
   1 场 56.4 分的"神级协同"这种噪声。

## 2. 取证方式（可复跑）

| 脚本 | 作用 | 是否有网络 |
|---|---|---|
| `tools/stratz_probe.py` | 30 个 STRATZ 查询，原样落 `samples/*.json`，查询文本记入 `_meta.json` | 需要（令牌） |
| `tools/opendota_probe.py` | OpenDota 三个端点，落精简样本与限流响应头 | 需要（免密钥） |
| `tools/data001_report.py` | 由样本算可用性表与指标，写 `testdata/data001-report.json` | 否 |
| `tools/test_data001.py` | 38 项离线断言，逐条复核报告里的每个结论 | 否 |

令牌只从 `STRATZ_API_KEY` 或 `~/.workbuddy/secrets/stratz_token.txt`（仓库外）读取，
不打印、不写入任何样本/报告；`test_data001` 有一项专门断言样本中不含 `Bearer`/JWT 片段。

## 3. STRATZ 实测

### 3.1 与需求直接相关的 Schema 事实

| 事实 | 证据 |
|---|---|
| 根类型是 `DotaQuery`，`heroStats` 下挂全部统计 | `samples/type-DotaQuery.json` |
| 段位有两套枚举：`RankBracket`(9 档，含 `IMMORTAL`)、`RankBracketBasicEnum`(4 组，`DIVINE_IMMORTAL`) | `samples/enum_rankbracket.json`、`enum_rankbracketbasicenum.json` |
| 位置枚举 `POSITION_1..5` + `UNKNOWN/FILTERED/ALL`；`ALL` 实测返回空 | `samples/enum_matchplayerpositiontype.json` |
| 模式枚举含 `ALL_PICK_RANKED`、`RANDOM_DRAFT`、`CAPTAINS_MODE` | `samples/enum_gamemodeenumtype.json` |
| 选人顺序有 `MatchStatsPickBanType{isPick,heroId,order,isCaptain,letter,...}`，**但没有"Immortal Draft"标志** | `samples/type_matchstats_pickban.json` |

### 3.2 P0 逐项（真实返回）

**胜率 / 出场率 / 样本量 / 分段位 / 分位置**：`heroStats.winWeek(heroIds, bracketIds, positionIds, groupBy:HERO_ID)`
返回周桶。同一批 5 个英雄 × 5 个位置 × 19 周全部有数据，Immortal 与 Divine 分别可取：

| 英雄 | 位置 | Immortal n | Immortal 胜率 | Divine n | Divine 胜率 |
|---|---|---|---|---|---|
| 1 Anti-Mage | 1 | 7,507 | 47.36% | 23,848 | 46.73% |
| 2 Axe | 3 | 6,602 | 47.02% | 25,171 | 47.96% |
| 8 Juggernaut | 1 | 4,781 | 46.52% | 23,018 | 49.06% |
| 14 Pudge | 4 | 8,053 | 46.86% | 25,069 | 47.78% |
| 44 Phantom Assassin | 1 | 7,887 | 48.61% | 27,591 | 50.10% |

（完整 5×5 表见 `testdata/data001-report.json` 的 `stratz.immortal_by_position`）

**Counter**：`matchUp(heroId, bracketBasicIds:[DIVINE_IMMORTAL], take:200)` 一次返回全部 127 个对手，
`vs[].winCount/matchCount` 是该对位胜率，`sum(winCount)/sum(matchCount)` 复现该英雄自身胜率
（AM 47.25% vs 接口给的 47.25%），说明字段自洽。

| 英雄 | 总对局 | 对手数 | 单对位中位 | 最大 | <30 场的对位 |
|---|---|---|---|---|---|
| 1 | 23,025 | 127 | 141 | 1,583 | 4 |
| 2 | 20,765 | 127 | 128 | 1,261 | 4 |
| 8 | 16,870 | 127 | 107 | 1,397 | 9 |
| 14 | 55,180 | 127 | 364 | 4,682 | 0 |
| 44 | 22,095 | 127 | 140 | 1,552 | 4 |

**Synergy**：`heroVsHeroMatchup(heroId, bracketBasicIds:[DIVINE_IMMORTAL], take:200)` 的 `advantage[].with`
给出全部 127 个队友组合，合计 18,476 场，单组合中位 111 场，n≥30 的 106 条。

**真实对线**：`laneOutcome(heroId, isWith:false, bracketBasicIds:[DIVINE_IMMORTAL], positionIds:[POSITION_1])`
给出 124 个对线对手、8,681 场对线，单对位中位 43 场，并区分 `winCount/lossCount/drawCount/stompWinCount/stompLossCount`。
加和恒等式在 124+123 行上全部成立：`win+loss+draw+stompWin+stompLoss == matchCount`——**stomp 是独立分类，不是 win/loss 的子集**。

**时间窗口 / 版本**：周桶是周四 00:00 UTC 起的整周，共 19 个，最新 `2026-12-03`（数据覆盖到约 12-10）。
补丁来自 `constants.gameVersions`（191 个，最新 7.42a / 2026-11-24）。没有任何 `lastUpdated` 字段。

### 3.3 两个必须记住的坑

**坑 1：省略 `positionIds` 的聚合会算错。** 4 个英雄的"无位置聚合"≈ 逐位置合计（比值 1.005–1.052），
但英雄 2 的最新周：Immortal 23,921 场 / 65.91%（逐位置合计 7,345 场 / 46.36%，比值 3.26），
Divine 159,583 场 / 64.31%（合计 28,257 场 / 47.34%，比值 5.65）。同一周、同一查询只差位置参数，
且逐位置数据正常——**位置无关的聚合不可信，必须逐位置查并核对合计**。此异常已写入报告 `anomalies`。

**坑 2：不设样本下限的 synergy 是噪声。** 未过滤时最高协同是英雄 89、**1 场**、56.395 分；
限制 n≥30 后第一名是英雄 108、70 场、13.233 分。`synergy` 是 STRATZ 自有评分，
与"对位胜率 − 自身胜率"并不等价（大样本下最大差 7.3 个百分点），只能用于排序，不能当效应量。

## 4. OpenDota 实测

**匿名可用**，响应头给出实时额度（本次）：

```
X-Rate-Limit-Remaining-Minute: 59   X-Rate-Limit-Remaining-Day: 2741
```

连续打 Explorer 后返回 `HTTP 429 {"error":"minute rate limit exceeded"}`——限流是真实存在的。

**Immortal 拿不到**：`/api/heroStats` 128 个英雄的 `8_pick/8_win` **全为 0**（B1..B7 分别
51.5 万 / 178 万 / 383 万 / 670 万 / 702 万 / 413 万 / 296 万）。字段存在但恒空，不能当 0 用。

**自建聚合也不通**：Explorer 里 `matches`(40 列) 与 `player_matches`(90 列，含 `lane/lane_role/lane_pos`)
**都没有 rank 列**；全库带 rank 的只有 `public_matches.avg_rank_tier`，而该表 `radiant_team`/`dire_team`
是 `[0,0,0,0,0]`，近 30 天 `avg_rank_tier>=80` 场次数为 **0**（它只是滚动流，不是历史库）。

**单场可以，但不可规模化**：`/api/matches/9137539677`（`has_parsed=true`）返回 10 名玩家的
`lane`、`lane_role`、`is_roaming`、`lane_pos`、`rank_tier`（含 80）与 16 条 `picks_bans`。
逐场取可行，但每分钟 60 次的额度决定了它做不了聚合。

**Counter 样本极薄**：`/api/heroes/1/matchups` 126 个对手、合计 3,035 场，单对位最少 **2** 场；
口径是**全场对阵**，不是对线。

## 5. 交叉核对（口径不同，只做一致性判断）

STRATZ Divine×位置1×最新周 与 OpenDota B7（Divine 档，全位置）：

| 英雄 | STRATZ n | STRATZ | OpenDota 7_pick | OpenDota | 差异 |
|---|---|---|---|---|---|
| 1 Anti-Mage | 23,848 | 46.73% | 33,325 | 46.93% | 0.2pp |
| 8 Juggernaut | 23,018 | 49.06% | 24,576 | 48.81% | 0.3pp |
| 44 Phantom Assassin | 27,591 | 50.10% | 34,472 | 49.23% | 0.9pp |
| 14 Pudge | 1,633 | 45.68% | 82,946 | 48.14% | 2.5pp |
| 2 Axe | 272 | 38.97% | 33,663 | 46.63% | 7.7pp |

前三个英雄两种来源相差 ≤1pp，可以互相印证；后两个差异全部来自**位置过滤**——
Axe 主要在位置 3（位置 1 只有 272 场）、Pudge 位置 1 只是 1,633 场的少数派打法。
这正是"不能把跨口径数字强行对比"的实例：差异不是数据错误，是口径不同。

## 6. 额度、认证、条款

| 项 | 结论 | 证据 |
|---|---|---|
| STRATZ 认证 | 必须 Bearer 令牌；无令牌 `403 {"message":"A bearer token is required"}` | 本次实测 |
| STRATZ 免费额度 | Default Token（Steam 登录即得，无需申请）：20 次/秒、250 次/分、2,000 次/时、10,000 次/天 | https://stratz.com/api 当前页面 |
| STRATZ 必需头 | `User-Agent: STRATZ_API` | 同上 |
| STRATZ 条款 | 禁止违法用途与作弊类应用；Individual/Multi-Token 需申请与引流，**本任务只用 Default** | 同上 |
| OpenDota 认证 | 匿名可用；注册可提高额度 | https://docs.opendota.com |
| OpenDota 实测额度 | 60 次/分、当日剩余 2,741 次（响应头，随请求递减） | `samples/opendota_meta.json` |
| OpenDota 条款 | 官方文档未要求缓存/署名；本任务仍按低频、少量英雄验证执行 | 文档页 |

风险：OpenDota 的额度按**出口 IP** 计算，本次经本机代理出口（`103.151.172.89`）与他人共享；
正式接入前应自建 key 并确认归属。

## 7. 未验证 / 不做的部分

- **真实游戏准确率**与本任务无关，仍未验收（沿用 CV-006 边界）。
- **Immortal Draft**：两源都无模式枚举或标志位，只有 `pickBans.order/isCaptain/letter` 的选人序列。
  没有标签就不判定，也不写"通过顺序推断"的规则。
- **P1 的"更细段位"**只在 `winWeek`（胜率）成立；Counter/Synergy 仍受 `DIVINE_IMMORTAL` 限制。
- 未做：全量英雄抓取、历史比赛批量下载、任何付费套餐、任何绕过限流的重试放大。
- 未建数据库、未写更新器、未设计推荐算法（不在本任务范围）。

## 8. 给下一步的建议

1. **数据模型按"周桶 + 位置 + 段位"三元组设计**，把 `min_sample` 作为一等参数（建议 Counter ≥30、Synergy ≥30、胜率 ≥200）。
2. Counter/Synergy 存储时**显式记录 `bracket=DIVINE_IMMORTAL`**，不要在下游伪装成 Immortal。
3. 每次抓取后跑一次"逐位置合计 vs 无位置聚合"的一致性校验（本次已发现英雄 2 的异常），不一致就拒绝入库。
4. 版本归属用 `gameVersions` 的 `asOfDateTime` 与周桶交叉；当前补丁缺行时退回周桶，不要沿用旧补丁标签。
5. 若未来需要 Immortal 单档的 Counter/Synergy，唯一免费路径是自建聚合（STRATZ `match.pickBans` 或
   OpenDota 逐场），属于新任务，不在本结论内。
