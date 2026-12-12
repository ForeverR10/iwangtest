# DATA-001-R5 — 统一测试输出的比较口径

## 一句话

R4 只把**报告**里的比较口径改对了，**测试输出**里还留着 R3 的旧表述；R5 只动测试文件，把
`t11_scope()` 的注释、用例名、`method` 字段改成与报告 `comparison_method` 一致的说法，并加一条
断言把两边钉在一起。

## 起点

R4 head `64d997a`，工作树 0 行。R4 已把
`stratz.scope_controls.same_week_control.comparison_method` 改成：

- `what` = "Python object equality after json.load() on both archived samples"
- `proves` = "the two parsed objects compare equal under Python's == semantics"
- `does_not_prove` = "strict JSON type identity: ... raw HTTP bytes are not compared either ..."

但 `test_data001.py` 的 `t11_scope()` 仍在生成旧结论：用例名
`the_default_query_returns_the_same_json_document`、`method` =
`parsed JSON equality (structure + values), not HTTP bytes`，注释也写着 "structure + values"。
于是重新生成的 `data001-tests.json` 与它本该支撑的报告互相矛盾。

## 改了什么

### 1. `t11_scope()`：注释

改前：`# R3: this is parsed-JSON equality (structure + values), NOT a byte compare of the HTTP bodies`

改后：明确写清比较是 **Python 对象 `==`**，弱于**严格 JSON 类型同一**（`True == 1`、`1 == 1.0`），
也不是 HTTP 报文字节比较（`stratz_probe.py` 用 `json.dumps(indent=1)` 重序列化，存档不是线路字节）。

### 2. `t11_scope()`：`method` 字段

```
Python object equality under == semantics; not strict JSON type identity or HTTP byte equality
```

### 3. `t11_scope()`：用例名

`the_default_query_returns_the_same_json_document` →
`the_default_query_returns_equal_python_objects`

### 4. `t11_scope()`：明细键名

`identical=same_doc` → `equal_by_python_eq=equal_by_eq`。键名叫 "identical" 时，读 JSON 的人
仍会理解为文档同一，与 `method` 自相矛盾。

### 5. 新增一条交叉断言（第 60 项）

`the_test_output_and_the_report_describe_the_same_comparison`：读报告的
`same_week_control.comparison_method`，要求

- `METHOD` 含 `Python object equality` / `strict JSON type identity` / `byte equality`；
- 报告 `what` 含 `Python object equality`，`what+proves+does_not_prove` 含 `strict JSON type identity`；
- 两侧都不出现旧词 `structure + values` / `same JSON document` / `parsed JSON equality`。

这条断言是「测试输出与报告口径一致」这个验收项的机器化检查，而不是靠比对两份文本。

### 6. 附带收尾（同一文件、同一类旧口径，请裁决）

`t9_report` 的 `the_report_proves_the_default_window_by_the_week_ordinal` 里还有
`identical=same`（同样暗示文档同一）。它在 `t11_scope()` 之外，严格说超出你给的改动点，
但属于同一类表述；只改了一个字典键名（`identical` → `equal_by_python_eq`），不动任何判定逻辑。
如果你认为不该动，撤销 `6f507fe` 这一个提交即可，其余修改不受影响。

## 变异探针（实测，不是断言）

把 `METHOD` 改回 R3 的 `parsed JSON equality (structure + values), not HTTP bytes`：

```
FAIL the_test_output_and_the_report_describe_the_same_comparison
59/60 passed
```

只红这一条，改回后 60/60。**已知边界**：用例名本身没有被断言守护（名字是同一个函数里写死的
字面量，自指式断言无法自证），名字的正确性靠代码评审，不靠测试。

## 重新生成的证据

`data001-report.json` 与 `data001-tests.json` 都绑到 `6f507fe`，`worktree_dirty=false`。
两份 JSON 都是 gitignore 的生成物，先提交源码再重跑，所以绑定值就是修复提交本身，且工作树仍为 0 行。

报告相对 R4 只有两处叶子变化：

```
$.commit       64d997a -> 6f507fe
$.generated_at 2026-12-12T16:06:20Z -> 2026-12-12T16:29:56Z
```

P0/P1 状态与 scope、`schema_version=2`、`comparison_method` 文本、anomalies 全部未变。

`data001-tests.json` 旧词计数（小写全文）：

```
identical 0 / same values 0 / same document 0
parsed json equality 0 / structure + values 0 / same_json_document 0
```

## 约束遵守

| 约束 | 状态 |
|---|---|
| 不重新抓取 | 未发起任何网络请求；报告与测试都只读 `samples/` |
| 不修改样本 | `samples/` 自 R2 起无 diff |
| 不改报告生成器 | `data001_report.py` 在 `64d997a..6f507fe` 内无 diff |
| 不改实验结论 | 报告除 commit/时间戳外零变化；P0/P1 仍是 PARTIAL GO 口径 |
| 不改 schema_version | 仍为 2 |
| 变更范围 | 仅 `poc/POC-DATA-001/tools/test_data001.py`（两个提交，同一文件） |

## 怎么复核

1. `changes.patch`：`64d997a..6f507fe`，只有 `test_data001.py` 一个文件。
2. `reports/data001-tests.json`：`results.scope` 里的
   `the_default_query_returns_equal_python_objects` 与
   `the_test_output_and_the_report_describe_the_same_comparison`。
3. `evidence/comparison-method-consistency.txt`：报告字段与测试输出并排，附旧词计数。
4. 自己复跑：`cd poc/POC-DATA-001 && python tools/data001_report.py && python tools/test_data001.py`
   （离线、无 token），应得 60/60。
