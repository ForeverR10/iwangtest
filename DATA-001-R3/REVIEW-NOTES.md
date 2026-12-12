# DATA-001-R3 审查说明

**一句话**：R2 的实验与结论不动，只改两处"说的比做的多"——把"响应逐字节相同"改成
"JSON 内容（结构与值）相同"，并把防回退断言的扫描范围从一个子集扩到整个报告对象。

- 产品提交：`e35705a`（父 `dcc1bcb`，基线 `00c95fc`）
- 增量：5 个文件、+94 / −21 行；没有新查询、没有新样本、没有重新抓取
- 断言：**58/58**，报告与测试均绑定 `e35705a`、`worktree_dirty=false`

## 1. 问题 A：措辞越界（已改）

你指出的成立。我的测试是 `json.load(a) == json.load(b)`，比较的是**解析后的对象**，
证明结构与值相同；它不比较空白、字段顺序、分帧。更进一步：`stratz_probe.py` 保存样本时是
`json.dumps(body, ensure_ascii=False, indent=1)`，**存档文件本身就不是原始 HTTP 字节**——
所以即使去比文件字节，也不是在比响应字节。

改动：

| 位置 | 原 | 现 |
|---|---|---|
| 文档 §1 边界 4 | 返回**逐字节相同**的响应 | 返回**内容相同**的响应：JSON 结构与值一致（解析后比较，非字节比对） |
| 文档 §3.4 表 6 行 | 响应**逐字节相同** | 响应 **JSON 内容（结构与值）相同**；解析后比较，非 HTTP 字节比对 |
| README 边界 4 | 与显式传该周逐字节相同 | 与显式传该周的响应 JSON 内容相同——结构与值，非字节比对 |
| CHANGELOG（R2 条目） | 三组响应**逐字节相同** | 三组响应 **JSON 内容（结构与值）相同**，并注明 R3 修正了此处说法 |
| `p0[3]` Evidence | 与显式传该周逐字节相同 | 与显式传该周的响应 JSON 内容（结构与值）相同（非 HTTP 字节比对） |

另外把口径做成**机器可读**，不再只写在散文里：

```json
"comparison_method": {
  "what": "parsed JSON equality (json.loads on both archived samples)",
  "proves": "same document structure and same values",
  "does_not_prove": "byte-level equality of the raw HTTP responses; whitespace, key order and framing are not compared",
  "why": "stratz_probe.py writes json.dumps(body, indent=1), so the archived file is a re-serialisation, not the wire bytes"
}
```

测试侧也把用例名改准：`the_default_query_equals_the_explicit_current_week` →
**`the_default_query_returns_the_same_json_document`**，并在断言里带
`method: "parsed JSON equality (structure + values), not HTTP bytes"`。

**结论没有变**：把窗口钉死的是回显周序号（`2971 == 1796860800 // 604800`），
不是"字节相等"这个说法。

## 2. 问题 B：扫描范围（已改）

原断言只拼了 `{reading, week_anom, p0}` 三块，注释却写"防止回退"。现在：

- 新增 `walk_strings(node, path)`，递归产出 `(json-path, string)`；
- 断言 `no_completion_ratio_or_byte_claim_anywhere_in_the_report` 遍历**整个报告对象**
  （`p0`、`p1`、`anomalies`、`probe_scope`、`cross_check`、`scope_controls`…全部），
  命中时把**具体字段路径**写进证据，便于定位；
- 违禁词：`fifth` / `1/5` / `五分之一` / `逐字节` / `byte for byte` / `byte-identical`
  （前三个防旧完成度表述，后三个防本轮修掉的越界措辞回流）。

## 3. 变异探针（证明守卫真的会红，而不只是"套件是绿的"）

把报告深拷贝后注入回归，再跑 `t9_report()`：

| 注入 | 新断言 | 旧断言（R2） |
|---|---|---|
| `p1[0].stratz.evidence += "；默认窗口约为整周的五分之一"` | **FAIL** | 通过（漏掉） |
| `p1[2].stratz.evidence += "；与显式查询逐字节相同"` | **FAIL** | 通过（漏掉） |
| `comparison_method.does_not_prove := "nothing"` | — | **FAIL**（新加的） |

前两行就是你担心的"从 `p1` 回流"，旧断言确实抓不到。

## 4. 范围

- 没有新查询、没有新样本、没有重新抓取；探针数仍 49。
- `p0[0]` 仍 `partial`；`scope` 设计与 `no_merged_bracket_cell_is_ever_available` 未动。
- R2 的同周配对、`cross_week_magnitude.reading` 未动。
- 报告 `schema_version` 仍为 2：本次是在 v2 内**新增子字段**（`comparison_method`），
  不影响 `p0/p1` 的 `status` / `scope` 消费方。

## 5. 复核顺序

1. `evidence/claim-scope.txt` — 口径表 + 变异探针结果，一页读完
2. `changed-files/test_data001.py` — `walk_strings()` 与两条守卫
3. `reports/data001-report.json` — `scope_controls.same_week_control.comparison_method`
4. 散文三处：文档 §3.4、README 边界 4、CHANGELOG

## 6. 状态

- 分支 `task/DATA-001`：`bebbb26` → `f735993` → `dcc1bcb` → **`e35705a`**
- `main` 仍 `00c95fc`；无 `accepted-poc-data-001`
- DATA-002 未启动
