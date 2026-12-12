# DATA-001 免费数据源可行性验证

基线：`accepted-poc-cv-006` / `00c95fc`（本任务只读该基线，不修改 CV-001~006）
采集时间：2026-12-12（UTC 12:54–13:4x）；R1 对照查询 2026-12-12 UTC 14:2x，客户端 7029 / SourceRevision 11336523
数据窗口：STRATZ 周桶 `2026-07-30 … 2026-12-03`（19 个完整周）

## 1. 结论（R1 修订）

**PARTIAL GO。** 数据源本身合格，但**数据能力边界必须与产品推荐能力边界分开**：
不能因为基础胜率可用，就把 Counter / Synergy 当成已满足高分段需求。

| 能力 | 判定 | 后续使用边界 |
|---|---|---|
| Divine / Immortal 分位置胜率、出场率 | **GO** | 用 `winWeek`（`bracketIds` 九档 + `positionIds`） |
| 当前补丁级胜率 | PARTIAL | `winWeek` 是**周窗口**，不是 7.42a 补丁过滤；本次仅抽样 5/128 英雄 |
| 独立对线统计 | PARTIAL | `laneOutcome` 可按周、按位置，但段位只到 `DIVINE_IMMORTAL` **合并档** |
| Counter | PARTIAL | 合并档、**非位置专属**；计数单位是对位次数，不是场次 |
| Synergy | PARTIAL | 合并档、**非位置专属**；必须低样本收缩 |
| OpenDota | 辅助 | 只能交叉核对与逐场探索，不能做当前版本/分段/位置主源 |
| Immortal Draft 识别 | **NO-GO** | 两源都无标志位，不做任何推断 |

四条边界必须写进后续推荐模型：

1. **Counter / Synergy / 对线三项都取不到 Immortal 单档。** 这三个字段的段位参数类型是
   `RankBracketBasicEnum`，最高档只有 `DIVINE_IMMORTAL`；能单独切 `IMMORTAL` 的只有
   `winWeek`/`winGameVersion`/`stats`（`RankBracket` 九档）。
2. **Counter / Synergy 结构上不分位置。** introspection 显示 `matchUp` 与
   `heroVsHeroMatchup` 的参数表里**没有 `positionIds`**（见 `stratz.scope_controls.argument_surface`）。
   这不是"本次没查"，是接口不给。
3. **当前补丁的版本归属滞后。** `winGameVersion` 里最新有数据的是 7.42（id 191），
   7.42a（id 192，2026-11-24 起）尚无任何行；"当前版本胜率"只能用 `winWeek` 周桶，
   而周桶是时间窗口，不能冒充补丁级统计。本次抽样只有 5 个英雄（1/2/8/14/44，共 128 个），
   全英雄覆盖率、缺失率、低样本分布**未验证**。
4. **样本很薄且默认窗口是"当前周桶"。** Immortal×位置×英雄的最薄格仅 37 场；Counter 单对位最少 4 场；
   更关键的是**省略 `week` 时返回的不是某个完整周，而是当前周桶**——本轮用同一次运行内的成对查询证明：
   不传 `week` 与显式传当前周（2971，`1796860800`）返回**内容相同**的响应：JSON 结构与值一致
   （解析后比较；**不是**原始 HTTP 字节比对，见 §3.4 的 `comparison_method`）。
   它的量级约为上一完整周（2970）的 0.2 倍，但**这是跨周对照，不是完成度**：
   两个窗口不同，且本轮 9.5 小时内 `lane`/`synergy` 零增长，说明刷新节奏未知，
   不能用"过了几天"去推算"填了几分"。任何下游使用都必须显式传 `week` 并设 `min_sample`。


## 2. 取证方式（可复跑）

| 脚本 | 作用 | 是否有网络 |
|---|---|---|
| `tools/stratz_probe.py` | 49 个 STRATZ 查询（33 条原探针 + 10 条 R1 口径对照 + 6 条 R2 同周对照），原样落 `samples/*.json`，查询文本记入 `_meta.json` | 需要（令牌） |
| `tools/opendota_probe.py` | OpenDota 三个端点，落精简样本与限流响应头 | 需要（免密钥） |
| `tools/data001_report.py` | 由样本算可用性表与指标（每格带 `scope`），写 `testdata/data001-report.json` | 否 |
| `tools/test_data001.py` | 57 项离线断言，逐条复核报告里的每个结论 | 否 |

R1 新增的 10 条、R2 新增的 6 条对照查询**都没有扩大样本**：不换英雄（仍是 1/2/8/14/44）、
不加周（仍用 2026-12-03 与当前周）、不批量。它们只做一件事——把"合并档 / 非位置 / 周窗口 / 默认即当前周桶"
这几个口径从"我在摘要里这么写"变成"响应总量这么变"。逐条见 §3.4。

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
| 段位/位置参数只对部分字段开放 | `winWeek`/`winGameVersion`/`stats` 有 `bracketIds`(九档)+`positionIds`+`gameModeIds`；`matchUp`/`heroVsHeroMatchup`/`laneOutcome` 只有 `bracketBasicIds`(合并档)，且前两者**无 `positionIds`** | `samples/type_herostatsquery.json` |
| 选人顺序有 `MatchStatsPickBanType{isPick,heroId,order,isCaptain,letter,...}`，**但没有"Immortal Draft"标志** | `samples/type_matchstats_pickban.json` |

### 3.2 P0 逐项（真实返回）

**段位口径先看清**：只有 `winWeek`/`winGameVersion`/`stats` 能吃 `RankBracket` 九档；下面
**Counter / Synergy / 真实对线三项都是 `DIVINE_IMMORTAL` 合并档**，其中 **Counter / Synergy
还没有任何位置维度**（接口无 `positionIds`）。凡是写这几项的地方，都不得去掉"合并档"三字。

**胜率 / 出场率 / 样本量 / 分段位 / 分位置**：`heroStats.winWeek(heroIds, bracketIds, positionIds, groupBy:HERO_ID)`
返回周桶。同一批 5 个英雄 × 5 个位置 × 19 周全部有数据，Immortal 与 Divine 分别可取。
注意这是**周窗口**，不是按 7.42a 补丁过滤；且只抽了 5 个英雄：

| 英雄 | 位置 | Immortal n | Immortal 胜率 | Divine n | Divine 胜率 |
|---|---|---|---|---|---|
| 1 Anti-Mage | 1 | 7,507 | 47.36% | 23,848 | 46.73% |
| 2 Axe | 3 | 6,602 | 47.02% | 25,171 | 47.96% |
| 8 Juggernaut | 1 | 4,781 | 46.52% | 23,018 | 49.06% |
| 14 Pudge | 4 | 8,053 | 46.86% | 25,069 | 47.78% |
| 44 Phantom Assassin | 1 | 7,887 | 48.61% | 27,591 | 50.10% |

（完整 5×5 表见 `testdata/data001-report.json` 的 `stratz.immortal_by_position`）

**Counter（`DIVINE_IMMORTAL` 合并档 · 非位置专属 · 全场对阵）**：
`matchUp(heroId, bracketBasicIds:[DIVINE_IMMORTAL], take:200)` 一次返回全部 127 个对手，
`vs[].winCount/matchCount` 是该对位胜率，`sum(winCount)/sum(matchCount)` 复现该英雄自身胜率
（AM 47.25% vs 接口给的 47.25%），说明字段自洽。

⚠ 表里的"总对局"是**对位累计次数**（`matchCountVs` 恒等于 `Σ vs[].matchCount`），不是比赛场次。
与 `winWeek` 同周场次相比为 3.31 倍且非整数，两套单位**不可换算**。下表为不传 `week` 的默认快照（R2 已证明它等于当前周桶 2971）：

| 英雄 | 总对局 | 对手数 | 单对位中位 | 最大 | <30 场的对位 |
|---|---|---|---|---|---|
| 1 | 23,025 | 127 | 141 | 1,583 | 4 |
| 2 | 20,765 | 127 | 128 | 1,261 | 4 |
| 8 | 16,870 | 127 | 107 | 1,397 | 9 |
| 14 | 55,180 | 127 | 364 | 4,682 | 0 |
| 44 | 22,095 | 127 | 140 | 1,552 | 4 |

**Synergy（`DIVINE_IMMORTAL` 合并档 · 非位置专属）**：
`heroVsHeroMatchup(heroId, bracketBasicIds:[DIVINE_IMMORTAL], take:200)` 的 `advantage[].with`
给出全部 127 个队友组合，合计 18,476 场（当前周桶默认值；显式指定上一完整周为 93,108），
单组合中位 111 场，n≥30 的 106 条。

**真实对线（`DIVINE_IMMORTAL` 合并档 · 可按位置）**：`laneOutcome(heroId, isWith:false, bracketBasicIds:[DIVINE_IMMORTAL], positionIds:[POSITION_1])`
给出 124 个对线对手、8,681 场对线（默认即当前周桶；显式上一完整周为 43,039），单对位中位 43 场，
并区分 `winCount/lossCount/drawCount/stompWinCount/stompLossCount`。
加和恒等式在 124+123 行上全部成立：`win+loss+draw+stompWin+stompLoss == matchCount`——**stomp 是独立分类，不是 win/loss 的子集**。
注意响应里的 `bracketBasicIds` 字段**恒为 `UNCALIBRATED`**，与请求无关，不能用来判断段位归属（见 §3.4）。

**时间窗口 / 版本**：周桶是周四 00:00 UTC 起的整周，共 19 个，最新 `2026-12-03`（数据覆盖到约 12-10）。
构造 `week` 参数要传 **Unix 周起始秒**（如 `1796256000` = 2026-12-03）；响应里回的 `week` 却是
**周序号**（`1796256000 / 604800 = 2970`），传周序号会得到空数组——两者编码不同，别混用。
补丁来自 `constants.gameVersions`（191 个，最新 7.42a / 2026-11-24）。没有任何 `lastUpdated` 字段。

### 3.3 两个必须记住的坑

**坑 1：省略 `positionIds` 的聚合会算错。** 4 个英雄的"无位置聚合"≈ 逐位置合计（比值 1.005–1.052），
但英雄 2 的最新周：Immortal 23,921 场 / 65.91%（逐位置合计 7,345 场 / 46.36%，比值 3.26），
Divine 159,583 场 / 64.31%（合计 28,257 场 / 47.34%，比值 5.65）。同一周、同一查询只差位置参数，
且逐位置数据正常——**位置无关的聚合不可信，必须逐位置查并核对合计**。此异常已写入报告 `anomalies`。

**坑 2：不设样本下限的 synergy 是噪声。** 未过滤时最高协同是英雄 89、**1 场**、56.395 分；
限制 n≥30 后第一名是英雄 108、70 场、13.233 分。`synergy` 是 STRATZ 自有评分，
与"对位胜率 − 自身胜率"并不等价（大样本下最大差 7.3 个百分点），只能用于排序，不能当效应量。

### 3.4 R1 对照实验：把口径从"我这么写"变成"响应这么变"

16 条对照查询的文本在 `samples/_meta.json`，机器可读结果在 `testdata/data001-report.json`
的 `stratz.scope_controls`，对应断言在 `test_data001.py` 的 `scope` 组（8 项）。

| # | 对照 | 只改了什么 | 结果 | 结论 |
|---|---|---|---|---|
| 1 | 对线段位过滤 | `bracketBasicIds` 分别 `DIVINE_IMMORTAL` / `HERALD_GUARDIAN` / 不传（同周同位置） | 8,681 / 4,563 / 65,987 | 段位过滤**真实生效**，合并档比全池窄 7.6 倍 |
| 2 | Counter 段位过滤 | 同上，`week` 固定为整周 | 116,390 / 68,630 / 923,385 | 同样生效；"接口忽略段位"的怀疑排除 |
| 3 | 回显字段 | 读三次响应里的 `bracketBasicIds` | 三次都是 `UNCALIBRATED` | **回显无用**，段位归属只能用总量对照证明 |
| 4 | `week` 编码 | 传 `1796256000` | 回显 `week: 2970` = `1796256000 / 604800` | 输入是 Unix 周起始秒，回显是周序号 |
| 5 | 传周序号 | `week: 2970` / `2971` | 两次都返回 `[]` | 只接受 Unix 秒，不接周序号 |
| 6 | 省略 `week`（R2 成对对照） | 默认查询 vs 显式 `week:1796860800`（当前周 2971） | 三条查询 `lane`/`counter`/`synergy` 响应 **JSON 内容（结构与值）相同**；解析后比较，非 HTTP 字节比对 | **默认窗口 = 当前周桶**，由回显周序号直接证明，不依赖任何比值 |
| 6b | 该周与上一完整周的体量 | 当前周 8,681 / 23,270 / 18,476 vs 上一周 43,039 / 116,390 / 93,108 | 比值 0.202 / 0.200 / 0.198 | **跨周量级，不是完成度**：窗口不同，不可读成"填了 1/5"；9.5h 内 lane/synergy 零增长，刷新节奏未知 |
| 7 | 计数单位 | `matchCountVs` vs `winWeek` 同周场次 | 116,390 vs 35,139（3.31） | 对位次数 ≠ 场次，不可换算 |
| 8 | 参数面（introspection） | `HeroStatsQuery` 各字段的 args | `matchUp`/`heroVsHeroMatchup` 无 `positionIds`、无 `bracketIds`；`laneOutcome`/`winWeek` 有 | Counter/Synergy **结构上不可能是分位置统计** |

第 6 条最容易让下游出错：不传 `week` 拿到的是当前周桶，接口不告警、字段也不标"这是未完成周"。
**R2 修正了一处口径**：R1 曾把"默认查询（周 2971）÷ 显式 2970"得到的 0.198–0.202 说成
"只有整周的五分之一"，这是拿两个不同周窗口相除，不能证明某一周的完成度。R2 改用同一次运行内的
成对查询（默认 vs 显式当前周），两份响应解析后的 **JSON 结构与值相同**，于是"默认 = 当前周桶"
由周序号本身支撑；
比值保留，但只标为跨周量级（`cross_week_magnitude.reading` 明确写了 "must never be reported as a
completion ratio"），并有断言 `no_completion_ratio_is_published`（扫描**整个报告对象**）防止回退。

**R3 校正了一处措辞越界**：R2 曾写"响应逐字节相同"。测试做的是 `json.load()` 之后的对象相等比较，
证明的是两份文档解析后**在 Python `==` 语义下相等**；而且探针保存样本时用
`json.dumps(body, indent=1)` 重新序列化，存档文件本来就不是原始 HTTP 字节。因此"逐字节"既非
测试所证，也非存档可比——现统一改为"JSON 内容相同"，并在报告里新增 `comparison_method`
机器可读字段说明它证明了什么、没证明什么。

**R4 把最后一处也说准了**：`==` 不等于严格 JSON 类型相等——Python 认为 `true == 1`、
`1 == 1.0`，所以 `bool↔number`、`int↔float` 的改型不会被这条断言发现。报告的
`comparison_method.proves` 现写"在 Python `==` 语义下相等"，`does_not_prove` 明确列出这一限制。
补一个已实测的旁证：这三对样本的叶子类型只有 `str` 与 `int`（无 `bool`、无 `float`），
且按**类型严格**的标准序列化（`sort_keys=True, separators=(',',':')`）比较，三对同样相等——
所以本轮的结论不受宽松语义影响，限制只是为将来样本写的。
第 8 条说明"非位置专属"不是本轮没查，而是 schema 不给。
第 3 条是本轮自己发现并写进文档的错误：原报告把请求文本里的
`bracketBasicIds:[DIVINE_IMMORTAL]` 当成了段位归属的证据，实际上该字段的回显恒为
`UNCALIBRATED`，过滤是否生效只能看总量。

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

- **全英雄覆盖未验证**：字段可用性只在 5/128 个英雄上证明；全量抓取后的覆盖率、缺失率、
  低样本分布，本任务没有测（`probe_scope` 已把这条写进报告）。
- **合并档内部切分未验证**：`DIVINE_IMMORTAL` 确实比全池窄（§3.4 第 1、2 条），但它是否
  **严格等于** `winWeek` 的 `IMMORTAL + DIVINE` 之和，本任务没有证明，不能默认相等。
- **Immortal 单档的 Counter / Synergy 不可得**：受 schema 限制（只有 `RankBracketBasicEnum`），
  唯一免费路径是自建聚合（逐场 `picks_bans`），属新任务。
- **真实游戏准确率**与本任务无关，仍未验收（沿用 CV-006 边界）。
- **Immortal Draft**：两源都无模式枚举或标志位，只有 `pickBans.order/isCaptain/letter` 的选人序列。
  没有标签就不判定，也不写"通过顺序推断"的规则。
- 未做：全量英雄抓取、历史比赛批量下载、任何付费套餐、任何绕过限流的重试放大。
- 未建数据库、未写更新器、未设计推荐算法（不在本任务范围）。

## 8. 给下一步的建议

1. **数据模型按"周桶 + 位置 + 段位"三元组设计**，把 `min_sample` 作为一等参数（建议 Counter ≥30、Synergy ≥30、胜率 ≥200）。
2. **`week` 与 `bracketBasicIds` 必须显式传且落库**：不传 `week` 会拿到当前周桶（覆盖率未知，
   且其相对上一周的体量只是跨周量级）；不传段位拿到的是全池。
   同时把请求参数原样存进记录，因为响应里没有任何字段能反推它们。
3. Counter/Synergy 存储时**显式记录 `bracket=DIVINE_IMMORTAL`、`position_specific=false`**，
   不要在下游伪装成 Immortal，更不要和 `winWeek` 的分位置胜率混在一张表里比较。
4. Counter/Synergy 的计数是**对位次数**，与 `winWeek` 的场次不同单位；入库时保留原单位与字段名，
   不要自行除以 5 或做任何"折算成场次"。
5. 每次抓取后跑一次"逐位置合计 vs 无位置聚合"的一致性校验（本次已发现英雄 2 的异常），不一致就拒绝入库。
6. 版本归属用 `gameVersions` 的 `asOfDateTime` 与周桶交叉；当前补丁缺行时退回周桶，不要沿用旧补丁标签。
7. 若未来需要 Immortal 单档的 Counter/Synergy，唯一免费路径是自建聚合（STRATZ `match.pickBans` 或
   OpenDota 逐场），属于新任务（DATA-002），不在本结论内。
