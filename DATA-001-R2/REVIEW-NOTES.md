# DATA-001-R2 审查说明

分支：`task/DATA-001`　提交：`dcc1bcb`（R2）　R1：`f735993`　首轮：`bebbb26`
基线：`00c95fc`（= `accepted-poc-cv-006`）　`main` **未动，未合并，未打 accepted 标签**

## 你指出的问题，以及我确认后的结论

你的原话是：**分子是 2971 周的数据，分母是 2970 周的数据，并不是同一个周窗口。**

我核对了 `_meta.json` 与原始样本，完全成立：

| 样本 | 查询是否带 `week` | 抓取时间 | 回显周序号 | 量 |
|---|---|---|---|---|
| `lane_safelane` | 否 | 13:22Z | **2971** | 8,681 |
| `lane_week_explicit` | 是，`1796256000` | 14:30Z | **2970** | 43,039 |
| `counter_1` | 否 | 13:29Z | —（`matchUp` 无 week 字段） | 23,025 对位次 |
| `counter_week_explicit` | 是，`1796256000` | 14:30Z | — | 116,390 对位次 |

所以 R1 的 0.198–0.202 是**跨周比值**，只能说明"这两周的体量差 5 倍"，
不能说明"当前周填了 1/5"。这个数字我撤掉，不当证据用。

## R2 做了什么

### 1. 同一运行内的成对查询（6 条，不换英雄、不加周）

对 `lane` / `counter` / `synergy` 各发两条：先发默认（不传 `week`），
紧接着发 `week:1796860800`（= 2971 × 604800 = 2026-12-10 00:00 UTC，当前周）。

结果：**三组响应体逐字节相同**（`default_equals_explicit_current_week` 三个键全为 `true`），
`lane` 回显 `week: 2971`，且 `1796860800 // 604800 == 2971`。

于是"省略 `week` 返回的是当前周桶"这句话有了**直接证据**，不再需要借另一个周的数字。

### 2. 比值降级，并写死语义

`scope_controls.same_week_control.cross_week_magnitude` 仍然记录当前周 vs 上一完整周
（0.202 / 0.200 / 0.198），但同级的 `reading` 字段写明：

> different week windows; describes week-to-week volume only and must never be
> reported as a completion ratio

报告侧新增断言 `no_completion_ratio_is_published`：只要报告里再出现
"fifth" / "1/5" / "五分之一" 这类确定性表述，或 `reading` 丢了这句话，测试就红。

### 3. 补一条反证，说明"时间"推不出"完成度"

同一周的两次采样相隔约 9.5 小时：`lane` 0、`synergy` 0、`counter` +245。
也就是说刷新节奏未知——如果按时间比例（2.6/7 ≈ 37%）推完成度，会与实测的 0.20 矛盾。
这条写进 `repeat_sample.reading`，明确"elapsed time does not imply a completeness fraction"。

### 4. 测试：替换而非新增

删掉 `omitting_the_week_argument_yields_a_partial_bucket`（它就是用跨周比值做证明的那条），改为：

- `the_default_query_equals_the_explicit_current_week` —— 三组逐字节相同
- `the_current_week_is_pinned_by_its_ordinal` —— 回显 2971，且 `2971 × 604800` 整除
- `the_cross_week_ratio_is_labelled_as_cross_week` —— 比值仍记录，但断言它标的是跨周

报告侧新增两条：`the_report_proves_the_default_window_by_the_week_ordinal`、
`no_completion_ratio_is_published`。总数 53 → **57**。

## 没有动的部分

- `p0[0]` 仍是 `partial`，按你的决定不动。
- `scope` 设计与 `no_merged_bracket_cell_is_ever_available` 不变量未改。
- 没有重做首轮采集，没有新增英雄/周/批量抓取；只有 6 条同周对照查询。
- `DATA-001-R1/` 目录原样保留，没有改已复核材料。

## 建议复核顺序（4 步，不需要令牌）

1. `evidence/same-week-control.txt` —— R2 的全部论据压在一页
2. `reports/data001-report.json` → `scope_controls.same_week_control`
3. `changed-files/test_data001.py` → 三条替换断言 + `no_completion_ratio_is_published`
4. `samples/r2_lane_default.json` 与 `samples/r2_lane_week_current.json` 直接 diff
   （counter / synergy 同理）

## 顺带修掉你的非阻塞建议

`INDEX.md` 的内部链接**全部指向固定 tag `data-001-r2`**，不再指向 `main`。
索引自身与它指向的文件都钉死了，不存在"索引通过固定提交访问、内部链接却漂移"的情况。

## 状态

- 分支 `task/DATA-001`：`bebbb26` → `f735993` → **`dcc1bcb`**
- 远端 `main` 仍 `00c95fc`；**无 `accepted-poc-data-001`**
- 报告与测试均绑定 `dcc1bcb`、`dirty=false`、57/57
- `changes.patch` = `f735993..dcc1bcb`；`changes-from-baseline.patch` = `00c95fc..dcc1bcb`
