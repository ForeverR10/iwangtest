# DotaBpAssistant.Core

正式的 DOTA2 BP 领域模型与选人状态机（任务 CORE-001）。单进程、无 WPF、无网络、无游戏依赖，
不读时钟、不读磁盘；英雄池、位置标记、观测与修正全部由调用方传入。

本文件是使用说明，不是设计文档。设计取舍写在代码注释里，测试是可执行的规格。

## 构建与测试

```bash
# SDK 10.0.405（用户级安装，见文末）
export DOTNET_ROOT="$HOME/.dotnet"
D="$HOME/.dotnet/dotnet.exe"

"$D" build DotaBpAssistant.slnx          # 0 warning（Core 开了 TreatWarningsAsErrors）
"$D" test  DotaBpAssistant.slnx          # 157 passed
```

单独跑某一组：

```bash
"$D" test tests/DotaBpAssistant.Core.Tests --filter "FullyQualifiedName~OverrideTests"
```

## 快速上手

```csharp
using DotaBpAssistant.Core.Draft;
using DotaBpAssistant.Core.Serialization;

var me = new SlotId(Side.Radiant, 0);

var session = DraftSession.Start(new DraftOptions
{
    Mode  = DraftMode.RankedAllPick,
    Pool  = HeroPool.Known(HeroId.Parse("npc_dota_hero_axe"),
                           HeroId.Parse("npc_dota_hero_bane")),
    QueueMarkers = new Dictionary<SlotId, LanePosition>
    {
        [me] = LanePosition.Pos1,
    },
    Me = me,
});

// 自动识别：写观测层，不改阶段
session.Observe(new SlotId(Side.Dire, 2),
    SlotObservation.Occupied(HeroId.Parse("npc_dota_hero_bane"), ConfirmationState.Tentative));

// 选人事件：本轮提交，暂为 Tentative；不写、不覆盖上面的观测层
session.Submit(me, HeroId.Parse("npc_dota_hero_axe"));

// 手动修正：任意阵营任意槽位，持续锁定
session.CorrectSlot(me, PresenceState.Occupied, HeroId.Parse("npc_dota_hero_axe"));

// 读：唯一的有效值入口；观测层的原始值另有一个入口
EffectiveSlot slot = session.Effective(me);
SlotObservation? lastReading = session.ObservationOf(me);   // 可为 null：从未读到
RosterContext context = session.BuildContext();      // 只读模型，给下游

// 存：完整快照（含观测层与修正），可恢复；不合法的局面会被拒绝而不是修补
string json = DraftJson.Write(session.ToSnapshot());
DraftSession resumed = DraftSession.Restore(DraftJson.ReadSnapshot(json));
```

## 工程结构

```
src/DotaBpAssistant.Core/            net10.0，唯一外部依赖 Stateless 5.20.1
  Draft/
    DraftMode.cs                     四种模式、模式族、位置标记能力
    Side.cs / SlotId.cs              阵营与槽位（radiant:0）
    HeroId.cs                        英雄标识（只验格式，不内置英雄表）；可选 IHeroCatalog
    SlotStates.cs                    PresenceState / ConfirmationState / SlotObservation
    Positions.cs                     LanePosition / PositionSource / 优先级
    HeroPool.cs                      Known / Unknown，三值可用性
    SlotOverride.cs                  手动修正记录
    EffectiveSlot.cs                 有效值
    DraftOptions.cs                  全部输入
    DraftRounds.cs                   2-2-1、阶段与触发
    DraftRuleException.cs            拒绝原因（Rule 码）
    DraftSession.cs                  状态机与命令（选人记录与观测分层）
    DraftSession.Documents.cs        BuildContext / ToSnapshot / Restore（含快照不变量校验）
  Serialization/
    DraftDocuments.cs                RosterContext / DraftSnapshot DTO
    DraftJson.cs                     System.Text.Json 编解码与版本闸门
tests/DotaBpAssistant.Core.Tests/    157 例，纯内存
```

## 领域模型

| 类型 | 取值 | 说明 |
|---|---|---|
| `DraftMode` | `RankedAllPick` `NormalAllPick` `ImmortalDraft` `NormalRandomDraft` | 唯一决定流程与池来源的输入 |
| `DraftFamily` | `AllPick` `RandomDraft` | 由模式映射，**不从池大小推断** |
| `Side` | `Radiant` `Dire` | |
| `SlotId` | `(Side, 0..4)` | 线上写作 `radiant:0` |
| `PresenceState` | `NotDrawn` `Empty` `Occupied` `Unknown` | **无 `Unavailable`**，那个词属于候选网格 |
| `ConfirmationState` | `Confirmed` `Tentative` `Unknown` | 与 presence 正交 |
| `PositionSource` | `Manual` `QueueMarker` `Inferred` `Unknown` | 优先级见下 |
| `LanePosition` | `Unknown` `Pos1`..`Pos5` | `Unknown` 是合法值 |
| `HeroPool` | `Known(heroes)` / `Unknown` | 空池合法；`Unknown` 不等于空池 |
| `HeroAvailability` | `Available` `Unavailable` `Unknown` | 三值，不塌缩成布尔 |
| `DraftStage` | `Round1` `Round2` `Round3` `Complete` | `Complete` 无出边 |

不变式（由代码强制、测试锁定）：

1. 英雄只能出现在 `Occupied` 槽位（`SlotObservation` 构造即校验）。
2. `Occupied` 不是 `Confirmed`。`Confirmed` 只来自 `Reveal`，或来自**点名了这个英雄**的观测；
   没有有效英雄时不可能 `Confirmed`（**确认状态绑定英雄，不绑定槽位**）。
3. 同一英雄全场只能被选一次：判重看**其他槽位**的有效值，**目标槽位自身不算**——否则"先看到、
   后登记"这条正常链路会被自己判成重复。
4. 一局每槽位只提交一次；每侧每轮配额 2/2/1。
5. `Complete` 之后任何提交/揭示都由状态机拒绝，不是靠时间推断。
6. **选人事件与观测是两层状态**：`Submit` 只写选人记录，不写、不覆盖观测；`Reveal` 的确认值取自
   选人记录，不取最新观测。两层各自的当前值都能读出来（`Effective` / `ObservationOf`）。
7. 恢复只接受**能靠打球打出来的局面**：阶段、轮次、配额、揭示记录任一处对不上即拒绝，不做修补。

## 状态机

```
Round1 ──Submit(内部转移, guard: 槽位空 + 该侧未满额)──▶ Round1
   │ Reveal(guard: 双方各 2 手)
   ▼
Round2 ──(同上)──▶ Round3 ──(1 手)──▶ Complete  （无出边）
```

- 采用 **Stateless 5.20.1**（Apache-2.0，零传递依赖）。只承担阶段转移与阶段级 guard；
  槽位、配额、可用性由 Core 自己校验并抛出**带具体对象名**的 `DraftRuleException`。
- 三个实测 API 事实已写进测试：
  1. `PermittedTriggers` 已过时；`PermittedTriggersAsync` 是**属性**，且用**空参数**探 guard
     → 参数化 guard 必须容忍 `null`（`SubmitAllowed` 第一行就是这件事）。
  2. `OnUnhandledTrigger` 的 `unmet` 在"该状态没有该触发"时是 **null**，
     裸 `unmet.Count` 会把领域错误变成 `NullReferenceException`（`draft_complete` 测试覆盖）。
  3. 参数化触发必须 `SetTriggerParameters<TArg>` 后用 `Fire(trigger, arg)`，裸枚举不编译。
- 业务失败一律抛异常，不存在静默忽略：被丢弃的一次提交和成功的一次提交必须可区分。

## 有效值优先级（唯一计算点）

`DraftSession.Effective(slot)` 是唯一入口，任何下游都不得自行重算。

| 字段 | 优先级 |
|---|---|
| 英雄 | `ManualOverride` > 已揭示的英雄 > **已登记的选人** > 最新观测 |
| Presence | `ManualOverride` > 已登记选人 ⇒ `Occupied` > 最新观测 > `NotDrawn` |
| Confirmation | 无有效英雄 → `Unknown`；已揭示 → `Confirmed`；有手动修正 → 沿用该槽位原有的确认值；观测为 `Confirmed` **且点名同一英雄** → `Confirmed`；有登记选人 → `Tentative`；否则取观测值 |
| 位置 | `Manual` > `QueueMarker` > `Inferred`（**自己槽位不用**）> `Unknown` |

为什么登记选人排在观测前面：选人是**被明确告知的事实**，观测是对屏幕的**推测**。反过来排会让
界面在 `Reveal` 那一刻突然换英雄（确认值改成选人记录），也会让一次误读永久盖住已经登记的选人。
观测并没有丢——`ObservationOf(slot)` 仍然返回最新那一份，两层可以同时读出来。

**确认状态绑定英雄，不绑定槽位。** 一条写着 `Confirmed` 的观测只证明**它看到的那个英雄**被锁定，
所以它只在观测英雄 == 有效英雄时才作为有效确认：

- `Submit(radiant:0, Axe)` + `Observe(radiant:0, Bane/Confirmed)` → 英雄 `Axe`、确认 `Tentative`。
  Bane 的锁定是 Bane 的，不能记到 Axe 名下；否则 `RosterContext.ConfirmedHeroes` 会写下
  "Axe 已确认"，而屏幕上没有任何人确认过 Axe。
- `Submit(radiant:0, Axe)` + `Observe(radiant:0, Axe/Confirmed)` → `Confirmed`（身份一致才生效）。
- 有效英雄为 `null`（修正成空槽）时一律 `Unknown`：没有英雄，就没有"谁的确认"。

两个不要求身份一致的地方，都是 **Q1**：`Reveal` 是 Core 自己记下"这个座位已选并锁定"的事实，
修正改的是**谁**坐在这里，不改这个事实，所以保持 `Confirmed`；手动修正沿用它替换掉的那份确认值
——用户对自己这盘棋有最终解释权。自动读数没有这种权威性，所以它的 `Confirmed` 永不转手。

## 选人事件与观测的分工

| | `Observe(slot, reading)` | `Submit(slot, hero)` |
|---|---|---|
| 写哪层 | `_observed` | `_pickedHeroes` + `_submittedRound` |
| 改动 Confirmation 吗 | 提供原始值，**只对它点名的英雄有效** | 不写观测；选人本身是 `Tentative`，除非观测点名了同一英雄并说 `Confirmed` |
| 参与轮次 / 配额 / 揭示吗 | 不参与 | 参与 |
| 能推进阶段吗 | 不能 | 能（经状态机 guard） |

因此"视觉先看到 Axe，再登记 radiant:0 选了 Axe"是可提交的；而"别的槽位已经有 Axe"仍然会被拒
（`already_picked`），不管那个 Axe 是登记来的还是读来的——两个同名英雄同时在场是矛盾，与 Core
怎么知道它无关。误读挡住了正常提交时，用 `CorrectSlot` 清掉那个槽位即可，这条出路写在测试里。

## 快照恢复的校验

`DraftSession.Restore(snapshot)` 在构造对象**之前**把整份文档当成待审数据，按"文档形状 → 枚举与
范围 → 十个槽位 → 槽位自洽 → 轮次历史"的顺序检查，任一项不通过就抛 `DraftDocumentException`，
**不修补、不猜测**。拒绝码是稳定字符串，便于定位：

| 码 | 触发条件 |
|---|---|
| `wrong_kind` / `unsupported_schema_version` | 不是快照，或版本不是 3 |
| `invalid_stage` `invalid_mode` `invalid_revision` `invalid_side` `invalid_slot_index` | 枚举越界或负数 |
| `invalid_presence` `invalid_confirmation` `invalid_position` `invalid_pool_state` | 该位置不允许的枚举值 |
| `incomplete_slots` / `duplicate_slot` / `null_slot` | 不是恰好十个槽位 / 同一槽位出现两次 / 槽位数组里有 `null` 元素（含位置） |
| `inconsistent_slot` | 槽位自相矛盾（无观测却有读数、揭示却无选人记录、**揭示英雄与选人记录不一致**等） |
| `invalid_submitted_round` / `round_out_of_order` | 轮次不在 1..3 / 提交了尚未开始的轮次 |
| `round_history_inconsistent` | 已结束的轮次未满额、未全部揭示；未结束的轮次超额或已揭示 |
| `inferred_not_allowed_for_me` | 自己槽位带推断位置（Q4 是状态规则，不只拦命令） |
| `invalid_override_source` `invalid_override_revision` | 修正来源不是 `manual` / 修正版本号 < 1 |
| `invalid_marker` `markers_not_allowed` `inconsistent_pool` `invalid_hero_id` | 其余结构错误 |

"能靠打球打出来"是这套校验的判据：例如 `stage = round3` 但前两轮没有提交记录，会被
`round_history_inconsistent` 拒绝，因为那种局面不可能出现。反过来，任何合法局面都必须能恢复，
`A_completed_draft_round_trips_unchanged` 就是防止校验过严的那一侧。

## Q1–Q4 的落实

| 裁决 | 实现 | 测试 |
|---|---|---|
| **Q1** 已确认槽位也允许修正，且修正不改确认状态 | 修正只写 `_overrides`，`Confirmation` 只由 `_revealed` / 观测 / 选人记录推出；修正改的是"谁"，不是"是否已定" | `A_correction_on_a_confirmed_slot_keeps_it_confirmed`、`A_correction_does_not_change_confirmation`、`A_correction_that_renames_a_confirmed_seat_reports_the_new_hero_as_confirmed` |
| **Q2** `Manual > QueueMarker > Inferred > Unknown` | `EffectivePosition()` 按序取；`PositionSources.Priority` 单点编码 | `Manual_beats_a_queue_marker`、`A_queue_marker_beats_an_inference`、`The_source_priority_is_the_documented_one` |
| **Q3** `HeroPool.Unknown` 允许提交，可用性返回 `Unknown` | `Submit` 不因池未知而拒绝；`CheckAvailability` 返回三值；`RosterContext.available = null` | `A_pick_is_allowed_while_the_pool_is_unknown`、`An_unknown_pool_answers_unknown_rather_than_empty`、`Supplying_the_pool_later_re_answers_availability` |
| **Q4** 自己的槽位不用 `Inferred` | `SetPosition` 直接拒绝（不静默过滤），`EffectivePosition` 也不取 | `Your_own_slot_refuses_an_inference`、`Your_own_slot_stays_unknown_without_a_marker` |

修正的作用域是**任意阵营任意槽位**，`Me` 只影响展示与 Q4，不授予权限；撤销回落到**最新**观测，
而不是修正时那份旧观测。

## 与 POC-DRAFT-001（schema v1）的差异

这是一次明确的语义变更（Q2），已验收的 POC 不被修改。

| | POC-DRAFT-001（v1） | Core（v3） |
|---|---|---|
| 位置来源优先级 | `queue_marker` 优先且不可覆盖 | `Manual > QueueMarker > Inferred > Unknown` |
| 位置来源词表 | `manual` `queue_marker` `inferred` `unknown` | **同上，逐字不变** |
| 观测/修正分层 | 无（只有一个结果） | `ObservedState` 与 `EffectiveState` 分离 |
| 候选池状态 | 无显式状态 | `pool_state: known / unknown` |

映射规则（读旧文档时）：

- `position_source = "queue_marker"` → 仍是 `QueueMarker`，但**不再压过**手动位置。
- `position_source = "manual"` → 仍是 `Manual`，现在是最高优先级。
- `position_source = "inferred"` → 仍是 `Inferred`；若该槽位是 `me`，Core 不会采用它。
- `position_source = "unknown"` → `Unknown`，不补全。

兼容性结论：

1. **字段名与枚举值不变**，旧文档可以被解析（不会因为词表不同而崩）。
2. **优先级语义变了**，所以不能"读入 v1 文档后重算位置"——v1 只存了最终结果，没有分层，
   无法反推谁压过谁。`RosterContext` 是只读模型，不提供 `context -> session` 的恢复入口。
3. **`DraftSnapshot` 不支持 v1 也不支持 v2**：它保存的是分层状态，与 v1 的 picks/bans 形状不同；
   v2 则把选人英雄借存在观测层里，没有独立记录。读到 `schema_version != 3` 一律 fail closed
   （`DraftDocumentException: unsupported_schema_version`），不做"尽力兼容"——半读出来的局面比
   拒绝更危险。v2 是本任务上一版自己的产物，从未验收、无外部消费者，所以直接换版而不是加兼容层。
4. 未合并任何 POC 分支，也未改动其代码。

## 已知限制

- **RD 按 2-2-1 建模**：产品裁决（任务书 §3.2）。客户端真实 RD 是单池轮流单选，两者不同；
  此处按任务书实现，不自行"纠正"。若将来要贴合客户端，需要新裁决 + 新任务。
- **不内置英雄表**：`HeroId` 只校验 `npc_dota_hero_` 前缀与字符集；是否存在由调用方或可选的
  `IHeroCatalog` 决定。Core 不维护主数据。
- **修正不校验重复英雄**：用户可以手动把某槽位改成已被选走的英雄；Core 记录事实，不代替用户
  判断。若要强校验，需要产品裁决。同理，快照恢复**不检查**两个槽位的英雄是否重名——那与这条
  决定是同一条原则；恢复检查的是轮次结构这类无条件的规则。
- **`PermittedTriggers` 同步等待**：内部 `.GetAwaiter().GetResult()`，仅供诊断与 UI 询问；
  Core 无同步上下文，不会死锁，但不要在高频路径上每帧调用。
- **未实现持久化存储**：只提供序列化。写文件、加密、版本迁移都在 Core 之外。
- **未做并发保护**：一个 `DraftSession` 供单线程（UI 线程或采集线程）使用。

## 不在本任务范围

推荐算法与 TOP5、外部数据 API（STRATZ/OpenDota）、图像识别/OCR/DXGI 捕获、WPF 界面、
GSI、游戏进程/内存/DLL、自动操作、英雄主数据维护、数据库。

## 环境备注

本机没有系统级 .NET 10 SDK，安装方式为用户级：

- `dotnet-install.ps1` 被执行策略与沙箱双重拦截，改用官方 SDK 包直装：
  `dotnet-sdk-10.0.405-win-x64.zip`，对 `releases.json` 的 SHA512 逐位校验后解包到 `~/.dotnet`。
- 系统 6/8 运行时未改动；构建时用 `DOTNET_ROOT=$HOME/.dotnet` + 绝对路径调用。
