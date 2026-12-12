# DATA-001-R4 审查说明

**一句话**：R3 的实验与结论不动，只把 `comparison_method` 的四个字段写到与代码行为完全一致——
`json.load` 而不是 `json.loads`，"Python `==` 语义"而不是"same values"，并显式写出
`true == 1`、`1 == 1.0` 这条类型限制。

- 产品提交：`64d997a`（父 `e35705a`，基线 `00c95fc`）
- 增量：4 个文件、+59 / −15 行；没有新查询、没有新样本、没有重抓
- 断言：**59/59**，报告与测试均绑定 `64d997a`、`worktree_dirty=false`
- `p0`/`p1` 的 status 与 scope 未动，`schema_version` 仍为 2

## 1. 你指出的两点，都成立

**（a）函数名。** R3 的 `what` 写 `json.loads`，但测试里 `load(name)` 实际调用的是
`json.load(open(...))`。只说清了"是解析后的比较"，没说清用的是哪个函数。

**（b）`==` 不是严格类型相等。** 这是更要紧的一条：`True == 1`、`1 == 1.0` 都为 `True`，
所以 `bool↔number`、`int↔float` 的改型不会被这条断言发现。R3 写"same document structure and
same values"，"values" 这个词在严格意义上过宽——它证明的是**两个 Python 对象在 `==` 语义下相等**。

## 2. 改后的字段（原文）

```json
"comparison_method": {
  "what": "Python object equality after json.load() on both archived samples",
  "proves": "the two parsed objects compare equal under Python's == semantics",
  "does_not_prove": "strict JSON type identity: Python == treats true and 1 as equal, and 1 and 1.0 as equal, so a bool/number or int/float retype would not be caught; raw HTTP bytes are not compared either (whitespace, key order, framing)",
  "why": "stratz_probe.py writes json.dumps(body, indent=1), so the archived file is a re-serialisation, not the wire bytes"
}
```

对照你的四条要求：`what` 改 `json.load` ✔；`proves` 改 Python `==` 语义、不再暗示严格类型 ✔；
`does_not_prove` 补 `true`/`1`/`1.0` 与 `bool/number`、`int/float` 改型 ✔；
文档 §3.4 与 `claim-scope.txt` 同步 ✔。

## 3. 顺手做的一个实测（不改结论，只把限制说清）

你提"需要结合实际样本确认"，我查了：

| 项 | 结果 |
|---|---|
| 三对样本的叶子类型 | 只有 `str` 与 `int`，**无 `bool`、无 `float`** |
| 类型严格的标准序列化比较（`sort_keys=True, separators=(',',':')`） | `lane` / `counter` / `synergy` **三对均相等** |

也就是说：`==` 的宽松语义在这三份文档上**咬不到**——没有 bool、没有 float，`str` 与 `int`
之间本来就不相等。所以本轮结论不依赖宽松语义；这条限制是**为将来样本写的**，写进报告是为了
下次有人拿带 `bool`/`float` 的样本套用这条断言时不会误判。

注意：这个旁证写在 `claim-scope.txt` 里，**没有**塞进 `comparison_method`。
报告字段保持保守表述，不让它再变成一次"说得比做的多"。

## 4. 新增断言

`the_comparison_method_names_the_python_equality_limit`：要求 `proves` 含 `Python` 与 `==`，
`does_not_prove` 含 `type`、`true`、`1.0`。

同时把 R3 那条 `the_equality_claim_is_scoped_in_the_report` 收紧：要求 `what` 含
`json.load`、**且不得出现 `json.loads`**、`does_not_prove` 含 `byte`。

（这条收紧立刻抓到我自己一次笔误：我原本在 `what` 里写"uses json.load, not json.loads"，
括号里那个 `json.loads` 字面量直接把断言弄红。去掉括号后通过——断言确实有牙。）

## 5. 变异探针（证明守卫会红）

| 注入 | `scoped` | `limit` |
|---|---|---|
| `proves := "same document structure and same values"` | pass | **FAIL** |
| `does_not_prove := "whitespace is not compared"` | **FAIL** | **FAIL** |
| `what := "parsed JSON equality (json.loads ...)"` | **FAIL** | pass |

加上 R3 的两条 P1 回流探针（注入"约为整周的五分之一"、"与显式查询逐字节相同"），
三条防线都实测会红。

## 6. 范围与状态

- 4 文件：`CHANGELOG.md`、文档 §3.4、`data001_report.py`、`test_data001.py`
- 未重抓、未改 R2 样本、未动 `p0/p1` 的 status/scope、未改 `schema_version`
- 58 → **59/59**，绑定 `64d997a`、`dirty=false`，工作树 0 行
- 分支 `task/DATA-001`：`bebbb26` → `f735993` → `dcc1bcb` → `e35705a` → **`64d997a`**
- `main` 仍 `00c95fc`；无 `accepted-poc-data-001`；DATA-002 未启动

## 7. 复核顺序

1. `evidence/claim-scope.txt` — R2→R3→R4 的表述阶梯 + 三条探针结果
2. `reports/data001-report.json` — `scope_controls.same_week_control.comparison_method`
3. `changed-files/test_data001.py` — 两条 comparison-method 守卫
4. `changed-files/DATA-001-free-data-source-validation.md` — §3.4 的 R3/R4 两段
