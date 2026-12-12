# POC-DATA-002-S0：免费逐场数据可行性验证

DATA-001 验证的是**聚合**数据能不能用；这里验证的是**逐场**数据能不能变成
可信统计。只做可行性探测，不做聚合器、不建库、不长期爬取。

结论与完整分析见 `docs/DATA-002-S0-逐场数据可行性.md`（PARTIAL GO）。

## 目录

```
POC-DATA-002-S0/
├── docs/DATA-002-S0-逐场数据可行性.md   结论、数字、边界
├── samples/                              原始探测响应 + _meta.json（入库）
├── tools/s0_probe.py                     采集探针（需要 token）
├── tools/s0_report.py                    由样本生成机器报告（离线）
├── tools/test_s0.py                      离线断言 61 项
└── testdata/                             生成物，不入库
```

## 复跑

```bash
# 1) 采集（需要 token；无 token 时跳过，直接用已入库的 samples/）
python tools/s0_probe.py --list
python tools/s0_probe.py                 # 全部，约 110 次调用
python tools/s0_probe.py --only volume   # 单组

# 2) 由样本生成报告（离线、确定性）
python tools/s0_report.py

# 3) 离线断言（不需要 token、不需要网络）
python tools/test_s0.py
python tools/test_s0.py --json testdata/data002-s0-tests.json
```

`s0_report.py` 只读 `samples/`，同一批样本除 `commit` 与 `generated_at`
外必须产出完全相同的文档；`test_s0.py` 里有多处**从样本重算**再与报告对账的
用例，不是只信报告自己的数字。

## Token

token 放在**仓库之外**，二选一：

- 环境变量 `STRATZ_API_KEY`
- `~/.workbuddy/secrets/stratz_token.txt`

探针从不打印、从不下盘 token；`test_s0.py` 里有一条守卫，扫描全部样本与报告，
确认 token 字符串不出现。**密钥、账号、私有配置一律不入库。**

## 样本命名

| 前缀 | 含义 |
|---|---|
| `limits_smoke` | 一次调用，限速头即证据 |
| `schema_*` / `enum_*` | 依赖的类型与枚举 |
| `catalog_heroes` | 128 英雄 id 表 |
| `volume_all_positions` / `volume_position_N` | 每周 Immortal 出场量 |
| `seed_leaderboard_<division>` | 各赛区 Immortal 榜（人口 + 种子） |
| `privacy_<steamid>` | 该种子历史是否可读（空列表 = 隐私） |
| `harvest_<steamid>` | 100 场，逐场统计所需字段 |
| `bfs_<steamid>` | 第二波，种子来自第一波比赛里发现的玩家 |
| `versions_*` | 补丁 id ↔ 名称，及当前补丁的聚合行数 |
| `stratz_match_<id>` / `opendota_match_<id>` | 同一场比赛的双源字段对照 |
| `denied_matches_by_ids` | 批量按 ID 取数被拒的证据 |
| `burst` / `burst_concurrent` | 顺序 14 次、并发 12 次的限速观测 |

OpenDota 的单场响应约 300 KB（含聊天、外观、热图），入库前裁成
"顶层大厅/模式/版本 + 逐人 lane/lane_role/lane_pos 摘要"，文件里带
`_excerpt` 标记，源 URL 在 `_meta.json` 里，需要全文可随时重取。

## 三条读样本前必知的坑

1. **`lane` 是阵营相对标签**，天辉 `SAFE_LANE` 与夜魇 `SAFE_LANE` 是两条
   不同的物理线。同名字段直接拼接会把手方错配（见 docs 第 6 节，3 场 × 10
   人跨源核对）。
2. **`lobbyType` 才是天梯的判据，不是 `gameMode`**。样本里有 451 场
   `PRACTICE` 同时标着 `ALL_PICK_RANKED`；按 mode 筛会把练习赛算进天梯。
3. **位置维度比总量晚一周**：最新周的位置覆盖只有 67%，已结算周才 99.8%。
   位置统计必须读已结算周。

## 与 DATA-001 的关系

| 项 | DATA-001（聚合） | DATA-002-S0（逐场） |
|---|---|---|
| 段位 | Counter/Synergy 只有 DIVINE_IMMORTAL 合并档 | `bracket=8` 精确到 Immortal |
| 位置 | 无位置维度 | 83.8% 的局十人位置齐全 |
| 当前补丁 | `winGameVersion` 对当前补丁 0 行 | `gameVersionId` 100% 存在 |
| 对线 | 只有段位合并的对线结果 | 可推导真实对位，但需物理线翻转 |

逐场路线补上了聚合路线的三个缺口，代价是样本稀疏（docs 第 7 节）。
