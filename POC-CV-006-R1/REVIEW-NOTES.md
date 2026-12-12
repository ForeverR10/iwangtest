# POC-CV-006-R1 修正说明

**基线** `6f2a019`（`accepted-poc-draft-001`）→ **上一轮** `ef58327` → **本轮 HEAD** `00c95fc`
**分支** `task/POC-CV-006`　**main** `6f2a019`（未动）　**accepted 标签**：未创建

本轮只处理复审指出的一个问题，不改其他部分。

## 问题

`tools/grid_integrity.py` 的 `order_consistency()` 中：

```python
tally = votes.get(sid) or {}
if not tally:
    continue
```

一个**没有任何归档场景观测支持**的表项因此跳过共识检查，仍可能通过
`order.table_is_the_consensus`。这与该函数"每个表项都必须得到场景投票支持"的声明不一致：
零票不是"无人反对"，而是"没有任何断言"。

这个盲区是结构层看不见的。`integrity.*` 只问到"名字在不在名册""有没有拾取美术""格位在不在
布局内""字段合不合理"，四项全过；只有证据层能拒。下面的证据文件正展示了这种表项。

## 修正

一处代码、一条新规则、一个负向用例、一项新变异，没有别的改动。

**`grid_integrity.py`**
- 空 tally 不再 `continue`，改为收录进 `unvoted` 并以独立检查
  `order.evidence_present` 判失败（"每个表项至少被一个场景观测到"）。
- 共识检查 `order.table_is_the_consensus` 保持只判严格多数票。两件事分开陈述：
  "有没有证据"与"证据支不支持这个英雄"不是同一条规则，混在一起会让诊断含糊。
- 函数 docstring 的 *evidence* 一段同步写明这一条。

**`test_cv006.py`**
- 新增 `a_slot_no_scene_observed_is_refused`：在 `all` 组空格位 `all:5:3` 放入
  `batrider`（表中未用、无人观测），断言 `problems == ["order.evidence_present"]`，
  即**只**触发这一条。夹具的选取刻意避开重复英雄、错误属性组、越界格位与字段非法，
  保证它只测这一条规则。
- `the_table_is_the_strict_plurality_of_its_scenes` 收紧：原断言是
  `real["ok"] or 共识检查通过`，等于给了一个绕过口；现在断言 `real["ok"]` 且四项检查中
  存在 `order.evidence_present`——真实表 107 项必须每项都有票。

**`probe_cv006_mutations.py`**
- 新增变异 **J**：把"记录并跳过"退回成单纯 `continue`（即修复前的行为），
  声明只有 `a_slot_no_scene_observed_is_refused` 变红。

## 证据

`evidence/unvoted-entry.txt`（可复跑）：

- 真实表：107 个表项，**零票表项 0 个**，票数分布 `{1:4, 2:10, 3:48, 4:45}`。
  所以这条规则对当前数据不改变任何结论——它不是为了让什么变绿而加的。
- 夹具：结构层 `problems: []`（八项全过），顺序层 `problems: ['order.evidence_present']`。
  这正是复审指出的盲区：只有证据层能拒。
- 真实表顺序层：`ok`，五项检查全过。

`evidence/mutation-results.txt`：10 项变异，每项声明必须变红的用例集，多红少红都算失败，
**10/10 精确捕获**；恢复后基线 0 失败。

## 测试

| 套件 | 结果 |
|---|---|
| `test_cv006` | **36/36**（provenance 8 / negative 10 / integrity 9 / order 6 / runtime 3） |
| `test_r2` | 46/46 |
| `test_cv002` | 64/64 |
| `test_cv003` | 40/40 |
| `test_cv004s1` | 22/22（不受影响） |
| `test_cv005` | 28/28（不受影响） |
| 合计 | **236 项** |
| `probe_cv006_mutations` | exit 0，10/10 |
| `probe_s1_regressions` | exit 0，22/22 |

六份报告均在 `00c95fc` 上、`worktree_dirty=false` 生成。

## 没有改的东西

- 未改 `poc/POC-CV-002`~`CV-005` 代码与任何历史报告；`data/` 下两个数据文件一字未动。
- 未改识别阈值、状态语义、`tentative` / `Disconnected`、5v5。
- 严格版本策略未降级，未加绕行开关；未用改预期结果的方式让任何用例变绿。
- A2 / B1 未纳入。

## 仍然未建立

- **真实游戏准确率**：归档五帧都是既有开发集，无 7029 客户端截图。本任务证明的是"数据
  在当时归档证据下自洽且守卫有效"。
- 表仍为 **107/132** 格（2 冲突 / 4 单帧），为既有边界，没有为补满而降投票门槛。
- 下一补丁若动英雄集合、`hero_order` 或 panorama 布局，本表必须重建；守卫会先拒绝。

## 本轮文件

```
changes.patch                  ef58327..00c95fc（本轮增量）
changes-from-baseline.patch   6f2a019..00c95fc（累计，含上一轮）
changed-files/                本轮改动文件的 head 完整版
reports/                      六份测试报告（commit=00c95fc, dirty=false）
evidence/                     零票表项证据、10 项变异输出
```

上一轮目录 `POC-CV-006/` 原样保留，未覆盖。
