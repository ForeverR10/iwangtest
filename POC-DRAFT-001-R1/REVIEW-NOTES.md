# POC-DRAFT-001-R1 修正说明

- 产品仓库（私有，Forgejo）：`iwang/DotaBpAssistant`，分支 `task/POC-DRAFT-001`
- 基线：`268009f`（R0 首轮交付，未验收）
- 本轮头部：`6f2a019`
- 主线基线仍为 `cb9ba46`（`main` 未动，未合并，无 accepted 标签）
- 工作树干净；`draft001-report.json` 记 `commit=6f2a019`、`worktree_dirty=false`

## 1. 问题 A：观察到的英雄仍可能被别的槽位提交

确认成立。`available()` 排除"任何槽位观察到的英雄"，而 `submit()` 只查
`banned / unavailable / 已提交 / 已确认`，于是出现「池子说不可选、状态机说可以」。

### 修法

把可用性判定收敛成一个谓词 `_blocked_for(side, slot)`，两个调用方共用：

| 调用方 | 用法 |
|---|---|
| `submit()` | `hero_id in _blocked_for(side, slot)` → 拒绝；拒绝原因由 `_blocked_message()` 按来源给出不同文案 |
| `available_for(side, slot)` | 新接口，逐槽位视图 |
| `available()` | 十个槽位视图求**交**（沿用语义：只有对所有槽位都可选才算"可选"），不再是第二份规则副本 |

谓词内容：`banned ∪ unavailable ∪ 已提交 ∪ 已确认 ∪ {在别的槽位被观察到的英雄}`。

### 同槽位规则（任务书要求明确）

"别的槽位"不含自己：**看见某英雄的那个槽位可以提交它**。这是 `observe → submit →
reveal` 的正常路径，提交后该槽位的观察记录被移除（原本就有，保持）。
语义上不冲突：`observe` 说"这块屏幕上有这个头像"，`submit` 说"这个位置选它"；只有同一个
槽位把这两件事连起来才成立。

其余槽位（同侧其它槽位、对侧任意槽位）提交该英雄都会被拒，且**不改变任何状态**。

## 2. 问题 B：没有标识用户自己的槽位

确认成立。`manual` 与 `inferred` 原来只差一个字符串，任何调用方都能把队友槽位标成
`manual`，模型无从分辨"用户修正"与"队友猜测"。

### 修法

- 新增构造参数 `me`：接受 `("radiant", 2)` 或 `{"side": "radiant", "slot": 2}`，
  构造时校验（未知 side、越界 slot、字符串形式、多余键均拒绝）。
- `manual` 只接受 `(side, slot) == me`；`me` 未声明时，**任何** `manual` 都被拒。
- `inferred` 只能用于其他槽位；对 `me` 槽位猜测被拒——自己的位置未知就保持未知。
- `queue_marker` 优先级不变（最高，仍不可被覆盖）。
- `roster_context` 增 `me`（`{side, slot, slot_id}` 或 `null`）与逐槽位 `is_me`。
- 删除原「猜测不得覆盖手工修正」分支：`manual` 现在只可能出现在 `me` 槽位，而该槽位不接受
  `inferred`，两者在构造层面互斥，那条检查已不可达。删掉比留一条永远不会触发的分支更诚实。

## 3. 测试

`tools/test_draft001.py`，27 → **35 项**（T1 6 / T2 7 / T3 16 / T4 6）：

| 新增用例 | 断言内容 |
|---|---|
| `a_hero_observed_on_another_slot_cannot_be_submitted` | 对侧与同侧其它槽位提交均被拒、消息点名 `radiant:0`、digest 不变、无 tentative 残留 |
| `the_slot_that_observed_a_hero_may_still_submit_it` | 同槽位提交成功 → `Tentative`，`reveal()` 后 `Confirmed` |
| `availability_and_submission_share_one_rule` | 逐一遍历十个槽位：`available_for` 列出该英雄 ⇔ `submit` 接受，零分歧；`available()` 为全体视图 |
| `manual_is_only_for_the_users_own_slot` | 自己的槽位接受，同侧队友与对侧同序号槽位均被拒，消息含 `is not the user's slot (radiant:2)` |
| `an_inference_may_not_describe_the_users_own_slot` | 猜自己被拒，猜队友仍可并带 `position_is_inference` |
| `without_a_known_user_slot_no_manual_position_is_accepted` | 无 `me` 时 `manual` 被拒、`inferred` 仍可用、`context()["me"]` 为 `null` |
| `the_context_names_the_users_slot` | `me` 三元组正确，十个槽位中只有一个 `is_me` |
| `an_invalid_user_slot_is_refused` | 未知 side / 越界 slot / 字符串形式 / 多余键四种非法 `me` 均被拒，dict 形式可用 |

`an_inferred_position_is_always_flagged` 相应改写：不再断言"猜测覆盖手工修正"（不可达），
改为断言"猜测不能落到用户槽位"+"位置重复被拒"。

## 4. 变异探针（本轮移入仓库）

`tools/probe_draft001_mutations.py`：逐条破坏一条规则，跑整套测试，要求**恰好**是声明过的
用例变红（多红=期望写错，少红=规则没人守），`finally` 恢复源码，最后在干净树上重跑一次，
保证磁盘上的报告属于干净工作树。

6 → **9 项**，全部被指定用例捕获：

| 变异 | 红 |
|---|---|
| A 观察当成确认 | `an_occupied_slot_is_never_a_confirmed_pick`、`a_seen_hero_leaves_the_pool_without_joining_the_roster` |
| B reveal 跳过完整性 | `reveal_requires_both_sides_to_finish` |
| C 提交不校验轮次 | `stale_and_future_round_events_are_refused` |
| D 提交即确认 | `a_round_only_publishes_on_reveal` 等 5 项 |
| E 可用性忽略观察 | `a_seen_hero_leaves_the_pool…`、`a_hero_observed_on_another_slot…`、`availability_and_submission_share_one_rule` |
| F 位置重复放行 | `an_inferred_position_is_always_flagged` |
| **G 提交忽略他处观察**（退回 R0 行为） | `a_hero_observed_on_another_slot_cannot_be_submitted`、`availability_and_submission_share_one_rule` |
| **H `manual` 忽略用户槽位** | `manual_is_only_for_the_users_own_slot`、`without_a_known_user_slot_no_manual_position_is_accepted` |
| **I 猜测可达用户槽位** | `an_inference_may_not_describe_the_users_own_slot`、`an_inferred_position_is_always_flagged` |

G 是最重要的一条：它正是本轮修掉的缺陷，退回旧行为时新用例立刻报红。

## 5. 没有改的东西

- 未改 `poc/POC-CV-001/`～`CV-005`（`git diff --stat 268009f..6f2a019 -- poc/POC-CV-001` 为空）。
- 未改 2-2-1 机器、轮次配额与揭示完整性、RD 复用 AP 机器、ban/unavailable 作为输入、
  模式不可推断、确定性重放。
- 未引入图像识别、屏幕捕获、WPF、推荐算法；仍是纯标准库 Python 参考实现。
- `schema_version` 保持 1：该契约尚未验收、无外部消费者；控制台字段变化属本轮审查范围。
  一旦验收，再加字段须升版本（与 POC-CV-005 同一纪律）。

## 6. 已知限制（未变）

RD 仍是 AP 形机器套 RD 池，不等于真实 Random Draft 轮转；无 ban 阶段状态机；队友位置只是
标记不是验证；用户槽位必须由调用方声明，模型不猜哪个槽位是自己。

## 7. CV 侧环境（与本轮无关，仅备查）

本机 DOTA2 客户端已从 7026 更新到 7029（12-12 13:17），`test_r2` / `test_cv002` /
`test_cv003` 因严格版本守卫失效；该状态在 `cb9ba46` 上同样存在，属独立任务
（POC-CV-006）范围，本轮未触达、未修复。
