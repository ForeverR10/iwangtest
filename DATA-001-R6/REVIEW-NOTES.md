# DATA-001-R6 — 补齐比较口径交叉断言

## 一句话

R5 那条交叉断言把报告三个字段拼成一段文本再搜关键词，等于"任一处提到就算过"；R6 把三项主张
拆成 9 个具名子断言，每条只在**必须承载它的那个字段**上判定，并用四组负向变异证明删掉任一限制都会红。

## 问题（R5 的实测漏洞）

R5 的判定是：

```python
said = " ".join(cm[k] for k in ("what", "proves", "does_not_prove"))
"strict JSON type identity" in said        # 三个字段拼起来，任一处有就算过
and "byte" in dnp.lower()                  # 只要出现 byte 这个词
```

两个后果：

- `does_not_prove` 里把 `raw HTTP bytes are not compared either (…)` 删掉、只要句子里还留着
  "byte"（例如改成 "byte order within the response is not normalised"），断言仍然通过。
- 某项主张被搬进别的字段（例如把类型限制写进 `proves`），也仍然通过，而交付物想表达的是
  "`what` / `proves` / `does_not_prove` 各说各的那一句"。

实测：用 `6f507fe`（R5）的测试文件跑这个变异 → **60/60，无红**；用 R6 的测试文件 → **59/60**，
只有 `the_test_output_and_the_report_describe_the_same_comparison` 红。这就是本轮存在的理由。

## 改了什么（只改 `t11_scope()` 里这一条）

判定改为 9 个具名子断言，全部为真才算通过，失败时把子断言名写进 `failed`：

| # | 子断言 | 钉住的字段与措辞 |
|---|---|---|
| 1 | `what_names_python_object_equality` | 报告 `what` 含 `Python object equality` |
| 2 | `what_names_json_load_not_json_loads` | 报告 `what` 含 `json.load` 且**不含** `json.loads` |
| 3 | `proves_names_python_eq_semantics` | 报告 `proves` 含 `Python` + `==` + `semantics` |
| 4 | `does_not_prove_states_type_identity_limit` | 报告 `does_not_prove` 含 `strict JSON type identity` |
| 5 | `does_not_prove_states_http_bytes_limit` | 报告 `does_not_prove` 含 `HTTP bytes` 且含 `not compared`（两项都要，光有 "byte" 不算） |
| 6 | `method_names_python_object_equality` | 测试 `METHOD` 含 `Python object equality` |
| 7 | `method_excludes_type_identity` | 测试 `METHOD` 含 `not strict JSON type identity` |
| 8 | `method_excludes_http_byte_equality` | 测试 `METHOD` 含 `HTTP byte equality` |
| 9 | `no_retired_wording` | 两侧都不含 `structure + values` / `same JSON document` / `parsed JSON equality` |

用例名、组别、总数都不动，仍是 `scope` 组的第 4 条，全套仍是 **60 项**。

## 负向变异（实测，改的是报告副本，跑完按字节还原）

报告 `comparison_method` 逐项破坏，观察变红集合：

| 变异 | 改法 | 结果 | 红的用例 |
|---|---|---|---|
| A | `proves` → `the two parsed objects compare equal`（去掉 `Python's == semantics`） | 58/60 | 交叉断言 + `the_comparison_method_names_the_python_equality_limit` |
| B | `does_not_prove` → 删掉 `raw HTTP bytes are not compared either (…)`，改留 `byte order … is not normalised` | 59/60 | **只有**交叉断言（第 5 项） |
| C | `does_not_prove` → 删掉 `strict JSON type identity` 一句，保留 `retype` | 58/60 | 交叉断言（第 4 项）+ limit 断言 |
| D | `what` → `Python object equality on both archived samples`（去掉 `json.load`） | 58/60 | 交叉断言（第 2 项）+ `the_equality_claim_is_scoped_in_the_report` |

B 是隔离得最干净的一组：旧措辞复核项（要求 `byte`）依然通过，只有新的第 5 项把它抓住，
证明本轮补的是真空白，而不是重复检查。

报告副本每次都被还原，`bytes identical: True`；`data001-report.json` 最终只有
`$.commit`、`$.generated_at` 两个叶子相对 R5 变化。

## 约束遵守

| 约束 | 状态 |
|---|---|
| 不改样本 / 不重新抓取 | 全程无网络；只读 `samples/` |
| 不改报告生成器 | `data001_report.py` 在 `6f507fe..c659a9b` 内无 diff |
| 不改实验结论 / schema_version | 报告除 commit/时间戳外零变化；`schema_version=2` |
| 变更范围 | 仅 `poc/POC-DATA-001/tools/test_data001.py`（30 增 9 删） |

## 证据

- `changes.patch`：`6f507fe..c659a9b`，一个文件。
- `reports/data001-tests.json`：`results.scope` 里该用例的 `claims`（9 项）与 `failed`（空）。
- `evidence/probe-matrix.txt`：上表 + 旧/新断言对同一变异的对照实测。
- `evidence/comparison-method-consistency.txt`：报告字段与测试输出并排 + 旧词计数（应为 0）。
- 复跑：`cd poc/POC-DATA-001 && python tools/data001_report.py && python tools/test_data001.py`，应 60/60。
