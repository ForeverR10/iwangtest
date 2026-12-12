# CHANGELOG

## 2026-12-13 — DATA-001-R4：比较口径与实际 Python 行为对齐

R3 把"逐字节"降到了"JSON 结构相同"，但那句话仍比自己说的宽松：

- **`what` 写错了函数**：R3 写 `json.loads`，实现走的是 `load()` 里的 `json.load`。现改为
  `Python object equality after json.load()`。
- **`proves` 说了"same values"，实际是 Python `==` 语义**：`True == 1`、`1 == 1.0` 均为真，
  所以 `bool↔number`、`int↔float` 的改型不会被这条断言发现。现改为
  "the two parsed objects compare equal under Python's `==` semantics"，
  `does_not_prove` 明确列出该限制。
- **测试**：`the_equality_claim_is_scoped_in_the_report` 改成校验 `json.load`（且不得出现
  `json.loads`）；新增 `the_comparison_method_names_the_python_equality_limit` 钉住
  "Python `==` / 类型身份 / `true` 与 `1.0`"这三个要点，防止后续改报告生成器时把限制丢掉。
  58 → **59 项**。
- **实测旁证**（写进文档 §3.4）：这三对样本的叶子类型只有 `str` 与 `int`，无 `bool`、无 `float`；
  按类型严格的标准序列化比较，三对同样相等。故本轮结论不受宽松语义影响，
  该限制是为将来样本写的。
- 不重抓、不动 R2 样本、不改 `p0/p1` 的 status/scope、不改 `schema_version`。

## 2026-12-12 — DATA-001-R3：把"测试证明了什么"写准

R2 的结论没错，但措辞越界一处、断言覆盖范围窄一处。

- **措辞**：R2 说三组响应"逐字节相同"。测试实际做的是 `json.load()` 之后的
  **对象相等比较**，证明的是 JSON 结构与值相同；且 `stratz_probe.py` 保存样本时用
  `json.dumps(body, indent=1)` 重新序列化，存档文件本来就不是原始 HTTP 字节。
  统一改为"JSON 内容（结构与值）相同"，文档 §1 边界 4 / §3.4 表第 6 行 / README 边界 4 同步。
- **机器可读**：`same_week_control.comparison_method` 新增四个键——`what` / `proves` /
  `does_not_prove` / `why`，把"证明了什么、没证明什么、为什么"写进报告对象，
  下游不必读散文猜口径。
- **断言扩到整个报告**：`no_completion_ratio_is_published` 原先只看 `reading`、对应 anomaly
  与 `p0`，覆盖范围窄于注释声称。现改为递归遍历**整个报告对象**，命中时回报具体字段路径，
  防止旧完成度表述从 `p1` 或别的字段回流。57 → **58 项**。

## 2026-12-12 — DATA-001-R2：残周证据换成同周对照

R1 说"省略 `week` 拿到的是整周的约 1/5"，依据是 0.198–0.202 三个比值。问题在于
分子是周 **2971** 的默认查询，分母是周 **2970** 的显式查询——**两个窗口相除，不能证明
某一周的完成度**。这个数字看起来漂亮，但经不起复核，R2 把它撤掉。

- **新增 6 条成对查询**（不换英雄、不加周）：同一次运行内先发默认查询，再发
  `week:1796860800`（当前周 2971），三组响应 **JSON 内容（结构与值）相同**
  （解析后比较，非 HTTP 字节比对——R3 修正了此处的"逐字节"说法）。于是"默认 = 当前周桶"
  由回显周序号直接证明，不再借别的周的数字。
- **比值降级为跨周量级**：`scope_controls.same_week_control.cross_week_magnitude`
  保留当前周 vs 上一完整周的体量（0.202 / 0.200 / 0.198），字段 `reading` 明确写
  "describes week-to-week volume only and must never be reported as a completion ratio"。
- **补一条反证**：同周两次采样（相隔约 9.5 小时），`lane` 与 `synergy` 零增长、
  `counter` +245，说明刷新节奏未知，"过了几天"推不出"填了几分"。
- **测试替换而非新增**：删掉用跨周比值做证明的断言，改为
  `the_default_query_equals_the_explicit_current_week`、`the_current_week_is_pinned_by_its_ordinal`、
  `the_cross_week_ratio_is_labelled_as_cross_week`，报告侧加
  `no_completion_ratio_is_published` 防回退。53 → **57 项**。
- 文档 §1 边界 4、§3.4 表（第 6 行拆成 6/6b）、README 边界 4 同步改写；
  不再出现"约为整周 1/5"的确定性表述。

## 2026-12-12 — DATA-001-R1：把可用性表的口径改准

首轮把 Counter / Synergy 标成 `available`，但产品要的是 Immortal 单档；交付指南里写的是
"只有合并档"，机器报告里却是 `available`——只要有人只读报告就会误判。R1 不改数据结论，
改**表述与结构**，并顺手把三处口径从"我这么写"变成"响应这么变"。

- **判定改为 PARTIAL GO。** Counter / Synergy / 对线三项一律降为 `partial`；
  当前版本统计也降为 `partial`（周窗口 ≠ 补丁过滤，且只抽样 5/128 英雄）。
  每格新增机器可读 `scope`：`brackets` / `position_specific` / `window`，
  并有断言守护"任何 `DIVINE_IMMORTAL` 格子不得判 `available`"。
- **10 条对照查询定口径**（不换英雄、不加周、不批量，总数 43 条探针）：
  ① 对线段位三档 8,681 / 4,563 / 65,987，Counter 三档 116,390 / 68,630 / 923,385 —— 段位过滤真实生效；
  ② 响应里的 `bracketBasicIds` 回显**恒为 `UNCALIBRATED`**，与请求无关 —— 首轮把它当段位证据是错的，
  已写进 `anomalies`，段位归属只能用总量对照证明；
  ③ `week` 输入是 Unix 周起始秒、回显是周序号（`1796256000 → 2970`），传周序号返回空数组；
  ④ **省略 `week` 拿到的是当前未跑满的周桶**（counter/synergy/lane 比值 0.198 / 0.198 / 0.202），
  样本悄悄缩到约 1/5，接口不告警；
  ⑤ `matchCountVs` 恒等于 `Σ vs.matchCount`，是**对位次数不是场次**，与 `winWeek` 同周场次比 3.31 倍且非整数，不可换算；
  ⑥ introspection 证明 `matchUp` / `heroVsHeroMatchup` **没有 `positionIds`** —— 非位置专属是 schema 决定，不是本轮没查。
- **测试 38 → 53 项**：新增 `report` 组 6 项（scope 完整性、合并档不得 available、周窗口自认、
  非位置专属、对线合并档、5/128 抽样口径）与 `scope` 组 8 项（逐条对照实验）。
- 报告 `schema_version` 1 → 2；`probe_scope` 记录"字段可用性只在 5 个英雄上证明，
  全英雄覆盖率/缺失率/低样本分布未验证"。

## 2026-12-12 — DATA-001：免费数据源可行性验证

不花钱能拿到什么、拿不到什么，用真实返回回答，而不是据网站宣传。结论：**GO，带三条硬边界**
（次日 R1 修订为 **PARTIAL GO**，因 Counter/Synergy 只到合并档，见上一条）。

- **STRATZ 是主源。** `heroStats.winWeek(heroIds, bracketIds:[IMMORTAL|DIVINE], positionIds:[POSITION_n])`
  给出周桶胜负与样本；`matchUp` 一次返回全部 127 个对手（单对位中位 107–364 场）；
  `heroVsHeroMatchup.with` 给出 127 个队友组合（中位 111 场，n≥30 共 106 条）；
  `laneOutcome` 给出**真实对线**结果并区分 win/loss/draw/stomp（平局约 23.6%）。
- **三条边界**：① Counter/Synergy 只有 `bracketBasicIds:[DIVINE_IMMORTAL]`，**无法单切 Immortal**；
  ② 当前补丁 7.42a（id 192）在 `winGameVersion` 尚无行，最新只有 7.42（id 191），
  "当前版本"只能走 `winWeek` 周桶；③ 最薄格仅 37 场、单对位最少 4 场，下游必须有最小样本门槛。
- **两个数据坑已写进报告**：省略 `positionIds` 的聚合对英雄 2 给出 3.26×/5.65× 的样本与
  65.9%/64.3% 的胜率（逐位置合计分别为 46.4%/47.3%），故"位置无关聚合"不可信；
  未过滤 synergy 的第一名是 1 场 56.4 分，n≥30 后是 70 场 13.2 分，故它只能排序不能当效应量。
- **OpenDota 降为辅助**：匿名可用（实测 60 次/分，响应头当日剩余 2,741），但
  `/api/heroStats` 的 `8_pick/8_win` 在 128/128 英雄上**全为 0**；Explorer 的 `matches`/`player_matches`
  没有 rank 列，`public_matches` 只有滚动流且队伍数组为 0；`matchups` 合计仅 3,035 场、单对位最少 2 场。
  单场（`has_parsed`）能拿到 `lane/lane_role/lane_pos/rank_tier` 与 16 条 `picks_bans`，但受额度限制无法聚合。
- **交叉核对**：AM/Jugg/PA 两源 Divine 档相差 ≤1pp；Axe（38.97% vs 46.63%）与 Pudge（45.68% vs 48.14%）
  的差异全部来自位置过滤（Axe 位置 1 仅 272 场），是口径差而非数据错误。
- 交付：`poc/POC-DATA-001/` 四个脚本（探针两个、报告一个、离线断言 38 项）、`samples/` 原始返回与
  `_meta.json` 查询文本、`docs/DATA-001-免费数据源验证.md`。令牌取自仓库外，样本内无 `Bearer`/JWT 片段
  （由断言守护）。样本入库、报告与断言输出不入库（可由脚本重建）。


## 2026-12-12 — POC-CV-006：客户端 7029 兼容性重建

客户端 2026-12-11 更新后，`test_r2` / `test_cv002` / `test_cv003` 成片变红。**这不是回归**：
`data/grid_order.json` 的溯源仍是 7026，严格守卫按设计拒绝使用旧表。本任务让数据真正属于 7029，
而不是让守卫闭嘴。

- **先取证再动手。** `tools/client_assets.py --diff` 对比当前客户端与上一次索引：`build` 变了
  （7026→7029、`11333096→11336523`、VPK 清单 `32d9f239…→150d2c7d…`），而 `heroes` / `art` /
  `panorama` **三组全空**——128 位英雄的编号与 `hero_order`、三个美术族 CRC、拾取界面布局与状态
  样式文件一处未变。卡片指纹 128 张 `7b76…`、模板库 143 个 `546637…` 与旧值逐字节相同。
  决定"哪个槽位是哪个英雄"的数据没动，所以冻结的表对 7029 依然成立。
- **重建是重新推导，不是覆盖戳记。** `build_grid_table.py --write` 从归档帧重新投票，产出与入库表
  逐条一致（107/107、场景/排除帧/冲突全同）；`asset_check.py --stamp` 写入 7029 溯源；
  `client_assets.py` 重导索引，结果除 `client` 段与 `generated_at` 外与旧索引逐字节相同。
  `test_cv006` 的 `the_stored_table_is_what_the_votes_produce_today` 把投票重跑进临时目录逐条比对，
  手改过的槽位会让它变红。
- **新增第二道门 `tools/grid_integrity.py`。** `asset_check.py` 只看"这张表是不是当前客户端导出的"，
  看不见表内部的问题：同一英雄占两格、英雄落在错误的属性分组、槽位落在布局不画的格子上
  （`all` 组只有 4 列）、英雄不在名册里或没有拾取美术。结构层八项检查接进运行时守卫
  `grid_table.py`，任一项失败即 `fallback_scan`（`status=table_integrity_failed`），不是警告。
  顺序层（共识 + 无整格错位）需要归档帧，因此只在构建与测试期跑，不进运行时。
  阈值来自实测：场景直接一致率 98.67%–100%、位移匹配 0/94…0/86；整组右移一格的对照组掉到
  0.81–0.85 与 8–11/79–85。
- **转绿来自数据，不是代码。** 同一台机器用 `6f2a019` 建临时工作树实跑：旧数据 35/46、63/64、
  17/25（2 skip）；**旧代码 + 新数据** 46/46、64/64、40/40；新数据 + 新代码同样全绿。
  旧数据的 11/1/8 个失败逐条都是版本失配的后果（表不可信→`table_decided==0`、版本检查先于卡片
  检查而返回另一 status），没有一条是逻辑错误。新增代码的保证由 `probe_cv006_mutations.py`
  10 项变异证明，每项声明必须变红的用例集，多红少红都算失败；探针第一版两项"未捕获"暴露的是
  探针自身写错（D 漏打 `elif` 分支、E 把证据用例当守卫用例），已按事实更正。
- **复审修正：零票表项不再跳过。** 顺序层的共识检查原先对空投票表项 `continue`，一个没有任何
  场景观测支持的表项因此可能整体放行——把"证据缺失"当成"无人反对"。现改为列入独立的
  `order.evidence_present` 并判定失败；结构层看不见这类表项（名字在名册、有拾取美术、格位合法、
  字段合理），只有证据层能拒。真实表 107 项全部至少有 1 票（`support` 1–4），结论不变；对应
  负向用例 `a_slot_no_scene_observed_is_refused` 与变异 J。
- 测试 `test_cv006` **36 项**（provenance 8 / negative 10 / integrity 9 / order 6 / runtime 3）。
  全套 236 项：46 + 64 + 40 + 22 + 28 + 36，两个探针 exit 0。

未修改 CV-001~CV-005 的历史基线与报告（`testdata/diag-out` 重跑后已还原）；未改识别阈值、
状态语义、5v5/tentative 语义；A2 / B1 未纳入。真实游戏准确率仍未验收：归档五帧都是既有开发集，
没有一帧来自 7029 客户端。

## 2026-12-12 — POC-DRAFT-001-R1：补齐两条业务约束

复审发现两个缺口，只修这两处，不扩大范围：

- **可选与可提交必须是同一条规则。** 原实现里 `available()` 排除了"别的槽位已观察到的
  英雄"，但 `submit()` 只看已提交/已确认，于是池子说没有、状态机还说可以。现在两处共用
  `_blocked_for()`：除"看见该英雄的那个槽位"外一律拒绝，并新增 `available_for(side, slot)`
  作为逐槽位视图（`available()` 由十个槽位视图求交得到，不再是第二份规则副本）。
- **用户槽位必须显式声明。** 新增构造参数 `me=(side, slot)`（也接受 `{"side","slot"}`）；
  `manual` 只接受该槽位，未声明时任何 `manual` 都被拒；`inferred` 只能用于其他槽位。
  原先"猜测不得覆盖手工修正"的分支因此不可达，已删除——两条来源现在互斥于构造层面。
  `roster_context` 增 `me` 与逐槽位 `is_me`。

测试 27 → **35 项**（T1 6 / T2 7 / T3 16 / T4 6），新增 8 项覆盖：他槽观察后提交被拒且状态
不变、观察槽位可提交自己看到的英雄、可用性与可提交在十个槽位逐一一致、`manual` 归属、
`inferred` 不得描述自己、无 `me` 时无 `manual`、`me` 非法输入、`context` 标明自己的槽位。
变异探针移入仓库 `tools/probe_draft001_mutations.py`：6 → **9** 项，新增"提交忽略他处观察"、
"`manual` 忽略用户槽位"、"猜测可达用户槽位"，9/9 全部被指定用例捕获。

未修改 POC-CV-001~005；未改 2-2-1 机器、RD 复用、ban 输入处理；未引入图像/捕获/WPF/推荐。

## 2026-12-12 — POC-DRAFT-001：选人状态与阵容输入模型

- **新增独立业务层** `poc/POC-DRAFT-001/tools/draft_model.py`：不读图、不读客户端文件、不启
  DOTA2，输入是值（模式、候选池、禁用/不可用、玩家槽位、位置），输出 `roster_context`。
  这是"识别结果 → 当前阵容 → 推荐输入"链路里此前完全缺失的一环：CV-005 只定了单条玩家栏
  记录的含义，没人负责"这一局选人本身"。
- **三条规则由代码强制，不靠注释**：①`observe()` 写独立表，`selection_confirmation` 恒为
  `Unknown`，观察永不升级为确认；②轮内提交是 `Tentative`，只有 `reveal()` 转 `Confirmed`；
  ③已识别英雄因"同一英雄不能选两次"退出候选池，但**不计入** `confirmed`。
- **AP/RD 共用 2-2-1 状态机**：双方同时提交、轮末揭示，轮次配额（2/2/1）与"必须两边交齐
  才能揭示"都是硬校验；`ranked_ap` / `normal_ap` / `immortal_draft`（无位置标记的 AP）/
  `normal_rd` 四种模式，模式是输入，**绝不从候选池大小推断**。
- **位置来源分级**：`queue_marker`（输入事实，不可被覆盖）> `manual`（用户手工指定）>
  `inferred`（对队友的猜测，恒带 `position_is_inference: true`，不得覆盖手工值），
  同侧位置重复直接拒绝。
- **词表与 CV-005 一致并由测试断言相等**：`presence_state` / `selection_confirmation` 与
  `player_contract` 逐项相等，槽位另有三个 draft 专有位置字段。`confirmed_heroes(context)`
  只读 `Confirmed`，非 `roster_context` 入参直接抛错。
- **测试** `tools/test_draft001.py`（27 项）：structural 10 / scenario 11 / synthetic 6，
  不启动 DOTA2、不需要 OpenCV（有一项断言模型源码不导入 cv2/numpy/PIL）。变异 6 项全部
  能被捕获：观察当确认→2 红、跳过轮次完整性→1 红、提交不校验轮次→1 红、提交即确认→4 红、
  已见英雄仍留池→1 红、位置重复放行→1 红。
- **明确限制**：RD 复用 2-2-1 机器，**不是**真实 Random Draft 的单池轮流单 pick，如实记录；
  没有 ban 阶段状态机（禁用/不可用作为输入传入）；没有推荐、评分、英雄属性。
- **未建 C# 工程**：本机无 .NET SDK（`sdk/` 目录不存在，`dotnet --version` 失败，仅有 6.0/8.0
  运行时），按"最小可行落地"交付可运行可测的参考实现，未擅自新建 `src/`、未改任何 CV 代码。

## 2026-12-11 — POC-CV-005：玩家栏输出契约与状态语义隔离

- **新增契约层** `tools/player_contract.py`：把 S1 定下的三个概念分成三个字段——
  `presence_state`（`NotDrawn / Empty / Occupied / Unknown`）、`hero_id`（可空）、
  `selection_confirmation`（`Confirmed / Tentative / Unknown`）。`Confirmed`、`Tentative`
  是**预留词表**，本阶段没有任何规则产出它们；缺少依据时一律 `Unknown`。
- **不改识别模型**：`player_slots.read_frame` 的 `state` 与全部阈值原样保留，契约层在其上
  映射（`state` → `presence_state`，补 `selection_confirmation`）。S1 曾用 `CONFIRMATION_HINTS`
  断言原始记录不得出现确认类字段，若把新字段塞进识别器会直接撞红。
- **单一访问函数** `confirmed_heroes(doc)`：只取 `Confirmed` 槽，并按契约结构校验入参；传入
  `read_frame` 原始记录（是 list、不是文档）会抛 `ContractError`。**这是结构保证，不是访问控制**：
  没有来源认证，任何通过校验的 dict 都算文档，也无法阻止消费者自己遍历 `doc["slots"]`（`hero_id`
  必须可读，用于展示/诊断/人工修正）。`tools/` 下另有字符串字面量扫描拦住"另开一道门"的明显写法，
  属复审期约定检查，看不见计算式绕过（例如按 `state == "Occupied"` 过滤原始记录）。
- **序列化有校验**：`dump()` 键序固定、无时间戳，同输入同字节；`load()` 重跑与 `build()` 相同的
  槽位规则，手写 JSON 无法造出 builder 会拒绝的组合；`Occupied + hero_id` 缺
  `selection_confirmation` 时**拒绝**，不推断成 `Confirmed` 也不悄悄降级。
  字段集合在**文档、槽、`frame` 三层都是精确集合**：多余字段直接拒绝，加字段必须升
  `contract_version`（`load` 本来就不读别版本文档）。
- **契约测试** `tools/test_cv005.py`（27 项）：structural 20 / dev_regression 4 / synthetic 3。
  5 帧 50 槽全部 `Unknown`、`confirmed_heroes` 全为空；同一批帧有 9 个 `Occupied`，所以"空阵容"
  是语义在生效、不是识别没抓到。变异验证：让访问器改取 `Occupied` → 红；`load` 取消校验 →
  红；恢复后 27/27。
- 未变：阈值、槽几何、状态词表、`player_slots.py`、网格与索引、CV-001~003 行为。未开游戏、
  未采集。`test_r2` 的 `tools_digest` 因新增两个 tools 文件而变（46/46 仍全绿）。

### POC-CV-005-R1：确认状态来源与保证边界

- **原始记录不再是确认状态的来源**：`build()` 无条件写 `selection_confirmation = "Unknown"`，
  **完全不读**原始记录里的同名字段（原实现会透传，等于让识别器决定"这一手是否锁定"）。新增
  反向用例 `raw_records_cannot_supply_a_confirmation`：给 `Occupied + hero_id` 的原始记录注入
  `Confirmed` / `Tentative` / `Unknown` 三种值，构建结果一律 `Unknown`、已确认阵容仍为空。
  未来若要有真实确认，必须由独立授权的逻辑更新**已构建**的文档，不能经由识别器记录。
- **`confirmation_requires_an_occupied_identified_slot` 改走 `load`**：该规则原先靠 `build`
  透传字段才能被测到，正是被关掉的那道门；现在用校验路径测，规则本身一字未改。
- **"消费者不能绕过入口"的说法收回**：`downstream_roster()` 只是测试文件内的临时函数，不是
  真实消费者，用例改名为 `the_accessor_returns_an_empty_roster_on_the_archive`，直接调用访问器
  并明写"仓库尚无 roster builder / 推荐引擎"。报告新增 `evidence_policy.guarantee_scope`
  （`established` / `not_established` / `deferred_to`），把"统一 API + 结构扫描"与"运行时访问
  控制"分开陈述；扫描自检保留，但不再当作架构隔离的证明。
- **"只接受 build/load 产出的文档"改为"接受通过结构校验的文档"**：模块与 `load()` 文档同步，
  并明确无来源认证。
- 未变：阈值、槽几何、状态词表、`player_slots.py`、网格与索引、CV-001~003 行为。未开游戏、
  未采集。`test_r2` 的 `tools_digest` 因新增两个 tools 文件而变（46/46 仍全绿）。

### POC-CV-005-R2：补齐 `frame` 必需字段校验

- **问题**：`_check_frame()` 只调「拒绝多余字段」，没查缺失，`{"frame": {}}` 能通过；而槽位层
  同时查缺失与多余。报告里「字段集合精确」的结论因此只对了一半。
- **修正**：`_reject_extra` 换成 `_require_exact`，**文档、槽、`frame` 三层共用**，先查缺失
  （`<where> is missing required field(s) …`）再查多余，错误信息点名缺了哪个字段。`frame` 的
  `source` / `size` / `scale` / `scale_source` 四个字段现在必须齐全；文档层顺带获得同一检查
  （此前靠 `kind`/`contract_version`/`slots` 的读取各自兜住，错误信息不指向缺失字段）。
- **测试**：新增 `load_refuses_missing_frame_fields`（`structural`）——逐个删除四个字段，`load()`
  均须抛 `ContractError` 且消息含该字段名；另断言 `{"frame": {}}` 被拒、`build()` 从稀疏 `info`
  仍产出四个键齐全的 `frame`（正常输出不受影响）。
- **修正一处测试夹具**：`load_enforces_the_same_rules_as_build` 原本用 `"frame": {}`，加上缺失
  检查后会先因 `frame` 缺字段而失败，槽位规则实际测不到；改为完整 `frame` 并写明缘由。
- **报告**：`contract.field_set` 改为「三层双向精确」，新增 `field_set_evidence` 指向缺失/多余
  两组用例。
- **变异**：A 把 `_check_frame` 退回 R1 只查多余 → 仅 `load_refuses_missing_frame_fields` 红；
  B 在 `_require_exact` 里关掉缺失检查 → 该用例 + `load_refuses_to_infer_confirmation` 红
  （后者退化成 `KeyError`，不再是 `ContractError`）。恢复后 28/28。
- **兼容**：R1 的 `CONTRACT-SAMPLE.json` 用新校验加载通过，`dump` 后字节一致。
- 未变：识别器、状态语义、确认来源规则、阈值、槽几何、`player_slots.py`、网格与索引、
  CV-001~003 行为。未开游戏、未采集、未新增文档。

## 2026-12-11 — POC-CV-004-S1-R2：场景归属证据改为「记录来源 + 一致性检查」

- **撤回无效推导**：R1 用「同一槽位两个不同英雄 ⇒ 两个不同房间」来支持场景数 3。该推导不
  成立——`Occupied` 只代表可识别头像、不代表选人已确认，同一房间在未确认时换人也会换头像；
  而且 `scene_evidence.py` 先读 `test_cv004s1.SCENES`、再用同一映射"验证"场景数，属自证。
  场景归属改为**已确认的样本来源记录**（项目负责人在 S0/S1 复审中确认），新增
  `test_cv004s1.ATTRIBUTION` 记录 `kind / confirmed_in / frozen_in / not_derived_from /
  corroboration`，报告 `evidence_policy.scenes.attribution` 直接引用该结构。
- **证据脚本降级为一致性检查**：`scene_evidence.py` 移入仓库 `tools/`（此前只随交付包发布，
  仓库里无法追溯它的表述）。五项检查全部是「冻结表 vs 逐帧测量」：帧↔场景齐全、逐场景
  `Occupied` 数与冻结计数一致、有 `Occupied` 的场景 = 3、1440p 与 `lobby-ap-picker-02` 逐槽
  一致、合计 9。原来"两个英雄 = 两个房间"的断言降为 `[INFO]` 佐证段，并新增
  "What a pass here does NOT show"。输出默认写临时目录，不会弄脏工作树。
- **用例措辞与字段**：`occupied_slots_come_from_three_independent_scenes` 的注释与说明改为
  "表与测量一致"，新增 `attribution` / `attribution_source` / `does_not_assert` 字段；
  判定条件未改，用例数仍为 22，映射（3 场景、1440p 与 lobby-02 同组）不变。
- **命名收尾**：用例改为 `occupied_scene_attribution_matches_frozen_measurements`（原名还
  带着 R1 的 "three independent scenes" 语义，与 `does_not_assert` 自相矛盾），
  `evidence_policy.dev_regression` 由 "three independent scenes, every frame a 4v5 lobby"
  改为 "spanning three owner-attributed scenes; every frame is a 4v5 lobby"，探针的预期
  捕获列表同步更名；报告重新生成。
- 文档同步：`docs/16` §3.1 与 §6(2)、`docs/15` §1 更正块改为同一口径；`docs/12` 无相关推导，
  未动。35/9/1/5、阈值、识别行为、状态机、网格逻辑、索引均未改；未采集截图、未启动游戏。

## 2026-12-11 — POC-CV-004-S1-R1：修正回归证据口径与变异探针

- **场景数更正为 3**：`docs/15`（S0）正文写「有画面的槽只出现在 2 个场景」，却漏掉了自己
  表格里已列的 `lobby-ap-picker-01`（`dire:0` = necrolyte，0.6627），`native-1440p-01`
  只是 `lobby-ap-picker-02` 的重拍。`docs/12` / `docs/15` / `docs/16` / 测试代码 / 报告 /
  交付说明统一为 **3**；逐帧观测（35/9/1/5）未删改。新增 `SCENES` 映射与用例
  `occupied_slots_come_from_three_independent_scenes`，让场景数与逐帧测量对齐。
  （该条原先写作"不同英雄所以不同房间"，推导不成立，见上方 R2 条目的撤回说明。）
- **术语统一**：`docs/12` 里所有「已选槽」改为「`Occupied` 槽」，并注明 `Occupied + hero_id`
  只表示存在可识别头像、不代表选人已确认（与 `docs/16` §2 一致）。
- **变异探针升级为有判定的工具**（`tools/probe_s1_regressions.py`）：每项变异事先声明必须变红
  的用例名；基线不绿、预期未捕获、恢复后不绿，任一情况都以退出码 1 结束，全部满足才返回 0。
  `Unavailable` / `tentative` 的源码变异改为调用套件导出的 `literal_guard()`，与正式用例同一
  检测入口。新增三项变异：余量值 +0.003、容差改回 0.15、`native-1440p-01` 被当成独立场景。
- **余量容差按指标定义**：弃用统一 `MARGIN_TOL=0.15`（对 0.0136 的置信度余量等于不设防），
  改为逐指标容差（0.1 / 0.001 / 0.002 / 整数 0），并新增
  `margin_tolerances_scale_with_each_margin`：非零余量的容差必须为正且不超过余量 20%，
  整数计数零容差，键集合必须一致。
- **字段更名**：`player_slots` 输出 `runner_up_score` → `score_margin`（该值一直是 `s1 - s2`，
  是分差不是次名得分）。网格侧同名字段属 CV-003 已验收基线，本轮不动，差异已在 `docs/16` §3.5
  记明并列为后续统一项。
- 测试 20 → 22 项（structural 6 / dev_regression 13 / synthetic 3）；未改阈值、识别行为、
  状态机、网格逻辑与索引；未采集截图、未启动游戏。

## 2026-12-11 — POC-CV-004-S1：玩家栏状态语义与回归基线

- 新增 `poc/POC-CV-001/tools/test_cv004s1.py`（20 项）：把 S0 的 50 槽测量冻结为可重复回归
  ——逐帧与合计状态计数（35/9/1/5）、每帧 10 槽枚举、`NotDrawn` 不并入 `Empty`、
  `steam-ap-01` 九个空槽逐槽 edge、余量表、六个阈值常量，以及一条覆盖缺口登记
  （`SLOT_MARGIN` 在现有 5 帧上从未成为判定者）；
  另含 3 项合成边界（均匀暗帧→全 `NotDrawn`、均匀面板→全 `Empty`、29/31 卡在 presence 阈值）。
- 新增 `poc/POC-CV-001/docs/16-POC-CV-004-S1-状态语义与回归基线.md`：固定
  `NotDrawn / Empty / Occupied / Unknown` 四类语义；玩家栏不设 `Unavailable`；
  `tentative` 改为独立的「选择确认状态」（当前 `Unknown`）；明确
  `Occupied + hero_id` 只证明存在可识别头像，**不证明选人已确认**。
- 修正 `docs/12` 三处数量错误：§0 摘要与 §3 由「8 个已选槽中 7 个正确」改为
  「9 个 `Occupied` 全部输出身份 + 1 个 `Unknown`」；§6 限制中「已选槽只在
  `steam-ap-02` 一帧」改为三处场景（9 槽）。只改文字，不改 R2 代码与任何测量值。
- 未改识别阈值、状态机、网格逻辑与索引；未实现 `tentative`/`Disconnected`；
  未采集截图、未启动游戏。

## 2026-12-11 — POC-CV-004-S0：玩家栏状态样本可用性审查

- 新增 `poc/POC-CV-001/tools/audit_states.py`（只读）：逐帧逐槽重测 5 张真实归档图的
  50 个玩家槽，复用 `player_slots` 不重写状态机，输出外观特征与两条 tentative 探针。
- 新增 `poc/POC-CV-001/docs/15-POC-CV-004-S0-状态样本审查.md`：逐状态判定
  `Empty` Sufficient / `Occupied` Partial / `Unknown` Missing /
  玩家栏 `Unavailable` Missing / `tentative` Missing；
  结论是暂不进入状态识别编码，并给出缺失样本与自然采集建议。
- 未改任何识别逻辑、阈值、状态模型与索引；未采集新截图、未启动游戏。

## 2026-12-11 — 仓库初始化，迁移 POC-CV-001 原型

- 创建私有仓库 `iwang/DotaBpAssistant`，主分支 `main`。
- 迁移已交付的 CV-001 原型（来源包 `HeroRecognition-POC-CV-001.zip`，sha256 `668430de…c532dc1`）。
- 原型置于 `poc/POC-CV-001/`，内部结构保持不变；报告配图置于 `deliverables/screenshots/`。
- 未修改算法、未重跑测试、未改动测试结论与问题记录。
- 打基线标签 `poc-cv-001-baseline`（迁移基线，非产品验收）。
- 纳入/排除明细见 `docs/migration-CV-001.md`。

## 2026-12-11 — POC-CV-003：客户端资产索引接入识别链路

- 新增 `poc/POC-CV-001/tools/asset_index.py`：索引的启动校验与唯一访问入口
  （结构、客户端版本、VPK 目录清单指纹、选人卡指纹、模板库覆盖、本地元数据、
  网格表 provenance），失败即降级为 R2 原有本地表并点名原因。
- `recognizer.py`：模板库成员、`hero_id`、显示名改由索引提供；索引不可信时
  自动回到接入前的路径。
- `recognize.py`：启动打印 `[index]` 裁决，新增 `--no-index` 供 A/B 对照；
  槽记录与 `testdata/diag-out/*.json` 的 schema 未变。
- 新增 `tools/test_cv003.py`（40 项，证据分 client/structural/fixture/real_frame/synthetic）
  与 `docs/14-POC-CV-003-索引接入.md`。
- 接入前后 5 张归档帧与 5 个合成场景逐字段零差异；`test_r2.py` 46/46、`test_cv002.py` 64/64 不变。
- Rev1（复审修正）：`_bank_for` 的缓存键改为成员集合本身（`frozenset(names)`），
  并新增经 `_bank_for` 的同数量不同成员回归；`client_build_mismatch_blocks_the_index`
  改为按 `client.ClientVersion` 查找失败记录并断言 `expected != actual`。
