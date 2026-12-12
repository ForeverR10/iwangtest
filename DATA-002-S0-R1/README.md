# POC-DATA-002-S0：免费逐场数据可行性验证（含 R1 统计边界修正）

DATA-001 验证的是**聚合**数据能不能用；这里验证的是**逐场**数据能不能变成
可信统计。只做可行性探测，不做聚合器、不建库、不长期爬取。

- 首轮 S0：`docs/DATA-002-S0-逐场数据可行性.md`（PARTIAL GO）
- **复审 R1**：`docs/DATA-002-S0-R1-统计边界修正.md`（PARTIAL GO，**取代 S0 的两张样本量表**）

## 目录

```
POC-DATA-002-S0/
├── docs/DATA-002-S0-逐场数据可行性.md          首轮结论
├── docs/DATA-002-S0-R1-统计边界修正.md         R1 修正：分母、版本、语义、代表性
├── samples/                                     原始探测响应 + _meta.json（入库）
├── tools/s0_probe.py                            首轮采集探针（需要 token）
├── tools/s0_report.py                           首轮机器报告（离线）
├── tools/test_s0.py                             首轮离线断言 61 项
├── tools/r1_probe.py                            R1 探针（9 次调用）
├── tools/r1_report.py                           R1 机器报告（离线）
├── tools/test_r1.py                             R1 离线断言 81 项
└── testdata/                                    生成物，不入库
```

## 复跑

```bash
# 首轮
python tools/s0_probe.py --list
python tools/s0_probe.py                 # 全部，约 110 次调用
python tools/s0_report.py                # 离线
python tools/test_s0.py

# R1（只加 9 次调用，不改任何 S0 样本）
python tools/r1_probe.py --only r1_schema,r1_target
python tools/r1_report.py                # 离线，约 2 秒
python tools/test_r1.py                  # 含一条：重跑 S0 全套，必须仍 61/61
```

`*_report.py` 只读 `samples/`，同一批样本除 `commit` 与 `generated_at`
外必须产出完全相同的文档；测试里有多处**从样本重算**再与报告对账的用例，
不是只信报告自己的数字。

### 在审查包里复跑时，数字会比仓库内少两条

审查包（GitHub `ForeverR10/iwangtest` 里的 `DATA-002-S0-R1/`）把 POC 目录放在仓库根上，
而 `test_s0.py` / `test_r1.py` 用 `dirname(dirname(ROOT))` 推仓库根：在产品仓库里
（`poc/POC-DATA-002-S0`）成立，在包里会**多退一级**，指到仓库外面去。
受影响的是两条读 git 的用例，它们问的是"报告记录的 `commit` 是否等于当前 `HEAD`"：

| 位置 | 套件 | 结果 | 未通过项 |
|---|---|---|---|
| 产品仓库（交付提交） | `test_s0.py` | **61/61** | — |
| 产品仓库（交付提交） | `test_r1.py` | **81/81** | — |
| 审查包内 | `test_s0.py` | **59/61** | `the_report_is_bound_to_the_current_commit`、`the_worktree_was_clean_when_the_report_was_generated` |
| 审查包内 | `test_r1.py` | **78/81** | 同上两条，外加连带失败的 `the_s0_suite_still_passes`（它要求 S0 那套全绿） |

包里这 3 条**必然红**，不是回归：包里 `HEAD` 是审查包自己的提交，样本重算出的报告
没有 `commit` 值，断言无从比较。它们只在产品仓库里才是有意义的断言，所以**没有为了
迁就包布局去放宽判定**。

作者侧的 61/61 与 81/81 不靠这份自述，而靠包里冻结的 `reports/report.json`：它的
`commit` 等于交付提交的全哈希、`worktree_dirty` 为 `false`，且该文件本身在
`CHECKSUMS.sha256` 里。要独立核这件事，验 `reports/report.json` 的校验和并读这两个字段，
比在包内重跑更直接。

包内复跑按这个顺序（`test_r1.py` 会连带重跑 S0 那套，所以 `s0_report.py` 必须先跑）：

```bash
cd DATA-002-S0-R1
python tools/s0_report.py      # 离线，写出 S0 报告
python tools/r1_report.py      # 离线，写出 R1 报告
python tools/test_r1.py        # 预期 78/81，未通过项见上表
```

## Token

token 放在**仓库之外**，二选一：

- 环境变量 `STRATZ_API_KEY`
- `~/.workbuddy/secrets/stratz_token.txt`

探针从不打印、从不下盘 token；测试里有一条守卫，扫描全部样本与报告，
确认 token 字符串不出现。**密钥、账号、私有配置一律不入库。**

## 样本命名

| 前缀 | 含义 |
|---|---|
| `limits_smoke` | 一次调用，限速头即证据 |
| `schema_*` / `enum_*` | 依赖的类型与枚举 |
| `catalog_heroes` | 128 英雄 id 表（**id 到 155，中间有断号**） |
| `volume_all_positions` / `volume_position_N` | 每周 Immortal 出场量 |
| `seed_leaderboard_<division>` | 各赛区 Immortal 榜（人口 + 种子） |
| `privacy_<steamid>` | 该种子历史是否可读（空列表 = 隐私） |
| `harvest_<steamid>` | 100 场，逐场统计所需字段 |
| `bfs_<steamid>` | 第二波，种子来自第一波比赛里发现的玩家 |
| `versions_*` | 补丁 id ↔ 名称，及当前补丁的聚合行数 |
| `stratz_match_<id>` / `opendota_match_<id>` | 同一场比赛的双源字段对照 |
| `denied_matches_by_ids` | 批量按 ID 取数被拒的证据 |
| `burst` / `burst_concurrent` | 顺序 14 次、并发 12 次的限速观测 |
| `r1_schema_herostats` / `r1_enum_groupby` | 聚合字段的完整参数表（**证明没有 lobby 过滤**） |
| `r1_alp_all` / `r1_alp_posN` | Immortal × All Pick Ranked 周量，全体与逐位置 |
| `r1_alp_gameversion` | 同上但按补丁聚合（**当前补丁 0 行**） |

OpenDota 的单场响应约 300 KB（含聊天、外观、热图），入库前裁成
"顶层大厅/模式/版本 + 逐人 lane/lane_role/lane_pos 摘要"，文件里带
`_excerpt` 标记，源 URL 在 `_meta.json` 里，需要全文可随时重取。

## 五条读样本前必知的坑

1. **`lane` 是阵营相对标签**，天辉 `SAFE_LANE` 与夜魇 `SAFE_LANE` 是两条
   不同的物理线。同名字段直接拼接会把手方错配（3 场 × 10 人跨源核对）。
2. **`lobbyType` 才是天梯的判据，不是 `gameMode`**。`gameMode=ALL_PICK_RANKED`
   的 886 场里，RANKED 753 / UNRANKED 114 / PRACTICE 19 —— 按 mode 筛会带进
   非排位。（首轮 README 曾写"451 场 PRACTICE 带 ALL_PICK_RANKED"，那是把
   PRACTICE 总数当成了交叉项，R1 已改。）
3. **位置维度比总量晚一周**，带 mode 过滤的位置聚合更晚：最新周模式占比只有
   65.9%，已结算周 97.0%。位置统计必须读已结算周。
4. **聚合接口没有 lobby 过滤**。`HeroStatsQuery` 的字段只有
   `bracketIds / positionIds / regionIds / gameModeIds / groupBy`，
   排位与练习在聚合层面切不开，只能当参数扫描。
5. **英雄论域是 `constants.heroes`，不是 `range(1,128)`**。真实 id 到 155，
   中间 28 个断号；按 1..128 迭代会漏掉 9 个真英雄（含全部新英雄）。

## 与 DATA-001 的关系

| 项 | DATA-001（聚合） | DATA-002（逐场） |
|---|---|---|
| 段位 | Counter/Synergy 只有 DIVINE_IMMORTAL 合并档 | `bracket=8` 精确到 Immortal |
| 位置 | 无位置维度 | 83.8% 的局十人位置齐全 |
| 当前补丁 | `winGameVersion` 对当前补丁 0 行 | `gameVersionId` 100% 存在 |
| 对线 | 只有段位合并的对线结果 | 可推导同物理路线组合，需物理线翻转 |
| 目标模式 | 无模式维度 | All Pick Ranked 占 97.0%，排位占比不可测 |

逐场路线补上了聚合路线的三个缺口，代价是尾部样本稀疏（见 R1 第 6 节敏感性表）。
