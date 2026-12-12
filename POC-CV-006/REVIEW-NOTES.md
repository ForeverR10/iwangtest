# POC-CV-006 评审材料 — 客户端 7029 兼容性重建与验证

基线 `accepted-poc-draft-001` / `6f2a019`；本轮 head `ef58327`；`main` 未动。未合并、未建 accepted 标签。

## 先看这三份，其余可跳

1. `evidence/client-diff-7026-vs-7029.json` — 客户端到底变了什么。
2. `evidence/baseline-control.txt` — 修复前后对照实验（同一提交，只换数据）。
3. `changed-files/grid_integrity.py` — 新增的第二道守卫。

## 一、问题定性

客户端 2026-12-11 更新后 `test_r2` / `test_cv002` / `test_cv003` 成片变红。**不是回归**：
`data/grid_order.json` 的溯源仍是 7026，`asset_check.py` 按严格策略拒绝使用旧表。本任务让数据
真正属于 7029，而不是放宽校验。

## 二、客户端差异（证据 1）

`tools/client_assets.py --diff`（CV-002 提供的工具，本身不知道版本是否该放行）对比当前客户端与
上一次索引：

```json
"build": { "ClientVersion": 7026->7029, "SourceRevision": 11333096->11336523,
           "manifest_sha256": "32d9f239fd5ad440"->"150d2c7d28586fb2" },
"heroes": {}, "art": {}, "panorama": {}
```

后三组为空是重点：**没有**英雄增删，128 位英雄的 `numeric_id` / `hero_order` / `role` /
`cm_enabled` / `guide_name` 全未变；三个美术族 CRC 全未变；拾取界面布局与状态样式文件 CRC、
`geometry_facts` / `slot_colours` / `state_classes` 全未变。卡片指纹 128 张 `7b76e559…`、模板库
143 个 `546637b0…` 与旧值逐字节相同。

决定"哪个槽位是哪个英雄"的三样东西——英雄集合、英雄顺序字段、拾取界面布局——一件都没动，
所以冻结的槽位表对 7029 依然成立。**没有**把"美术没变"当唯一证据：panorama 组也单独核对过，
因为 `asset_check.py` 的注释已说明布局/排序改动可以不碰任何一张卡。

## 三、重建做了什么

```
python tools/build_grid_table.py --write   # 从归档帧重新投票
python tools/asset_check.py --stamp        # 写入 7029 溯源
python tools/client_assets.py              # 从当前客户端重导索引
```

`changes.patch` 里两个数据文件各只有 10 行变化（版本、日期、VPK 清单、`generated_at`），
`slots` 与英雄数据一字未动。这不是"只盖了个戳"：

- 投票被重跑并逐条比对 —— `test_cv006` 的 `the_stored_table_is_what_the_votes_produce_today`
  把 `build_grid_table.main()` 重跑进临时目录，与入库 `slots` 107/107 相同，场景/排除帧/冲突
  也全同。手改一个槽位会让它变红。
- 索引是从 7029 客户端重新导出的，最直接的证据是 VPK 清单摘要变了（`150d2c7d…`），而这只能
  来自重新读取客户端。

## 四、新增守卫与"顺序一致性"的口径

`asset_check.py` 只回答"这张表是不是当前客户端导出的"，看不见表内部问题：同一英雄占两格、
英雄落在错误属性分组、槽位落在布局不画的格子上（`all` 组只有 4 列）、英雄不在名册或没有拾取
美术——这些都会带着正确的戳。`tools/grid_integrity.py` 分两层：

- **结构层**（8 项）：`slot_ids`、`slot_lattice`、`cells_unique`、`heroes_unique`、
  `entry_fields`、`roster`、`attr_consistency`、`client_art`。接进运行时守卫
  `grid_table.py`，失败即 `fallback_scan`（`status=table_integrity_failed`），不是警告。
- **顺序层**（2 项）：共识（每槽是各场景的严格多数票）+ 无整格错位（直接一致率 ≥95%、
  ±1 格匹配率 <10%）。需要归档帧，只在构建与测试期跑，**不进运行时**，避免生产机依赖 testdata。

阈值来自测量：归档上直接一致率 98.67%–100%、位移匹配 0/94 与 0/90 与 0/75 与 0/86；把整组
右移一格做对照，掉到 0.81–0.85、8–11/79–85。两区间间隔很宽，切线在中间。

**口径说明（请负责人确认）**：本任务把"顺序一致性"落实为"槽位序列是帧证据的共识、且没有相对
帧的整格错位"。不采用"与客户端某字段单调对应"，因为实测网格顺序**不是**按 `hero_order` 或
`numeric_id` 排序（`agi` 首行 order 依次 46/68/29/126/48/5），它是客户端自带的固定编排，没有
外部排序真值。若原意是别的口径，需要一条明确的排序来源，本任务不擅自发明。

## 五、转绿来自数据，不是代码（证据 2）

同一台机器、同一个提交 `6f2a019` 建临时工作树，只替换 `data/` 下两个文件：

| | 旧数据 | 新数据 |
|---|---|---|
| `test_r2` | 35/46 | **46/46** |
| `test_cv002` | 63/64 | **64/64** |
| `test_cv003` | 17/25（2 skip） | **40/40** |

**中间这一列是关键**：新数据配旧代码就全绿，说明三套的转绿与新增代码无关。旧数据的 11/1/8 个
失败逐条都是版本失配的后果（表不可信 → `table_decided == 0`；版本检查先于卡片检查而返回另一
status），没有一条是逻辑错误。没有改任何预期结果。

新增代码的保证由 `probe_cv006_mutations.py` 9 项变异证明，每项声明**必须变红的用例集**，
多红少红都算失败（`evidence/mutation-results.txt`）。第一版探针两项"未捕获"暴露的是探针自身
写错：D 只打掉 `if` 分支、`elif` 仍在拦；E 把"实测量为 0"的证据用例当成了阈值守卫用例。
两处已按事实更正——证据用例不冒充守卫用例。

## 六、当前状态

| 套件 | 结果 | 报告 |
|---|---|---|
| `test_r2` | 46/46 | `reports/r2-report.json` |
| `test_cv002` | 64/64 | `reports/cv002-report.json` |
| `test_cv003` | 40/40 | `reports/cv003-report.json` |
| `test_cv004s1` | 22/22（不受影响） | — |
| `test_cv005` | 28/28（不受影响） | — |
| `test_cv006` | 35/35 | `reports/cv006-report.json` |

六份报告均 `commit=ef58327`、`worktree_dirty=false`；两个探针 exit 0。全套 235 项。

## 七、未建立的部分（不要据此扩大结论）

- **真实游戏准确率仍未验收**：归档五帧都是既有开发集，没有一帧来自 7029 客户端。
- 合成图与手改表只证明拒绝逻辑，不证明识别质量。
- 表仍是 107/132 格（2 个冲突、4 个单帧条目），为既有边界；没有为"补满"降低投票门槛。
- 下一次补丁若改动英雄集合、`hero_order` 或 panorama 布局，本表必须重建；守卫会先拒绝，
  不会静默答错。
- A2（`runner_up_score`/`score_margin` 统一）、B1（网格 `Unavailable` 补标注）未纳入，未发现
  硬依赖。

## 八、如何独立核对

每个文件都有 `sha256`，见 `CHECKSUMS.sha256`（含 `MANIFEST.json` 自身）。`changes.patch` 可对
基线反向应用。报告里的 `commit` 与 `tools_digest` 指向产生它的代码；`data/` 下两份 JSON 是交付物
本身，不在 `changed-files/` 之外另存副本。
