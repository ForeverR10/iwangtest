# POC-DRAFT-001 选人状态与阵容输入模型 — 交付说明

- 产品仓库（私有，Forgejo）：`iwang/DotaBpAssistant`
- 分支：`task/POC-DRAFT-001`
- 基线：`accepted-poc-cv-005` / `cb9ba46`
- 头部：`268009f`
- `main`：仍 `cb9ba46`，**未合并，未创建 accepted 标签**
- 工作树：干净；`draft001-report.json` 记 `commit=268009f`、`worktree_dirty=False`

## 1. 做了什么

新增 `poc/POC-DRAFT-001/`：一个不读图、不读客户端文件、不启动 DOTA2 的业务层，输入是
标准化值（模式、候选池、禁用、玩家槽位、位置），输出 `roster_context`。

```
标准化识别输入 → Draft State（模式/轮次/选择/阵容）→ Roster Context（已确认/观察到未确认/未知/可选）
```

改动 5 个文件、`+1224/−0`，全部是新增：`.gitignore`（1 行忽略报告）、`CHANGELOG.md`、
`README.md`、`tools/draft_model.py`、`tools/test_draft001.py`。**没有修改 `poc/POC-CV-001/` 下任何文件**
（`git diff --stat cb9ba46 HEAD -- poc/POC-CV-001` 为空）。

## 2. 三条被代码强制的规则

| 规则 | 实现方式 | 对应测试 |
|---|---|---|
| 观察永不升级为确认 | `observe()` 写入独立的 `_observed` 表，`selection_confirmation` 保持 `Unknown` | `an_occupied_slot_is_never_a_confirmed_pick` |
| 轮内提交是 `Tentative`，只有 `reveal()` 转 `Confirmed` | `submit()` 写 `_submitted`，`reveal()` 才并进 `_confirmed` | `a_submission_is_tentative_until_the_reveal`、`a_round_only_publishes_on_reveal` |
| 可选 ≠ 已确认 | 已见英雄从 `available` 移除（去重），但不进 `confirmed` | `a_seen_hero_leaves_the_pool_without_joining_the_roster` |

## 3. 关键设计决策

1. **词表复用 CV-005，不新造。** 槽位三字段与 `player_contract.py` 同名同词表，测试里有两项
   直接断言这条：`vocabularies_match_the_cv005_contract`（三组词表集合相等）、
   `roster_slots_speak_the_cv005_field_names`（槽位字段名一致）；CV-005 若改词表，
   这里会直接失败而不是悄悄漂移。
2. **模式是输入，绝不推断。** `mode` 由调用方给出；不从候选池大小、不从英雄列表反推 AP/RD。
   AP 家族（`ranked_ap` / `normal_ap` / `immortal_draft`）与 `normal_rd` 共用同一台状态机，
   差别只在候选池与标签。
3. **2-2-1 同时选择 + 轮末揭示。** 每轮双方各 2/2/1 个位置同时提交，提交即 `Tentative`，
   `reveal()` 校验两边配额都满才发布。提交可带 `round_index`，与当前轮不符直接拒绝
   （防迟到事件与提前事件）。
4. **位置来源分级，猜测必须自曝。** `queue_marker`（队列标记，事实）> `manual`（用户手工指定）
   > `inferred`（对队友的猜测，恒带 `position_is_inference: true`）。低等级不能覆盖高等级，
   同侧位置重复拒绝。三项断言都在 `an_inferred_position_is_always_flagged` 与
   `queue_markers_are_facts_and_cannot_be_overridden` 里。
5. **唯一阵容读取入口。** `confirmed_heroes(context)` 只读 `selection_confirmation == "Confirmed"`，
   传非 `roster_context` 直接抛 `ContractError`（fail closed，不做"尽力过滤"）。
6. **确定性。** 纯值 + 纯函数，无 I/O、无时间、无随机；`dump()` 键序固定，`digest()` 可复算。
   测试 `the_same_event_log_replays_to_the_same_state` 验证重放一致。

## 4. 测试

`tools/test_draft001.py`，**27/27**，四组：`T1_model` 5 / `T2_rounds` 7 / `T3_roster` 9 /
`T4_robustness` 6。不依赖 OpenCV、不依赖 DOTA2、不读截图。

六项源码变异各自可被捕获（`evidence/mutation-results.txt`）：

| 变异 | 被捕获的用例 |
|---|---|
| A 观察当成确认 | `an_occupied_slot_is_never_a_confirmed_pick`、`a_seen_hero_leaves_the_pool_without_joining_the_roster` |
| B reveal 跳过配额完整性 | `reveal_requires_both_sides_to_finish` |
| C 提交不校验轮次 | `stale_and_future_round_events_are_refused` |
| D 提交即确认 | `a_round_only_publishes_on_reveal` 等 4 项 |
| E 已见英雄仍留在可选池 | `a_seen_hero_leaves_the_pool_without_joining_the_roster` |
| F 允许同侧位置重复 | `an_inferred_position_is_always_flagged` |

恢复源码后 `27/27`。

## 5. 环境发现：DOTA2 客户端今天更新，CV 侧读实时客户端的用例现在失败

**这不是本任务引入的，但必须报。** 今天 13:17 本机 DOTA2 客户端更新：

```
已记录（data/grid_order.json / asset_index.json）：ClientVersion 7026, SourceRevision 11333096 (Dec 10 2026)
本机现状（game/dota/steam.inf）          ：ClientVersion 7029, SourceRevision 11336523
```

后果（在 `268009f` 上实跑）：

| 套件 | 结果 | 变化原因 |
|---|---|---|
| `test_cv005` | 28/28 | 不读客户端，绿 |
| `test_cv004s1` | 22/22 | 用归档帧与冻结记录，绿 |
| `test_r2` | 35/46 | 11 项读实时客户端/表校验，`version_mismatch → fallback_scan` |
| `test_cv002` | 63/64 | `committed_index_matches_live_client`：`32d9f239` vs 实时 `150d2c7d` |
| `test_cv003` | 17/27（2 skipped） | 8 项 `version_mismatch`，含 `guard_reads_the_installed_build {client_version: 7029}` |

**归因证据（关键）**：在基线 `cb9ba46` 的干净 worktree 上复跑 `test_r2`，同样是 **35/46**、
同样的 `tools_digest=9766908b458256f2`。也就是说这些失败在合并 `268009f` 之前就已存在，
与 DRAFT-001 无关；`poc/POC-CV-001/` 的代码与数据在本任务中一字节未改。

这是守卫的**设计行为**，不是缺陷：客户端 build 一旦变化，冻结的 4×33 网格表在严格策略下
一律失效（`policy_effective` 恒为 `strict`，没有可降级的开关）。处理方法只有一条——用新客户端
重新构建表/card fingerprint/index 并重新 corroborate、重新验收，那是独立的 CV 任务，
不在 DRAFT-001 范围内，我没有执行，也没有改动任何冻结数据。

## 6. 未做 / 已知限制

- **未建 C# Core 工程。** 产品基线是 C#/.NET 10，但本机没有 .NET SDK（`dotnet --version` 失败，
  只有 6.0/8.0 运行时）。按任务书"如现有项目尚无正式 C# Core 工程，先评估最小可行落地方式，
  不得擅自进行大规模迁移或重构"，交付可运行、可自动测试的参考实现（纯标准库）。模型是纯数据 +
  纯函数，移植到 C# 是机械工作；是否现在装 SDK 10 并落 `src/` 由负责人决定。
- **RD 不是真实 Random Draft。** 真实 RD 是单池轮流单 pick；本任务决定 RD 复用 2-2-1 机器，
  README 与测试都如实标注差异，不假装等价。
- **没有 ban 阶段状态机。** 禁用/不可用英雄作为输入传入并校验（`banned` / `unavailable`），
  因为目前没有可驱动 ban 阶段的识别证据。
- **队友位置永远是"标记"而非"验证"。** `inferred` 只是来源标签。
- **无推荐、无评分、无英雄属性。** 只做状态与阵容输入。

## 7. 状态

分支已推 `origin/task/POC-DRAFT-001` = `268009f`；`main` 未动，未合并，未打 accepted 标签。
等负责人复审。
