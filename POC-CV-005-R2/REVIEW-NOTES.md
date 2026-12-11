> 发布位置：GitHub `ForeverR10/iwangtest`，目录 `POC-CV-005-R2/`。
> 本文件是原 ZIP 交付说明的正文，仅更正了一处 commit 行（原写 `a30bbd7`，五份报告实际全部在 `cb9ba46` 上生成）。

# POC-CV-005-R2 交付说明

- 任务：补齐 `frame` 必需字段校验（R1 复审唯一阻塞项）
- 基线：`3cebf4c`（POC-CV-005-R1）
- 本轮 Commit：`cb9ba46`（`c79c9d2` 功能修正 + `a30bbd7`、`cb9ba46` 报告证据措辞与列表格式）
- 分支：`task/POC-CV-005`（未合并 `main`，未创建 `accepted` 标签）
- 工作树：干净（五份报告均 `commit=cb9ba46`、`worktree_dirty=False`）

## 1. 问题确认

你指出的边界成立。R1 的 `_check_frame()` 只调用
`_reject_extra(frame, FRAME_FIELDS, "frame")`，没有检查缺失，因此

```json
{"kind": "player_bar_contract", "contract_version": 1,
 "frame": {}, "slots": [ ... ]}
```

会一路通过 `load()`，四个 provenance 字段被当成"不存在也没关系"。槽位层
（`_check_slot`）当时已经"先查缺失、再查多余"，文档层靠 `kind` /
`contract_version` / `slots` 的逐项读取各自兜住，三层里只有 `frame` 缺了缺失
检查。所以报告里 "field set is exact" 的结论只覆盖了"不许多余"这一半。

## 2. 修正

`_reject_extra` 换成 `_require_exact(obj, allowed, where)`，**文档、槽、`frame`
三层共用**，检查顺序固定：

1. 缺失：`<where> is missing required field(s) <names>; the field set is exact
   in both directions (<allowed>)`
2. 多余：消息保持原样（`outside the contract`），原有三个用例的断言不变

`_check_frame()` 现在拒绝 `{"frame": {}}` 和任何缺字段的 frame：`source` /
`size` / `scale` / `scale_source` 必须齐全。`_check_document()` 顺带获得同一
检查——此前缺 `kind` 也会被拒，但报的是 `kind=None`，不指向"你少写了一个字段"。

字段**值**的语义没动：`scale: null` 仍是合法值（`build()` 在 info 不含 scale
时就是这么写的），缺 `scale` 这个键不是合法值。这是"精确字段集合"与"值校验"
两件事，本轮只统一前者。

## 3. 测试

新增 `load_refuses_missing_frame_fields`（`structural`）：

- 依次删除 `source` / `size` / `scale` / `scale_source`，`load()` 均须抛
  `ContractError`，且消息里点名被删的那个字段；
- 显式断言 `{"frame": {}}` 被拒（就是你举的那个结构）；
- 断言 `build()` 从稀疏 info（只给 `size`）仍产出四键齐全的 frame，所以正常
  输出与既有样本不受影响。

同时修了一处被这次修正暴露的夹具问题：`load_enforces_the_same_rules_as_build`
原本用 `"frame": {}`，加上缺失检查后会先被字段集合拦下，三条槽位规则（
`NotDrawn` 带身份、`Occupied` 空身份、重复 `slot_id`）实际一条都测不到。现改为
完整 frame，并在注释里写明为何必须完整。

`test_cv005` 从 27 项增至 **28 项**（structural 21 / dev_regression 4 /
synthetic 3）。

## 4. 契约样本兼容

`CONTRACT-SAMPLE.json` 用新代码从 `steam-ap-02` 重新生成，与 R1 包内样本
**字节一致**（2165 B，sha256 `1998983be1a65c0156f034de4169de4076af86abf5d8a424ca39a09738fc5ee6`）。
`build()` 的正常输出没有变化。

## 5. 报告口径

- `contract.field_set` 改为：`exact in both directions at document, slot and
  frame level: a missing field is refused, an extra field is refused, and a new
  field requires a contract_version bump`
- 新增 `contract.field_set_evidence`，`missing_fields` 与 `extra_fields` **两个键都是
  用例名的显式列表**（前者单元素，后者三项），不用任何缩写：
  `["load_refuses_missing_frame_fields"]`；
  `["load_refuses_extra_document_fields", "load_refuses_extra_slot_fields",
  "load_refuses_extra_frame_fields"]`
- 三条多余字段用例的 note 由 "exact at this level" 改为 "exact at this level
  in both directions"，不再暗示只查一半

## 6. 回归

| 套件 | 结果 |
|---|---|
| `test_cv005` | **28/28** |
| `test_cv004s1` | 22/22 |
| `test_r2` | 46/46（`tools_digest=9766908b458256f2`） |
| `test_cv002` | 64/64 |
| `test_cv003` | 40/40 |
| `probe_s1_regressions` | exit 0，10 项变异按声明变红，恢复后 22/22 |

`tools_digest` 由 `17d90bab3afa78dc` 变为 `9766908b458256f2`：本轮改了
`player_contract.py` 与 `test_cv005.py`，`test_r2` 对 `tools/*.py` 全体求摘要，
变化是预期的，46 项仍全绿。最后一次改动只碰了报告字符串，摘要仍会随之变化，
所以五份报告是在最终 commit 上一起重跑的。

## 7. 变异验证

| 变异 | 预期 | 实际 |
|---|---|---|
| A：`_check_frame` 退回 R1，只查多余字段 | 仅 `load_refuses_missing_frame_fields` 红 | 一致（四字段 `refused` 全 False） |
| B：`_require_exact` 里关掉缺失检查（三层同时失守） | 该用例红；槽位缺字段退化为 `KeyError` | 一致：该用例 + `load_refuses_to_infer_confirmation`（`KeyError: 'selection_confirmation'`） |

恢复后 28/28。两项原始输出在包内（`CV005-R2-MUT-A.txt` / `-B.txt`）。B 的第二
条红说明缺失检查还承担着"缺字段时报 `ContractError` 而不是漏 `KeyError`"的职责。

## 8. 未变的边界

- `player_slots.py` 零改动；阈值、槽几何、状态词表、识别行为均未变。
- 确认来源规则未动：`build()` 仍无条件 `Unknown`，不读原始记录的确认键。
- 场景/回归基线、CV-001~003、网格与索引未改。
- 未实现 `tentative` / `Disconnected`；未开游戏、未采集截图、未新增文档。

## 9. 包内容

- `CV005R2_DIFF.patch`：本轮 `3cebf4c..cb9ba46`（3 文件）
- `CV005_DIFF.patch`：累积 `676b7b7..cb9ba46`（4 文件）——最终复审用这一份
- 五份测试报告（`cv005` / `cv004s1` / `r2` / `cv002` / `cv003`）
- `S1-PROBE-cv005r2.txt`：S1 变异探针输出
- `CV005-R2-MUT-A.txt` / `-B.txt`：两项变异原始输出
- `CONTRACT-SAMPLE.json`：`steam-ap-02` 的真实契约文档（10 槽，全 `Unknown`，
  与 R1 样本字节一致）
- 本说明、`FILE_MANIFEST.txt`、`CHECKSUMS.sha256`

两份 patch 均通过 `git apply --check --reverse`。
