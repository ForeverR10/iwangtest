# CORE-001-R2 — 审查说明

对象：产品提交 `2d3871b`（parent `cfce376`），分支 `task/CORE-001`，基线 `main` = `c659a9b`。
本轮只改五处，全部围绕 R2 复审给的两个发现。**未改 Q1–Q4、2-2-1、模式规则、任何已确认裁决。**

---

## 1. 找到并修掉的问题：确认状态挂在了错的英雄身上

### 现象（复审给的原样复现）

```
Submit(radiant:0, Axe)
Observe(radiant:0, Bane, Confirmed)
```

旧 `Effective()` 得到 `Hero = Axe`、`Confirmation = Confirmed`，`BuildContext()` 随后把 **Axe**
写进 `ConfirmedHeroes`。屏幕上从来没有任何东西确认过 Axe。

### 原因

旧判定只问"最新观测是不是 `Confirmed`"，不问"它说的是谁"：

```csharp
// 旧
else if (observed is { Confirmation: ConfirmationState.Confirmed })
    confirmation = ConfirmationState.Confirmed;
```

`Confirmation` 被当成**槽位**的属性。它实际是**英雄**的属性——一条写着 "locked" 的读数只证明
它看到的那个英雄被锁定。

### 现在的规则（`DraftSession.cs` 第 212–300 行，注释里逐条写明）

| 条件（按序） | Confirmation |
|---|---|
| 有效英雄为 `null` | `Unknown` |
| 已揭示 | `Confirmed` |
| 有手动修正 | 沿用该槽位原有的确认值（Q1） |
| 观测为 `Confirmed` **且点名的是有效英雄** | `Confirmed` |
| 有登记选人 | `Tentative` |
| 其余 | 观测自身的值 |

对应复审要求的四条测试都在 `ConfirmationBindingTests.cs`：冲突（`A_reading_of_another_hero_does_not_confirm_the_registered_pick`）、一致（`A_reading_that_names_the_registered_pick_still_confirms_it`）、冲突但仍以选人为英雄（`A_conflicting_tentative_reading_leaves_the_pick_tentative`）、**快照往返后一致**（`A_pick_whose_reading_disagrees_survives_a_snapshot_round_trip` /
`A_pick_whose_reading_agrees_survives_a_snapshot_round_trip`）。另外在**上下文层**也钉了一次
（`A_reading_of_another_hero_keeps_the_wrong_hero_out_of_the_confirmed_list`），因为那才是错误真正外溢的地方。

### 两处**故意**不比对英雄身份——这是 Q1，不是漏改

复审判定"手动修正仍遵守 Q1：修正不改确认状态"。要让这条和"确认绑定英雄"同时成立，只能这样分：

| 场景 | 结论 | 理由 |
|---|---|---|
| 已揭示的座位被修正成另一个英雄 | 仍 `Confirmed` | `Reveal` 是 Core 自己记下"这个座位已选并锁定"，是**座位**的事实；修正改的是**谁**坐这里，不改这个事实 |
| 修正替换掉的那份确认，跟着新英雄走 | 沿用原值 | 用户对自己这盘棋有最终解释权；自动读数没有 |
| 自动读数说 `Confirmed`，但说的是别的英雄 | **不转给**当前有效英雄 | 读数只是对屏幕的推测，它没有这种权威性 |

这条不对称写进了 `Effective()` 的注释和 Core README，不再是隐含行为。它是本轮唯一一处
"两个 Q1 相关规则看起来互相打架"的地方，所以单独列出，方便驳回。

### 连带收紧一处

有效英雄为 `null` 时（修正成空槽）一律 `Unknown`。旧实现会保留 `Confirmed` 却配上
`HeroId = null`——一个"确认了空气"的状态。`A_correction_that_empties_a_seat_leaves_nothing_confirmed` 锁死它。

---

## 2. 找到并修掉的问题：`slots` 里的 null 元素会漏成 `NullReferenceException`

`ReadSlots` 原本 `foreach` 后直接读 `slot.Side`。JSON 数组能携带 `null`，`System.Text.Json`
会把它原样交给属性（`SlotSnapshot` 是引用类型），于是外部文档的一个畸形元素变成了 Core 内部
的运行时异常。

现在按位置检查，抛 `DraftDocumentException: null_slot`，消息带下标：

```
the snapshot's slot list has a null entry at position 0; every entry must describe a slot
```

三条测试覆盖两条入口：内存构造的 `DraftSnapshot`（`A_null_entry_in_the_slot_list_is_a_document_error_when_built_in_memory`）、
位置不是 0 时消息里的下标（`A_null_entry_later_in_the_slot_list_names_its_position`）、
以及真正从 JSON 读入的路径（`A_null_entry_that_came_from_json_is_refused_with_the_same_code`）。

---

## 3. `schema_version` 仍是 3，理由

文档形状没变：没有新增/删除字段，没有改枚举。变的是**同一份快照怎么被读**——旧版本读出来的
确认状态是错的。换版本号意味着"旧文件不能读了"，而旧文件（R1 写过、从未验收、无消费者）
在本轮之后读出来反而是正确的，所以换版只会白白作废一份数据。若复审认为应当换版以标记语义
变化，我按裁决改，代价是 R1 的快照全部拒绝。

---

## 4. 我自行决定的三处（可逐条驳回）

1. **`null_slot` 用独立错误码**，不并入 `incomplete_slots`。理由是定位：一个是"少了槽位"，
   一个是"有一项根本不是槽位"。若希望错误码更少，合并只需改一行。
2. **修正成空槽时确认状态归零**（见上）。这是对 Q1 的收紧解释：Q1 说修正不改确认状态，
   但"确认"需要一个英雄作为对象。若驳回，改动是 `Effective()` 里一个分支。
3. **`A_revealed_seat_stays_confirmed_even_if_a_late_reading_names_someone_else` 里用 `Hood`**，
   而不是"名单里第一个非揭示英雄"——后者会撞上同轮其他座位合法确认的同一个英雄，让断言
   测到别的东西。纯粹是夹具选择，不影响语义。

---

## 5. 测试与反向变异

- 构建 `0 warning 0 error`；`dotnet test` = **157 passed / 0 failed / 0 skipped**。
- 143 → 157：`ConfirmationBindingTests`(11) 新增，`SnapshotValidationTests` +3。
  **未删除、未放宽任何既有测试**；`OverrideTests` 里四条 Q1 断言一条没动，全部仍绿——
  这也是"确认绑定英雄"没有把 Q1 改坏的直接证据。
- 反向变异（`mutations.py`，跑完自动 `git checkout --` 还原）：

| 把缺陷放回去 | 变红 |
|---|---|
| A 判重不再排除目标槽位（R1） | 3 |
| B `Restore` 去掉轮次校验（R1） | 5 |
| C `Reveal` 改取最新观测（R1） | 6 |
| D 观测的 `Confirmed` 不再要求点名有效英雄（R2） | 4（含上下文层与往返两条） |
| E 修正成空槽仍保留原确认（R2） | 1 |
| F `slots` 里的 null 直接解引用（R2） | 3 |

A–C 重跑是为了证明 R1 的修复在本轮改动之后依然成立，不是为了凑数。

---

## 6. 仍未做

与上一轮相同，均按已批准范围：状态图导出仍是 README 里的 ASCII（`UmlDotGraph` 三行可加，未加）；
RD 仍按 2-2-1 并写明与真实客户端的偏差；无线程安全、无持久化；`Restore` 不检查两个槽位英雄是否
重名（与"修正不校验唯一性"同一条原则）。
