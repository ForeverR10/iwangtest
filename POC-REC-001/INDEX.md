# POC-REC-001 — 位置级英雄推荐原型

Product repo: `iwang/DotaBpAssistant`, branch `task/REC-001` = `5ce2eae`
(parent `86d4f47` = DATA-003-S0-R2 head, which stays where it is; `main` = `c659a9b`).

## 一句话

给一个位置，按「该英雄在该位置的近期队伍胜率」给出候选短名单，并把样本量、区间、证据等级、与 50% 基线的差距逐行印出来。**不含任何成对项**。

## 结论（五个位置，结算周 1795651200）

| 位置 | 中位样本 | moderate+ 候选 | 能区分的名次 | TOP5 与第 6 名分差 |
|---|---|---|---|---|
| 1 | 99 | 65 / 127 | 1 | 0.02pp |
| 2 | 390 | 104 / 127 | 1 | 0.33pp |
| 3 | 268 | 82 / 127 | 2 | 0.06pp |
| 4 | 463 | 88 / 127 | 2 | 0.34pp |
| 5 | 243 | 75 / 127 | 1 | 0.33pp |

**五个位置的 TOP5 边界全部落在 0.5pp 以内。** 这个原型能给「这个英雄比位置中位数强」的判断，不能给「第 1 名比第 3 名好在哪」的判断。所以输出是**短名单**，不是排名。

## 复现（本目录自包含，不需要私有仓库）

```bash
python tools/recommend_cli.py --position 2      # 终端输出，见 cli-output.txt
python tools/test_recommend.py                  # 24/24
python tools/recheck.py                         # 55/55：README 引用的数字全部由 out/ 派生
```

`tools/` 里带 `pairs_model.py`（DATA-003），`s0/` 里带 `s0_report.py`、`r1_report.py` 与 303 场样本，路径回退按 `pairs_model._s0_tools()` 的既有三布局解析。

## 目录

| 文件 | 内容 |
|---|---|
| `README.md` | 完整说明：口径表、五个位置名单、真实陷阱、限制 |
| `REVIEW-NOTES.md` | 三个设计决策与理由；本轮没做什么；下一步 |
| `changes.patch` | `86d4f47..5ce2eae` 全量差异（13 文件，+5,007 行，`git apply --reverse --check` 通过） |
| `tools/recommend.py` | 候选、证据、排序、排除、可区分名次 |
| `tools/recommend_cli.py` | CLI 与终端渲染 |
| `tools/test_recommend.py` | 24 项 |
| `tools/build_out.py` | 重建 `out/` 与 `summary.json` |
| `tools/recheck.py` | README 数字回查（不存期望值，全部从 `summary.json` 派生） |
| `out/summary.json` | 五位置 + 排序对照 + 限制 |
| `out/recommend-position_{1..5}.json` | 每位置完整结果（含 withheld 与 excluded） |
| `out/example-draft.json` | 排除 visage/pudge/invoker 后的位置 2 |
| `cli-output.txt` / `test-output.txt` | 实跑输出 |
| `CHECKSUMS.sha256` | 逐文件 sha256，需在仓库根执行 `sha256sum -c` |

## 这一轮没有改动的东西

- `task/DATA-003` 停在 `86d4f47`，DATA-003-S0 的边界（0 可用对子）原样有效。
- `main` 仍是 `c659a9b`，无 `accepted` 标签。
- 没有新增审计器、没有改 `tier()` 阈值、没有改 `WIN_PRIOR` 默认值。
- 没有接实时 API、没有启动 DOTA2、没有引入新数据源。
