# POC-DRAFT-001 选人状态与阵容输入模型

独立于屏幕捕获与图像识别的选人状态模型。输入是标准化的值（模式、候选池、禁用、
玩家槽位、位置），输出是推荐引擎以后可以直接消费的阵容上下文。**不读图、不读客户端
文件、不启动 DOTA2。**

## 为什么单独做一层

POC-CV-005 已经定死了一条玩家栏记录的含义：`presence_state` / `hero_id` /
`selection_confirmation`，且 `Occupied` **不代表**这名玩家已经锁定该英雄。缺的是
"这一局选人本身"由谁负责：哪一轮开着、每边还能提交几个、什么算确认、什么还能选。
没有这一层，每个消费者都会各自重推一遍规则，且推得略有不同。

数据流：

```
标准化识别输入            英雄、玩家槽位、位置、候选池
    -> Draft State       模式、轮次、选择、双方阵容
    -> Roster Context    已确认 / 已观察未确认 / 未知 / 可选
    -> （以后）推荐引擎   Counter、Synergy、位置适配、阵容完整性
```

## 五条被代码强制的规则

1. **观察永远不变确认。** `observe()` 写进独立的一张表，`selection_confirmation`
   保持 `Unknown`；只有 `reveal()` 会把**提交**变成 `Confirmed`。
2. **提交是 `Tentative`。** 2-2-1 轮次内双方同时选、轮末才揭示，所以提交正好是词表里
   已有的 tentative，不是 confirmed。
3. **可选 ≠ 已确认。** 已识别出英雄会从候选池里移除，因为同一英雄无法被选两次；这是
   去重，不是"这一手已锁定"。`sides[*].confirmed` 仍为空。
4. **可选与可提交是同一条规则。** 某英雄在别的槽位被看到后，其它槽位提交它一律被拒——
   池子说"没有"，状态机不能还说"可以"。唯一例外是**看见它的那个槽位**：它提交自己看到
   的英雄是正常路径（`observe` → `submit` → `reveal`），此时观察记录被提交取代。
5. **`manual` 只属于用户自己的槽位。** 模型构造时要声明 `me=(side, slot)`。没有声明时，
   任何槽位都不能声称是"用户手工修正"；队友只能 `inferred` 且恒带 `position_is_inference`；
   反过来也不能把用户自己的槽位当队友去猜。

## 接口

```python
model = DraftModel(mode, pool=[...], banned=[...], unavailable=[...],
                   markers={"radiant": [1,2,3,4,5]},   # markers 可省略
                   me=("radiant", 2))                  # 用户自己的槽位，可省略
model.observe(side, slot, hero_id, presence_state)     # 视觉层结果，永不确定
model.submit(side, slot, hero_id, round_index=None)    # 轮内提交，Tentative
model.reveal(round_index=None)                         # 揭示该轮，转 Confirmed
model.set_position(side, slot, position, source="manual"|"inferred")
model.available_for(side, slot)                        # 该槽位还能选什么，与 submit 同规则
context = model.context()                              # 见下
confirmed_heroes(context, side=None)                   # 唯一阵容读取入口
dump(context) / digest(context)                        # 确定性序列化与摘要
```

`context` 结构（节选，字段顺序固定）：

```json
{
  "kind": "roster_context", "schema_version": 1,
  "mode": "ranked_ap", "mode_family": "ap",
  "me": {"side": "radiant", "slot": 2, "slot_id": "radiant:2"},
  "phase": "pick", "round": 1, "rounds_total": 3,
  "picks_per_side_per_round": [2, 2, 1], "open_round_picks_per_side": 2,
  "complete": false,
  "sides": {
    "radiant": {
      "slots": [{"slot_id": "radiant:0", "index": 0, "presence_state": "Occupied",
                 "hero_id": "npc_dota_hero_axe",
                 "selection_confirmation": "Tentative",
                 "position": 1, "position_source": "queue_marker",
                 "position_is_inference": false, "is_me": false}],
      "confirmed": [], "tentative": [{"slot_index": 0, "hero_id": "..."}],
      "observed": [], "unknown_slots": [1, 2, 3, 4]
    }
  },
  "confirmed_heroes": {"radiant": [], "dire": []},
  "available": ["..."], "banned": [], "unavailable": [], "pool_size": 124
}
```

槽位里的三个字段与 POC-CV-005 契约同名同词表（`test_draft001.py` 有两项断言），
另加四个 draft 专有字段：位置、位置来源、是否推测、是否用户自己（`is_me`）。
`confirmed_heroes()` 只读 `Confirmed`，且对非 `roster_context` 输入直接抛错，不做"尽力过滤"。

## 模式与轮次

| 模式 | 家族 | 候选池 | 位置标记 |
|---|---|---|---|
| `ranked_ap` | ap | 常规可选英雄池 | 有 |
| `normal_ap` | ap | 常规可选英雄池 | 无 |
| `immortal_draft` | ap | 常规可选英雄池 | 无（复用 AP 流程） |
| `normal_rd` | rd | 系统提供的受限池 | 有 |

AP 与 RD **共用同一状态机**，差别只在候选池与标签；模式是输入，绝不从候选池大小推断。
轮次 2-2-1，双方同时提交，轮末 `reveal()`。

位置：队列标记是事实（`queue_marker`），用户手工指定是事实（`manual`），对队友的猜测
一律 `inferred` 且 `position_is_inference: true`；队列标记不可被覆盖，`manual` 只接受
`me` 声明的那个槽位，`inferred` 则只能用于其他槽位。没有声明 `me` 时没有任何槽位可以
被标成 `manual`——"用户修正"这个权威不能落到别人身上。

## 明确限制

- **RD 不是真实 Random Draft 的模拟。** 任务决定 RD 复用 2-2-1 机器，真实 RD 是单池轮流
  单pick。这里如实记录，不假装等价。
- **没有 ban 阶段状态机。** 禁用/不可用英雄作为输入传入并经校验，因为项目目前没有可驱动
  ban 阶段的识别证据。
- **没有推荐、评分、英雄属性。** 只做状态与阵容输入。
- **队友位置永远是"标记"而非"验证"。**
- **用户槽位必须由调用方声明。** 模型不猜哪个槽位是自己；没有 `me` 时 `manual` 一律被拒，
  这是有意的：宁可没有手工位置，也不要一个来自别人的"手工位置"。

## 运行

```bash
python tools/test_draft001.py                    # 35 项，输出 testdata/draft001-report.json
python tools/probe_draft001_mutations.py         # 9 项源码变异，验证测试真的锁住规则
python tools/draft_model.py --mode ranked_ap --json /tmp/ctx.json
```

依赖：仅标准库 + 仓库内 `poc/POC-CV-001/data/heroes.json`（128 个 `npc_dota_hero_*`，
用于拒绝拼写错误与未知英雄）。不需要 OpenCV，不需要 DOTA2。

## 关于 C# Core 工程

产品基线是 C#/.NET 10，但本机**没有 .NET SDK**（`C:\Program Files\dotnet\sdk` 不存在，
`dotnet --version` 失败，只有 6.0/8.0 运行时），因此本次按"最小可行落地"交付可运行、
可自动测试的参考实现，未擅自新建 `src/` 工程。模型是纯数据 + 纯函数，无 I/O、无时间、
无随机，移植到 C# 是机械工作。是否现在安装 SDK 10 并落地 Core 工程，由项目负责人决定。
